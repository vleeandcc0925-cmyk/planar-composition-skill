# -*- coding: utf-8 -*-
r"""新视频4（v4）测量脚本 —— 只读原片与包外抽帧，只写本目录的 读数\。

口径来源（照抄，不新立）：
  甲R 相对容差 tol = dist_rgb(accent, bg) * k      口径补全_2026-12-14\scripts\accent_relative_tol.py
  480 宽缩略图                                       同上 load(maxw=480)
  底色＝RGB 每通道 8 级量化后取众数桶，再取桶内均值   同上 dominant(step=8)
  平坦度＝距主色 RGB 距离 <12 的像素占比             同上 flatness(tol=12)
  深底／浅底＝底色 L* <50                            同上 analyse()
  色相桶＝30 度一桶，sat>=0.20 且 max>=40，桶占比>=1%  口径补全_2026-12-14\scripts\color_count_candidates.py
  乙 高饱和＝sat>=0.45 且 val>=0.25                   口径补全_2026-12-14\scripts\accent_rulers.py
  丙 四色阈值（只用其中蓝）                           口径补全_2026-12-14\scripts\accent_rulers.py
  sym＝1-mean(|灰度-左右翻转|)/255                     口径补全_2026-12-14\scripts\breach_candidates.py

本脚本新增的自定项（都不是从原文来的，全部标「自定」）：
  强调色取法：原片没有配方、没有声明色值，故在「高饱和像素」里用与底色同一把众数桶尺取众数桶均值。
  竖条刻度间距、点列间距、字行墨迹框、颗粒强度、半调点距：为本片新写的量法，阈值见各函数注释。

不 import skill 包；sys.dont_write_bytecode=True；不写任何第三方画面文件。
"""
import sys, os, json, subprocess, math
sys.dont_write_bytecode = True

import numpy as np
from PIL import Image

SRC = r"13442239960614053.mp4"
FFMPEG = r"ffmpeg"
EXIST_FRAMES = r"frames_1fps_v4"
TMP_FRAMES = r"frames_full_1fps"
OUT = r"."

W0, H0, FPS, NFRAMES = 1800, 1080, 25, 300
TW, TH = 480, 288
KS = [0.25, 0.35, 0.45, 0.55, 0.65]
K_MAIN = 0.35


# ---------- 基础 ----------
def hex2rgb(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], np.float64)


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
    out = np.stack([116 * f[:, 1] - 16,
                    500 * (f[:, 0] - f[:, 1]),
                    200 * (f[:, 1] - f[:, 2])], axis=1)
    return out.reshape(shp + (3,))


def rgb_dist(a, b):
    return float(np.sqrt(((np.asarray(a, np.float64) - np.asarray(b, np.float64)) ** 2).sum()))


def de76(a, b):
    return float(np.sqrt(((lab_of(np.asarray(a, np.float64)) - lab_of(np.asarray(b, np.float64))) ** 2).sum()))


def share_rgb(px, acc, tol):
    d = np.sqrt(((px - acc) ** 2).sum(1))
    return float((d < tol).mean() * 100)


def share_lab(p_lab, c_lab, de):
    d = np.sqrt(((p_lab - c_lab) ** 2).sum(1))
    return float((d < de).mean() * 100)


def dominant(px, topn=6, step=8):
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


def flatness(px, modal_rgb, tol=12.0):
    d = np.sqrt(((px - np.asarray(modal_rgb, np.float64)) ** 2).sum(1))
    return float((d < tol).mean() * 100)


def hsv_split(a):
    mx = a.max(2)
    mn = a.min(2)
    d = mx - mn
    sat = np.where(mx > 0, d / np.maximum(mx, 1e-6), 0.0)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    hue = np.zeros_like(mx)
    nz = d > 0
    idx = nz & (mx == r)
    hue[idx] = (60 * ((g[idx] - b[idx]) / d[idx])) % 360
    idx = nz & (mx == g)
    hue[idx] = 60 * ((b[idx] - r[idx]) / d[idx]) + 120
    idx = nz & (mx == b)
    hue[idx] = 60 * ((r[idx] - g[idx]) / d[idx]) + 240
    return hue, sat


def thumb(a_full, maxw=480):
    im = Image.fromarray(a_full.astype(np.uint8))
    W, H = im.size
    sw = min(W, maxw)
    sh = max(1, int(sw * H / W))
    return np.asarray(im.resize((sw, sh))).astype(np.float64)


# ---------- 取帧 ----------
def extract_1fps_full():
    os.makedirs(TMP_FRAMES, exist_ok=True)
    pat = os.path.join(TMP_FRAMES, "f_%03d.png")
    cmd = [FFMPEG, "-v", "error", "-y", "-i", SRC, "-vf",
           "select='not(mod(n\\,25))'", "-vsync", "0", pat]
    subprocess.run(cmd, check=True)
    fs = sorted(os.path.join(TMP_FRAMES, f) for f in os.listdir(TMP_FRAMES) if f.endswith(".png"))
    return fs


def decode_all_thumb():
    cmd = [FFMPEG, "-v", "error", "-i", SRC, "-vf", "scale=%d:%d" % (TW, TH),
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    p = subprocess.run(cmd, capture_output=True, check=True)
    buf = np.frombuffer(p.stdout, np.uint8)
    n = len(buf) // (TW * TH * 3)
    return buf[:n * TW * TH * 3].reshape(n, TH, TW, 3)


# ---------- 连通域 ----------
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


def modal_spacing(vals):
    """把一组坐标排序后取相邻差分的众数（四舍五入到 0.5 px）。"""
    v = sorted(vals)
    if len(v) < 2:
        return None, []
    d = [round(v[i + 1] - v[i], 1) for i in range(len(v) - 1)]
    dd = [round(x * 2) / 2 for x in d]
    from collections import Counter
    c = Counter(dd)
    mode, n = c.most_common(1)[0]
    return {"间距众数_px": mode, "该间距出现次数": n, "相邻差分总数": len(d),
            "差分前10": d[:10]}, d


# ---------- 主测量 ----------
def measure_frame(a_full, tag):
    a = thumb(a_full, 480)
    px = a.reshape(-1, 3)
    p_lab = lab_of(px)
    dom = dominant(px)
    modal = np.array(dom[0]["rgb"], np.float64)
    flat = flatness(px, modal)
    Lbg = float(lab_of(modal)[0])

    hue, sat = hsv_split(a)
    mx = a.max(2)
    sel = (sat >= 0.20) & (mx >= 40)
    if sel.sum() > 0:
        satpx = a[sel].reshape(-1, 3)
        acc_dom = dominant(satpx, topn=4)
        acc = np.array(acc_dom[0]["rgb"], np.float64)
        acc_hex = acc_dom[0]["hex"]
        acc_share_in_sat = acc_dom[0]["share"]
    else:
        acc, acc_hex, acc_share_in_sat = modal, rgb2hex(modal), 0.0

    c_lab = lab_of(acc)
    d_rgb = rgb_dist(acc, modal)
    d_e = de76(acc, modal)

    res = {"帧": tag, "缩略图": [a.shape[1], a.shape[0]],
           "bg_实测众数": dom[0]["hex"], "bg_实测占比": dom[0]["share"],
           "平坦度_<12": round(flat, 3), "bg_L*": round(Lbg, 3),
           "主色前四": dom[:4],
           "高饱和像素占比": round(float(sel.mean() * 100), 4),
           "强调色_自定取法": acc_hex, "强调色在高饱和里占比": acc_share_in_sat,
           "dist_RGB(强调色,底色)": round(d_rgb, 3),
           "dE76(强调色,底色)": round(d_e, 3),
           "甲R_k%.2f_480宽" % K_MAIN: round(share_rgb(px, acc, d_rgb * K_MAIN), 4),
           "丁R_k%.2f_480宽" % K_MAIN: round(share_lab(p_lab, c_lab, d_e * K_MAIN), 4),
           "甲_tol60_480宽": round(share_rgb(px, acc, 60), 4),
           "甲_tol30_480宽": round(share_rgb(px, acc, 30), 4),
           "甲R_k梯": {("k%.2f" % k): round(share_rgb(px, acc, d_rgb * k), 4) for k in KS},
           "丁R_k梯": {("k%.2f" % k): round(share_lab(p_lab, c_lab, d_e * k), 4) for k in KS},
           "甲_tol梯": {("t%d" % t): round(share_rgb(px, acc, t), 4) for t in (5, 10, 15, 20, 30, 45, 60, 90, 120)},
           "换算容差_甲R_k%.2f" % K_MAIN: round(d_rgb * K_MAIN, 2),
           "换算容差_丁R_k%.2f" % K_MAIN: round(d_e * K_MAIN, 2)}

    # 乙 高饱和占比
    val = mx / 255.0
    res["乙_高饱和占比"] = round(float(((sat >= 0.45) & (val >= 0.25)).mean() * 100), 4)
    # 丙 四色阈值（蓝）
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    blue = ((b > 120) & (b - r > 60) & (b - g > 40)).mean()
    res["丙_蓝阈值占比"] = round(float(blue * 100), 4)
    # 黑/灰（非蓝的深色）
    gray = a.mean(2)
    dark_neutral = ((gray < 110) & ~((b > 120) & (b - r > 60) & (b - g > 40))).mean()
    res["深色非蓝占比"] = round(float(dark_neutral * 100), 4)

    # 色相桶
    if sel.any():
        hb = (hue[sel] // 30).astype(np.int32)
        cc = np.bincount(hb, minlength=12)
        sh = cc / cc.sum()
        res["色相桶数(>=1%)"] = int((sh >= 0.01).sum())
        res["色相桶明细"] = {"桶%d_%d-%d度" % (i, i * 30, i * 30 + 29): round(float(sh[i]) * 100, 3)
                          for i in range(12) if sh[i] >= 0.01}
        res["色相桶占比_全部12桶"] = [round(float(x) * 100, 3) for x in sh]
    else:
        res["色相桶数(>=1%)"] = 0
        res["色相桶明细"] = {}

    # 族
    fam = []
    fam.append("浅底" if Lbg >= 50 else "深底")
    if dom[0]["share"] < 10.0:
        fam.append("满版")
    res["族_按L*与主色占比"] = "+".join(fam)
    res["族_按原脚本视频帧口径"] = "视频克制型"
    res["族_两种口径并存"] = True

    # sym（整幅对称度，候选 A；不能数破口处数）
    gl = gray
    res["sym_整幅对称度"] = round(1.0 - float(np.abs(gl - gl[:, ::-1]).mean()) / 255.0, 4)
    return res, a_full


def measure_bars_and_dots(a_full, tag):
    """竖条刻度间距 / 点列间距（全分辨率；阈值自定）。"""
    gray = a_full.mean(2)
    bg = float(np.median(np.concatenate([gray[:, :8].reshape(-1), gray[:, -8:].reshape(-1)])))
    ink = np.abs(gray - bg) > 20
    bl = blobs(ink, 8)
    bars, dots = [], []
    for b in bl:
        y1, y2, x1, x2 = b["bbox"]
        w = x2 - x1 + 1
        h = y2 - y1 + 1
        fill = b["area"] / float(w * h)
        if w <= 10 and h >= 15 and fill >= 0.8:
            bars.append({"cx": (x1 + x2) / 2.0, "cy": (y1 + y2) / 2.0, "w": w, "h": h, "area": b["area"]})
        elif b["area"] <= 80 and 0.6 <= w / float(h) <= 1.7 and fill >= 0.6:
            dots.append({"cx": (x1 + x2) / 2.0, "cy": (y1 + y2) / 2.0, "area": b["area"]})
    out = {"帧": tag, "墨块总数(>=8px)": len(bl), "竖条数": len(bars), "点状块数": len(dots)}

    # 竖条：按 y 聚成带（同一带内 y 差 <= 40 px），带内取 x 排序后的相邻差分
    bands = []
    for b in sorted(bars, key=lambda t: t["cy"]):
        placed = False
        for bd in bands:
            if abs(bd["cy_mean"] - b["cy"]) <= 40:
                bd["items"].append(b)
                bd["cy_mean"] = float(np.mean([x["cy"] for x in bd["items"]]))
                placed = True
                break
        if not placed:
            bands.append({"cy_mean": b["cy"], "items": [b]})
    band_res = []
    for bd in bands:
        if len(bd["items"]) < 4:
            continue
        xs = [x["cx"] for x in bd["items"]]
        ms, d = modal_spacing(xs)
        if ms:
            band_res.append({"带y均值": round(bd["cy_mean"], 1), "竖条数": len(xs),
                             "x范围": [round(min(xs), 1), round(max(xs), 1)],
                             "间距": ms})
    out["竖条带"] = band_res

    dot_rows = []
    for d0 in sorted(dots, key=lambda t: t["cy"]):
        placed = False
        for rw in dot_rows:
            if abs(rw["cy_mean"] - d0["cy"]) <= 12:
                rw["items"].append(d0)
                rw["cy_mean"] = float(np.mean([x["cy"] for x in rw["items"]]))
                placed = True
                break
        if not placed:
            dot_rows.append({"cy_mean": d0["cy"], "items": [d0]})
    row_res = []
    for rw in dot_rows:
        if len(rw["items"]) < 5:
            continue
        xs = [x["cx"] for x in rw["items"]]
        ms, d = modal_spacing(xs)
        if ms:
            row_res.append({"行y均值": round(rw["cy_mean"], 1), "点数": len(xs),
                            "x范围": [round(min(xs), 1), round(max(xs), 1)], "间距": ms})
    out["点列行"] = row_res
    return out


def measure_text_lines(a_full, tag):
    """字行墨迹框：找「字形状」连通域并聚成行（阈值自定）。"""
    gray = a_full.mean(2)
    bg = float(np.median(np.concatenate([gray[:, :8].reshape(-1), gray[:, -8:].reshape(-1)])))
    ink = np.abs(gray - bg) > 60
    bl = blobs(ink, 12)
    glyphs = []
    for b in bl:
        y1, y2, x1, x2 = b["bbox"]
        w = x2 - x1 + 1
        h = y2 - y1 + 1
        if h < 8 or h > 90 or w < 3 or w > 90:
            continue
        ar = w / float(h)
        fill = b["area"] / float(w * h)
        if 0.25 <= ar <= 3.0 and 0.12 <= fill <= 0.95:
            glyphs.append({"y1": y1, "y2": y2, "x1": x1, "x2": x2, "h": h, "w": w})
    # 聚行：同一行内 y 中心差 <= 0.6*h，且 x 相邻
    glyphs.sort(key=lambda t: (t["y1"], t["x1"]))
    lines = []
    for g in glyphs:
        placed = False
        for ln in lines:
            yc = (g["y1"] + g["y2"]) / 2.0
            lyc = (ln["y1"] + ln["y2"]) / 2.0
            lh = ln["y2"] - ln["y1"] + 1
            if abs(yc - lyc) <= 0.6 * max(g["h"], lh) and \
               (g["x1"] - ln["x2"] <= 60) and (ln["x1"] - g["x2"] <= 60):
                ln["items"].append(g)
                ln["y1"] = min(ln["y1"], g["y1"])
                ln["y2"] = max(ln["y2"], g["y2"])
                ln["x1"] = min(ln["x1"], g["x1"])
                ln["x2"] = max(ln["x2"], g["x2"])
                placed = True
                break
        if not placed:
            lines.append({"y1": g["y1"], "y2": g["y2"], "x1": g["x1"], "x2": g["x2"], "items": [g]})
    out = []
    for ln in lines:
        n = len(ln["items"])
        if n < 4:
            continue
        hs = [g["h"] for g in ln["items"]]
        if float(np.std(hs)) / max(1.0, float(np.mean(hs))) > 0.45:
            continue
        w = ln["x2"] - ln["x1"] + 1
        h = ln["y2"] - ln["y1"] + 1
        if w < 2 * h:
            continue
        out.append({"字形数": n, "行墨迹框_px": [int(ln["x1"]), int(ln["y1"]), int(w), int(h)],
                    "字形高_中位_px": round(float(np.median(hs)), 1),
                    "字形高_最小最大": [int(min(hs)), int(max(hs))],
                    "归一化位置": [round(ln["x1"] / float(W0), 4), round(ln["y1"] / float(H0), 4),
                                round(w / float(W0), 4), round(h / float(H0), 4)]})
    out.sort(key=lambda t: (t["行墨迹框_px"][1], t["行墨迹框_px"][0]))
    return {"帧": tag, "候选字行数": len(out), "字行": out}


def measure_grain_and_halftone(a_full, tag):
    """颗粒强度（8x8 块亮度标准差的中位）与半调点距（2D FFT 主峰）。阈值自定。"""
    gray = a_full.mean(2)
    h, w = gray.shape
    bh, bw = h // 8, w // 8
    blocks = gray[:bh * 8, :bw * 8].reshape(bh, 8, bw, 8).swapaxes(1, 2).reshape(bh, bw, 64)
    stds = blocks.std(axis=2)
    res = {"帧": tag, "块亮度标准差_中位": round(float(np.median(stds)), 3),
           "块亮度标准差_95分位": round(float(np.percentile(stds, 95)), 3),
           "块标准差>6的块占比": round(float((stds > 6).mean() * 100), 3)}
    # 半调点距：在 512x512 中心块与右下块上做 2D FFT
    fft_res = []
    for name, (y0, x0) in (("中心块", (h // 2 - 256, w // 2 - 256)),
                           ("右下块", (h - 512 - 40, w - 512 - 40)),
                           ("左下块", (h - 512 - 40, 40))):
        if y0 < 0 or x0 < 0:
            continue
        blk = gray[y0:y0 + 512, x0:x0 + 512]
        blk = blk - blk.mean()
        F = np.abs(np.fft.fft2(blk))
        F[0, 0] = 0
        peak = F.max()
        mean = F.mean()
        iy, ix = np.unravel_index(np.argmax(F), F.shape)
        fy = iy if iy <= 256 else iy - 512
        fx = ix if ix <= 256 else ix - 512
        freq = math.sqrt(fy * fy + fx * fx) / 512.0
        period = (1.0 / freq) if freq > 0 else None
        fft_res.append({"块": name, "主峰/均值": round(float(peak / mean), 2),
                        "主峰频率_周期每像素": round(freq, 5),
                        "对应点距_px": None if period is None else round(period, 2)})
    res["半调FFT"] = fft_res
    return res


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    os.makedirs(OUT, exist_ok=True)

    report = {"片源": SRC, "口径": {
        "缩略图宽度": 480, "主尺": "甲R（RGB 相对容差）", "k": K_MAIN,
        "容差定义": "tol = dist_RGB(强调色, 底色) * k",
        "浅底复核尺": "丁R（CIELAB ΔE76 相对容差，k 同为 %.2f）" % K_MAIN,
        "底色取法": "RGB 每通道 8 级量化取众数桶，再取桶内均值（口径补全脚本 dominant(step=8)）",
        "强调色取法": "自定：原片无配方，在 sat>=0.20 且 max>=40 的像素里用同一把众数桶尺取众数桶均值",
        "色相桶": "30 度一桶；sat>=0.20 且 max>=40；桶占比>=1% 计入（口径补全 color_count_candidates.py）"}}

    # 1) 抽 12 张全分辨率帧（写会话工作目录，不写项目目录）
    fs = extract_1fps_full()
    report["自抽1fps帧数"] = len(fs)
    report["自抽帧目录"] = TMP_FRAMES

    # 2) 与包外已有抽帧比对（证明可复用）
    cmp_rows = []
    for i, f in enumerate(fs):
        mine = np.asarray(Image.open(f).convert("RGB")).astype(np.float64)
        ex = os.path.join(EXIST_FRAMES, "%03d.jpg" % (i + 1))
        if not os.path.exists(ex):
            cmp_rows.append({"帧": i, "已有帧": "缺"})
            continue
        other = np.asarray(Image.open(ex).convert("RGB")).astype(np.float64)
        if other.shape != mine.shape:
            cmp_rows.append({"帧": i, "尺寸不同": [list(mine.shape), list(other.shape)]})
            continue
        d = np.abs(mine - other)
        cmp_rows.append({"帧": i, "平均绝对差_0-255": round(float(d.mean()), 3),
                         "差>24的像素占比": round(float((d.max(2) > 24).mean() * 100), 4)})
    report["与包外已有抽帧比对"] = cmp_rows

    # 3) 逐帧测量（12 张全分辨率帧）
    frames_res, bars_res, text_res, grain_res = [], [], [], []
    for i, f in enumerate(fs):
        a_full = np.asarray(Image.open(f).convert("RGB")).astype(np.float64)
        tag = "t=%ds(帧%d)" % (i, i * FPS)
        r, _ = measure_frame(a_full, tag)
        frames_res.append(r)
        bars_res.append(measure_bars_and_dots(a_full, tag))
        text_res.append(measure_text_lines(a_full, tag))
        grain_res.append(measure_grain_and_halftone(a_full, tag))
    report["逐帧_配色与强调色"] = frames_res
    report["逐帧_竖条与点列"] = bars_res
    report["逐帧_字行"] = text_res
    report["逐帧_颗粒与半调"] = grain_res

    # 4) 全片 300 帧缩略图：帧差与切点
    allf = decode_all_thumb()
    report["解码帧数"] = int(allf.shape[0])
    g = allf.astype(np.float32).mean(3)
    diffs = [float(np.abs(g[i] - g[i - 1]).mean()) for i in range(1, g.shape[0])]
    order = np.argsort(diffs)[::-1]
    top = [{"帧对": [int(i + 1), int(i)], "时间_s": round((i + 1) / float(FPS), 3),
            "平均绝对差": round(diffs[i], 3)} for i in order[:8]]
    report["帧差_前8大"] = top
    med = float(np.median(diffs))
    report["帧差_中位"] = round(med, 3)
    report["帧差_全序列"] = [round(x, 2) for x in diffs]

    # 切点判定（自定）：帧差 > 中位 8 倍且 > 20
    cuts = []
    for i, dv in enumerate(diffs):
        if dv > max(20.0, med * 8):
            cuts.append({"帧": int(i + 1), "时间_s": round((i + 1) / float(FPS), 3), "平均绝对差": round(dv, 3)})
    report["切点候选_自定判据"] = {"判据": "帧差 > max(20, 中位×8)", "候选": cuts}
    # 切点前后 5 帧的帧差（看是硬切还是渐变）
    if cuts:
        c0 = cuts[0]["帧"]
        report["切点前后帧差"] = {("帧%d->%d" % (k, k + 1)): round(diffs[k], 3)
                             for k in range(max(0, c0 - 6), min(len(diffs), c0 + 5))}

    # 5) 全片逐帧蓝色占比曲线（出现顺序的代理）
    blue_curve = []
    for i in range(allf.shape[0]):
        a = allf[i].astype(np.float64)
        r, gg, b = a[..., 0], a[..., 1], a[..., 2]
        blue = ((b > 120) & (b - r > 60) & (b - gg > 40)).mean()
        blue_curve.append(round(float(blue * 100), 3))
    report["全片逐帧_丙蓝阈值占比"] = blue_curve
    report["全片逐帧_丙蓝占比_统计"] = {"最小": min(blue_curve), "最大": max(blue_curve),
                                "中位": round(float(np.median(blue_curve)), 3)}

    with open(os.path.join(OUT, "measure_v4_report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)

    # 文本摘要
    L = []
    A = L.append
    A("新视频4（v4）测量读数　生成：measure_v4.py")
    A("片源：%s" % SRC)
    A("口径：480 宽；主尺 甲R（tol = dist_RGB(强调色,底色) × k，k=%.2f）；浅底复核 丁R（ΔE76 × k）" % K_MAIN)
    A("强调色取法＝自定（原片无配方，在高饱和像素里取众数桶均值）")
    A("")
    A("== 1 与包外已有抽帧比对（证明 frames_1fps_v4 就是本片）")
    for r in cmp_rows:
        A("  %s" % json.dumps(r, ensure_ascii=False))
    A("")
    A("== 2 逐帧配色与强调色面积（480 宽）")
    A("%-14s %-8s %-8s %8s %8s %9s %9s %9s %8s %8s %6s %6s" % (
        "帧", "底色", "强调色", "dRGB", "dE76", "甲R_k.35", "丁R_k.35", "甲_tol60", "乙高饱和", "丙蓝阈", "色相桶", "sym"))
    for r in frames_res:
        A("%-14s %-8s %-8s %8.1f %8.1f %9.3f %9.3f %9.3f %8.3f %8.3f %6d %6.4f" % (
            r["帧"], r["bg_实测众数"], r["强调色_自定取法"], r["dist_RGB(强调色,底色)"],
            r["dE76(强调色,底色)"], r["甲R_k%.2f_480宽" % K_MAIN], r["丁R_k%.2f_480宽" % K_MAIN],
            r["甲_tol60_480宽"], r["乙_高饱和占比"], r["丙_蓝阈值占比"],
            r["色相桶数(>=1%)"], r["sym_整幅对称度"]))
    A("")
    A("== 3 甲R k 梯（同一张帧，k 从 0.25 到 0.65）")
    for r in frames_res:
        A("  %-14s %s" % (r["帧"], " ".join("%s=%.3f" % (k, v) for k, v in r["甲R_k梯"].items())))
    A("")
    A("== 4 色相桶明细")
    for r in frames_res:
        A("  %-14s 桶数=%d %s" % (r["帧"], r["色相桶数(>=1%)"], json.dumps(r["色相桶明细"], ensure_ascii=False)))
    A("")
    A("== 5 竖条刻度带与点列行（全分辨率；阈值自定）")
    for r in bars_res:
        A("  %s 墨块=%d 竖条=%d 点状=%d" % (r["帧"], r["墨块总数(>=8px)"], r["竖条数"], r["点状块数"]))
        for bd in r["竖条带"]:
            A("      竖条带 y=%.0f 条数=%d x=%s 间距众数=%.1fpx（%d/%d）" % (
                bd["带y均值"], bd["竖条数"], bd["x范围"], bd["间距"]["间距众数_px"],
                bd["间距"]["该间距出现次数"], bd["间距"]["相邻差分总数"]))
        for rw in r["点列行"]:
            A("      点列行 y=%.0f 点数=%d x=%s 间距众数=%.1fpx（%d/%d）" % (
                rw["行y均值"], rw["点数"], rw["x范围"], rw["间距"]["间距众数_px"],
                rw["间距"]["该间距出现次数"], rw["间距"]["相邻差分总数"]))
    A("")
    A("== 6 候选字行（全分辨率；阈值自定）")
    for r in text_res:
        A("  %s 候选字行数=%d" % (r["帧"], r["候选字行数"]))
        for ln in r["字行"]:
            A("      字形数=%d 框=%s 字形高中位=%.1fpx 归一化=%s" % (
                ln["字形数"], ln["行墨迹框_px"], ln["字形高_中位_px"], ln["归一化位置"]))
    A("")
    A("== 7 颗粒与半调（全分辨率；阈值自定）")
    for r in grain_res:
        A("  %s 块std中位=%.3f 95分位=%.3f >6占比=%.3f%%" % (
            r["帧"], r["块亮度标准差_中位"], r["块亮度标准差_95分位"], r["块标准差>6的块占比"]))
        for ff in r["半调FFT"]:
            A("      %s 主峰/均值=%.2f 点距=%s" % (ff["块"], ff["主峰/均值"], ff["对应点距_px"]))
    A("")
    A("== 8 帧差与切点（480×288 灰度，全 300 帧）")
    A("  解码帧数=%d 帧差中位=%.3f" % (report["解码帧数"], report["帧差_中位"]))
    for t in top:
        A("  帧对 %s t=%.3fs 平均绝对差=%.3f" % (t["帧对"], t["时间_s"], t["平均绝对差"]))
    A("  切点候选：%s" % json.dumps(report["切点候选_自定判据"], ensure_ascii=False))
    A("  切点前后帧差：%s" % json.dumps(report.get("切点前后帧差", {}), ensure_ascii=False))
    A("")
    A("== 9 全片逐帧丙蓝阈值占比（每 10 帧取 1 个）")
    A("  " + " ".join("%d:%.1f" % (i, blue_curve[i]) for i in range(0, len(blue_curve), 10)))
    A("  统计：%s" % json.dumps(report["全片逐帧_丙蓝占比_统计"], ensure_ascii=False))

    txt = "\n".join(L) + "\n"
    with open(os.path.join(OUT, "measure_v4_report.txt"), "w", encoding="utf-8") as f:
        f.write(txt)
    print(txt)


if __name__ == "__main__":
    main()
