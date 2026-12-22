# -*- coding: utf-8 -*-
r"""新视频4（v4）第四轮补测 —— 只读原片与本轮自抽帧，只写本目录的 读数。

补三件事：
  1 镜头 B 的强调色面积按「可见区」（去掉上下黑边）重算一遍，与含黑边的读数并排
  2 中央窄带（画宽 45%–55%）近黑像素占比曲线，用来定位中央黑色主体（火箭）出现的大致帧
  3 镜头 A 右下单词的字形高（前三轮只量到两帧）
阈值全部自定。不 import skill 包；不写任何第三方画面文件。
"""
import sys, os, json, subprocess
sys.dont_write_bytecode = True

import numpy as np
from PIL import Image

SRC = r"13442239960614053.mp4"
FFMPEG = r"ffmpeg"
TMP_FRAMES = r"frames_full_1fps"
OUT = r"."

W0, H0, FPS = 1800, 1080, 25
TW, TH = 480, 288
K = 0.35


def rgb2hex(c):
    return "#%02X%02X%02X" % tuple(int(max(0, min(255, round(v)))) for v in c)


def lab_of(rgb_array):
    c = np.asarray(rgb_array, np.float64) / 255.0
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    M = np.array([[0.4124, 0.3576, 0.1805],
                  [0.2126, 0.7152, 0.0722],
                  [0.0193, 0.1192, 0.9505]])
    shp = c.shape[:-1]
    xyz = c.reshape(-1, 3) @ M.T
    xyz = xyz / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    out = np.stack([116 * f[:, 1] - 16, 500 * (f[:, 0] - f[:, 1]), 200 * (f[:, 1] - f[:, 2])], axis=1)
    return out.reshape(shp + (3,))


def dominant(px, topn=2, step=8):
    q = (px // step).astype(np.int32)
    key = (q[:, 0] * (256 // step)) * (256 // step) ** 2 + q[:, 1] * (256 // step) + q[:, 2]
    uniq, inv, cnt = np.unique(key, return_inverse=True, return_counts=True)
    order = np.argsort(-cnt)
    res = []
    for i in order[:topn]:
        m = inv == i
        c = px[m].mean(0)
        res.append({"hex": rgb2hex(c), "rgb": [round(float(v), 2) for v in c],
                    "share": round(float(cnt[i] / len(px) * 100), 4)})
    return res


def hsv_sat(a):
    mx = a.max(2)
    mn = a.min(2)
    d = mx - mn
    return np.where(mx > 0, d / np.maximum(mx, 1e-6), 0.0), mx


def blobs(m, min_area=1):
    h, w = m.shape
    seen = np.zeros_like(m, bool)
    out = []
    ys, xs = np.nonzero(m)
    for y0, x0 in zip(ys, xs):
        if seen[y0, x0]:
            continue
        stack = [(y0, x0)]
        seen[y0, x0] = True
        n = 0
        y1 = y2 = y0
        x1 = x2 = x0
        while stack:
            cy, cx = stack.pop()
            n += 1
            y1, y2 = min(y1, cy), max(y2, cy)
            x1, x2 = min(x1, cx), max(x2, cx)
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    ny, nx = cy + dy, cx + dx
                    if 0 <= ny < h and 0 <= nx < w and m[ny, nx] and not seen[ny, nx]:
                        seen[ny, nx] = True
                        stack.append((ny, nx))
        if n >= min_area:
            out.append({"area": n, "bbox": (y1, y2, x1, x2)})
    return out


def decode_all_thumb():
    cmd = [FFMPEG, "-v", "error", "-i", SRC, "-vf", "scale=%d:%d" % (TW, TH),
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    p = subprocess.run(cmd, capture_output=True, check=True)
    buf = np.frombuffer(p.stdout, np.uint8)
    n = len(buf) // (TW * TH * 3)
    return buf[:n * TW * TH * 3].reshape(n, TH, TW, 3)


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    os.makedirs(OUT, exist_ok=True)
    rep = {}
    fs = sorted(os.path.join(TMP_FRAMES, f) for f in os.listdir(TMP_FRAMES) if f.endswith(".png"))

    # 1 镜头 B 可见区面积
    rows = []
    for i, f in enumerate(fs):
        if i * FPS < 150:
            continue
        a_full = np.asarray(Image.open(f).convert("RGB")).astype(np.float64)
        g = a_full.mean(2)
        rm = g.mean(1)
        top = 0
        while top < H0 and rm[top] < 40:
            top += 1
        bot = 0
        while bot < H0 and rm[H0 - 1 - bot] < 40:
            bot += 1
        crop = a_full[top:H0 - bot]
        im = Image.fromarray(crop.astype(np.uint8))
        sw = 480
        sh = max(1, int(sw * crop.shape[0] / crop.shape[1]))
        a = np.asarray(im.resize((sw, sh))).astype(np.float64)
        px = a.reshape(-1, 3)
        p_lab = lab_of(px)
        dom = dominant(px)
        modal = np.array(dom[0]["rgb"], np.float64)
        sat, mx = hsv_sat(a)
        val = mx / 255.0
        sel = (sat >= 0.45) & (val >= 0.25)
        d0 = dominant(a[sel].reshape(-1, 3))
        acc = np.array(d0[0]["rgb"], np.float64)
        dr = float(np.sqrt(((acc - modal) ** 2).sum()))
        de = float(np.sqrt(((lab_of(acc) - lab_of(modal)) ** 2).sum()))
        rows.append({"帧": "t=%ds(帧%d)" % (i, i * FPS),
                     "可见区": [int(crop.shape[1]), int(crop.shape[0])],
                     "上黑边_px": top, "下黑边_px": bot,
                     "底色": dom[0]["hex"], "强调色": d0[0]["hex"],
                     "dRGB": round(dr, 2), "dE76": round(de, 2),
                     "甲R_k0.35_可见区480宽": round(float((np.sqrt(((px - acc) ** 2).sum(1)) < dr * K).mean() * 100), 4),
                     "丁R_k0.35_可见区480宽": round(float((np.sqrt(((p_lab - lab_of(acc)) ** 2).sum(1)) < de * K).mean() * 100), 4)})
    rep["1_镜头B可见区面积"] = rows

    # 2 中央窄带
    allf = decode_all_thumb()
    g = allf.astype(np.float32).mean(3)
    x1, x2 = int(TW * 0.45), int(TW * 0.55)
    curve = [round(float((g[i][:, x1:x2] < 60).mean() * 100), 3) for i in range(g.shape[0])]
    rep["2_中央窄带近黑占比_全300帧"] = curve
    rep["2_统计"] = {"最小": min(curve), "最大": max(curve), "中位": round(float(np.median(curve)), 3)}
    jumps = []
    for i in range(1, len(curve)):
        if curve[i] - curve[i - 1] > 2.0:
            jumps.append({"帧": i, "时间_s": round(i / float(FPS), 3),
                          "前": curve[i - 1], "后": curve[i]})
    rep["2_单帧跳升超过2个百分点的位置"] = jumps

    # 3 镜头 A 右下单词字形高
    ta = []
    for i, f in enumerate(fs):
        if i * FPS >= 150:
            continue
        a_full = np.asarray(Image.open(f).convert("RGB")).astype(np.float64)
        g2 = a_full.mean(2)
        bg = float(np.median(np.concatenate([g2[:, :8].reshape(-1), g2[:, -8:].reshape(-1)])))
        x1_, y1_, x2_, y2_ = 1170, 815, 1370, 892
        sub = g2[y1_:y2_, x1_:x2_]
        ink = np.abs(sub - bg) > 60
        bl = blobs(ink, 12)
        gh = []
        for b in bl:
            by1, by2, bx1, bx2 = b["bbox"]
            w = bx2 - bx1 + 1
            h = by2 - by1 + 1
            fill = b["area"] / float(w * h)
            if 8 <= h <= 90 and 3 <= w <= 90 and 0.25 <= w / float(h) <= 3.0 and 0.12 <= fill <= 0.95:
                gh.append(h)
        ta.append({"帧": "t=%ds(帧%d)" % (i, i * FPS), "字形数": len(gh),
                   "字形高_中位_px": round(float(np.median(gh)), 1) if gh else None,
                   "字形高_最小最大": [int(min(gh)), int(max(gh))] if gh else None})
    rep["3_镜头A右下单词字形高"] = ta

    with open(os.path.join(OUT, "measure_v4_pass4.json"), "w", encoding="utf-8") as fp:
        json.dump(rep, fp, ensure_ascii=False, indent=1, default=float)

    L = []
    A = L.append
    A("新视频4（v4）第四轮补测　生成：measure_v4_pass4.py")
    A("")
    A("== 1 镜头 B 强调色面积：按可见区（去上下黑边）重算，480 宽")
    for r in rows:
        A("  %s 可见区=%s 上黑边=%d 下黑边=%d 底色=%s 强调色=%s dRGB=%.1f dE=%.1f 甲R=%.3f%% 丁R=%.3f%%" % (
            r["帧"], r["可见区"], r["上黑边_px"], r["下黑边_px"], r["底色"], r["强调色"],
            r["dRGB"], r["dE76"], r["甲R_k0.35_可见区480宽"], r["丁R_k0.35_可见区480宽"]))
    A("")
    A("== 2 中央窄带（画宽 45%–55%）近黑像素占比，全 300 帧，每 5 帧取 1 个")
    A("  " + " ".join("%d:%.1f" % (i, curve[i]) for i in range(0, len(curve), 5)))
    A("  统计：%s" % json.dumps(rep["2_统计"], ensure_ascii=False))
    A("  单帧跳升 >2 个百分点：%s" % json.dumps(jumps, ensure_ascii=False))
    A("")
    A("== 3 镜头 A 右下单词字形高（区域 x1170–1370, y815–892）")
    for r in ta:
        A("  %s 字形数=%d 中位=%s 最小最大=%s" % (r["帧"], r["字形数"], r["字形高_中位_px"], r["字形高_最小最大"]))
    txt = "\n".join(L) + "\n"
    with open(os.path.join(OUT, "measure_v4_pass4.txt"), "w", encoding="utf-8") as fp:
        fp.write(txt)
    print(txt)


if __name__ == "__main__":
    main()
