# -*- coding: utf-8 -*-
# 脚本 v3_m09_shapes_retry.py —— 收紧阈值重试：极小字 / 圆窗内径 / 卡片外接框
# 说明：v3_m08 的三处掩膜被阴影与同色系方格污染，bbox 覆盖整个取样区，不能当读数；
#       本脚本收紧规则重试。若仍不干净，拆解文件里写「未量出」，不采用任何数字。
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
        return {"pixels": 0}
    return {"bbox": [int(x0 + xs.min()), int(y0 + ys.min()), int(x0 + xs.max()), int(y0 + ys.max())],
            "w_px_1728": int(xs.max() - xs.min() + 1), "h_px_1728": int(ys.max() - ys.min() + 1),
            "w_px_480w": round(float(xs.max() - xs.min() + 1) * 480 / 1728, 1),
            "h_px_480w": round(float(ys.max() - ys.min() + 1) * 480 / 1728, 1),
            "pixels": int(mask.sum()),
            "fill_ratio": round(float(mask.sum()) / float((ys.max() - ys.min() + 1) * (xs.max() - xs.min() + 1)), 3)}

res = {}

# ① 005 极小字：比竖纹更亮的像素（三通道最小值 > 165；竖纹 #A28986 的最小值是 134）
a5 = load("005.jpg")
x0, y0, x1, y1 = 350, 235, 410, 290
sub = a5[y0:y1, x0:x1]
res["tiny_text_005"] = {"rule": "min(RGB) > 165，区域 x350-410,y235-290（自定）", "result": bbox(sub.min(axis=2) > 165, x0, y0)}

# ② 003 左圆窗：窗内是游戏画面，取偏绿像素（G - R > 8）
a3 = load("003.jpg")
x0, y0, x1, y1 = 180, 400, 820, 980
s = a3[y0:y1, x0:x1]
res["circle_left_003"] = {"rule": "G - R > 8（窗内草地），区域 x180-820,y400-980（自定）", "result": bbox((s[..., 1] - s[..., 0]) > 8, x0, y0)}
x0, y0, x1, y1 = 900, 40, 1700, 800
s = a3[y0:y1, x0:x1]
res["circle_right_003"] = {"rule": "G - R > 8，区域 x900-1700,y40-800（自定）", "result": bbox((s[..., 1] - s[..., 0]) > 8, x0, y0)}

# ③ 009 紫卡片：与 #C4AEDC 距离 < 12
a9 = load("009.jpg")
card = np.array([0xC4, 0xAE, 0xDC], np.float64)
d = np.sqrt(((a9 - card) ** 2).sum(2))
res["card_009"] = {"rule": "与 #C4AEDC 的 RGB 距离 < 12（自定）", "result": bbox(d < 12)}

json.dump(res, open(os.path.join(OUT, "v3_m09_shapes_retry.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
for k, v in res.items():
    print(k, v.get("result"))
