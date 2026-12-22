# -*- coding: utf-8 -*-
# 脚本 v3_m02_scenes.py —— 场景切分（底色/图案切换）
# 量法：ffmpeg 解码到内存，缩到 240x150；每帧算 6x6x6 RGB 直方图（216 格）；
#       相邻帧直方图 L1 距离；边界 = 距离 > 局部中位数(±15 帧) * 3 且 > 0.35。
# 输出：v3_m02_scenes.json（含每段起止帧/时间、段内平均色、段内主色占比）
import json, subprocess, os
import numpy as np

FFMPEG = r"ffmpeg"
VIDEO  = r"13442240306497374.mp4"
OUT    = r"."
SW, SH = 240, 150

cmd = [FFMPEG, "-v", "error", "-i", VIDEO, "-vf", "scale=%d:%d:flags=area" % (SW, SH), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
a = np.frombuffer(p.stdout, dtype=np.uint8)
n = a.size // (SW * SH * 3)
fr = a[: n * SW * SH * 3].reshape(n, SH, SW, 3)

q = (fr // 43).astype(np.int32)          # 6 级/通道
idx = q[..., 0] * 36 + q[..., 1] * 6 + q[..., 2]
hist = np.zeros((n, 216), dtype=np.float32)
for i in range(n):
    hist[i] = np.bincount(idx[i].ravel(), minlength=216) / float(SW * SH)

d = np.abs(hist[1:] - hist[:-1]).sum(axis=1)      # L1, 0..2
W = 15
local_med = np.array([np.median(d[max(0, i - W): i + W + 1]) for i in range(len(d))])
bounds = []
for i, dv in enumerate(d):
    if dv > 0.35 and dv > 3.0 * max(local_med[i], 0.02):
        bounds.append(i + 1)                     # 新场景从第 i+1 帧开始

starts = [0] + bounds
ends = bounds + [n]
segs = []
for s, e in zip(starts, ends):
    if e - s < 3:
        continue
    seg = fr[s:e].astype(np.float32)
    mean_rgb = seg.reshape(-1, 3).mean(axis=0)
    h = hist[s:e].mean(axis=0)
    top = np.argsort(h)[::-1][:3]
    segs.append({
        "frame_start": int(s), "frame_end": int(e - 1),
        "t_start": round(s / 30.0, 3), "t_end": round((e - 1) / 30.0, 3),
        "dur_sec": round((e - s) / 30.0, 3), "frames": int(e - s),
        "mean_rgb": [round(float(x), 1) for x in mean_rgb],
        "top3_quantized_bins": [{"bin": int(b), "share": round(float(h[b]), 4)} for b in top],
    })

out = {"scale": [SW, SH], "frames": int(n), "fps": 30,
       "rule": "相邻帧 216 格直方图 L1 距离 > 0.35 且 > 3*局部中位数(±15帧)",
       "boundary_frames": [int(b) for b in bounds],
       "segments": segs,
       "hist_L1_series": [round(float(x), 4) for x in d]}
json.dump(out, open(os.path.join(OUT, "v3_m02_scenes.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print("frames", n, "boundaries", len(bounds))
for s in segs:
    print(s["frame_start"], s["frame_end"], s["t_start"], s["t_end"], s["dur_sec"], s["mean_rgb"], [t["share"] for t in s["top3_quantized_bins"]])
