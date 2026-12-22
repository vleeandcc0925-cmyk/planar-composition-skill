# -*- coding: utf-8 -*-
# 脚本 v3_m10_onsets_ref.py —— 按核对基准的起音口径重算卡点
# 参考口径（只读引用，未改）：核对基准（不随包）:67 —— 单声道、窗 1024、跳 256、谱通量＋自适应中值阈值，
#   分辨率约 11.6 毫秒（256/22050）。
# 本脚本自定部分：阈值公式 = 局部中位数(±20 帧)×1.5 + 0.1×全局中位数；峰间隔 ≥3 帧。
#   核对基准没有写阈值公式，所以本轮读数只能与「同脚本」比，不能直接与 A 段/视频5 的数比——标「自定」。
import json, os, sys, subprocess
sys.dont_write_bytecode = True
import numpy as np

FFMPEG = r"ffmpeg"
VIDEO  = r"13442240306497374.mp4"
OUT    = r"."
SR, WIN, HOP = 22050, 1024, 256

pa = subprocess.run([FFMPEG, "-v", "error", "-i", VIDEO, "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"],
                     stdout=subprocess.PIPE, stderr=subprocess.PIPE)
pcm = np.frombuffer(pa.stdout, dtype=np.int16).astype(np.float64) / 32768.0
nfr = 1 + (len(pcm) - WIN) // HOP
w = np.hanning(WIN)
mag = np.zeros((nfr, WIN // 2 + 1))
for i in range(nfr):
    seg = pcm[i * HOP: i * HOP + WIN]
    mag[i] = np.abs(np.fft.rfft(seg * w))
flux = np.maximum(mag[1:] - mag[:-1], 0).sum(axis=1)
flux = np.concatenate([[0.0], flux])
gm = float(np.median(flux))
W = 20
thr = np.array([np.median(flux[max(0, i - W): i + W + 1]) * 1.5 + 0.1 * gm for i in range(len(flux))])
peaks = []
for i in range(1, len(flux) - 1):
    if flux[i] > thr[i] and flux[i] >= flux[i - 1] and flux[i] > flux[i + 1]:
        if peaks and (i - peaks[-1]) < 3:
            if flux[i] > flux[peaks[-1]]:
                peaks[-1] = i
            continue
        peaks.append(i)
onset_t = [round(p * HOP / SR, 3) for p in peaks]

sc = json.load(open(os.path.join(OUT, "v3_m02_scenes.json"), encoding="utf-8"))
bounds = sc["boundary_frames"]
align = []
for b in bounds:
    t = b / 30.0
    if onset_t:
        d = min(onset_t, key=lambda x: abs(x - t))
        align.append({"boundary_t": round(t, 3), "nearest_onset_t": d, "delta_sec": round(d - t, 3)})
deltas = [abs(a["delta_sec"]) for a in align]
out = {"sr": SR, "win": WIN, "hop": HOP, "resolution_ms": round(HOP / SR * 1000, 2),
       "threshold_rule": "局部中位数(±20帧)×1.5 + 0.1×全局中位数；峰间隔>=3帧（自定）",
       "onset_count": len(onset_t), "onset_times_sec": onset_t,
       "boundaries": bounds, "boundary_vs_onset": align,
       "abs_delta_median_sec": round(float(np.median(deltas)), 3) if deltas else None,
       "abs_delta_max_sec": round(float(np.max(deltas)), 3) if deltas else None,
       "count_within_2frames_66ms": int(sum(1 for d in deltas if d <= 0.066))}
json.dump(out, open(os.path.join(OUT, "v3_m10_onsets_ref.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print("onsets", len(onset_t), onset_t)
print("median abs delta", out["abs_delta_median_sec"], "max", out["abs_delta_max_sec"], "within66ms", out["count_within_2frames_66ms"])
for a in align:
    print(a)
