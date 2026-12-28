# H3 Opening Guard · 接续防亮斑

[中文使用说明](#中文使用说明) · [English guide](#english-guide) · [MITNC-1.0](LICENSE)

| 你的工作流 · Workflow | 搜索节点 · Search for | 作用 · Purpose |
| --- | --- | --- |
| Motion Context、普通视频片段 · Decoded clips | **H3 Opening Guard Universal** | 抑制片头局部亮斑 · Reduce local opening highlights |
| MiniMax H3 Director · 导演台 | **H3 Opening Guard** | 跳过开头空间调色，检查接缝 · Skip the opening grade and flag possible cuts |

## 中文使用说明

从 **1.1.1** 起，节点说明、参数和提示跟随 ComfyUI 界面语言，支持简体中文、繁體中文和英文。插件写入的报告统一使用英文，导演台原有的报告保持不变。

| 报告内容 | 含义 |
| --- | --- |
| `Adjusted 1/3` | 检查了开头 3 帧，其中 1 帧已调整 |
| `Unchanged` / `Skipped` / `Off` | 未检测到明确亮斑 / 输入不符合要求 / 已关闭或强度为零 |
| `possible cuts near segment 2, frame 1` | 第 2 段第 1 帧附近疑似跳镜，请回看 |
| `no abrupt jumps detected` | 接缝处未检测到明显跳变 |

### 安装

在 ComfyUI-Manager 搜索 `comfyui-h3-openingguard`，或在 ComfyUI 根目录执行以下命令。只需安装一次。重启后端，刷新网页，双击画布搜索上表中的节点。通用节点从 **1.1.0** 开始提供，仅使用 ComfyUI 环境中的 PyTorch 和 NumPy，无需下载模型、导演台或其他接续插件。

```sh
git clone https://github.com/Penumbrill/ComfyUI-H3-OpeningGuard.git custom_nodes/ComfyUI-H3-OpeningGuard
```

### 通用版 · H3 Opening Guard Universal

推荐搭配 [H3 Motion Context](https://github.com/NikoDemon80/ComfyUI-H3-Motion-Context)，也可接其他输出 `IMAGE` 帧序列的节点。

```text
片段 A ───────────────────────────────────────────→ 合并 A + B
片段 B → VAE 解码 → Motion Context Trim → Universal ──↗
                          └─ audio ──────────────→ 音频拼接
```

1. 把 Trim 的 `images` 接通用节点的 `images`，再把输出送去合并。其他工作流可直接接单段解码画面。每个后续片段各接一次。合并后再接只会检查整条视频的开头。
2. 从 `opening_frames = 1`、`strength = 0.50` 开始。若前 3 帧都有亮斑，可设为 3。片段至少需要检查帧数加 3 帧。把 `report` 接到文本预览可查看调整结果。
3. 若 Trim 有 `level_first_frame`，建议先单用其中一种校正，避免重复压暗。音频使用 Trim 的输出，保持原帧率。

节点用随后三帧估计局部亮度，检测到稳定区域短暂偏亮时才减弱亮斑。它会尝试对齐相机平移，仅对分析数据做匹配。输出保持原分辨率、帧数和帧序，不放大、不插帧、不二次采样。默认每个 RGB 通道最多减去 0.04（0–1 范围）。未命中或关闭时原样返回。命中时为保护其他分支会复制该段图像批次，长片段需留出相应内存或显存。

**限制**　运动、遮挡和真实闪光可能误判。手电筒、闪电或舞台灯光等刻意保留的光效建议关闭。全局曝光变化、持续过曝与已经丢失的高光细节不属于修复范围。

### 导演台版 · H3 Opening Guard

使用 [AIMixer 导演台](https://github.com/AIMixer/ComfyUI_MiniMaxH3_Director) 时推荐沿用原节点，默认不叠加通用版。下图折叠了导演台，方便看清连接。右侧的参考图校色为可选步骤。

![ComfyUI 实拍 · Director → H3 Opening Guard → ColorTransfer, Load Image → image_ref](docs/wiring.png)

| 从 | 接到 |
| --- | --- |
| 导演台第一个输出 `images` | **直连** H3 Opening Guard 的 `images` |
| H3 Opening Guard 的 `images` | 视频合成的 `images`，或原生 ColorTransfer 的 `image_target` |
| 可选的 Load Image 输出 `IMAGE` | ColorTransfer 的 `image_ref` |
| ColorTransfer 的 `image` | 视频合成节点的 `images` |

开启「段间引导」和后续段的「引用上段」，重新生成对应段。原节点通过提交钩子识别直连关系，在该导演台执行期间跳过 `match_export_opening_grade`，不改上游文件。所有共用此导演台的输出都会生效。接口不可用时保留原处理并记录警告。控制台的 `skipped spatial opening grade` 表示确实跳过了一次调色。

启用 `check_seams` 并选「全部导出」，把导演台的 `report` 接到文本预览。合并帧数匹配时，检查接续段开头最多 12 帧的突变。只提示疑似跳镜，不自动删帧或重跑。旧工作流可继续使用原节点。

## English guide

Since **1.1.1**, node labels, descriptions and tooltips follow the ComfyUI locale. English, Simplified Chinese and Traditional Chinese are included. Guard reports use English. The Director's own report is preserved.

### Installation

Search ComfyUI-Manager for `comfyui-h3-openingguard` or run the command below from your ComfyUI root. Restart the backend and refresh the browser. Both nodes come in one package. Universal requires version **1.1.0** or later and uses only the PyTorch and NumPy already in ComfyUI.

```sh
git clone https://github.com/Penumbrill/ComfyUI-H3-OpeningGuard.git custom_nodes/ComfyUI-H3-OpeningGuard
```

### Universal · decoded clips

Connect [H3 Motion Context Trim](https://github.com/NikoDemon80/ComfyUI-H3-Motion-Context)’s `images` or any single decoded continuation to **H3 Opening Guard Universal**. Send the output to your concatenation node. Repeat for each continuation **before** combining clips. Keep Trim’s audio connected to your audio chain. If Trim offers `level_first_frame`, try one correction at a time.

Start with `opening_frames = 1` and `strength = 0.50`. Increase the frame count only if a patch lasts longer. The node needs three more frames than the selected window. Connect `report` to a text preview for the outcome.

Universal uses three following frames as a local brightness baseline and estimates camera pans for analysis. It subtracts a smooth, bounded offset in stable areas, up to 0.04 per channel at default strength on a 0–1 scale. It leaves the remaining frames untouched. No resizing of output frames, resampling, interpolation between frames or audio processing. When disabled or uncertain, it passes the original batch through. A correction requires an extra copy of the clip in RAM or VRAM.

Fast movement, occlusion and intentional flashes can confuse detection. Bypass it for deliberate lighting effects. It cannot recover clipped detail or fix persistent overexposure.

### Director · original node

Connect the first `images` output of [MiniMax H3 Director](https://github.com/AIMixer/ComfyUI_MiniMaxH3_Director) **directly** to **H3 Opening Guard**, then to your video encoder. The screenshot above shows optional native grading. Route Guard to ColorTransfer’s `image_target`, Load Image to `image_ref`, and ColorTransfer to the encoder. Keep the original audio and frame rate connections.

Enable continuity and referencing the previous segment, then regenerate the continuation. A submission hook scopes the opening-grade bypass to this Director execution, affecting all its branches. No Director files are edited. Missing hooks produce a warning and leave the upstream behavior intact. Look for `skipped spatial opening grade` in the console. For optional cut detection, enable `check_seams`, select full export and preview Director’s `report`. When frame counts match, up to 12 opening frames per join are checked. No frames are removed or regenerated.

## License

Copyright © 2026 Penumbrill. [MIT + NO CLAUDE, MITNC-1.0](LICENSE) · Source available under the terms in LICENSE. 本项目使用附带排除条款的 MITNC-1.0，具体范围以协议原文为准。
