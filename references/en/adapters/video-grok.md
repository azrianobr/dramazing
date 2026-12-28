> Translated from [references/zh/adapters/video-grok.md](../../zh/adapters/video-grok.md), which is the source of truth.

# Generating video on the Grok website

Video is generated with the video feature (Imagine) of the Grok website, through its normal interface: upload the first frame, paste the prompt, choose the settings, click submit, and download with the page's own download button.

**Do not operate Grok with scripts.** On 12-22 its Acceptable Use Policy was checked (effective 2026-08-14, https://x.ai/legal/acceptable-use-policy ): it forbids accessing the service by unauthorized automated or non-human means, naming bots and scripts, and also forbids getting around rate limits. So do not run scripts in the page to submit, do not call the page's internal endpoints, and do not fetch videos in bulk with scripts. Whether a browser agent clicking on your behalf counts as authorized is not stated separately in the terms; read literally it may also be forbidden, so the account owner decides before using one. For automation, use the official API (billed by usage, with separate terms).

With a browser agent, do only what a person would do: click buttons, upload the image, type, click download. One clip at a time, at a low rate, with the account owner watching. On a CAPTCHA, a rate-limit message or a login request, stop and hand over to the account owner.

## Steps for each shot (submit only one at a time)

1. Reopen the Imagine page and switch to "Video". First clear any image and text left in the input box from the previous shot.
2. Upload the first frame through the upload button of the input box: `frames/<segment ID>/f<N>.png`. Convert a PNG over 2 MB to a JPG of about 400 KB first. Wait for the thumbnail to appear (about 30 seconds) and confirm there is exactly 1 image.
3. Paste the whole prompt of this shot into the input box, without line breaks.
4. Check the settings:
   - Resolution 1080p (set by the user on 12-22). The page sometimes drops to 720p by itself, so look every time.
   - Duration from this shot's `seconds`: 6, 10 or 15 seconds (the 15-second option exists only from 10-11). The page defaults to 6 seconds and the setting is shared between tabs, so change it by hand for a 10-second cut.
   - Aspect ratio of the work: 16:9, or 9:16 for vertical works. This option disappears once a first frame is attached: the video follows the first frame's ratio, so the first frame itself must have the right aspect.
   - Sound on ("video audio").
5. Click submit. Wait until the address bar changes to the real address containing `/post/`; one starting with `tmp_` does not count. Note the shot ID and the conversation id.
6. Wait for this one to finish before submitting the next. A 6-second shot takes about a minute and a half; a 10-second shot takes a little longer.
7. Download with the page's download button. The file is named after the conversation id (`grok-video-<conversation id>.mp4`); take the files in one by one with `ingest.sh $W --file <file> E01-03-s1`. "Delete video" sits right below the download button, so look before you click.

## Things to know

- **1080p is available only with a first frame alone, no reference images.** With reference images attached, only 720p is left.
- **Do not click "Optimize prompt"** (the wand icon next to the sound button; labelled 优化提示词 in the Chinese UI). It rewrites the whole prompt: it invents props that are not in the first frame, and it turns "performance note, never spoken aloud" into wording the model may read out. If you click it by mistake, click "Restore original prompt" in the same place, then check that the text in the input box matches `prompt`.
- **If the upload stalls** (the thumbnail is greyed out and the send button cannot be clicked), refresh the page and upload again. After a reconnect, an extra image may appear in the input box and the resolution drops to 720p; again, refresh and upload only one image.
- **Grok cannot "replace the subject and keep the motion identical to a source video".** It accepts only images, not a video as a motion reference. Keyframe mode plus a prompt written to the source's seconds pins only the one pose in the middle frame; Grok fills in the size and timing of every other move. 猫踢球 (10-13) replaced a dance teacher with a cat: the 6-second "浪子踢球" was roughly right, but one stretch had the wrong pose and the finish came about 0.5 seconds early, and the user gave up after seeing it. When the user wants "identical", say first that Grok gets only close, and recommend a dedicated motion-transfer tool.
- **If you click submit before the thumbnail appears, the page shows no error and the submission is lost** (《随叫随到》, twice). Leaving before you have the real address also loses it (《地瓜干》 s8, s11).
- **One submission may produce two videos.** The page has no setting for the number. Take in both, pick the one without burned-in subtitles and with the better performance, and keep the other as a spare; for rework, check the spare first.
- **After a disconnect, a timeout or an empty post page, look in the library first; do not resubmit right away.** Claim videos one by one against the first frames in `frames/`, and submit again only after confirming the video really is not there.
- **Only an image and no video usually means the concurrency limit.** When the page shows "too many requests", stop, wait for the previous one to finish and then submit; do not look for ways around it. In 《一百六》 14 cuts were submitted in a row, 8 came back image-only, and they were resubmitted as retractions, wasting 12 submissions. In 《贴牌》 an hour of "too many requests" in a row came from the settings, a repeated first frame and the way of submitting, not from the quota.
- **Generated, then withdrawn: the post keeps only the first-frame image.** This happened to 《三十年》 s2 more than ten times in a row: the page reached "generating 18%", then the video vanished; the server said it had generated a video but returned no file; a manual submission by the user did the same. For a while even the already successful s5, resubmitted unchanged, was withdrawn. Order of work: first resubmit a cut that already worked, unchanged, as a control. If the control is withdrawn too, the service is at fault; wait and retry, do not change the content. If the control works, then change the line or the framing (s2 went through first time after "月供六千三" became "一个月六千三"). Withdrawn and failed generations still use quota, so trial shots can go at 480p first.
- **The page may log out or switch to the English interface.** If it is logged out, stop and ask the user to log in; do not fill in the account or password for the user.
- **The preview box during generation is always landscape.** It is landscape for vertical videos too and does not mean you got a landscape video, so do not cancel (《老地方》 was cancelled by mistake once, at 3%).
- **Raw clip sizes.** Horizontal 1080p is 1920×1088; vertical 1080p is 1088×1920, and 720p is 704×1280. "Upscale" gives 1904×1072. The editing scripts scale and crop everything to the work's canvas, so no manual work is needed.
- **If a submission never produces a video and shows no error,** the first frame was most likely blocked by moderation, usually because a character looks like a minor. Do not resubmit in different ways to get around moderation. First find what is wrong with the first frame (childlike look, expression, freckles), redraw it following `prompt-rules.md`, and tell the user.
- **"No text of any kind" does not stop burned-in subtitles.** When you take clips in, look at the bottom third of every video; for how to prevent and repair it, see "Prevent burned-in subtitles, in this order" in `prompt-rules.md`.

## Keyframe mode and upscaling

- **Keyframe mode**: it has three slots: first frame, middle frame, last frame. The middle frame sits at its default position (3.0 seconds in a 6-second clip, 5.0 seconds in a 10-second clip, about 7.3 seconds in a 15-second clip). If you add the middle frame and then change the duration, the label can stay at the old time (猫踢球 still showed "3.0s" after switching to 10 seconds). Reload the page and upload again, and plan the timing only after the new time shows. Dragging a thumbnail scrambles the order of the whole set. The highest resolution is 720p. The last frame locks the composition, not the faces. See `one-take.md` (《夜馆》) and `showcase.md` (the transformations in 《狐月》) for how to use it.
  - Interface as of 10-12: the entry is the icon next to "Video", no longer under "+". Uploaded images default to the "reference" role. Click each thumbnail and set it to first, middle or last frame in its menu, or click the empty slot after the first frame before uploading. It is right when arrows appear between the three images and the middle frame shows its time. Clicking a thumbnail inserts an "Image N" tag into the input box; select all and replace it when you paste the prompt.
- **"Upscale → 1080p"** (升级): the "Upscale" menu on the video page. It takes about 30 seconds and adds a file `generated_video_1080_hd.mp4` (1904×1072). It only enlarges the picture. Frame count and motion stay the same, so cut points set on the 720p video work unchanged. For keyframe-mode videos, finish the 720p version first and upscale only after it is final.
- **"Extend"** (扩展): not tested.

## Stalled downloads

The download button keeps spinning and nothing lands after several minutes, or a 0-byte file lands: the page is waiting on Grok's file server, and more clicks only open more stalled requests.

1. Keep only one Grok page playing while you download: close the other tabs, or pause the video that is playing. The library and the Imagine home page load dozens of videos automatically; do not open them while downloading.
2. Click download once and check that the button starts spinning. If it does not, the click did not register; click again.
3. Download the next one only after the previous one has finished.
4. If nothing has landed after a few minutes, refresh this page, pause the video and click again. After a refresh the download often finishes at once.
5. Move a 0-byte file away before downloading again, or the next file lands with a `(1)` name.
6. If it still does not move after a refresh, the problem is probably on Grok's side; try again in a few minutes. The menu next to the button has "Delete video"; do not click it.
7. After downloading, check with `ffprobe` that the length is right.

## Recording usage

Grok's usage page (in the settings of the Imagine page) shows the percentage of this week's quota. Read it at three points:

1. Before the trial shot.
2. After the batch.
3. After rework.

Each time, append a line to `_logs/usage.tsv`:

```
time	event	ep	Imagine%	total%	note
2026-10-05T07:30	before batch	E05	0	0	weekly quota just reset
```

Subtract the readings to get this episode's video usage. For reference: about 0.2% to 0.3% per shot (10-second shots cost more), about 7% to 12% for an episode of 30 to 35 shots. Remake of 《渡口》 episode 1: 39 submissions (12 of them 10 s) used 7%.
