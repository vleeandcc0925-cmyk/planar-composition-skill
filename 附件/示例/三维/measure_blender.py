# -*- coding: utf-8 -*-
"""量 Blender 那三张图：面与面分不分得开、强调色占多少、颜色数几个。

跑法：python measure_blender.py
依赖：示例42／43／44 三张 PNG 已经由 Blender 渲好（bpy 脚本见本页第 4 节）。

版本：v1.0（2026-12-14）
变更记录：
  v1.0  2026-12-14  首版。面中心像素坐标来自 bpy 的 world_to_camera_view（可见面三个：
                    +x 面 937,539／−y 面 628,596／+z 面 683,284），这里按坐标取样比色。
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.environ.get("PC_SCRIPTS") or os.path.join(HERE, "..", "..", "技术", "代码库", "scripts")
sys.path.insert(0, os.path.abspath(SCRIPTS))

import numpy as np
from PIL import Image
from pc import measure

OUT = os.path.abspath(os.path.join(HERE, "..", "输出"))
BG = "#141414"
ACCENT = "#3B4BFF"
FACES = {"+x面": (937, 539), "−y面": (628, 596), "+z面": (683, 284)}
R = {}


def load(name):
    return np.asarray(Image.open(os.path.join(OUT, name)).convert("RGB"))


def patch(img, xy, r=6):
    x, y = xy
    return img[y - r:y + r, x - r:x + r].reshape(-1, 3).mean(0)


for name, key in (("示例42_三维_Blender_体块_1920x1080.png", "带光带材质"),
                  ("示例43_三维_Blender_去光去材质_1920x1080.png", "去光去材质")):
    img = load(name)
    cols = {k: patch(img, v) for k, v in FACES.items()}
    d = {}
    ks = list(cols)
    for i in range(len(ks)):
        for j in range(i + 1, len(ks)):
            d[ks[i] + "↔" + ks[j]] = round(float(measure.de76(cols[ks[i]], cols[ks[j]])), 2)
    small = measure.shrink(img)
    acc = measure.accent_measure(small, np.asarray(measure.hex2rgb(ACCENT), np.float64),
                                 np.asarray(measure.hex2rgb(BG), np.float64))
    hb = measure.hue_bins(small)
    R[key] = {"三个可见面ΔE76": d,
              "面色RGB16": {k: [round(float(v)) for v in c] for k, c in cols.items()},
              "强调色%": round(float(acc["share_rgb"]), 3),
              "色相桶": int(hb[0]),
              "底色是否仍是#141414": bool(np.abs(img[5, 5].astype(int) - np.array([20, 20, 20])).sum() <= 3)}

with open(os.path.join(HERE, "_测量_Blender.json"), "w", encoding="utf-8") as f:
    json.dump(R, f, ensure_ascii=False, indent=2)
print(json.dumps(R, ensure_ascii=False, indent=2))
print("已写入 _测量_Blender.json")
