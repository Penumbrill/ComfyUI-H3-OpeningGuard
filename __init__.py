"""H3 Opening Guard for decoded clips and AIMixer MiniMax H3 Director."""
from contextvars import ContextVar
from functools import wraps
import json
import logging
import sys

import numpy as np
import nodes
from server import PromptServer
from .universal import H3OpeningGuardUniversal

log = logging.getLogger("H3-OpeningGuard")
_DIRECTOR = "MiniMaxH3Director"
_KEY = "_h3_opening_guard_v1"
_scope = ContextVar("h3_opening_guard", default=False)


class H3OpeningGuard:
    CATEGORY = "MiniMaxH3"
    FUNCTION = "forward"
    RETURN_TYPES = ("IMAGE",)
    RETURN_NAMES = ("images",)
    DESCRIPTION = (
        "Skip the Director's local color adjustment at the start of each continuation. "
        "Connect Director.images directly to this node before running the workflow."
    )

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "images": ("IMAGE", {"tooltip": "Connect the first image output of MiniMax H3 Director directly."}),
            "enabled": ("BOOLEAN", {"default": True, "label_on": "ON", "label_off": "OFF",
                         "tooltip": "Skip the opening grade during generation. Existing frames pass through unchanged."}),
            "check_seams": ("BOOLEAN", {"default": True,
                         "tooltip": "Flag possible jumps in the Director report when exporting all clips. No frames are removed."}),
        }}

    def forward(self, images, enabled=True, check_seams=True):
        return (images,)


NODE_CLASS_MAPPINGS = {
    "H3OpeningGuard": H3OpeningGuard,
    "H3OpeningGuardUniversal": H3OpeningGuardUniversal,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "H3OpeningGuard": "H3 Opening Guard",
    "H3OpeningGuardUniversal": "H3 Opening Guard Universal",
}


def _seam_note(plan, frames, lengths, is_active):
    # Only merged, timeline-ordered output can be mapped to UI group numbers.
    if (plan.export_mode != "all" or not lengths or len(lengths) < 2
            or len(lengths) != len(plan.segments) or frames is None
            or sum(lengths) != len(frames) or frames.ndim != 4):
        return ""
    checked, alerts, cut = 0, [], 0
    for i in range(1, len(lengths)):
        cut += lengths[i - 1]
        if not is_active(plan, plan.segments[i]) or min(lengths[i-1:i+1]) < 5:
            continue
        # Inspect a small thumbnail of each frame. Never alter the original tensor.
        n, m = min(18, lengths[i - 1]), min(24, lengths[i])
        clip = frames[cut-n:cut+m, ::max(1, frames.shape[1]//72),
                      ::max(1, frames.shape[2]//128), :3]
        rgb = clip.detach().float().cpu().numpy()
        # Remove global exposure steps, then compare against nearby motion.
        centered = rgb - rgb.mean(axis=(1, 2), keepdims=True)
        delta = np.abs(np.diff(centered, axis=0)).mean(axis=(1, 2, 3)) * 255
        lo, hi = n-1, min(n+11, len(delta))
        peak = lo + int(delta[lo:hi].argmax())
        nearby = np.delete(delta, peak)
        checked += 1
        if delta[peak] > max(18., 3.5 * np.percentile(nearby, 80)):
            alerts.append(f"segment {i+1}, frame {peak-lo+1}")
    if alerts:
        return "Seam check: review possible cuts near " + "; ".join(alerts) + "."
    if checked:
        return f"Seam check: no abrupt jumps detected in the first 12 frames (joins checked: {checked})."
    return ""


def _install():
    # Director imports the grade function by name. Wrap that local symbol only.
    cls = nodes.NODE_CLASS_MAPPINGS.get(_DIRECTOR)
    module = sys.modules.get(getattr(cls, "__module__", ""))
    execute = getattr(module, "execute_director_plan_core", None)
    if getattr(execute, "_opening_guard", False):
        return True
    core = sys.modules.get(getattr(execute, "__module__", ""))
    grade = getattr(core, "match_export_opening_grade", None)
    active = getattr(core, "is_continuity_active", None)
    if not callable(grade) or not callable(execute):
        log.warning("No compatible Director found. Passing images through unchanged.")
        return False

    @wraps(grade)
    def guarded(*args, **kwargs):
        if _scope.get():
            body = args[0] if args else kwargs.get("body")
            if body is not None:
                log.info("H3-OpeningGuard: skipped spatial opening grade")
                return body
        return grade(*args, **kwargs)

    @wraps(execute)
    def scoped(plan, *args, **kwargs):
        raw = getattr(plan, "raw", None)
        mode = raw.get(_KEY) if isinstance(raw, dict) else None
        enabled = mode in ("guard", "check")
        token = _scope.set(enabled)
        try:
            result = execute(plan, *args, **kwargs)
        finally:
            _scope.reset(token)
        if enabled and isinstance(result, tuple) and len(result) >= 5 and isinstance(result[3], str):
            note = ""
            if mode == "check" and callable(active):
                try:
                    note = _seam_note(plan, result[0], result[4], active)
                except Exception:
                    log.warning("Seam check unavailable", exc_info=True)
            header = "H3 Opening Guard · ON" + ("\n" + note if note else "")
            result = (*result[:3], header + "\n" + result[3], *result[4:])
        return result

    scoped._opening_guard = True
    core.match_export_opening_grade = guarded
    module.execute_director_plan_core = scoped
    return True


def _on_prompt(request):
    # The IMAGE node runs after Director. Inspect the submitted graph *before*
    # execution so the upstream sampler can opt out. Bypassed nodes are absent.
    graph = request.get("prompt") if isinstance(request, dict) else None
    if not isinstance(graph, dict) or not any(
        isinstance(n, dict) and n.get("class_type") == _DIRECTOR for n in graph.values()
    ):
        return request
    modes = {}
    for entry in graph.values():
        if not isinstance(entry, dict) or entry.get("class_type") != "H3OpeningGuard":
            continue
        inputs = entry.get("inputs", {})
        if not isinstance(inputs, dict) or inputs.get("enabled", True) is not True:
            continue
        link = inputs.get("images")
        if not isinstance(link, (list, tuple)) or len(link) != 2 or link[1] != 0:
            continue
        key = str(link[0])
        if not isinstance(graph.get(key), dict) or graph[key].get("class_type") != _DIRECTOR:
            log.warning("Wire Director.images directly to H3 Opening Guard.")
            continue
        modes[key] = modes.get(key, False) or inputs.get("check_seams", True) is True

    # Only pre-node workflows use the legacy flag. A bypassed visible node
    # must never fall back to the old opt-out preference.
    workflow = request
    for field in ("extra_data", "extra_pnginfo", "workflow"):
        value = workflow.get(field)
        workflow = value if isinstance(value, dict) else {}
    metadata = workflow.get("extra")
    legacy = isinstance(metadata, dict) and metadata.get("H3_OpeningGrade") is False
    if legacy and not any(isinstance(n, dict) and n.get("type") == "H3OpeningGuard"
                          for n in workflow.get("nodes") or []):
        for key, entry in graph.items():
            if isinstance(entry, dict) and entry.get("class_type") == _DIRECTOR:
                modes.setdefault(key, True)

    # An execution-only field makes the Director's Comfy cache key change
    # with the switch. No workflow file or other in-flight prompt is modified.
    for key, entry in graph.items():
        if not isinstance(entry, dict) or entry.get("class_type") != _DIRECTOR:
            continue
        inputs = entry.get("inputs")
        data = inputs.get("timeline_data") if isinstance(inputs, dict) else None
        if not isinstance(data, str) or (key not in modes and _KEY not in data):
            continue
        try:
            timeline = json.loads(data)
        except ValueError:
            continue
        if not isinstance(timeline, dict):
            continue
        timeline.pop(_KEY, None)
        if key in modes and _install():
            timeline[_KEY] = "check" if modes[key] else "guard"
        entry["inputs"]["timeline_data"] = json.dumps(timeline, ensure_ascii=False, separators=(",", ":"))
    return request


PromptServer.instance.add_on_prompt_handler(_on_prompt)
