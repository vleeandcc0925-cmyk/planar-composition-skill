# -*- coding: utf-8 -*-
r"""新视频4（v4）第三轮补测 —— 只读原片与本轮自抽帧，只写本目录的 读数。

补三件事：
  1 上下/左右黑边：逐帧数「整行（或整列）平均灰度 < 40」的连续条带高度
  2 字行：把区域收紧到只包住字，重算行墨迹框（第二轮的区域太宽，把横线与刻度也量进去了）
  3 出现顺序的代理：全 300 帧里，中央竖带（画宽 40%–60%）的近黑像素占比曲线，
    用来定位「中央黑色主体（火箭）」大约哪一帧出现
阈值全部自定。不 import skill 包；不写任何第三方画面文件。
"""
import sys, os, json, subprocess
from collections import Counter
sys.dont_write_bytecode = True

import numpy as np
from PIL import Image

SRC = r"13442239960614053.mp4"
FFMPEG = r"ffmpeg"
TMP_FRAMES = r"frames_full_1fps"
OUT = r"."

W0, H0, FPS = 1800, 1080, 25
TW, TH = 480, 288

TIGHT = {
    "镜头A_左上两行小字": (0, (405, 238, 600, 318)),
    "镜头A_右下单词": (0, (1190, 808, 1380, 882)),
    "镜头B_左上两行小字": (1, (365, 262, 575, 352)),
    "镜头B_右下单词": (1, (1255, 895, 1420, 975)),
}


def decode_all_thumb():
    cmd = [FFMPEG, "-v", "error", "-i", SRC, "-vf", "scale=%d:%d" % (TW, TH),
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    p = subprocess.run(cmd, capture_output=True, check=True)
    buf = np.frombuffer(p.stdout, np.uint8)
    n = len(buf) // (TW * TH * 3)
    return buf[:n * TW * TH * 3].reshape(n, TH, TW, 3)


def bars(gray, thr=40.0):
    h, w = gray.shape
    rm = gray.mean(1)
    cm = gray.mean(0)
    top = 0
    while top < h and rm[top] < thr:
        top += 1
    bot = 0
    while bot < h and rm[h - 1 - bot] < thr:
        bot += 1
    lef = 0
    while lef < w and cm[lef] < thr:
        lef += 1
    rig = 0
    while rig < w and cm[w - 1 - rig] < thr:
        rig += 1
    return top, bot, lef, rig


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    os.makedirs(OUT, exist_ok=True)
    rep = {}

    fs = sorted(os.path.join(TMP_FRAMES, f) for f in os.listdir(TMP_FRAMES) if f.endswith(".png"))

    # 1 黑边
    bar_rows = []
    for i, f in enumerate(fs):
        a = np.asarray(Image.open(f).convert("RGB")).astype(np.float64)
        g = a.mean(2)
        t, b, l, r = bars(g)
        bar_rows.append({"帧": "t=%ds(帧%d)" % (i, i * FPS), "上黑边_px": t, "下黑边_px": b,
                         "左黑边_px": l, "右黑边_px": r,
                         "上占比": round(t / float(H0), 4), "下占比": round(b / float(H0), 4)})
    rep["1_黑边"] = bar_rows

    # 2 收紧区域的字行
    text_rows = []
    for i, f in enumerate(fs):
        a = np.asarray(Image.open(f).convert("RGB")).astype(np.float64)
        shot = 0 if i * FPS < 150 else 1
        g = a.mean(2)
        bg = float(np.median(np.concatenate([g[:, :8].reshape(-1), g[:, -8:].reshape(-1)])))
        for name, (sh, (x1, y1, x2, y2)) in TIGHT.items():
            if sh != shot:
                continue
            sub = g[y1:y2, x1:x2]
            ink = np.abs(sub - bg) > 60
            rows = ink.sum(1)
            lines = []
            y = 0
            while y < len(rows):
                if rows[y] > 0:
                    y0 = y
                    while y < len(rows) and rows[y] > 0:
                        y += 1
                    lines.append((y0, y - 1))
                else:
                    y += 1
            merged = []
            for (a0, a1) in lines:
                if merged and a0 - merged[-1][1] <= 2:
                    merged[-1] = (merged[-1][0], a1)
                else:
                    merged.append((a0, a1))
            out = []
            for (a0, a1) in merged:
                band = ink[a0:a1 + 1]
                cols = band.sum(0)
                xs = np.nonzero(cols)[0]
                if len(xs) == 0:
                    continue
                w = int(xs[-1] - xs[0] + 1)
                h = int(a1 - a0 + 1)
                out.append({"行墨迹框_px": [int(x1 + xs[0]), int(y1 + a0), w, h],
                            "归一化": [round((x1 + xs[0]) / float(W0), 4), round((y1 + a0) / float(H0), 4),
                                     round(w / float(W0), 4), round(h / float(H0), 4)]})
            text_rows.append({"帧": "t=%ds(帧%d)" % (i, i * FPS), "区域": name,
                              "行数": len(out), "行": out})
    rep["2_字行_收紧区域"] = text_rows

    # 3 中央竖带近黑占比曲线（全 300 帧，480x288）
    allf = decode_all_thumb()
    g = allf.astype(np.float32).mean(3)
    x1, x2 = int(TW * 0.40), int(TW * 0.60)
    curve = []
    for i in range(g.shape[0]):
        band = g[i][:, x1:x2]
        curve.append(round(float((band < 60).mean() * 100), 3))
    rep["3_中央竖带近黑占比_全300帧"] = curve
    rep["3_统计"] = {"最小": min(curve), "最大": max(curve),
                    "中位": round(float(np.median(curve)), 3)}
    first = next((i for i, v in enumerate(curve) if v > 5.0), None)
    rep["3_首次超过5%的帧"] = first
    rep["3_首次超过5%的时间_s"] = None if first is None else round(first / float(FPS), 3)

    with open(os.path.join(OUT, "measure_v4_pass3.json"), "w", encoding="utf-8") as fp:
        json.dump(rep, fp, ensure_ascii=False, indent=1, default=float)

    L = []
    A = L.append
    A("新视频4（v4）第三轮补测　生成：measure_v4_pass3.py")
    A("")
    A("== 1 黑边（整行/整列平均灰度 < 40 的连续条带；阈值自定）")
    for r in bar_rows:
        A("  %s 上=%dpx(%.4f) 下=%dpx(%.4f) 左=%dpx 右=%dpx" % (
            r["帧"], r["上黑边_px"], r["上占比"], r["下黑边_px"], r["下占比"], r["左黑边_px"], r["右黑边_px"]))
    A("")
    A("== 2 字行（收紧区域）")
    for r in text_rows:
        A("  %s %s 行数=%d" % (r["帧"], r["区域"], r["行数"]))
        for ln in r["行"]:
            A("      框=%s 归一化=%s" % (ln["行墨迹框_px"], ln["归一化"]))
    A("")
    A("== 3 中央竖带（画宽 40%–60%）近黑像素占比，全 300 帧，每 5 帧取 1 个")
    A("  " + " ".join("%d:%.1f" % (i, curve[i]) for i in range(0, len(curve), 5)))
    A("  统计：%s" % json.dumps(rep["3_统计"], ensure_ascii=False))
    A("  首次超过 5%% 的帧：%s（t=%s s）" % (first, rep["3_首次超过5%的时间_s"]))
    txt = "\n".join(L) + "\n"
    with open(os.path.join(OUT, "measure_v4_pass3.txt"), "w", encoding="utf-8") as fp:
        fp.write(txt)
    print(txt)


if __name__ == "__main__":
    main()
