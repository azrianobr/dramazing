#!/usr/bin/env python3
"""成片逐句响度拉齐：按字幕时段逐句量 ebur128，和目标差超过阈值的句子加 volume，最后 1 毫秒起手限幅。

用法：python3 scripts/level.py --work works/<作品> [--ep 1] [--target -15.2] [--th 1]

- 原成片备份为 video/E01.final.pre-level.mp4，每次都从备份调，重复跑结果一样。
- 重新 assemble 之后再跑会自动刷新备份：调完会在 video/E01.final.level.json 记下成片的大小和修改时间，
  对不上就说明成片是新拼的，先把它当新备份。
- 只动音频，画面 -c:v copy。
"""
import argparse, json, os, re, shutil, subprocess

ap = argparse.ArgumentParser()
ap.add_argument('--work', required=True)
ap.add_argument('--ep', type=int, default=1)
ap.add_argument('--target', type=float, default=-15.2, help='目标响度 LUFS')
ap.add_argument('--th', type=float, default=1.0, help='差超过多少 dB 才动')
a = ap.parse_args()

ep = f'E{a.ep:02d}'
vd = os.path.join(a.work, 'video')
final = os.path.join(vd, f'{ep}.final.mp4')
raw = os.path.join(vd, f'{ep}.final.pre-level.mp4')
mark = os.path.join(vd, f'{ep}.final.level.json')
srt_path = os.path.join(vd, f'{ep}.srt')

def stamp(p):
    st = os.stat(p)
    return {'size': st.st_size, 'mtime': round(st.st_mtime, 3)}

done = None
if os.path.exists(mark):
    try: done = json.load(open(mark))
    except Exception: done = None
if not os.path.exists(raw) or done != stamp(final):
    shutil.copy2(final, raw)
    print('备份成片 →', raw)

srt = open(srt_path, encoding='utf-8').read()
its = re.findall(r'(\d\d):(\d\d):(\d\d),(\d+) --> (\d\d):(\d\d):(\d\d),(\d+)', srt)
ts = [(int(i[0])*3600 + int(i[1])*60 + int(i[2]) + int(i[3])/1000,
       int(i[4])*3600 + int(i[5])*60 + int(i[6]) + int(i[7])/1000) for i in its]
pat = re.compile(r'I:\s+(-?[\d.]+) LUFS')
chain = []
for k, (s, e) in enumerate(ts):
    o = subprocess.run(['ffmpeg', '-hide_banner', '-ss', str(s), '-t', str(e - s), '-i', raw,
                        '-af', 'ebur128', '-f', 'null', '-'], capture_output=True, text=True).stderr
    m = pat.findall(o)
    if not m: continue
    if float(m[-1]) <= -50:  # 不到 0.4 秒的短句 ebur128 量不出来，不能当成没声音去猛加
        print(f'{s:6.2f}s 量不出响度（字幕 {e - s:.2f} 秒），不调'); continue
    g = a.target - float(m[-1])
    if abs(g) <= a.th: continue
    s0 = max(0, s - 0.08)
    e0 = min(e + 0.25, ts[k+1][0] - 0.02) if k + 1 < len(ts) else e + 0.25
    chain.append(f"volume=enable='between(t,{s0:.3f},{e0:.3f})':volume={g:.1f}dB")
    print(f'{s:6.2f}s {g:+.1f} dB')
af = ','.join(chain + ['alimiter=limit=0.79:attack=1:level=false'])
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', raw, '-c:v', 'copy', '-af', af,
                '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', final], check=True)
json.dump(stamp(final), open(mark, 'w'))
print(f'✓ {final}（调了 {len(chain)} 句）')
