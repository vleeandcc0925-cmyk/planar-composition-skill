# -*- coding: utf-8 -*-
"""形式扩展四页的测量脚本：数据可视化 / 演示 / 印刷 三组量出来的数（品牌那组由 品牌/build_brand.py 自己打印）。

用法：python _测量_形式扩展.py
输出：屏幕表格 + 同目录 _测量_形式扩展.json

版本：v1.0（2026-12-14）
变更记录：
  v1.0  2026-12-14  首版。给 附件\\形式\\ 新增的四页提供「能动手就量出来」的数：
                    网格与柱距是否对齐、遮住装饰后柱高是否仍可读、演示页缩到 25% 还剩多少墨、
                    A5 300dpi 的出血与标记、暗部藏字的亮度差、CMYK 往返与总墨量。
"""
import copy
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.environ.get("PC_SCRIPTS") or os.path.join(HERE, "..", "技术", "代码库", "scripts")
sys.path.insert(0, os.path.abspath(SCRIPTS))

import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402
import compose  # noqa: E402
from pc import measure  # noqa: E402

OUT = os.path.join(HERE, "输出")
REP = {}


def load(name):
    with open(os.path.join(HERE, name), encoding="utf-8") as f:
        return json.load(f)


def render(recipe, t=0.0):
    return compose.render_still(recipe, t)


def strip(recipe, names):
    r = copy.deepcopy(recipe)
    r["layers"] = [l for l in r["layers"] if l.get("name") not in names]
    return r


def hex2rgb(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], np.float64)


def ratio(a, b):
    la, lb = measure.lab_of(hex2rgb(a))[0], measure.lab_of(hex2rgb(b))[0]
    return (max(la, lb) + 16) / (min(la, lb) + 16)   # 粗略用 L* 比，下面另算 WCAG


def wcag(a, b):
    def L(h):
        c = hex2rgb(h) / 255.0
        c = np.where(c <= 0.03928, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
        return float(0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2])
    la, lb = L(a), L(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


# ---------------- A 数据可视化 ----------------
def bar_geometry(rec):
    """按配方算出柱与网格线的像素位置：柱宽按画高、柱距按画宽、网格格宽按画高。"""
    W, H = rec["canvas"]["w"], rec["canvas"]["h"]
    grid = [l for l in rec["layers"] if l["op"] == "grid"][0]["params"]
    bars = [l for l in rec["layers"] if l["op"] == "rect" and l["params"].get("w") == 0.052]
    gx = [grid["x"] * W + k * grid["cw"] * H for k in range(int(grid["cols"]) + 1)]
    spans = [(b["params"]["x"] * W, b["params"]["x"] * W + b["params"]["w"] * H) for b in bars]
    crossed = 0
    for (x0, x1) in spans:
        if any(x0 + 1 < g < x1 - 1 for g in gx):
            crossed += 1
    return {
        "canvas": [W, H],
        "grid_lines_px": [round(g, 1) for g in gx],
        "grid_span_px": round(gx[-1] - gx[0], 1),
        "bar_spans_px": [[round(a, 1), round(b, 1)] for a, b in spans],
        "bars_crossed_by_gridline": crossed,
        "bar_width_px": round(spans[0][1] - spans[0][0], 1),
    }


def bar_tops(img, rec, bg=(20, 20, 20)):
    """在柱中心竖线上从上往下找「连续 20 行都不是底色」的第一行，得到柱顶行号。"""
    W, H = rec["canvas"]["w"], rec["canvas"]["h"]
    bars = [l for l in rec["layers"] if l["op"] == "rect" and l["params"].get("w") == 0.052]
    a = img.astype(np.int16)
    dif = np.abs(a - np.array(bg)).sum(2)
    tops = []
    for b in bars:
        x = int((b["params"]["x"] + b["params"]["w"] * H / W / 2.0) * W)
        col = dif[:, x] > 100
        run = 0
        top = None
        for y in range(H):
            run = run + 1 if col[y] else 0
            if run >= 20:
                top = y - 19
                break
        tops.append(top)
    return tops


def part_a():
    r6 = load("配方6_数据可视化_1440x1440.json")
    r7 = load("配方7_数据可视化_同配方169_1920x1080.json")
    g6, g7 = bar_geometry(r6), bar_geometry(r7)

    full = render(r6)
    bare = render(strip(r6, ["发丝网格", "刻度节点"]))
    t_full = bar_tops(full, r6)
    t_bare = bar_tops(bare, r6)
    W, H = r6["canvas"]["w"], r6["canvas"]["h"]
    bars = [l for l in r6["layers"] if l["op"] == "rect" and l["params"].get("w") == 0.052]
    intend = [round(b["params"]["y"] * H) for b in bars]
    dif_px = [abs(int(t_bare[i]) - int(intend[i])) if t_bare[i] is not None else None for i in range(len(bars))]

    # 遮挡装饰前后，同一根柱的柱顶是否一致（像素级）
    same = sum(1 for i in range(len(bars)) if t_full[i] == t_bare[i])
    # 去掉装饰后，柱身高度的相对比例与配方意图是否一致
    h_meas = [round((0.80 * H) - t) for t in t_bare if t is not None]
    h_int = [round(b["params"]["h"] * H) for b in bars]

    REP["A_数据可视化"] = {
        "1440方版": g6, "1920x1080同配方": g7,
        "遮挡装饰": {
            "柱顶行_全幅": t_full, "柱顶行_只留数据": t_bare,
            "柱顶一致根数": same, "柱数": len(bars),
            "柱顶与配方意图差px": dif_px,
            "实测柱高px": h_meas, "配方意图柱高px": h_int,
        },
        "对比度": {
            "柱#C9C9C9对底#141414": round(wcag("#C9C9C9", "#141414"), 2),
            "强调色#3B4BFF对底#141414": round(wcag("#3B4BFF", "#141414"), 2),
            "网格#2A2A2A对底#141414": round(wcag("#2A2A2A", "#141414"), 2),
        },
    }


# ---------------- B 演示 ----------------
BG = (20, 20, 20)


def gray(a):
    return a.astype(np.float64).mean(2)


def probe(rec, layer, scale):
    """只画这一层文字，取其包围盒；在整页成图上量这段字的「峰值对比 / 强墨像素占比」。

    scale=1.0 用原尺寸整页；scale=0.25 先把整页缩到 480 宽再量（模拟投影/缩略）。
    峰值对比 = 这段字里最亮的笔画与底色的灰度差（0–255）；强墨占比 = 灰度差 > 40 的像素占比。
    """
    only = copy.deepcopy(rec)
    only["layers"] = [layer]
    mask = render(only)
    dm = np.abs(gray(mask) - np.mean(BG))
    ys, xs = np.nonzero(dm > 6)
    if len(xs) == 0:
        return None
    page = render(rec)
    if scale == 1.0:
        img = page
        y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    else:
        img = np.asarray(Image.fromarray(page).resize(
            (int(round(rec["canvas"]["w"] * scale)), int(round(rec["canvas"]["h"] * scale))), Image.LANCZOS))
        y0, y1 = int(ys.min() * scale), int(np.ceil((ys.max() + 1) * scale))
        x0, x1 = int(xs.min() * scale), int(np.ceil((xs.max() + 1) * scale))
        y0, x0 = max(0, y0), max(0, x0)
        y1, x1 = min(img.shape[0], max(y1, y0 + 1)), min(img.shape[1], max(x1, x0 + 1))
    crop = img[y0:y1, x0:x1]
    d = np.abs(gray(crop) - np.mean(BG))
    return {"框px": [int(x1 - x0), int(y1 - y0)], "峰值对比": round(float(d.max()), 1),
            "强墨占比%": round(float((d > 40).mean() * 100.0), 2),
            "平均对比": round(float(d.mean()), 1)}


def part_b():
    pages = ["配方8_演示_封面_1920x1080.json", "配方9_演示_内容页_1920x1080.json",
             "配方10_演示_结论页_1920x1080.json"]
    res = []
    for p in pages:
        rec = load(p)
        H = rec["canvas"]["h"]
        texts = [l for l in rec["layers"] if l["op"] in ("text", "glyph_fill")]
        sizes = [l["params"]["size"] * H for l in texts]
        small = min(texts, key=lambda l: l["params"]["size"])
        big = max(texts, key=lambda l: l["params"]["size"])
        res.append({
            "页": p.split("_")[1] + "_" + p.split("_")[2],
            "文字层数": len(sizes),
            "最大字px": round(max(sizes), 1), "最小字px": round(min(sizes), 1),
            "字号跨度": round(max(sizes) / min(sizes), 2),
            "最小字折算pt@144dpi": round(min(sizes) / 144 * 72, 2),
            "缩25%后最小字px": round(min(sizes) * 0.25, 2),
            "最小字层": small["name"], "最大字层": big["name"],
            "最小字原尺寸": probe(rec, small, 1.0),
            "最小字缩25%": probe(rec, small, 0.25),
            "最大字原尺寸": probe(rec, big, 1.0),
            "最大字缩25%": probe(rec, big, 0.25),
        })
    REP["B_演示"] = res


# ---------------- C 印刷 ----------------
def part_c():
    rec = load("配方11_印刷_A5_300dpi.json")
    W, H = rec["canvas"]["w"], rec["canvas"]["h"]
    dpi = 300.0
    mm = lambda px: px / dpi * 25.4
    trim = 35
    img = render(rec)
    Image.fromarray(img).save(os.path.join(OUT, "示例12_印刷_A5_300dpi.png"))

    # 暗部藏字亮度差（CIELAB L*）
    lb = float(measure.lab_of(hex2rgb("#141414"))[0])
    lt = float(measure.lab_of(hex2rgb("#303030"))[0])

    # CMYK：PIL 的无 ICC 直转，只用来量「往返会丢多少色」与总墨量
    im = Image.fromarray(img).convert("CMYK")
    ca = np.asarray(im, np.float64) / 255.0
    box = (int(0.94 * W), int(0.66 * H), int(1.0 * W), int(0.90 * H))
    acc = ca[box[1]:box[3], box[0]:box[2]]
    acc_mean = acc.reshape(-1, 4).mean(0) * 100.0
    tac_acc = float(acc_mean.sum())
    back = np.asarray(im.convert("RGB"), np.float64)
    dE_acc = float(measure.de76(back[box[1]:box[3], box[0]:box[2]].reshape(-1, 3).mean(0),
                                hex2rgb("#3B4BFF")))
    bg_area = (int(0.02 * W), int(0.02 * H), int(0.10 * W), int(0.08 * H))
    bgm = ca[bg_area[1]:bg_area[3], bg_area[0]:bg_area[2]].reshape(-1, 4).mean(0) * 100.0
    halftone_cell_px = 3
    REP["C_印刷"] = {
        "画幅px": [W, H], "画幅mm": [round(mm(W), 1), round(mm(H), 1)],
        "出血px": round(3 / 25.4 * dpi, 2), "出血实际取px": trim,
        "出血实际mm": round(mm(trim), 2),
        "裁切框线宽px": round(0.0005 * H, 2), "裁切框线宽mm": round(mm(0.0005 * H), 3),
        "标记伸出裁切线px": 28, "标记伸出mm": round(mm(28), 2),
        "标记会被裁掉的比例%": round(28 / 44.0 * 100, 1),
        "暗部藏字L*_底": round(lb, 2), "暗部藏字L*_字": round(lt, 2),
        "暗部藏字L*差": round(lt - lb, 2),
        "强调色CMYK均值%": [round(v, 1) for v in acc_mean], "强调色总墨量TAC%": round(tac_acc, 1),
        "强调色CMYK往返ΔE76": round(dE_acc, 2),
        "底色CMYK均值%": [round(v, 1) for v in bgm], "底色总墨量TAC%": round(float(bgm.sum()), 1),
        "半调网点格px": halftone_cell_px, "半调网点格mm": round(mm(halftone_cell_px), 3),
        "等效网线lpi": round(25.4 / mm(halftone_cell_px), 0),
    }


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    print("== A 数据可视化 ==")
    part_a()
    print(json.dumps(REP["A_数据可视化"], ensure_ascii=False, indent=2))
    print("")
    print("== B 演示 ==")
    part_b()
    for row in REP["B_演示"]:
        print(json.dumps(row, ensure_ascii=False))
    print("")
    print("== C 印刷 ==")
    part_c()
    print(json.dumps(REP["C_印刷"], ensure_ascii=False, indent=2))
    with open(os.path.join(HERE, "_测量_形式扩展.json"), "w", encoding="utf-8") as f:
        json.dump(REP, f, ensure_ascii=False, indent=2)
    print("")
    print("已写入 _测量_形式扩展.json")
