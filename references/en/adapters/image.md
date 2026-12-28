> Translated from [references/zh/adapters/image.md](../../zh/adapters/image.md), which is the source of truth.

# Image adapters

The image step cares only about the result: each image is a PNG at the image's `target` location in the task list `tasks.json` (`sheets/C01.png`, `frames/E01-03/f1.png`). Any tool will do.

The image tool must be able to do two things:

- **Accept reference images.** Storyboard frames must follow the character, scene and prop sheets, so faces and costumes stay consistent. With a tool that cannot take reference images, characters look different in every image.
- **Make images in the work's aspect ratio.** A storyboard frame is the video's first frame, so its aspect ratio must match the final cut: `aspect` in `project.json`, 16:9 landscape when left out, 9:16 for vertical works. Sheets never reach the final cut and stay 16:9.

## Four providers

Choose one with `--provider`, or set it in `images.provider` in `project.json`.

### manual: make images by hand (default)

```bash
node scripts/frames.mjs batch --work $W --only "E01-01/"
```

This exports the images for this round to `_handoff/images/`, one `.txt` per image, containing the prompt, the reference images to upload in order, and where to put the result. Make them in any image tool: ChatGPT, Midjourney, Jimeng, Kling and ComfyUI all work. Then put each one back:

```bash
node scripts/frames.mjs place --work $W --target frames/E01-01/f1.png --from ~/Downloads/xxx.webp
```

`place` converts jpg / webp to PNG, puts it in place and marks the task done in the task list. If an old image is already there, it is renamed `.v<N>.png` and kept.

### cmd: your own command line

If you have an image tool or API that runs from the command line, write a command template in `project.json`:

```json
"images": {
  "provider": "cmd",
  "cmd": "my-image-tool --prompt-file {prompt} --ref {refs} --out {out}"
}
```

| Placeholder | Replaced with |
|---|---|
| `{prompt}` | Path of the prompt file (the style sentence is already added) |
| `{refs}` | Reference image paths, space-separated, in order |
| `{out}` | Output path, relative to the work directory |
| `{work}` | The work directory |

The command runs in the work directory. It counts as a success if `{out}` exists when it finishes. On failure, the error output is saved in `_logs/img-*.err`.

### codex: Codex CLI built-in image generation (tested)

The 6 episodes of *Dukou (渡口)* used this provider. Install [Codex CLI](https://github.com/openai/codex) and log in. Reference images are passed with `-i`. An image takes about 2 to 4 minutes; `--jobs 3` runs them in parallel. Usage for each image is logged in `_logs/images-usage.jsonl`.

### openai: OpenAI Images API (official, or a compatible service; both tested)

Calls the image API directly, without Codex: `/images/edits` when there are reference images (uploaded in order), `/images/generations` when there are none. About 20 to 40 seconds per image; `--jobs 3` runs them in parallel.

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

- Without `baseUrl`, the official OpenAI address is used. For a compatible service, put its address here and use its spelling of the model name (some need an `openai/` prefix).
- If the primary model is unusable, the script retries once with `fallbackModel`: when credit runs out (402, quota) or when the service does not yet accept the model (not supported, model_not_found). Tested on 2026-11-05: the compatible service listed `openai/gpt-image-2.6-sunburst` in its model list but its image endpoints answered "not supported", and this rule kept images coming from 2.5.
- The key is read only from the environment variable `DZ_IMAGES_KEY` and is never written to a file. It is not `OPENAI_API_KEY`, because Codex CLI reads that variable too and may switch to API billing when it is set.
- The size is computed from each image's aspect and sent: storyboard frames use the work's aspect, sheets use 16:9, and the long edge defaults to 2048 (1152×2048 for vertical 9:16). Change it with `images.longEdge`; a fixed `images.size` wins. Sunburst custom sizes must have width and height in multiples of 16, a longest edge of at most 3840, a long edge at most 3 times the short edge, and 655,360 to 8,294,400 pixels in total; the script rounds to these rules and caps ratios beyond 3:1 at 3:1. Without a size the images came out 941×1672, smaller than Grok's 1080p. The "aspect ratio" line at the end of the prompt stays, and an image more than 3% off the target ratio gets a warning.
- Quality defaults to `high`. Without it the service picks `auto` on its own: in *三十年* whole frames mostly came out mid-tier, and `fix` edits often dropped to the lowest tier (129–301 output image tokens against 1158 for a whole frame) and looked soft. To save credit, set `images.quality` to `medium` or `low`.
- Each image's time, actual size, and the model, quality and size the service reports are logged in `_logs/images-usage.jsonl`.
- On macOS, if `baseUrl` is a local-network address, turn the terminal app on under System Settings → Privacy & Security → Local Network, or the call fails with `EHOSTUNREACH`.

## Changing one image: fix

```bash
node scripts/frames.mjs fix --work $W --target frames/E01-03/f2.png --prompt <file>
```

The original goes in as reference image 1. The prompt file names only the one thing to change; `fix` wraps it in a fixed form: change only this, keep the person's identity, framing, lighting and costume as in the original. Change one thing per run; for two changes, run it twice. To redraw from scratch without the original, add `--raw`. Works with `codex`, `cmd` and `openai`.

## Choosing angles: grid

```bash
node scripts/frames.mjs grid --work $W --from frames/E01-03/f1.png --name corridor
node scripts/frames.mjs grid --work $W --name corridor --crop 2,3
```

Takes a scene sheet or a first frame as reference 1 and makes one 16:9 grid: the same scene and the same people, with only the camera height and shot size changing. The closing sentence is replaced by a grid-only one (rows and columns, thin white lines between panels, no text). With `manual` it exports a brief to `_handoff/grid/<name>.txt`. Tested through a compatible service with `openai` (the 《大水》 office, two people, one image).

It also writes `_handoff/grid/<name>.json` with the row and column labels. `--crop row,col` (counting from 1) only cuts, it makes no image: it cuts that cell along the white lines and saves `<name>-r<row>c<col>.png`; if the lines are not all found it splits evenly with a 2% inset on each side. Without the `.json` it assumes 3 rows × 4 columns. A cell is about 400×300 and not in the work's aspect: use it only as an angle reference.

## When you switch tools

- **Make 1 segment first in the first episode, and compare.** Check that faces, costumes and sets match the sheets, then generate the batch.
- **If characters are inconsistent**, first check that the reference images were passed in, and in the right order (sheets first).
- **For a young woman**, write "an adult woman in her early twenties, with a restrained expression" in the sheet and the first frame. Otherwise some video tools judge her a minor and refuse to generate. See `../prompt-rules.md`.
