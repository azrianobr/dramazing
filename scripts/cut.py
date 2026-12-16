#!/usr/bin/env python3
"""把视频工具出的镜头（Grok 6/10 秒、其他工具 5/10 秒等）按分镜时长剪短、拼成段：有台词的镜头至少留到台词说完（whisper 测），
多出来的时间从无台词镜头里扣（每个镜头最少 2 秒，project.json 的 minShot 可改）。镜头原片在 <dir>/E02-03/s1.mp4（ingest.sh 收进来的）。
手工修正写在 <dir>/fix.json：{"E01-06": {"skip": [2], "fix": {"1": 4.0}, "in": {"3": 1.25}, "extra": {"5": 4.5}}}
  skip=不用的镜头号，fix=强制时长（秒），in=从原片第几秒开始取（默认 0，动作来得晚时用），extra=分镜外追加的镜头（号: 时长，接在段尾），
  speed=加速系数（号: 1.2；画面和声音同一个系数，口型不错位，音高不变）
--rate 4.0：有台词的镜头按实测语速自动加速到每秒约 4.0 字（只加不减，系数上限 1.3，再快人物动作就假；project.json 的 maxSpeed 可改）；fix.json 的 speed 优先。
  不写 --rate 时用 project.json 的 cutRate（定稿的语速存进项目，重剪不会漏）；--rate 0 = 这次不自动加速
  写了 fix（强制时长）的镜头照样自动加速，fix 是加速后的成片秒数
project.json 写了 cutTail（秒）时，有台词的镜头按「台词说完 + cutTail」切，不再至少留到分镜时长（台词后人物干站着会显得拖）。
画布按 project.json 的 aspect（不写是 16:9，长边 1920）。插入镜头（cut.insert）直接取作品目录里的素材，按分镜时长、insert.fit 放进画布；
贴屏（cut.screen 写了 file 和 corners）把素材按四个角贴到镜头里的屏幕上。素材没有声音时垫静音。
盖画面（cut.cover）：这一切的人物镜头照常剪、声音照常用，从第 cover.at 秒起画面换成录屏，盖完再回到人物（台词说到一半切到录屏）；
这一切至少留到 at + 录屏时长，原片不够长就把录屏截短
转场（cut.transition = {"type": "dissolve" | "fadewhite" | "fadeblack", "seconds": 0.3}）：进入这一切时用叠化、闪白或黑场，
转场以剪点为中心，前后各借原片的一半时长，所以剪点和段长不变；段首那一切的转场留一截「引入」给 assemble.mjs 和上一段接
用法：cut.py --work <作品目录> --ep 1 [--dir video] [E01-02 E01-03 ...]（不写段号 = 整集）"""
import argparse, json, math, os, re, subprocess, sys, tempfile
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dzlang import load, L, T, units, canvas, cut_tail, max_speed, min_shot, cut_rate, insert_of, cover_of, title_of, title_image, chat_frames, ffmpeg_fit, IMAGE_EXT
ap = argparse.ArgumentParser(); ap.add_argument('--work', required=True); ap.add_argument('--ep', type=int, default=1)
ap.add_argument('--dir', default='video'); ap.add_argument('--rate', type=float, default=None); ap.add_argument('segs', nargs='*'); a = ap.parse_args()
WORK = os.path.abspath(a.work); W = os.path.join(WORK, a.dir); load(WORK); CW, CH = canvas()
SPMAX, MINSHOT = max_speed(), min_shot()
RATE = a.rate if a.rate is not None else (cut_rate() or 0)
if a.rate is None and RATE: print(T(f'自动加速：用 project.json 的 cutRate {RATE}', f'auto speed-up: cutRate {RATE} from project.json', f'자동 가속: project.json의 cutRate {RATE}'))
WD = os.path.expanduser(os.environ.get('WHISPER_MODELS', '~/models/whisper'))
ep = next(e for e in json.load(open(f'{WORK}/storyboard.json'))['episodes'] if e['ep'] == a.ep)
plan = {s['id']: [c['seconds'] for c in s['cuts']] for s in ep['segments']}
CUTS = {s['id']: s['cuts'] for s in ep['segments']}
SEGS = [s['id'] for s in ep['segments']]
XF = ('dissolve', 'fadewhite', 'fadeblack')
def trans_of(c):
    t = c.get('transition') if isinstance(c, dict) else None
    return t if t and t.get('type') in XF and t.get('seconds', 0) > 0 else None
def half(t):
    """转场一半的时长，取整到帧格（至少 1 帧）：前一切多留这么长、后一切提前这么长"""
    return max(1, round(t['seconds'] * 12)) / 24 if t else 0.0
def kept_trans(seg):
    """这一段每个保留下来的切的「进入转场」：被 skip 的切上写的转场挪到下一个保留的切"""
    sk, out, carry = FIX.get(seg, {}).get('skip', []), {}, None
    for i, c in enumerate(CUTS[seg]):
        t = trans_of(c) or carry
        if i + 1 in sk: carry = t; continue
        out[i + 1], carry = t, None
    return out
P = json.load(open(f'{W}/prompts.json'))
FIX = json.load(open(f'{W}/fix.json')) if os.path.exists(f'{W}/fix.json') else {}
# 哪个镜头有台词：优先看 video-prompts 写的 shots.json；旧作品没有它，就在提示词里找带引号的台词
SHOTS = json.load(open(f'{W}/shots.json')) if os.path.exists(f'{W}/shots.json') else None
LETTER = {'zh': '[一-鿿]', 'ko': '[가-힣]'}.get(L()['whisper'], '[A-Za-z]')

def has_lines(key):
    if SHOTS is not None and key in SHOTS: return any(l.get('say') for l in SHOTS[key].get('lines') or [])  # 只有动作没有台词的节拍 say 是空的，不算台词
    return bool(re.search(r'[“"「][^"”」]*' + LETTER, P.get(key, {}).get('prompt', '')))

def speech_end(f, skip=0):
    """台词起止（秒，从入点 skip 算起）；入点之前说完的不算"""
    t = tempfile.mktemp()
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', f, '-ar', '16000', '-ac', '1', t + '.wav'], check=True)
    subprocess.run(['whisper-cli', '-m', f'{WD}/ggml-large-v3-turbo.bin', '-l', L()['whisper'], '-f', t + '.wav', '--vad', '-vm',
                    f'{WD}/ggml-silero-v5.1.2.bin', '-oj', '-of', t], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    tr = [s for s in json.load(open(t + '.json'))['transcription'] if re.sub(r'\W', '', s['text']) and s['offsets']['to'] / 1000 > skip]
    if not tr: return 0, 0, ''
    return max(0, tr[0]['offsets']['from'] / 1000 - skip), tr[-1]['offsets']['to'] / 1000 - skip, ''.join(s['text'] for s in tr)


def rate_of(key, start, end):
    """实测语速：这个镜头台词的字（词）数 ÷ 开口到说完的秒数；测不出返回 0"""
    says = [x.get('say', '') for x in (SHOTS or {}).get(key, {}).get('lines', []) if x.get('kind', 'line') == 'line']
    n = sum(units(x) for x in says)
    return n / (end - start) if n and end - start >= 0.5 else 0

def rate_note(key, start, end):
    """用来校准 langs.json 的 rate"""
    r = rate_of(key, start, end)
    if not r: return ''
    return T(f'，语速 {r:.2f}', f', rate {r:.2f}', f', 말 속도 {r:.2f}')

def dur(f):
    if f.lower().endswith(IMAGE_EXT): return math.inf  # 图片素材多长都行
    return float(subprocess.check_output(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', f]))

AV_GAP = 0.25  # 音画长度差的上限（秒）：AAC、loudnorm 会在末尾补几十毫秒，不算问题；再大多半是音轨被截短或拼歪了

def check_av(f):
    """出片后核对音轨和画面的 stream 时长（帧数 ÷ 24 不准：变帧率的片子会算错）"""
    out = subprocess.check_output(['ffprobe', '-v', 'error', '-show_entries', 'stream=codec_type,duration', '-of', 'csv=p=0', f], text=True)
    d = {k: float(v) for k, v in (l.split(',') for l in out.split() if l.count(',') == 1 and l.split(',')[1] not in ('', 'N/A'))}
    if 'audio' in d and 'video' in d and abs(d['audio'] - d['video']) > AV_GAP:
        g = d['audio'] - d['video']
        sys.exit(T(f'✗ {f}：音轨 {d["audio"]:.2f} 秒，画面 {d["video"]:.2f} 秒，差 {g:.2f} 秒，超过 {AV_GAP} 秒，音画会错位',
                   f'✗ {f}: audio {d["audio"]:.2f} s, video {d["video"]:.2f} s, off by {g:.2f} s (over {AV_GAP} s); sound and picture will drift',
                   f'✗ {f}: 오디오 {d["audio"]:.2f}초, 영상 {d["video"]:.2f}초, {g:.2f}초 차이({AV_GAP}초 초과). 소리와 화면이 어긋납니다'))

def has_audio(f):
    if f.lower().endswith(IMAGE_EXT): return False
    return bool(subprocess.check_output(['ffprobe', '-v', 'error', '-select_streams', 'a', '-show_entries', 'stream=index', '-of', 'csv=p=0', f]).strip())

def src_of(seg, n):
    """镜头 n 的素材：插入镜头取 cut.insert.file，其余取视频工具出的 <dir>/<段>/s<n>.mp4"""
    cuts = CUTS[seg]; ins = insert_of(cuts[n - 1]) if n <= len(cuts) else None
    return os.path.join(WORK, ins['file']) if ins else f'{W}/{seg}/s{n}.mp4'

def screen_of(seg, n):
    """贴屏设置：{file, corners}；没写 screen 返回 None"""
    cuts = CUTS[seg]
    return cuts[n - 1].get('screen') if n <= len(cuts) else None

NORM = 'loudnorm=I=-16:TP=-1.5:LRA=11,'

def media_in(f, seconds):
    """ffmpeg 输入参数：图片循环成 seconds 秒的视频"""
    return ['-loop', '1', '-framerate', '24', '-t', f'{seconds:.3f}', '-i', f] if f.lower().endswith(IMAGE_EXT) else ['-i', f]

def screen_mask(corners, p):
    """贴屏的遮罩：屏幕四边形内白、外黑"""
    im = Image.new('L', (CW, CH), 0); ImageDraw.Draw(im).polygon([tuple(x) for x in corners], fill=255); im.save(p)

for seg in a.segs or list(plan):
    fx = FIX.get(seg, {}); fixd = {int(k): v for k, v in fx.get('fix', {}).items()}
    extra = {int(k): v for k, v in fx.get('extra', {}).items()}
    inp = {int(k): v for k, v in fx.get('in', {}).items()}
    spd = {int(k): v for k, v in fx.get('speed', {}).items()}
    shots, D, talk, nums, IN, SP = [], [], [], [], [], []
    # 只出了试探镜头、或者还没出齐时：有的镜头照样测台词（给语速校准用），这一段先不拼
    missing = [i + 1 for i in range(len(plan[seg])) if i + 1 not in fx.get('skip', []) and not os.path.exists(src_of(seg, i + 1))]
    # 贴屏要素材和四个角都齐，否则成片里会留一块灰屏
    noscreen = [i + 1 for i in range(len(plan[seg])) if i + 1 not in fx.get('skip', []) and screen_of(seg, i + 1) is not None
                and not (screen_of(seg, i + 1).get('corners') and os.path.exists(os.path.join(WORK, screen_of(seg, i + 1).get('file', ''))))]
    for i, p in enumerate(plan[seg]):
        if missing:
            n = i + 1
            if n not in missing and not insert_of(CUTS[seg][i]) and has_lines(f'{seg}/s{n}'):
                st, e, txt = speech_end(f'{W}/{seg}/s{n}.mp4', inp.get(n, 0))
                print(T(f'  {seg}/s{n} 台词 {st:.1f}–{e:.1f}s「{txt.strip()}」', f'  {seg}/s{n} speech {st:.1f}–{e:.1f}s "{txt.strip()}"', f'  {seg}/s{n} 대사 {st:.1f}–{e:.1f}초 「{txt.strip()}」') + rate_note(f'{seg}/s{n}', st, e))
            continue
        n = i + 1
        if n in fx.get('skip', []): continue
        f = src_of(seg, n); shots.append(f); nums.append(n); IN.append(inp.get(n, 0)); length = dur(f) - IN[-1]
        sp = spd.get(n, 1.0)
        if n in fixd:
            # 强制时长也照常按 --rate 自动加速（fix.json 写了 speed 时用 speed），不然改时长会悄悄把加速丢掉
            if n not in spd and RATE and has_lines(f'{seg}/s{n}') and not insert_of(CUTS[seg][i]):
                st, e, txt = speech_end(f, IN[-1]); r = rate_of(f'{seg}/s{n}', st, e)
                if r: sp = round(min(SPMAX, max(1.0, RATE / r)), 2)
                print(T(f'  {seg}/s{n} 强制 {fixd[n]}s「{txt.strip()}」', f'  {seg}/s{n} fixed {fixd[n]}s "{txt.strip()}"', f'  {seg}/s{n} 고정 {fixd[n]}초 「{txt.strip()}」') + rate_note(f'{seg}/s{n}', st, e)
                      + (T(f'，加速 ×{sp}', f', speed ×{sp}', f', 가속 ×{sp}') if sp != 1 else ''))
            # 入点 + 时长×倍速超出原片时，后面会用最后一帧补齐，成片里就是一段定格（《换回来》E01-03/s1 卡了 0.3 秒）
            if fixd[n] * sp > length + 0.02:
                print(T(f'  ⚠ {seg}/s{n} 原片不够：从 {IN[-1]}s 起只剩 {length:.2f}s，要用 {fixd[n] * sp:.2f}s，末尾会定格 {fixd[n] - length / sp:.2f}s；把 in 提前或把 fix 改短',
                        f'  ⚠ {seg}/s{n} source too short: {length:.2f}s left after {IN[-1]}s, needs {fixd[n] * sp:.2f}s; the last {fixd[n] - length / sp:.2f}s will freeze. Move "in" earlier or shorten "fix"',
                        f'  ⚠ {seg}/s{n} 원본 부족: {IN[-1]}초부터 {length:.2f}초 남음, {fixd[n] * sp:.2f}초 필요; 끝 {fixd[n] - length / sp:.2f}초가 멈춤. in을 앞당기거나 fix를 줄이세요'))
            D.append(fixd[n]); talk.append(True); SP.append(sp); continue
        if insert_of(CUTS[seg][i]):  # 插入镜头按分镜时长，不参与扣时间
            D.append(min(p, length)); talk.append(True); SP.append(1.0); continue
        has = has_lines(f'{seg}/s{n}')
        d = p
        if has:
            st, e, txt = speech_end(f, IN[-1]); r = rate_of(f'{seg}/s{n}', st, e)
            if n not in spd and RATE and r: sp = round(min(SPMAX, max(1.0, RATE / r)), 2)
            # 以下 d 是原片秒数，加速后的成片时长 = d / sp
            if e and cut_tail() is not None: d = max(MINSHOT * sp, min(length - 0.05, e + cut_tail() * sp))  # 台词说完留 cutTail 秒就切，不等分镜时长
            else: d = max(p * sp if sp == 1 else e + 0.35 * sp, min(length - 0.05, e + 0.35 * sp)) if e else p * sp
            print(T(f'  {seg}/s{n} 台词到 {e:.1f}s「{txt.strip()}」', f'  {seg}/s{n} speech ends at {e:.1f}s "{txt.strip()}"', f'  {seg}/s{n} 대사 끝 {e:.1f}초 「{txt.strip()}」') + rate_note(f'{seg}/s{n}', st, e)
                  + (T(f'，加速 ×{sp}', f', speed ×{sp}', f', 가속 ×{sp}') if sp != 1 else ''))
        else:
            d = p * sp
        d = min(d, length - 0.05) / sp
        cv = cover_of(CUTS[seg][i])
        if cv:  # 盖画面：至少留到录屏放完；原片不够长就只能截短录屏。at 是原片秒数，加速后跟着提前
            d = max(d, cv['at'] / sp + cv.get('seconds', dur(os.path.join(WORK, cv['file'])))); has = True
        D.append(min(d, (length - 0.05) / sp)); talk.append(has); SP.append(sp)
    if missing:
        print(T(f'  {seg} 缺镜头 {missing}：这一段先不拼', f'  {seg} missing shots {missing}: segment not assembled yet', f'  {seg} 빠진 숏 {missing}: 이 구간은 아직 잇지 않습니다'))
        continue
    if noscreen:
        print(T(f'  {seg} 镜头 {noscreen} 的贴屏缺素材或四个角（screen.file / screen.corners）：这一段先不拼', f'  {seg} shots {noscreen} lack the screen file or corners (screen.file / screen.corners): segment not assembled yet', f'  {seg} 숏 {noscreen}의 화면 합성 소재나 모서리(screen.file / screen.corners)가 없습니다: 이 구간은 아직 잇지 않습니다'))
        continue
    for n, v in extra.items():
        shots.append(f'{W}/{seg}/s{n}.mp4'); nums.append(n); IN.append(inp.get(n, 0)); D.append(v); talk.append(True); SP.append(spd.get(n, 1.0))
    over = sum(D) - sum(plan[seg]) - sum(extra.values())
    for i in sorted(range(len(D)), key=lambda i: -D[i]):
        if over <= 0: break
        if talk[i]: continue
        c = min(over, max(0, D[i] - MINSHOT)); D[i] -= c; over -= c
    # 时长取整到帧格（1/24 秒）：截取点、淡出、shots.json 和实际出片用同一个长度，assemble 按它放字幕
    D = [round(max(1, round(x * 24)) / 24, 4) for x in D]
    # 转场：PRE = 这一切前面多借的秒数（和上一切叠在一起），POST = 后面多借的秒数。段首的 PRE、段尾的 POST 是和相邻段的接缝，留给 assemble.mjs
    kt = kept_trans(seg); si = SEGS.index(seg)
    TR = [kt.get(n) if n <= len(CUTS[seg]) else None for n in nums]
    if si == 0: TR[0] = None  # 全集第一切前面没有东西可叠
    PRE = [half(t) for t in TR]
    nxt = next((t for t in kept_trans(SEGS[si + 1]).values()), None) if si + 1 < len(SEGS) else None
    POST = PRE[1:] + [half(nxt)]
    bad = [nums[i] for i in range(len(shots)) if IN[i] - PRE[i] * SP[i] < -0.001]
    if bad:
        print(T(f'✗ {seg} 镜头 {bad} 的转场要往前借原片，但入点前面不够：把 fix.json 的 in 往后挪，或把转场改短',
                f'✗ {seg} shots {bad}: the transition borrows footage before the in-point and there is not enough; move "in" later in fix.json or shorten the transition',
                f'✗ {seg} 숏 {bad}: 전환이 시작점 앞의 원본을 빌리는데 부족합니다. fix.json의 in을 뒤로 옮기거나 전환을 줄이세요')); sys.exit(1)
    fc, ins, tmp = '', [], tempfile.mkdtemp()
    for i, f in enumerate(shots):
        sp = SP[i]; pre, post = PRE[i], POST[i]; Li = pre + D[i] + post
        x = len([v for v in ins if v == '-i']); ins += media_in(f, IN[i] + (D[i] + post) * sp)
        fo = max(0, pre + D[i] - 0.08)  # 后面接转场的切不淡出声音，交给 acrossfade
        a0, a1 = round(IN[i] - pre * sp, 3), round(IN[i] + (D[i] + post) * sp, 3)
        cut = CUTS[seg][nums[i] - 1] if nums[i] <= len(CUTS[seg]) else {}
        ins_c = insert_of(cut)
        fc += f'[{x}:v]trim={a0}:{a1},setpts=(PTS-STARTPTS)/{sp},fps=24[t{i}];' + ffmpeg_fit(CW, CH, ins_c['fit'] if ins_c else 'crop', f't{i}', f'p{i}') + ';'
        cv = None if ins_c else cover_of(cut)
        if cv: cv = {**cv, 'at': round(cv['at'] / sp + pre, 3)}
        if cv and cv['at'] < pre + D[i] - 0.3:
            # 盖画面：录屏按 fit 放进画布，时间轴挪到第 at 秒，盖在人物镜头上；声音不动
            cf = os.path.join(WORK, cv['file']); cl = round(min(cv.get('seconds', dur(cf)), pre + D[i] - cv['at']), 3)
            y = len([v for v in ins if v == '-i']); ins += media_in(cf, cl)
            fc += (f'[{y}:v]trim=0:{cl},setpts=PTS-STARTPTS,fps=24[cv{i}];' + ffmpeg_fit(CW, CH, cv['fit'], f'cv{i}', f'cf{i}') + ';'
                   f"[cf{i}]setpts=PTS+{cv['at']}/TB[cs{i}];[p{i}][cs{i}]overlay=0:0:eof_action=pass:enable='between(t,{cv['at']},{cv['at'] + cl:.3f})'[pc{i}];")
        else:
            fc += f'[p{i}]null[pc{i}];'
        sc = cut.get('screen')
        if sc and not ins_c:
            # 贴屏：素材拉成画布大小，透视变换到四个角（ffmpeg 的顺序是左上、右上、左下、右下），四边形外用遮罩挖掉
            (x0, y0), (x1, y1), (x2, y2), (x3, y3) = sc['corners']
            sf = os.path.join(WORK, sc['file']); m = f'{tmp}/mask{i}.png'; screen_mask(sc['corners'], m)
            y = len([v for v in ins if v == '-i']); ins += media_in(sf, Li) + ['-loop', '1', '-framerate', '24', '-t', f'{Li:.3f}', '-i', m]
            fc += (f'[{y}:v]trim=0:{Li},setpts=PTS-STARTPTS,fps=24,tpad=stop_mode=clone:stop_duration={Li},trim=0:{Li},'
                   f'scale={CW}:{CH},setsar=1,format=rgba,perspective={x0}:{y0}:{x1}:{y1}:{x3}:{y3}:{x2}:{y2}:sense=destination[s{i}];'
                   f'[{y + 1}:v]format=gray[m{i}];[s{i}][m{i}]alphamerge[sm{i}];[pc{i}][sm{i}]overlay=0:0:shortest=1[q{i}];')
        else:
            fc += f'[pc{i}]null[q{i}];'
        tt = title_of(cut)
        if tt and tt['at'] < D[i] - 0.3:
            # 花字的起止：剪辑把这一切剪短了就跟着提前收
            t0, t1 = pre + tt['at'], pre + min(tt['at'] + tt['seconds'], D[i])
        if tt and tt['at'] < D[i] - 0.3 and tt.get('style') == 'chat':
            # 聊天气泡：逐帧画好（弹出、输入中、出字、淡出都在帧里），按时间叠上去
            nfr = max(1, round((t1 - t0) * 24))
            for k, im in enumerate(chat_frames(tt, CW, CH, nfr)): im.save(f'{tmp}/chat{i}_{k:04d}.png')
            y = len([v for v in ins if v == '-i']); ins += ['-framerate', '24', '-i', f'{tmp}/chat{i}_%04d.png']
            fc += (f'[{y}:v]format=rgba,setpts=PTS-STARTPTS+{t0}/TB[tt{i}];'
                   f"[q{i}][tt{i}]overlay=0:0:eof_action=pass:enable='between(t,{t0},{t1:.3f})'[r{i}];")
        elif tt and tt['at'] < D[i] - 0.3:
            # 普通花字：画成透明 PNG，淡入淡出叠在这一切上
            tp = f'{tmp}/title{i}.png'; title_image(tt, CW, CH).save(tp)
            y = len([v for v in ins if v == '-i']); ins += ['-loop', '1', '-framerate', '24', '-t', f'{Li:.3f}', '-i', tp]
            fc += (f'[{y}:v]format=rgba,fade=t=in:st={t0}:d=0.15:alpha=1,fade=t=out:st={max(t0, t1 - 0.2):.3f}:d=0.2:alpha=1[tt{i}];'
                   f"[q{i}][tt{i}]overlay=0:0:shortest=1:enable='between(t,{t0},{t1:.3f})'[r{i}];")
        else:
            fc += f'[q{i}]null[r{i}];'
        # 每切画面补/截到正好 nf 帧、声音补/截到同样的 nf/24 秒再拼：提速镜头两条流各差几十毫秒，不钉住会在段内越积越多（《大水》第 1 段末尾声音早约 0.1 秒）
        nf = round(Li * 24)
        fc += f'[r{i}]format=yuv420p,tpad=stop_mode=clone:stop_duration=1,trim=end_frame={nf},setpts=PTS-STARTPTS[v{i}];'
        if has_audio(f):
            # 只给有台词的切做 loudnorm，而且在整条原片上量（6 秒带说话，量得稳），再截取；没台词的切保持原音量
            # 以前整段一起做：段里只要有一句短台词，其它切的近乎静音就被一起拉高约 30 dB（《光坐着》开头的雨声）
            ln = (NORM + 'aresample=48000,') if has_lines(f'{seg}/s{nums[i]}') else ''
            fc += f'[{x}:a]{ln}atrim={a0}:{a1},asetpts=PTS-STARTPTS,aresample=48000,' + (f'atempo={sp},' if sp != 1 else '') + (f'afade=t=out:st={fo}:d=0.08,' if not post else '') + f'apad,atrim=end_sample={nf * 2000},asetpts=N/SR/TB[a{i}];'
            # 时间戳按采样数重算：loudnorm 会让这一切声音的 pts 跳一下，concat 据此把下一切往后推约 2 帧，剪点留空档、后面的字幕和配音越来越晚（《改口费》《干拌吗》）
        else:  # 录屏、截图没有声音：垫一段同样长的静音，concat 才拼得上
            fc += f'anullsrc=channel_layout=stereo:sample_rate=48000,atrim=end_sample={nf * 2000},asetpts=PTS-STARTPTS[a{i}];'
    k = len(shots)
    if not any(PRE[1:]):
        fc += ''.join(f'[v{i}][a{i}]' for i in range(k)) + f'concat=n={k}:v=1:a=1[v][a];[a]aresample=48000[ao]'
    else:
        # 段内有转场：一切一切往上接，转场处 xfade + acrossfade（同样长，两条流一起缩短），其余照常首尾相接
        lv, la, run = 'w0', 'a0', round((PRE[0] + D[0] + POST[0]) * 24) / 24
        fc += ''.join(f'[v{i}]settb=AVTB[w{i}];' for i in range(k))
        for i in range(1, k):
            Li = round((PRE[i] + D[i] + POST[i]) * 24) / 24
            if PRE[i]:
                d = 2 * PRE[i]; off = run - d
                fc += f"[{lv}][w{i}]xfade=transition={TR[i]['type']}:duration={d:.4f}:offset={off:.4f}[xv{i}];[{la}][a{i}]acrossfade=d={d:.4f}[xa{i}];"
                run = off + Li
            else:
                fc += f'[{lv}][{la}][w{i}][a{i}]concat=n=2:v=1:a=1[xv{i}][xa{i}];'; run += Li
            lv, la = f'xv{i}', f'xa{i}'
        fc += f'[{lv}]null[v];[{la}]aresample=48000[ao]'
    out = f'{W}/{seg}.mp4'
    subprocess.run(['ffmpeg', '-v', 'error', '-y', *ins, '-filter_complex', fc, '-map', '[v]', '-map', '[ao]', '-c:v', 'libx264',
                    '-crf', '10', '-preset', os.environ.get('X264_PRESET', 'slow'), '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', out], check=True)
    check_av(out)
    # pre/post：这一切前后多借的秒数；段首的 pre、段尾的 post 是给 assemble.mjs 接相邻段的「引入」「引出」，tr 是进入这一切的转场
    json.dump([{'shot': n, 'dur': d, **({'in': i} if i else {}), **({'speed': s} if s != 1 else {}), **({'src': os.path.relpath(f, WORK)} if n <= len(CUTS[seg]) and insert_of(CUTS[seg][n - 1]) else {}),
                **({'pre': pr, 'tr': {'type': t['type'], 'seconds': 2 * pr}} if pr else {}), **({'post': po} if po else {})}
               for n, d, i, f, s, pr, po, t in zip(nums, D, IN, shots, SP, PRE, POST, TR)], open(f'{W}/{seg}.shots.json', 'w'))
    print(T(f'✓ {seg} 镜头 {D} → {dur(out):.1f}s（分镜 {sum(plan[seg])}s）', f'✓ {seg} shots {D} → {dur(out):.1f}s (storyboard {sum(plan[seg])}s)', f'✓ {seg} 숏 {D} → {dur(out):.1f}초 (콘티 {sum(plan[seg])}초)'))
