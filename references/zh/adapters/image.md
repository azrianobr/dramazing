# 出图适配

出图这一步只认结果：每张图是一个 PNG，放在任务单 `tasks.json` 里这张图的 `target` 位置（`sheets/C01.png`、`frames/E01-03/f1.png`）。用什么工具出都行。

出图工具要能做到两件事：

- **能传参考图。** 分镜图要参照人物、场景、道具的设定图，脸和服装才能前后一致。不能传参考图的工具，人物每张都会变样。
- **能按作品画幅出图。** 分镜图就是视频的首帧，比例要和成片一致：`project.json` 的 `aspect`，不写是 16:9 横图，竖屏作品是 9:16。设定图不进成片，一律 16:9。

## 四种方式

用 `--provider` 选，或者写在 `project.json` 的 `images.provider` 里。

### manual：手动出图（默认）

```bash
node scripts/frames.mjs batch --work $W --only "E01-01/"
```

把这一轮要出的图导出到 `_handoff/images/`，每张一个 `.txt`，里面写着提示词、要按顺序上传的参考图、出好后放到哪。拿去任何出图工具里出：ChatGPT、Midjourney、即梦、可灵、ComfyUI 都行。出好后放回来：

```bash
node scripts/frames.mjs place --work $W --target frames/E01-01/f1.png --from ~/Downloads/xxx.webp
```

`place` 会把 jpg / webp 转成 PNG、放到位置、在任务单里记为完成。位置上已有旧图时，旧图改名为 `.v<N>.png` 留着。

### cmd：接你自己的命令行

有能在命令行出图的工具或 API，就在 `project.json` 里写一个命令模板：

```json
"images": {
  "provider": "cmd",
  "cmd": "my-image-tool --prompt-file {prompt} --ref {refs} --out {out}"
}
```

| 占位符 | 换成 |
|---|---|
| `{prompt}` | 提示词文件的路径（已经拼好画风句） |
| `{refs}` | 参考图路径，空格分隔，按顺序 |
| `{out}` | 输出路径，相对作品目录 |
| `{work}` | 作品目录 |

命令在作品目录里执行，结束后 `{out}` 存在就算成功。失败时错误输出存在 `_logs/img-*.err`。

### codex：Codex CLI 内置出图（实测过）

《渡口》6 集用的是这一种。要装好 [Codex CLI](https://github.com/openai/codex) 并登录。参考图用 `-i` 传进去，一张图约 2 到 4 分钟，`--jobs 3` 并行。每张图的用量记在 `_logs/images-usage.jsonl`。

### openai：OpenAI 图像接口（官方，或兼容的服务；两种都实测过）

不经过 Codex，直接调图像接口：有参考图时用 `/images/edits`，参考图按顺序上传；没有时用 `/images/generations`。一张图约 20 到 40 秒，`--jobs 3` 并行。

```json
"images": {
  "provider": "openai",
  "baseUrl": "https://api.openai.com/v1",
  "model": "gpt-image-2.6-sunburst",
  "fallbackModel": "gpt-image-2.5-sunburst",
  "quality": "high",
  "longEdge": 2048
}
```

- `baseUrl` 不写就是 OpenAI 官方地址；接兼容的服务时换成它的地址，型号名按那个服务的写法（有的要带 `openai/` 前缀）。
- 主模型用不了时，脚本自动改用 `fallbackModel` 再出一次：余额不足（402、quota），或服务还不认这个模型（not supported、model_not_found）。2026-11-05 实测：兼容服务的模型列表里已经有 `openai/gpt-image-2.6-sunburst`，出图接口却回「not supported」，就是靠这条退回 2.5 继续出图。
- 密钥只从环境变量 `DZ_IMAGES_KEY` 读，不写进任何文件。不用 `OPENAI_API_KEY`，因为 Codex CLI 也读这个变量，设了它，Codex 可能改成按 API 计费。
- 尺寸按这张图的画幅算好再传：分镜图按作品画幅，设定图按 16:9，长边默认 2048（竖屏 9:16 是 1152×2048），可用 `images.longEdge` 改，`images.size` 写死时以它为准。Sunburst 自定义尺寸的要求：宽高都是 16 的倍数，最长边不超过 3840，长边不超过短边的 3 倍，总像素在 655,360～8,294,400 之间；脚本按这几条取整，比例超过 3 倍时按 3 倍出。以前不传尺寸，出来是 941×1672，比 Grok 的 1080p 还小。提示词末尾的「画面比例」那句照样留着，出好的图比例偏差超过 3% 会提醒。
- 质量档位默认传 `high`。不传时服务端按 `auto` 自己挑：《三十年》首帧整张出时多是中档，`fix` 改图时常落到最低档（输出 129–301 个图像 token，整张出是 1158），画面发糊。要省额度就在 `images.quality` 写 `medium` 或 `low`。
- 每张图的耗时、实际尺寸，以及服务端返回的型号、质量档位、尺寸，记在 `_logs/images-usage.jsonl`。
- macOS 上 `baseUrl` 是局域网地址时，终端 App 要在「系统设置 → 隐私与安全性 → 本地网络」里打开，否则报 `EHOSTUNREACH`。

## 改一张图：fix

```bash
node scripts/frames.mjs fix --work $W --target frames/E01-03/f2.png --prompt <文件>
```

原图自动作为参考图 1。提示词文件只写要改的那一处，`fix` 会套上固定句式：只改这一处，人物身份、构图、光线、服装保持原图不变。一次只改一处，要改两处就跑两次。要从头重画、不带原图，加 `--raw`。走 `codex`、`cmd`、`openai` 时可用。

## 挑机位：grid

```bash
node scripts/frames.mjs grid --work $W --from frames/E01-03/f1.png --name 楼道
node scripts/frames.mjs grid --work $W --name 楼道 --crop 2,3
```

拿一张场景设定图或首帧当参考图 1，出一张 16:9 宫格图：同一场景、同样的人，只换机位高度和景别。末尾那句换成宫格专用的「几行几列、格间细白线、不加文字」。`manual` 时导出说明到 `_handoff/grid/<名字>.txt`。走 `openai` 经兼容服务实测过（《大水》办公区，两个人物，1 张）。

出图时同时写下 `_handoff/grid/<名字>.json`，记几行几列、每行每列是什么。`--crop 行,列`（从 1 数）只切图、不出图：沿格间白线切出那一格，存成 `<名字>-r<行>c<列>.png`；白线没找全就等分切、四边往里收 2%。没有 `.json` 时按 3 行 4 列算。切出的格约 400×300，比例也不是作品画幅，只当机位参考。

## 换工具时注意

- **第一集先出 1 段对照。** 看脸、服装、场景和设定图是否一致，再批量。
- **人物不一致**，先检查参考图有没有传进去、顺序对不对（设定图在前）。
- **年轻女性**的设定图和首帧写明「二十出头的成年女子，神情克制」，否则有的视频工具会判成未成年人拒绝出片。见 `../prompt-rules.md`。
