# -*- coding: utf-8 -*-
r"""新视频4（v4）第二轮补测 —— 只读原片与本轮自抽帧，只写本目录的 读数\。

补五件事（第一轮 measure_v4.py 的对应读数不作废，两轮并排登记）：
  1 已有抽帧 frames_1fps_v4 与本片的对应关系：逐张在 300 帧里找最像的一帧（判是不是同片、差几帧）
  2 强调色取法加一把尺：在「乙 高饱和像素」（sat>=0.45 且 val>=0.25）里取众数桶均值，
    与第一轮的「sat>=0.20 且 max>=40」并排；第一轮在 t=8s、t=10s 两帧跳到了浅蓝
  3 字行：按镜头给定区域裁切后量行墨迹框与字形高（第一轮的通用检测漏了镜头 A 的右下单词）
  4 竖条刻度与点列的间距：把同一帧所有相邻差分合并计数，取前 3 档
  5 颗粒与半调：颗粒只在非白块里量；半调先做高通再找 3–40 px 的周期峰，找不到就写未量出

阈值全部自定，文中逐处标注。不 import skill 包；不写任何第三方画面文件。
"""
import sys, os, json, subprocess, math
from collections import Counter
sys.dont_write_bytecode = True

import numpy as np
from PIL import Image

SRC = r"13442239960614053.mp4"
FFMPEG = r"ffmpeg"
EXIST_FRAMES = r"frames_1fps_v4"
TMP_FRAMES = r"frames_full_1fps"
OUT = r"."

W0, H0, FPS = 1800, 1080, 25
TW, TH = 480, 288
K_MAIN = 0.35
KS = [0.25, 0.35, 0.45, 0.55, 0.65]

# 区域（像素，全分辨率 1800x1080；按第一轮检测到的字行位置放宽给定）
REGIONS = {
    "镜头A_左上两行小字": (0, (380, 215, 640, 330)),
    "镜头A_右下单词": (0, (1140, 790, 1420, 890)),
    "镜头B_左上两行小字": (1, (340, 250, 640, 350)),
    "镜头B_右下单词": (1, (1220, 880, 1480, 980)),
}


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
    out = np.stack([116 * f[:, 1] - 16, 500 * (f[:, 0] - f[:, 1]), 200 * (f[:, 1] - f[:, 2])], axis=1)
    return out.reshape(shp + (3,))


def rgb_dist(a, b):
    return float(np.sqrt(((np.asarray(a, np.float64) - np.asarray(b, np.float64)) ** 2).sum()))


def de76(a, b):
    return float(np.sqrt(((lab_of(np.asarray(a, np.float64)) - lab_of(np.asarray(b, np.float64))) ** 2).sum()))


def share_rgb(px, acc, tol):
    return float((np.sqrt(((px - acc) ** 2).sum(1)) < tol).mean() * 100)


def share_lab(p_lab, c_lab, de):
    return float((np.sqrt(((p_lab - c_lab) ** 2).sum(1)) < de).mean() * 100)


def dominant(px, topn=4, step=8):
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

    # ---------- 1 已有抽帧与本片的对应关系 ----------
    allf = decode_all_thumb()
    g = allf.astype(np.float32).mean(3)
    match = []
    for i in range(1, 13):
        p = os.path.join(EXIST_FRAMES, "%03d.jpg" % i)
        if not os.path.exists(p):
            match.append({"已有帧": "%03d.jpg" % i, "结果": "缺"})
            continue
        im = Image.open(p).convert("RGB").resize((TW, TH))
        a = np.asarray(im).astype(np.float32).mean(2)
        d = np.abs(g - a[None, :, :]).mean(axis=(1, 2))
        j = int(np.argmin(d))
        match.append({"已有帧": "%03d.jpg" % i, "最像的本片帧号": j, "该帧时间_s": round(j / float(FPS), 3),
                      "平均绝对差": round(float(d[j]), 3),
                      "与同秒帧(帧%d)的差" % ((i - 1) * FPS): round(float(d[(i - 1) * FPS]), 3)})
    rep["1_已有抽帧对应关系"] = match

    # ---------- 2 强调色第二把取法 ----------
    fs = sorted(os.path.join(TMP_FRAMES, f) for f in os.listdir(TMP_FRAMES) if f.endswith(".png"))
    acc_rows = []
    for i, f in enumerate(fs):
        a_full = np.asarray(Image.open(f).convert("RGB")).astype(np.float64)
        im = Image.fromarray(a_full.astype(np.uint8))
        a = np.asarray(im.resize((480, 288))).astype(np.float64)
        px = a.reshape(-1, 3)
        p_lab = lab_of(px)
        dom = dominant(px)
        modal = np.array(dom[0]["rgb"], np.float64)
        hue, sat = hsv_split(a)
        mx = a.max(2)
        val = mx / 255.0
        sel_a = (sat >= 0.20) & (mx >= 40)          # 第一轮取法
        sel_b = (sat >= 0.45) & (val >= 0.25)        # 乙 高饱和判据
        row = {"帧": "t=%ds(帧%d)" % (i, i * FPS), "底色": dom[0]["hex"]}
        for tag, sel in (("A_sat0.20", sel_a), ("B_sat0.45", sel_b)):
            if sel.sum() == 0:
                row[tag] = {"结果": "该判据下无像素"}
                continue
            d0 = dominant(a[sel].reshape(-1, 3))
            acc = np.array(d0[0]["rgb"], np.float64)
            dr = rgb_dist(acc, modal)
            de = de76(acc, modal)
            row[tag] = {"强调色": d0[0]["hex"], "该组像素占比": round(float(sel.mean() * 100), 4),
                        "桶内占比": d0[0]["share"],
                        "dRGB": round(dr, 2), "dE76": round(de, 2),
                        "甲R_k0.35": round(share_rgb(px, acc, dr * K_MAIN), 4),
                        "丁R_k0.35": round(share_lab(p_lab, lab_of(acc), de * K_MAIN), 4),
                        "甲R_k梯": {("k%.2f" % k): round(share_rgb(px, acc, dr * k), 4) for k in KS},
                        "甲_tol60": round(share_rgb(px, acc, 60), 4)}
        acc_rows.append(row)
    rep["2_强调色两把取法并排"] = acc_rows

    # ---------- 3 字行（按区域裁切） ----------
    text_rows = []
    for i, f in enumerate(fs):
        a_full = np.asarray(Image.open(f).convert("RGB")).astype(np.float64)
        shot = 0 if i * FPS < 150 else 1
        gray = a_full.mean(2)
        bg = float(np.median(np.concatenate([gray[:, :8].reshape(-1), gray[:, -8:].reshape(-1)])))
        for name, (sh, (x1, y1, x2, y2)) in REGIONS.items():
            if sh != shot:
                continue
            sub = gray[y1:y2, x1:x2]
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
                if merged and a0 - merged[-1][1] <= 3:
                    merged[-1] = (merged[-1][0], a1)
                else:
                    merged.append((a0, a1))
            out_lines = []
            for (a0, a1) in merged:
                band = ink[a0:a1 + 1]
                cols = band.sum(0)
                xs = np.nonzero(cols)[0]
                if len(xs) == 0:
                    continue
                w = int(xs[-1] - xs[0] + 1)
                h = int(a1 - a0 + 1)
                bl = blobs(band, 6)
                gh = []
                for b in bl:
                    by1, by2, bx1, bx2 = b["bbox"]
                    gh.append(by2 - by1 + 1)
                out_lines.append({"行墨迹框_px": [int(x1 + xs[0]), int(y1 + a0), w, h],
                                  "字形数": len(bl),
                                  "字形高_中位_px": round(float(np.median(gh)), 1) if gh else None,
                                  "字形高_最小最大": [int(min(gh)), int(max(gh))] if gh else None,
                                  "归一化": [round((x1 + xs[0]) / float(W0), 4), round((y1 + a0) / float(H0), 4),
                                           round(w / float(W0), 4), round(h / float(H0), 4)]})
            text_rows.append({"帧": "t=%ds(帧%d)" % (i, i * FPS), "区域": name,
                              "行数": len(out_lines), "行": out_lines})
    rep["3_字行按区域"] = text_rows

    # ---------- 4 竖条与点列间距合并计数 ----------
    sp_rows = []
    for i, f in enumerate(fs):
        a_full = np.asarray(Image.open(f).convert("RGB")).astype(np.float64)
        gray = a_full.mean(2)
        bg = float(np.median(np.concatenate([gray[:, :8].reshape(-1), gray[:, -8:].reshape(-1)])))
        ink = np.abs(gray - bg) > 20
        bl = blobs(ink, 8)
        bars, dots = [], []
        for b in bl:
            by1, by2, bx1, bx2 = b["bbox"]
            w = bx2 - bx1 + 1
            h = by2 - by1 + 1
            fill = b["area"] / float(w * h)
            if w <= 10 and h >= 15 and fill >= 0.8:
                bars.append(((bx1 + bx2) / 2.0, (by1 + by2) / 2.0))
            elif b["area"] <= 80 and 0.6 <= w / float(h) <= 1.7 and fill >= 0.6:
                dots.append(((bx1 + bx2) / 2.0, (by1 + by2) / 2.0))

        def band_diffs(items, tol):
            groups = []
            for cx, cy in sorted(items, key=lambda t: t[1]):
                for gp in groups:
                    if abs(gp["cy"] - cy) <= tol:
                        gp["items"].append((cx, cy))
                        gp["cy"] = float(np.mean([q[1] for q in gp["items"]]))
                        break
                else:
                    groups.append({"cy": cy, "items": [(cx, cy)]})
            diffs = []
            for gp in groups:
                if len(gp["items"]) < 4:
                    continue
                xs = sorted(q[0] for q in gp["items"])
                diffs += [round(xs[k + 1] - xs[k], 1) for k in range(len(xs) - 1)]
            return diffs

        bd = band_diffs(bars, 40)
        dd = band_diffs(dots, 12)
        def top3(diffs):
            c = Counter(round(x * 2) / 2 for x in diffs)
            return [{"间距_px": k, "次数": v} for k, v in c.most_common(3)]
        sp_rows.append({"帧": "t=%ds(帧%d)" % (i, i * FPS), "竖条数": len(bars), "点状数": len(dots),
                        "竖条相邻差分": top3(bd), "竖条差分总数": len(bd),
                        "点列相邻差分": top3(dd), "点列差分总数": len(dd)})
    rep["4_竖条与点列间距"] = sp_rows

    # ---------- 5 颗粒与半调 ----------
    gr_rows = []
    for i, f in enumerate(fs):
        a_full = np.asarray(Image.open(f).convert("RGB")).astype(np.float64)
        gray = a_full.mean(2)
        h, w = gray.shape
        bh, bw = h // 8, w // 8
        blocks = gray[:bh * 8, :bw * 8].reshape(bh, 8, bw, 8).swapaxes(1, 2).reshape(bh, bw, 64)
        means = blocks.mean(axis=2)
        stds = blocks.std(axis=2)
        nonwhite = means < 200
        res = {"帧": "t=%ds(帧%d)" % (i, i * FPS),
               "非白块占比": round(float(nonwhite.mean() * 100), 3)}
        if nonwhite.sum() > 0:
            s = stds[nonwhite]
            res["非白块_块内亮度std_中位"] = round(float(np.median(s)), 3)
            res["非白块_块内亮度std_95分位"] = round(float(np.percentile(s, 95)), 3)
            res["非白块_std>6占比"] = round(float((s > 6).mean() * 100), 3)
        # 半调：找最蓝的 256x256 窗口，高通后找 3–40 px 周期峰
        r_, g_, b_ = a_full[..., 0], a_full[..., 1], a_full[..., 2]
        blue = (b_ > 120) & (b_ - r_ > 60) & (b_ - g_ > 40)
        best = None
        for yy in range(0, h - 256, 64):
            for xx in range(0, w - 256, 64):
                sh = float(blue[yy:yy + 256, xx:xx + 256].mean())
                if best is None or sh > best[0]:
                    best = (sh, yy, xx)
        ht = {"最蓝窗口蓝色占比": round(best[0] * 100, 3), "窗口左上": [best[2], best[1]]}
        win = gray[best[1]:best[1] + 256, best[2]:best[2] + 256]
        k = 9
        pad = np.pad(win, k // 2, mode="edge")
        blur = np.zeros_like(win)
        for dy in range(k):
            for dx in range(k):
                blur += pad[dy:dy + 256, dx:dx + 256]
        blur /= float(k * k)
        hp = win - blur
        F = np.abs(np.fft.fft2(hp))
        F[0, 0] = 0
        fy = np.fft.fftfreq(256)[:, None]
        fx = np.fft.fftfreq(256)[None, :]
        freq = np.sqrt(fy * fy + fx * fx)
        band = (freq >= 1.0 / 40.0) & (freq <= 1.0 / 3.0)
        if band.any():
            Fb = np.where(band, F, 0)
            pk = float(Fb.max())
            mn = float(F[band].mean())
            iy, ix = np.unravel_index(np.argmax(Fb), Fb.shape)
            f0 = float(freq[iy, ix])
            ht["高频带主峰/带内均值"] = round(pk / mn, 2)
            ht["主峰周期_px"] = round(1.0 / f0, 2) if f0 > 0 else None
            ht["判据"] = "主峰/带内均值 >= 6 才登记为点距读数，否则写未量出"
            ht["结论"] = "已量出" if (pk / mn) >= 6 else "未量出"
        else:
            ht["结论"] = "未量出"
        res["半调"] = ht
        gr_rows.append(res)
    rep["5_颗粒与半调"] = gr_rows

    with open(os.path.join(OUT, "measure_v4_pass2.json"), "w", encoding="utf-8") as fp:
        json.dump(rep, fp, ensure_ascii=False, indent=1, default=float)

    L = []
    A = L.append
    A("新视频4（v4）第二轮补测　生成：measure_v4_pass2.py")
    A("")
    A("== 1 已有抽帧 frames_1fps_v4 与本片的对应关系（在 300 帧里找最像的一帧）")
    for m in match:
        A("  %s" % json.dumps(m, ensure_ascii=False, default=float))
    A("")
    A("== 2 强调色两把取法并排（480 宽；甲R k=0.35；丁R k=0.35 复核）")
    for r in acc_rows:
        A("  %s 底色=%s" % (r["帧"], r["底色"]))
        for tag in ("A_sat0.20", "B_sat0.45"):
            v = r[tag]
            if "强调色" not in v:
                A("      %s %s" % (tag, v))
                continue
            A("      %s 强调色=%s 组占比=%.3f%% dRGB=%.1f dE=%.1f 甲R=%.3f%% 丁R=%.3f%% 甲tol60=%.3f%%" % (
                tag, v["强调色"], v["该组像素占比"], v["dRGB"], v["dE76"], v["甲R_k0.35"], v["丁R_k0.35"], v["甲_tol60"]))
    A("")
    A("== 3 字行（按区域裁切；全分辨率）")
    for r in text_rows:
        A("  %s %s 行数=%d" % (r["帧"], r["区域"], r["行数"]))
        for ln in r["行"]:
            A("      框=%s 字形数=%d 字形高中位=%s 归一化=%s" % (
                ln["行墨迹框_px"], ln["字形数"], ln["字形高_中位_px"], ln["归一化"]))
    A("")
    A("== 4 竖条刻度与点列间距（合并计数）")
    for r in sp_rows:
        A("  %s 竖条=%d 点状=%d" % (r["帧"], r["竖条数"], r["点状数"]))
        A("      竖条差分前3档：%s（共 %d 个差分）" % (json.dumps(r["竖条相邻差分"], ensure_ascii=False), r["竖条差分总数"]))
        A("      点列差分前3档：%s（共 %d 个差分）" % (json.dumps(r["点列相邻差分"], ensure_ascii=False), r["点列差分总数"]))
    A("")
    A("== 5 颗粒与半调")
    for r in gr_rows:
        A("  %s 非白块占比=%.3f%% 中位std=%s 95分位=%s std>6占比=%s" % (
            r["帧"], r["非白块占比"], r.get("非白块_块内亮度std_中位"),
            r.get("非白块_块内亮度std_95分位"), r.get("非白块_std>6占比")))
        A("      半调：%s" % json.dumps(r["半调"], ensure_ascii=False))
    txt = "\n".join(L) + "\n"
    with open(os.path.join(OUT, "measure_v4_pass2.txt"), "w", encoding="utf-8") as fp:
        fp.write(txt)
    print(txt)


if __name__ == "__main__":
    main()
