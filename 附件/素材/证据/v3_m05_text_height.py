# -*- coding: utf-8 -*-
# 脚本 v3_m05_text_height.py —— 字号跨度（字高像素量）
# 量法（自定）：在指定裁剪框内把颜色按 8 级量化，列出占比前 5 的颜色及其像素外接框；
#       文字色由读帧确认后，取该色在框内的外接框高度＝字高。原片 1728 宽，
#       同时换算到 480 宽口径（x0.2778）。
# 裁剪框来自读帧（v3 的 005.jpg、009.jpg），不是自动检测——标「自定（裁剪框由读帧给出）」。
import json, os, sys
sys.dont_write_bytecode = True
import numpy as np
from PIL import Image

FRAMES = r"frames_1fps_v3"
OUT    = r"."

CROPS = [
    # (帧, 名称, x0, y0, x1, y1)  —— 1728x1080 坐标
    ("005.jpg", "tiny_my",    330, 225,  430,  300),
    ("005.jpg", "mid_my",     840, 370, 1320,  730),
    ("005.jpg", "royal_vert",1430, 120, 1728,  960),
    ("009.jpg", "big_Igot",   600, 640, 1130,  960),
    ("009.jpg", "only_on_card",720, 570, 1010, 720),
]

def rgb2hex(c):
    return "#%02X%02X%02X" % tuple(int(max(0, min(255, round(v)))) for v in c)

res = []
for fn, name, x0, y0, x1, y1 in CROPS:
    a = np.asarray(Image.open(os.path.join(FRAMES, fn)).convert("RGB"), dtype=np.float64)[y0:y1, x0:x1]
    px = a.reshape(-1, 3)
    q = (px // 8).astype(np.int32)
    key = q[:, 0] * 32 * 32 + q[:, 1] * 32 + q[:, 2]
    uniq, inv, cnt = np.unique(key, return_inverse=True, return_counts=True)
    order = np.argsort(-cnt)[:5]
    cands = []
    for i in order:
        m = inv == i
        ys, xs = np.nonzero(m.reshape(a.shape[:2]))
        c = px[m].mean(0)
        cands.append({
            "hex": rgb2hex(c),
            "share_pct": round(float(cnt[i] / len(px) * 100), 2),
            "bbox_in_frame": [int(x0 + xs.min()), int(y0 + ys.min()), int(x0 + xs.max()), int(y0 + ys.max())],
            "h_px_1728": int(ys.max() - ys.min() + 1),
            "w_px_1728": int(xs.max() - xs.min() + 1),
            "h_px_480w": round(float(ys.max() - ys.min() + 1) * 480.0 / 1728.0, 1),
        })
    res.append({"frame": fn, "crop": name, "box": [x0, y0, x1, y1], "top5_colors": cands})

json.dump({"note": "裁剪框由读帧给出（自定）；颜色量化步长 8（自定）", "rows": res},
          open(os.path.join(OUT, "v3_m05_text_height.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
for r in res:
    print(r["frame"], r["crop"])
    for c in r["top5_colors"]:
        print("   ", c["hex"], c["share_pct"], "bbox", c["bbox_in_frame"], "h1728", c["h_px_1728"], "h480", c["h_px_480w"])
