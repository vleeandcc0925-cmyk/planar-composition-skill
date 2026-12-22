# -*- coding: utf-8 -*-
# 脚本 v3_m01_identity_cuts.py  —— 本视频（v3）的第 1 个测量脚本
# 作用：① 用数值确认包外 frames_1fps_v3 是否就是本片；② 整片逐帧统计，切点（跳变）定位。
# 量法：ffmpeg 解码到内存（不落盘任何画面文件），numpy 统计。
# 输出：v3_m01_identity.json、v3_m01_cuts.json（本目录）
import json, subprocess, os, sys
import numpy as np
from PIL import Image

FFMPEG = r"ffmpeg"
VIDEO  = r"13442240306497374.mp4"
FRAMES = r"frames_1fps_v3"
OUT    = r"."
W, H   = 1728, 1080

def decode(vf, w, h):
    cmd = [FFMPEG, "-v", "error", "-i", VIDEO, "-vf", vf, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    a = np.frombuffer(p.stdout, dtype=np.uint8)
    n = a.size // (w * h * 3)
    return a[: n * w * h * 3].reshape(n, h, w, 3), p.stderr.decode("utf-8", "ignore")

# ---------- ① 身份核对：1fps 全分辨率帧 vs 包外 v3 的 17 张 jpg ----------
fr, err = decode("fps=1", W, H)
res = {"video": os.path.basename(VIDEO), "decoded_1fps_frames": int(fr.shape[0]), "ffmpeg_err": err[:300]}
names = sorted(os.listdir(FRAMES))
rows = []
for i, nm in enumerate(names):
    if i >= fr.shape[0]:
        break
    j = np.asarray(Image.open(os.path.join(FRAMES, nm)).convert("RGB"), dtype=np.float32)
    if j.shape[:2] != (H, W):
        rows.append({"file": nm, "note": "size mismatch", "size": list(j.shape[:2])})
        continue
    d = np.abs(j - fr[i].astype(np.float32))
    rows.append({"file": nm, "t_sec": float(i), "mean_abs_diff": round(float(d.mean()), 3),
                 "p99_abs_diff": round(float(np.percentile(d, 99)), 1)})
res["identity_rows"] = rows
res["identity_mean_of_means"] = round(float(np.mean([r["mean_abs_diff"] for r in rows if "mean_abs_diff" in r])), 3)
json.dump(res, open(os.path.join(OUT, "v3_m01_identity.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)

# ---------- ② 整片逐帧统计（缩小到 480x300，只为统计） ----------
SW, SH = 480, 300
sm, err2 = decode("scale=%d:%d:flags=area" % (SW, SH), SW, SH)
sm = sm.astype(np.float32)
mean_rgb = sm.reshape(sm.shape[0], -1, 3).mean(axis=1)
diff = np.abs(sm[1:] - sm[:-1]).reshape(sm.shape[0] - 1, -1).mean(axis=1)
med = float(np.median(diff))
cuts = []
for i, dv in enumerate(diff):
    if dv > max(18.0, 6 * med):
        cuts.append({"frame_from": int(i), "frame_to": int(i + 1), "t_sec": round((i + 1) / 30.0, 3), "mean_abs_diff": round(float(dv), 2)})
out = {"scale": [SW, SH], "frames": int(sm.shape[0]), "fps": 30,
       "diff_median": round(med, 3), "diff_max": round(float(diff.max()), 2),
       "cut_rule": "相邻帧平均绝对差 > max(18, 6*中位数)，在 480x300 RGB 上算",
       "cuts": cuts,
       "per_frame_mean_rgb": [[round(float(x), 1) for x in row] for row in mean_rgb],
       "per_frame_diff": [round(float(x), 2) for x in diff]}
json.dump(out, open(os.path.join(OUT, "v3_m01_cuts.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print("identity mean_of_means:", res["identity_mean_of_means"])
print("frames:", sm.shape[0], "diff_median:", round(med, 2), "diff_max:", round(float(diff.max()), 2))
print("cuts:", len(cuts))
for c in cuts:
    print("  ", c)
