# H3 Opening Guard · 接续防亮斑

[中文使用说明](#中文使用说明) · [English guide](#english-guide) · [MITNC-1.0](LICENSE)

当上一段的灯光、窗户或天空在下一段开头留下亮斑时，可以用这个节点跳过 [MiniMax H3 Director](https://github.com/AIMixer/ComfyUI_MiniMaxH3_Director) 的开头空间调色。可选的接缝检查会在导演台报告中标记疑似跳镜的位置。

If a bright area from the previous shot lingers at the start of a continuation, this node lets you skip the Director’s opening grade. An optional check flags sudden visual changes near joins in the Director report.

![ComfyUI 实拍 · Director → H3 Opening Guard → ColorTransfer, Load Image → image_ref](docs/wiring.png)

## 中文使用说明

### 安装

**推荐搭配接续插件使用。** 想用本节点防亮斑，推荐 [AIMixer 导演台](https://github.com/AIMixer/ComfyUI_MiniMaxH3_Director) 的「段间引导」。如果只需要独立的音画接续，也可以选择 [H3 Motion Context](https://github.com/NikoDemon80/ComfyUI-H3-Motion-Context)。请按导演台提示，避免在同一套 ComfyUI 中同时安装两者。

> 当前版本的防亮斑和接缝检查只支持导演台。单独使用 Motion Context 时，Guard 仅透传图像。

1. 在导演台工作流中确认第二段能引用上一段。
2. 在支持 Git 链接的安装器中粘贴本仓库地址，或进入 **ComfyUI 根目录**执行以下命令。两种方式任选一种。
3. 重启 ComfyUI 后端，刷新网页。双击画布搜索 `H3 Opening Guard`。不需要额外模型。

```sh
git clone https://github.com/Penumbrill/ComfyUI-H3-OpeningGuard.git custom_nodes/ComfyUI-H3-OpeningGuard
```

### 接线

上图折叠了导演台，方便看清端口。右侧的 `ColorTransfer` 和下方的 `Load Image` 是 ComfyUI 原生节点。防亮斑本身不需要参考图。

| 从 | 接到 |
| --- | --- |
| 导演台的第一个输出 `images` | **直接**连接 H3 Opening Guard 的 `images` |
| H3 Opening Guard 的 `images` | ColorTransfer 的 `image_target` |
| Load Image 的 `IMAGE` | ColorTransfer 的 `image_ref` |
| ColorTransfer 的 `image` | 原视频合成节点的 `images` |

音频和帧率沿用原来的接线。图中校色示例为 `reinhard_lab`、`per_frame`、强度 `0.40`。不需要全片校色时，直接把 Guard 输出接到视频合成节点即可。

### 使用与验证

- **防亮斑 / enabled** 默认开启。把「段间引导」和后续段的「引用上段」打开，重新生成要检查的接续段。首段没有上段可匹配，旧缓存里的画面也不会被改写。
- **接缝检查 / check_seams** 默认开启。选「全部导出」，把导演台的 `report` 接到文本预览。合并帧数与分段匹配时，检查接续段开头最多 12 帧。快速运镜、闪光可能误报，缓慢漂移可能漏报。它只提示位置，不自动删帧或重跑。
- **对比效果** 时保持种子和其他选项相同，关闭防亮斑或旁路节点后重跑同一段。报告中的 `H3 Opening Guard · ON` 表示已启用。控制台出现 `skipped spatial opening grade` 才表示实际跳过了一次处理。
- **分组开关可选**。图中使用 [Danbooru Gallery](https://github.com/Aaalice233/ComfyUI-Danbooru-Gallery) 的组忽略管理器。只把 Guard 放进「接续防亮斑」，另把 Load Image 与 ColorTransfer 放进「参考图校色」，再把这两个组分别加入管理器。

<img src="docs/switch.png" width="490" alt="组忽略管理器中独立开启的接续防亮斑与参考图校色 / Independent group switches">

## English guide

### Installation

**Recommended continuation setup.** Use the built-in continuity controls in [AIMixer MiniMax H3 Director](https://github.com/AIMixer/ComfyUI_MiniMaxH3_Director) for opening protection. For standalone video and audio continuation, [H3 Motion Context](https://github.com/NikoDemon80/ComfyUI-H3-Motion-Context) is another option. Director advises against installing both in the same ComfyUI environment.

> This version requires Director for both opening protection and seam checks. With Motion Context alone, Guard passes images through unchanged.

1. In your Director workflow, check that the second segment can reference the previous segment.
2. Use a Git URL installer or run the following command from the **ComfyUI root**.
3. Restart the backend, refresh the browser and search for **H3 Opening Guard**. No additional model is needed.

```sh
git clone https://github.com/Penumbrill/ComfyUI-H3-OpeningGuard.git custom_nodes/ComfyUI-H3-OpeningGuard
```

### Wiring and controls

The first screenshot shows a collapsed Director. Connect its first output, `images`, **directly** to Guard. For optional reference grading, route Guard to the built-in ColorTransfer’s `image_target` and Load Image’s `IMAGE` to `image_ref`. Send the result to your video encoder. The example uses `reinhard_lab`, `per_frame` and strength `0.40`. Without reference grading, connect Guard straight to the encoder. Keep the original audio and frame rate connections.

- **enabled** defaults to on. Enable continuity and reference the previous segment. Regenerate the continuation. The first segment and already rendered files are unaffected. For a comparison, bypass Guard or switch it off and rerun the same segment with the same seed.
- **check_seams** defaults to on. Select full export and connect Director’s `report` to a text preview. When segment counts match the merged video, the check looks at up to 12 opening frames per active join. A flash or fast pan can trigger a warning. Gradual drift can go unnoticed. No frames are cut or regenerated.
- **Verification** — `H3 Opening Guard · ON` indicates activation. The console message `skipped spatial opening grade` confirms an actual skip. The optional [Group Ignore Manager](https://github.com/Aaalice233/ComfyUI-Danbooru-Gallery) shown above controls Guard and the two reference nodes in separate groups.

### Compatibility · 兼容性

Tested with ComfyUI 0.42.5 and [Director 6aad6da](https://github.com/AIMixer/ComfyUI_MiniMaxH3_Director/commit/6aad6da). On submission, a prompt hook reads the direct link and inline switches, then scopes a runtime wrapper around `match_export_opening_grade` to that Director execution. All branches sharing the Director see the same result. The IMAGE tensor passes through unchanged. The node cannot repair an existing video, force continuous camera motion, or fix audio. If the upstream hook is missing, the node logs a warning and passes images through.

插件在提交时识别直连节点和节点内开关，在对应导演台执行期间跳过调色，不修改导演台文件。同一导演台的所有输出分支共享效果。节点不放大、不二采、不处理音频，也无法修复已导出的视频。上游接口缺失时会警告并透传图像。升级前的工作流仍可使用 `extra.H3_OpeningGrade = false`，换成可视化节点后请移除旧标记。

## License

Copyright © 2026 Penumbrill. [MIT + NO CLAUDE, MITNC-1.0](LICENSE) · Source available under the terms in LICENSE. 本项目使用附带排除条款的 MITNC-1.0，具体范围以协议原文为准。
