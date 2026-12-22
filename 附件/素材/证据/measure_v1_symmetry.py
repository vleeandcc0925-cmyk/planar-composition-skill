# -*- coding: utf-8 -*-
"""measure_v1_symmetry.py —— v1 Aperture 整幅对称度 sym。

算法照册 1 `语法-骨架与对称.md:43`：sym = 1 − 平均(|灰度 − 灰度翻转|) ÷ 255。
该处原文自标「逐帧核对（读帧）级算法，未在本册复跑」，本脚本在本片上实跑。
灰度用 v1_common.gray（sRGB 数值上的 Rec.709 权重，不线性化）。
除左右翻转外，另报上下翻转与 180° 旋转两个辅助读数（自定，册 1 只规定了左右）。
"""
import sys, json, os
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from v1_common import iter_frames, gray, W, H, FPS

def sym_of(g, mode):
    if mode == "lr":
        f = g[:, ::-1]
    elif mode == "ud":
        f = g[::-1, :]
    else:
        f = g[::-1, ::-1]
    return round(float(1.0 - np.abs(g - f).mean() / 255.0), 4)

def main():
    src, out = sys.argv[1], sys.argv[2]
    rows = []
    for i, f in enumerate(iter_frames(src)):
        g = gray(f)
        rows.append({"n": i, "t": round(i / FPS, 4), "sym_lr": sym_of(g, "lr"), "sym_ud": sym_of(g, "ud"), "sym_180": sym_of(g, "180")})
    rep = {"source": os.path.basename(src),
           "method": "sym = 1 − 平均(|灰度 − 灰度翻转|)/255，1920×1080 原分辨率；左右翻转照册 1:43，上下与 180° 为自定辅助读数",
           "frames": rows}
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(rep, fh, ensure_ascii=False, indent=1)
    for n in (0, 11, 22, 23, 40, 56, 57, 70, 82):
        r = rows[n]
        print("n=%d t=%.3f sym_lr=%.4f sym_ud=%.4f sym_180=%.4f" % (r["n"], r["t"], r["sym_lr"], r["sym_ud"], r["sym_180"]))
    lr = [r["sym_lr"] for r in rows]
    print("sym_lr min=%.4f max=%.4f mean=%.4f" % (min(lr), max(lr), sum(lr) / len(lr)))

if __name__ == "__main__":
    main()
