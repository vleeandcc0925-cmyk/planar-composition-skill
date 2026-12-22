# -*- coding: utf-8 -*-
# 脚本 v3_m04_grid.py —— 网格/条纹周期（自相关法）
# 量法：480 宽灰度图；沿 x 方向对每一行做自相关后取平均（y 方向同理），
#       在 8..200 px（480 宽口径）范围内找自相关峰；报最强峰与次强峰的周期。
#       同时换算回原片 1728 宽的像素数（x3.6）。
# 说明：背景在动（旋转/漂移），所以周期是「当帧读数」，不是全片常数；
#       现有册子的三套网格周期（32 自定／57、228 实测读帧／38、252 实测）一律并列，本脚本不改它们。
import json, os, sys
sys.dont_write_bytecode = True
import numpy as np
from PIL import Image

FRAMES = r"frames_1fps_v3"
OUT    = r"."
SCALE = 1728.0 / 480.0

def load(path, maxw=480):
    im = Image.open(path).convert("RGB")
    W, H = im.size
    sw = min(W, maxw); sh = max(1, int(sw * H / W))
    return np.asarray(im.resize((sw, sh))).astype(np.float64).mean(2)

def acf_peaks(profile, lo=8, hi=200):
    p = profile - profile.mean()
    if np.allclose(p, 0):
        return []
    n = len(p)
    ac = np.correlate(p, p, mode="full")[n - 1:]
    ac = ac / ac[0]
    peaks = []
    for lag in range(lo, min(hi, n - 2)):
        if ac[lag] > ac[lag - 1] and ac[lag] >= ac[lag + 1] and ac[lag] > 0.05:
            peaks.append((float(ac[lag]), lag))
    peaks.sort(reverse=True)
    return peaks[:3]

rows = []
for nm in sorted(os.listdir(FRAMES)):
    gl = load(os.path.join(FRAMES, nm))
    # 用中间 60% 行/列，避开边缘
    h, w = gl.shape
    band_rows = gl[int(h * 0.2): int(h * 0.8), :]
    band_cols = gl[:, int(w * 0.2): int(w * 0.8)]
    px = acf_peaks(band_rows.mean(axis=0))      # 沿 x 的周期（竖条纹/竖格）
    py = acf_peaks(band_cols.mean(axis=1))      # 沿 y 的周期（横条纹/横格）
    rows.append({"frame": nm,
                 "x_periods_480w": [{"lag_px": int(l), "acf": round(a, 3), "orig_px_1728": round(l * SCALE, 1)} for a, l in px],
                 "y_periods_480w": [{"lag_px": int(l), "acf": round(a, 3), "orig_px_1728": round(l * SCALE, 1)} for a, l in py]})

json.dump({"sample_width": 480, "orig_width": 1728, "rows": rows},
          open(os.path.join(OUT, "v3_m04_grid.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
for r in rows:
    print(r["frame"], "X:", [(p["lag_px"], p["acf"], p["orig_px_1728"]) for p in r["x_periods_480w"]],
          "Y:", [(p["lag_px"], p["acf"], p["orig_px_1728"]) for p in r["y_periods_480w"]])
