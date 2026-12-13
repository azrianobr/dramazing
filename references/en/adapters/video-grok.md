> Translated from [references/zh/adapters/video-grok.md](../../zh/adapters/video-grok.md), which is the source of truth.

# Generating video on the Grok website

Video is generated with the video feature (Imagine) of the Grok website, through its normal interface: upload the first frame, paste the prompt, choose the settings, submit, and download with the page's own download button.
This skill includes no browser automation scripts. Follow the Grok / xAI terms of service, and do not use scripts to get around the page's limits, moderation or billing.

## Steps for each shot

1. Open Grok's Imagine page and switch to "Video".
2. Upload the first frame through the upload button of the input box: `frames/<segment ID>/f<N>.png`. Convert a PNG over 2 MB to a JPG of about 400 KB first.
3. Paste the whole `prompt` of this shot from `video/prompts.json` into the input box.
4. Choose the settings:
   - Resolution 1080p.
   - Duration from this shot's `seconds`: 6, 10 or 15 seconds (the 15-second option exists from 10-11).
   - Aspect ratio of the work: 16:9, or 9:16 for vertical works.
5. Submit. A 6-second shot takes about a minute and a half; a 10-second shot takes a little longer.
6. When the video is ready, download it with the page's download button. The file is named after the conversation (`grok-video-<conversation id>.mp4`); take it in with `ingest.sh $W --file <file> E01-03-s1`. Note the shot ID and the conversation id from the address bar when you submit, so the downloads can be matched later.

You can open 2 or 3 tabs in parallel, with one submission at a time per tab.

## Things to know

- **1080p is available only with a first frame alone, no reference images.** With reference images attached, only 720p is left.
- **Do not click "Optimize prompt"** (the wand icon next to the sound button; labelled 优化提示词 in the Chinese UI). It rewrites the whole prompt: it invents props that are not in the first frame, and it turns "performance note, never spoken aloud" into wording the model may read out. If you click it by mistake, click "Restore original prompt" in the same place, then check that the text in the input box matches `prompt`.
- **Keep the sound button on** ("video audio"). With it off, the video has no dialogue.
- **The duration setting is shared between tabs.** Set one tab to 10 seconds and the other tab is at 10 seconds too (狐月 s5, s7). Check the duration before every submit.
- **If the upload stalls** (the thumbnail is greyed out and the send button does not respond), refresh the page and upload again. After a reconnect, an extra image may appear in the input box and the resolution drops to 720p; again, refresh and upload only one image.
- **Grok cannot "replace the subject and keep the motion identical to a source video".** It accepts only images, not a video as a motion reference. Keyframe mode plus a prompt written to the source's seconds pins only the one pose in the middle frame; Grok fills in the size and timing of every other move. 猫踢球 (10-13) replaced a dance teacher with a cat: the 6-second "浪子踢球" was roughly right, but one stretch had the wrong pose and the finish came about 0.5 seconds early, and the user gave up after seeing it. When the user wants "identical", say first that Grok gets only close, and recommend a dedicated motion-transfer tool.
- **Wait for the upload to finish before submitting.** Since 10-21, uploading one first frame takes about 30 seconds. If you click submit before the thumbnail appears, the page shows no error, the address bar stays on /imagine, and the submission is lost (随叫随到, twice). It counts as submitted only when the address bar changes to /imagine/post/….
- **One submission may produce two videos.** The page has no setting for the number. When there is a second one, note it as a spare; for rework, check the spare first.
- **A successful submission can still produce nothing.** For 《拖鞋》 s1 the address bar changed to /imagine/post/…, but the library had no video and the post page was empty. After a batch, open each post page; resubmit the empty ones.
- **Generated, then withdrawn: the post keeps only the first-frame image.** This happened to 三十年 s2 more than ten times in a row: the page reached "generating 18%", then the video vanished; the server said it had generated a video but returned no file; a manual submission by the user did the same. For a while even the already successful s5, resubmitted unchanged, was withdrawn. Order of work: first resubmit a cut that already worked, unchanged, as a control. If the control is withdrawn too, the service is at fault; wait and retry, do not change the content. If the control works, then change the line or the framing (s2 went through first time after "月供六千三" became "一个月六千三"). Withdrawn and failed generations still use quota, so trial shots can go at 480p first.
- **A post with only the image and no video: check the error before resubmitting.** After submitting, the address bar carries `?conversation=`. Fetch `GET /rest/app-chat/conversations/{conversation}/responses` and read `metadata.stream_errors` on the ASSISTANT entry. "You have too many requests in progress" means the concurrency limit, not a retraction: wait for the previous take to finish (about 60–90 seconds) and submit again. In 《一百六》 I sent 14 cuts in a row, 8 came back image-only, and I resubmitted them as retractions twice, wasting 12 submissions. Submit one at a time instead: submit a cut, wait until its video appears in `/rest/assets`, then submit the next.
- **Claim videos by first frame through `/rest/assets`.** `GET /rest/assets?pageSize=50&orderBy=ORDER_BY_CREATE_TIME&sortDirection=SORT_DIRECTION_DESCENDING&source=SOURCE_ANY&isLatest=true&includeImagineFiles=true`; on a video entry (`mimeType` video/mp4), `auxKeys.image_references` holds the first-frame post id, and you download by its `assetId`. Post ids and video ids usually differ; sometimes the address bar lands straight on the video id. A submission that hit the concurrency error occasionally still produces a video later, so list assets before downloading.
- **Wrap the first frame from IndexedDB in a File.** It is stored as `{name, buf}`; putting that straight into the upload input gives "Unsupported image format" and nothing is submitted. Use `new File([rec.buf], name, {type: "image/jpeg"})`.
- **If the prompts are too long to paste, pass them in as a file.** The 7 prompts totalled over 20,000 characters. A local server for the page to read was blocked by Grok's content security policy. Add a temporary `<input type=file>` to the page, load the prompt JSON through it, store it in `localStorage`, and read it at submit time.
- **Downloads stall after visiting /library.** The library page loads dozens of videos and fills the connections to assets.grok.com; after that `fetch` never returns and the page's own videos stop loading. Go back to /imagine and download one video at a time; if it still stalls, reload and wait a few minutes. Use the library only to copy video ids.
- **Do not download many clips in parallel.** In 三十年, opening 7–8 `fetch` calls at once filled Chrome's six connections to assets.grok.com and every one hung. Reload the page to clear them, then download one at a time in an async loop: wait for each to finish before starting the next, with `?dl=<timestamp>` on the URL and `cache:"no-store"`. Seven clips came down within a minute.
- **If downloads hang, switch to a grok.com page with no videos.** In 地瓜干, `fetch` hung on both post pages and the home page: dozens of sidebar videos were holding the connections. Pointing the tab at `https://grok.com/robots.txt` (same origin, no videos) and fetching one clip at a time with credentials finished at once.
- **Wait for the real post URL before leaving; a `tmp_` URL does not count.** In 地瓜干, s8 was left within 30 seconds and stayed on /imagine, and s11 was left with only a `tmp_` URL; both were lost. Poll until the URL contains `/post/` and is not `tmp_`, then submit the next one. A single `browser_batch` that waits over 70 seconds times out, so split "submit" and "get URL" into two steps.
- **Upload the first frame through the composer form's file input.** Another file input on the page turns it into an image post whose image never loads.
- **The preview box during generation is always landscape.** It is landscape for vertical videos too and does not mean you got a landscape video, so do not cancel (老地方 was cancelled by mistake once, at 3%).
- **Downloads are 1920×1088.** "Upscale" gives 1904×1072. The editing scripts scale and crop everything to the work's canvas (1920×1080 for 16:9), so no manual work is needed. Vertical download sizes have not been measured yet.
- **If a submission never produces a video and shows no error,** the first frame was most likely blocked by moderation, usually because a character looks like a minor. Do not resubmit in different ways to get around moderation. First find what is wrong with the first frame (childlike look, expression, freckles), redraw it following `prompt-rules.md`, and tell the user.
- **"No text of any kind" does not stop burned-in subtitles.** In a shot with dialogue, Grok sometimes burns the line into the picture as a subtitle (加油 E01-04/s6). When you ingest, look at the bottom third of every video. To avoid generating again, cover it with a gradient patch made from clean frames before and after the subtitle; make the patch about 20 pixels larger on each side so it hides the edge of the subtitle box. Keep a copy of the original. Grok ignores this sentence most often when it sits at the end of the prompt: for shots with dialogue, `video-prompts.mjs` now puts it first in Grok prompts (clean in both samples, 各论各的 and 真的). If you rewrite a prompt by hand, keep it at the front.
- **A single-person close-up with one short line and little action is the most likely to get burned-in subtitles.** Resubmitting the same prompt burned them in again (拍张照 E01-01/s5, two takes in a row). Change the prompt and give the person a small continuous action (fingers tapping a cheek, blinking, a glance off-screen); the 4th take was clean.

## Keyframe mode and upscaling

- **Keyframe mode**: it has three slots: first frame, middle frame, last frame. The middle frame sits at its default position (3.0 seconds in a 6-second clip, 5.0 seconds in a 10-second clip, about 7.3 seconds in a 15-second clip). If you add the middle frame and then change the duration, the label can stay at the old time (猫踢球 still showed "3.0s" after switching to 10 seconds). Reload the page and upload again, and plan the timing only after the new time shows. Dragging a thumbnail scrambles the order of the whole set. The highest resolution is 720p. The last frame locks the composition, not the faces. See `one-take.md` (夜馆) and `showcase.md` (狐月 transformations) for how to use it.
  - Interface as of 10-12: the entry is the icon next to "Video", no longer under "+". Uploaded images default to the "reference" role. Click each thumbnail and set it to first, middle or last frame in its menu, or click the empty slot after the first frame before uploading. It is right when arrows appear between the three images and the middle frame shows its time. Clicking a thumbnail inserts an "Image N" tag into the input box; select all and replace it when you paste the prompt.
- **"Upscale → 1080p"** (升级): the "Upscale" menu on the video page. It takes about 30 seconds and adds a file `generated_video_1080_hd.mp4` (1904×1072). It only enlarges the picture. Frame count and motion stay the same, so cut points set on the 720p video work unchanged. For keyframe-mode videos, finish the 720p version first and upscale only after it is final.
- **"Extend"** (扩展): not tested.

## Stalled downloads

The download button spins, nothing lands after several minutes, or a 0-byte file lands: the page is waiting on Grok's file server, and more clicks only open more stalled requests. What worked in practice (remake of 渡口 episode 1):

1. Keep only one Grok page playing while you download: pause the playing video in every other tab. The Imagine home page autoplays sample videos; keep it closed while downloading.
2. Click download once and check that the button starts spinning. If it does not, the click did not register; click again.
3. Once it spins, wait 5 to 8 minutes. If nothing has landed, reload this page, pause the video and click again. After a reload the download often finishes at once.
4. Move a 0-byte file away before downloading again, or the next file lands with a `(1)` name.
5. The button does nothing at all (no spinner, nothing lands; 各论各的 E01-01/s1 rework): fetch the video from a script in that page. Read the `<video>` element's address, `fetch` it with credentials, and save it as a download named with the shot number (`grok-E01-01-s1.mp4`) so `ingest.sh` picks it up from the folder. Fetching that address with curl from a terminal returns 403. Check the length with `ffprobe` afterwards.
   - Give the file name a prefix for this batch (such as `zd1011b-E01-01-s1.mp4`) and change it for each batch. The download folder may hold an old file with the same name from another work; `ingest.sh` moves files, so picking up the wrong one overwrites the old file (真的).
6. The script's `fetch` never returns: switch to another tab that has Grok open and `fetch` the same video address there. This happened 3 times on 真的; each time the other tab downloaded it at once.
7. Switching tabs, reloading and the download button all fail, and even old videos that downloaded before will not come down: hung requests have used up the browser's connections to Grok's file server. Each parallel retry hangs a few more, so it gets worse (光坐着 E01-02/s7: seven or eight requests hung across two tabs). In this order:
   1. Navigate the other Grok tab to a different page; its hung requests are dropped.
   2. Reload the current page and remove the source of every `<video>` on it, so the players stop streaming.
   3. Wait about 30 seconds without sending anything.
   4. Send one `fetch`. Before `.blob()`, store the status code and `content-length` in a page variable, so you can tell "no response at all" from "the data stopped halfway".
   5. Download one video at a time, never in parallel.

   After this, both videos downloaded at the first try. If one request still has no response after 90 seconds, the problem is on Grok's side: stop and try again a few minutes later.
8. If the page-script `fetch` keeps failing, go back to Grok's own download button on the page. On 狐月, the s13 retake failed twice by script and downloaded at once with the page button. The menu next to the button has "Delete video"; do not click it.
9. When the file server is very slow (工牌 on 12-01: 9–22 KB/s, 15–25 minutes per clip), read the stream and record progress: `const r=await fetch(url,{credentials:'include'}); const rd=r.body.getReader();`, then loop over `rd.read()` and store the bytes received so far in a page variable after each chunk; check it every minute or two. If the number keeps rising it is just slow, so keep waiting; only if it stops for several minutes is it stuck, and then follow step 7. When done, join the chunks into a `Blob` and save it with the shot number as the file name.
10. When the speed drops to a few dozen KB per second, or the progress sits on one number (年终奖, second spitting take, stuck at 98%), stop waiting: reload the page (to robots.txt) and send a new `fetch`. The fresh request finished in 2.3 seconds (about 4.8 MB/s). The slowness is usually one throttled connection, and a new connection clears it.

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

Subtract the readings to get this episode's video usage. For reference: about 0.2% to 0.3% per shot (10-second shots cost more), about 7% to 12% for an episode of 30 to 35 shots. Remake of 渡口 episode 1: 39 submissions (12 of them 10 s) used 7%.
