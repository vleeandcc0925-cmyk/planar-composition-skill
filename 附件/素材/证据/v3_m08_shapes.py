# -*- coding: utf-8 -*-
# 脚本 v3_m08_shapes.py —— ① 极小字复核 ② 圆窗内径 ③ 卡片外接框
# 量法全部自定（阈值与区域由读帧给出），读数按 1728 宽与 480 宽两套报。
import json, os, sys
sys.dont_write_bytecode = True
import numpy as np
from PIL import Image

FRAMES = r"frames_1fps_v3"
OUT    = r"."

def load(fn):
    return np.asarray(Image.open(os.path.join(FRAMES, fn)).convert("RGB"), dtype=np.float64)

def bbox(mask, x0=0, y0=0):
    ys, xs = np.nonzero(mask)
    if len(ys) == 0:
        return None
    return {"bbox": [int(x0 + xs.min()), int(y0 + ys.min()), int(x0 + xs.max()), int(y0 + ys.max())],
            "w_px_1728": int(xs.max() - xs.min() + 1), "h_px_1728": int(ys.max() - ys.min() + 1),
            "w_px_480w": round(float(xs.max() - xs.min() + 1) * 480 / 1728, 1),
            "h_px_480w": round(float(ys.max() - ys.min() + 1) * 480 / 1728, 1),
            "pixels": int(mask.sum())}

res = {}

# ① 005 极小字：与两条竖纹色都差得远的像素
a5 = load("005.jpg")
x0, y0, x1, y1 = 330, 225, 430, 300
sub = a5[y0:y1, x0:x1]
c1 = np.array([0xA2, 0x89, 0x86], np.float64)
c2 = np.array([0xB5, 0x85, 0x7C], np.float64)
d1 = np.sqrt(((sub - c1) ** 2).sum(2)); d2 = np.sqrt(((sub - c2) ** 2).sum(2))
m = np.minimum(d1, d2) > 45
r = bbox(m, x0, y0)
res["tiny_text_005"] = {"rule": "与竖纹两色 #A28986/#B5857C 的 RGB 距离都 >45 的像素（自定）", "result": r}

# ② 003 左圆窗内径：与白/粉两条纹色都差得远的像素
a3 = load("003.jpg")
cw = np.array([0xFF, 0xFF, 0xFE], np.float64); cp = np.array([0xB5, 0x85, 0x7C], np.float64)
def window(x0, y0, x1, y1, tag):
    s = a3[y0:y1, x0:x1]
    d = np.minimum(np.sqrt(((s - cw) ** 2).sum(2)), np.sqrt(((s - cp) ** 2).sum(2)))
    return {"tag": tag, "region": [x0, y0, x1, y1], "rule": "与条纹两色距离都 >40（自定）", "result": bbox(d > 40, x0, y0)}
res["circle_left_003"] = window(180, 400, 820, 980, "左圆窗")
res["circle_right_003"] = window(900, 40, 1700, 800, "右圆窗")

# ③ 009 紫卡片外接框
a9 = load("009.jpg")
card = np.array([0xC4, 0xAE, 0xDC], np.float64)
d = np.sqrt(((a9 - card) ** 2).sum(2))
res["card_009"] = {"rule": "与 #C4AEDC 的 RGB 距离 < 30（自定）", "result": bbox(d < 30)}

json.dump(res, open(os.path.join(OUT, "v3_m08_shapes.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
for k, v in res.items():
    print(k, v.get("result"))
