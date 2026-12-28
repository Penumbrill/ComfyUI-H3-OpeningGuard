"""Conservative, per-clip highlight suppression for ComfyUI IMAGE batches."""
import numpy as np
import torch
import torch.nn.functional as F


def _translations(frames):
    """Estimate confident camera pans for analysis only, in whole pixels."""
    b, h, w, _ = frames.shape
    shifts = [(0, 0)] * b
    if min(h, w) < 128:
        return shifts
    step = max(2, min(8, (max(h, w) + 319) // 320))
    # Coarse phase correlation, followed by an integer search on a sparse
    # grid. Require a strong peak and a large reduction in the residual.
    planes = []
    for frame in frames:
        small = F.avg_pool2d(frame[..., 1].float()[None, None], step)[0, 0]
        planes.append(small.cpu().numpy())
    planes = np.stack(planes)
    if not np.isfinite(planes).all():
        return shifts
    planes -= planes.mean((1, 2), keepdims=True)
    win = np.outer(np.hanning(planes.shape[1]), np.hanning(planes.shape[2]))
    ft = np.fft.rfft2(planes * win)
    cross = ft[1:] * ft[0].conj()
    corr = np.fft.irfft2(cross / np.maximum(np.abs(cross), 1e-8),
                         s=planes.shape[-2:], axes=(-2, -1))
    limit = min(96, min(h, w) // 6)
    margin = limit + step + 1
    y = torch.linspace(margin, h-margin-1, 32, device=frames.device).long()
    x = torch.linspace(margin, w-margin-1, 44, device=frames.device).long()
    ref = frames[0, y[:, None], x, 1].float()
    offsets = torch.arange(-step, step+1, device=frames.device)
    oy, ox = torch.meshgrid(offsets, offsets, indexing="ij")
    for k, response in enumerate(corr, 1):
        if response.max() < .14:
            continue
        peak = np.unravel_index(response.argmax(), response.shape)
        dy, dx = ((p if p <= s//2 else p-s)*step for p, s in zip(peak, response.shape))
        if max(abs(dy), abs(dx)) > limit:
            continue
        err = (frames[k, y[:, None], x, 1].float() - ref).abs().mean()
        if err < .008:
            continue
        yy = y[None, :, None] + dy + oy.reshape(-1, 1, 1)
        xx = x[None, None, :] + dx + ox.reshape(-1, 1, 1)
        costs = (frames[k, yy, xx, 1].float() - ref).abs().mean((1, 2))
        idx = int(costs.argmin())
        if costs[idx] < min(.028, .55 * float(err)):
            shifts[k] = (int(dy + oy.flatten()[idx]), int(dx + ox.flatten()[idx]))
    return shifts


def _tiles(frames):
    # Sample fixed points in each tile. Only the detection grid is reduced.
    _, h, w, _ = frames.shape
    rows, cols = max(4, min(24, h // 12)), max(4, min(40, w // 12))

    def points(size, count):
        return ((torch.arange(count * 8, device=frames.device) + .5)
                * (size / (count * 8))).long()

    y, x = points(h, rows), points(w, cols)
    shifts = _translations(frames)
    sampled = []
    for frame, (dy, dx) in zip(frames, shifts):
        yy, xx = y + dy, x + dx
        patch = frame[yy.clamp(0, h-1)[:, None], xx.clamp(0, w-1), :3].float()
        sampled.append(patch)
    rgb = torch.stack(sampled).cpu().numpy()
    luma = rgb @ np.array([.2126, .7152, .0722], dtype=np.float32)
    grid = luma.reshape(len(frames), rows, 8, cols, 8).transpose(0, 1, 3, 2, 4).reshape(
        len(frames), rows, cols, 64)
    # Ignore borders that have no corresponding area in another frame.
    for dy, dx in shifts:
        if dy:
            edge = int(np.ceil(abs(dy) * rows / h))
            grid[:, slice(-edge, None) if dy > 0 else slice(0, edge)] = 0
        if dx:
            edge = int(np.ceil(abs(dx) * cols / w))
            grid[:, :, slice(-edge, None) if dx > 0 else slice(0, edge)] = 0
    return grid, shifts


def _detect(grid, count):
    # Estimate a positive, spatially smooth excess only where the following
    # three frames agree. Do not copy colour, shapes or texture from them.
    ref = np.median(grid[count:], axis=0)
    drift = np.median(np.ptp(grid[count:], axis=0), axis=-1)
    delta = grid[:count] - ref
    level = np.median(delta, axis=-1)
    scatter = np.median(np.abs(delta - level[..., None]), axis=-1)
    maps = []
    previous = None
    for k in range(count):
        # Reject large changes of lighting and cuts. Require a fading signal
        # that starts on the very first delivered frame.
        if np.mean(np.abs(level[k]) > .018) > .50:
            break
        # A moving patch usually has a bright trailing side and a dark
        # leading side. Leave these ambiguous cases alone.
        if np.sum(level[k] < -.018) >= max(3, .5 * np.sum(level[k] > .018)):
            break
        good = ((level[k] > .018) & (level[k] < .19)
                & (scatter[k] < .012) & (drift < .015)
                & ((delta[k] > .010).mean(axis=-1) >= .83))
        if previous is not None:
            good &= (previous > 0) & (level[k] <= previous + .008)
        # Suppress isolated tiles and moving boundaries.
        pad = np.pad(good.astype(np.int8), 1)
        votes = sum(pad[i:i+good.shape[0], j:j+good.shape[1]]
                    for i in range(3) for j in range(3))
        good &= votes >= 4
        if not good.any():
            break
        previous = np.where(good, level[k], 0)
        maps.append(np.minimum(previous, .08))
    return maps


class H3OpeningGuardUniversal:
    CATEGORY = "MiniMaxH3"
    FUNCTION = "correct"
    RETURN_TYPES = ("IMAGE", "STRING")
    RETURN_NAMES = ("images", "report")
    DESCRIPTION = (
        "Reduce brief bright patches in stable areas at the start of a decoded clip. "
        "Connect after trimming and before joining clips. No Director required."
    )

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "images": ("IMAGE", {"tooltip": "One decoded continuation with the overlapping frames removed."}),
            "enabled": ("BOOLEAN", {"default": True,
                "tooltip": "Turn off to pass the clip through unchanged."}),
            "opening_frames": ("INT", {"default": 1, "min": 1, "max": 8,
                "tooltip": "Number of opening frames to check. The next three frames provide the reference."}),
            "strength": ("FLOAT", {"default": .5, "min": 0., "max": 1., "step": .05,
                "tooltip": "Maximum reduction per RGB channel is 0.08 times this value on a 0 to 1 scale."}),
        }}

    @torch.no_grad()
    def correct(self, images, enabled=True, opening_frames=1, strength=.5):
        if not enabled or strength <= 0:
            return images, "Off"
        n = min(8, max(1, int(opening_frames)))
        if (images.ndim != 4 or images.shape[-1] < 3 or len(images) < n + 3
                or min(images.shape[1:3]) < 32 or not images.is_floating_point()):
            return images, f"Skipped: provide at least {n+3} floating-point RGB frames of 32 x 32 pixels or larger."
        grid, shifts = _tiles(images[:n+3])
        if not np.isfinite(grid).all():
            return images, "Skipped: invalid pixel values."
        maps = _detect(grid, n)
        if not maps:
            return images, "Unchanged: no clear local bright patch detected."

        # The input can be shared by other branches. Allocate only on a hit.
        out = images.clone()
        for i, field in enumerate(maps):
            field = torch.from_numpy(field).to(images.device)[None, None]
            shade = F.interpolate(field, size=images.shape[1:3], mode="bilinear",
                                  align_corners=False)[0, 0]
            if shifts[i] != (0, 0):
                shade = torch.roll(shade, shifts[i], dims=(0, 1))
            rgb = out[i, ..., :3]
            # Bound by the darkest channel so that neutral subtraction
            # preserves RGB differences without clipping a colour channel.
            amount = torch.minimum((shade * min(1., strength)).to(rgb.dtype),
                                   rgb.amin(dim=-1).clamp_min_(0))
            rgb.sub_(amount.unsqueeze(-1))
        return out, f"Adjusted {len(maps)}/{n} opening frames."
