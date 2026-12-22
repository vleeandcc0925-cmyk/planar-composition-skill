# -*- coding: utf-8 -*-
# 脚本 v3_m06_rhythm.py —— 切点剖面（跳变还是插值）＋音频起音
# 量法：① 480x300 相邻帧平均绝对差（与 v3_m01 同口径），对 v3_m02 的每个边界取前后 6 帧剖面；
#       ② ffmpeg 解音频为单声道 22050Hz s16le，算每 1/30 秒 RMS；起音强度 = 正向差分；
#          峰 = 强度 > 均值 + 2*标准差；再算每个场景边界到最近起音峰的时间差。
import json, os, sys, subprocess
sys.dont_write_bytecode = True
import numpy as np

FFMPEG = r"ffmpeg"
VIDEO  = r"13442240306497374.mp4"
OUT    = r"."

# ---- ① 画面 ----
SW, SH = 480, 300
p = subprocess.run([FFMPEG, "-v", "error", "-i", VIDEO, "-vf", "scale=%d:%d:flags=area" % (SW, SH),
                    "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
a = np.frombuffer(p.stdout, dtype=np.uint8)
n = a.size // (SW * SH * 3)
fr = a[: n * SW * SH * 3].reshape(n, SH, SW, 3).astype(np.float32)
diff = np.abs(fr[1:] - fr[:-1]).reshape(n - 1, -1).mean(axis=1)
sc = json.load(open(os.path.join(OUT, "v3_m02_scenes.json"), encoding="utf-8"))
bounds = sc["boundary_frames"]
prof = []
for b in bounds:
    lo, hi = max(0, b - 7), min(len(diff), b + 6)
    prof.append({"boundary_frame": int(b), "t_sec": round(b / 30.0, 3),
                 "diff_before_after": [round(float(x), 1) for x in diff[lo:hi]],
                 "peak_at_boundary": round(float(diff[b - 1]), 1),
                 "local_median": round(float(np.median(diff[lo:hi])), 1)})

# ---- ② 音频 ----
SR = 22050
pa = subprocess.run([FFMPEG, "-v", "error", "-i", VIDEO, "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"],
                     stdout=subprocess.PIPE, stderr=subprocess.PIPE)
pcm = np.frombuffer(pa.stdout, dtype=np.int16).astype(np.float32) / 32768.0
hop = SR // 30
nfr = len(pcm) // hop
rms = np.array([np.sqrt(np.mean(pcm[i * hop:(i + 1) * hop] ** 2)) for i in range(nfr)])
loge = np.log10(np.maximum(rms, 1e-5))
ons = np.maximum(np.diff(loge), 0)
thr = float(ons.mean() + 2 * ons.std())
peaks = [int(i + 1) for i in range(len(ons)) if ons[i] > thr and (i == 0 or ons[i] >= ons[i - 1]) and (i == len(ons) - 1 or ons[i] > ons[i + 1])]
onset_t = [round(pk / 30.0, 3) for pk in peaks]
align = []
for b in bounds:
    t = b / 30.0
    if onset_t:
        d = min(onset_t, key=lambda x: abs(x - t))
        align.append({"boundary_t": round(t, 3), "nearest_onset_t": d, "delta_sec": round(d - t, 3)})

out = {"frames": int(n), "fps": 30,
       "diff_rule": "480x300 相邻帧平均绝对差",
       "boundary_profiles": prof,
       "audio": {"sr": SR, "frames": int(nfr), "onset_threshold": round(thr, 4),
                 "onset_count": len(onset_t), "onset_times_sec": onset_t},
       "boundary_vs_onset": align}
json.dump(out, open(os.path.join(OUT, "v3_m06_rhythm.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print("boundaries:", bounds)
for x in prof:
    print(x["boundary_frame"], x["t_sec"], "peak", x["peak_at_boundary"], "med", x["local_median"], x["diff_before_after"])
print("onsets:", len(onset_t), onset_t[:40])
for x in align:
    print(x)
