# -*- coding: utf-8 -*-
"""measure_v1_motion.py —— v1 Aperture 逐帧运动、元素出现顺序与切点性质（v2，修连通域）。

量法说明（每项都标「照搬包内」或「自定」）：
- 逐帧解码：v1_common.iter_frames（ffmpeg 管道 rgb24，原分辨率 1920x1080，不经 JPEG）。
- 相位相关（自定）：FFT 互功率谱峰值，取整像素位移；A 段左结构区是周期斜带，会混叠，
  只作旁证，位移以「竖分界 x」与「墨迹带 x0」为准。
- 墨迹带（自定）：A 段把 Y<50 的黑墨去掉光圈膨胀区后按行投影成带，报每带外接框。
- 连通域（自定）：按行游程 + 并查集（先全部 union，再统一归并统计），报面积前几名。
- 网格周期（照搬包内 附件/素材/证据/measure6.py 的一维自相关）：列/行均值剖面，
  峰搜索滞后 12..80，取第一峰。
- 切点是否插值（自定）：对切点帧做最小二乘拟合 F_n ≈ a·F_{n-1} + b·F_{n+1}，报 a、b 与残差比。
- 标题是否 180° 翻转（自定）：C 段标题窗与 n=82 同窗做归一化相关，比「原样」与「转 180°」。
"""
import sys, json, os
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from v1_common import iter_frames, gray, W, H, FPS

VIDEO = sys.argv[1]
OUT = sys.argv[2]

A_END, B_END = 22, 56
KEEP_FULL = {21, 22, 23, 24, 55, 56, 57, 58}

def erode(m, r=1):
    out = m.copy()
    for _ in range(r):
        t = out.copy()
        t[1:, :] &= out[:-1, :]; t[:-1, :] &= out[1:, :]
        t[:, 1:] &= out[:, :-1]; t[:, :-1] &= out[:, 1:]
        out = t
    return out

def dilate(m, r=1):
    out = m.copy()
    for _ in range(r):
        t = out.copy()
        t[1:, :] |= out[:-1, :]; t[:-1, :] |= out[1:, :]
        t[:, 1:] |= out[:, :-1]; t[:, :-1] |= out[:, 1:]
        out = t
    return out

def runs_of(row):
    d = np.diff(np.concatenate(([0], row.astype(np.int8), [0])))
    s = np.nonzero(d == 1)[0]; e = np.nonzero(d == -1)[0] - 1
    return list(zip(s.tolist(), e.tolist()))

def label(mask, min_area=1):
    """按行游程 + 并查集的连通域标记（4 邻域）。先收集全部游程并 union，再统一归并。"""
    parent = []
    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]; a = parent[a]
        return a
    all_runs = []
    prev = []
    for y in range(mask.shape[0]):
        cur = []
        for a, b in runs_of(mask[y]):
            i = len(parent); parent.append(i)
            for pa, pb, pi in prev:
                if a <= pb and pa <= b:
                    ra, rb = find(i), find(pi)
                    if ra != rb:
                        parent[rb] = ra
            cur.append((a, b, i))
            all_runs.append((y, a, b, i))
        prev = cur
    comps = {}
    for y, a, b, i in all_runs:
        r = find(i)
        c = comps.setdefault(r, {"area": 0, "x0": a, "x1": b, "y0": y, "y1": y, "sx": 0.0, "sy": 0.0})
        n = b - a + 1
        c["area"] += n
        c["x0"] = min(c["x0"], a); c["x1"] = max(c["x1"], b)
        c["y0"] = min(c["y0"], y); c["y1"] = max(c["y1"], y)
        c["sx"] += n * (a + b) / 2.0; c["sy"] += n * y
    out = []
    for c in comps.values():
        if c["area"] < min_area:
            continue
        out.append({"area": int(c["area"]), "x0": int(c["x0"]), "x1": int(c["x1"]),
                    "y0": int(c["y0"]), "y1": int(c["y1"]),
                    "w": int(c["x1"] - c["x0"] + 1), "h": int(c["y1"] - c["y0"] + 1),
                    "cx": round(c["sx"] / c["area"], 1), "cy": round(c["sy"] / c["area"], 1)})
    out.sort(key=lambda d: -d["area"])
    return out

def bbox(mask, x0=0, y0=0, roi=None):
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return None
    d = {"x0": int(xs.min() + x0), "y0": int(ys.min() + y0), "x1": int(xs.max() + x0), "y1": int(ys.max() + y0),
         "w": int(xs.max() - xs.min() + 1), "h": int(ys.max() - ys.min() + 1),
         "area_px": int(mask.sum()), "cx": round(float(xs.mean() + x0), 1), "cy": round(float(ys.mean() + y0), 1)}
    if roi:
        d["touches_roi"] = bool(d["x0"] <= roi[0] or d["x1"] >= roi[2] - 1 or d["y0"] <= roi[1] or d["y1"] >= roi[3] - 1)
    return d

def row_bands(mask, gap=4, min_area=40):
    rc = mask.sum(axis=1)
    ys = np.nonzero(rc > 0)[0]
    if len(ys) == 0:
        return []
    bands, s, p = [], ys[0], ys[0]
    for y in ys[1:]:
        if y - p > gap:
            bands.append((int(s), int(p))); s = y
        p = y
    bands.append((int(s), int(p)))
    out = []
    for a, b in bands:
        sub = mask[a:b + 1]
        if sub.sum() < min_area:
            continue
        bb = bbox(sub, 0, a)
        out.append({"y0": a, "y1": b, "h": b - a + 1, "x0": bb["x0"], "x1": bb["x1"], "w": bb["w"], "area_px": bb["area_px"]})
    return out

def col_runs(mask, min_w=1):
    cols = np.nonzero(mask.any(axis=0))[0]
    if len(cols) == 0:
        return []
    runs, s, p = [], cols[0], cols[0]
    for c in cols[1:]:
        if c - p > 1:
            runs.append((int(s), int(p))); s = c
        p = c
    runs.append((int(s), int(p)))
    return [{"x0": a, "x1": b, "w": b - a + 1} for a, b in runs if b - a + 1 >= min_w]

def pca_angle(mask, x0=0, y0=0):
    ys, xs = np.nonzero(mask)
    if len(xs) < 50:
        return None
    x = xs.astype(np.float64) + x0; y = ys.astype(np.float64) + y0
    c = np.cov(np.vstack([x - x.mean(), y - y.mean()]))
    w, v = np.linalg.eigh(c)
    vx, vy = v[:, np.argmax(w)]
    ang = np.degrees(np.arctan2(vy, vx)) % 180.0
    return {"angle_deg": round(float(ang), 1), "major_sd": round(float(np.sqrt(w.max())), 1),
            "minor_sd": round(float(np.sqrt(w.min())), 1)}

def phase_corr(a, b):
    A = np.fft.rfft2(a - a.mean()); B = np.fft.rfft2(b - b.mean())
    R = A * np.conj(B); R = R / (np.abs(R) + 1e-9)
    r = np.fft.irfft2(R, s=a.shape)
    iy, ix = np.unravel_index(np.argmax(r), r.shape)
    dy = int(iy if iy < a.shape[0] // 2 else iy - a.shape[0])
    dx = int(ix if ix < a.shape[1] // 2 else ix - a.shape[1])
    return {"dx": dx, "dy": dy, "peak": round(float(r.max()), 4)}

def ncorr(a, b):
    a = a - a.mean(); b = b - b.mean()
    d = np.sqrt((a * a).sum() * (b * b).sum())
    return round(float((a * b).sum() / d), 4) if d > 0 else None

def period_from_profile(p, lo=12, hi=80):
    """照搬包内 附件/素材/证据/measure6.py：一维自相关第一峰（滞后 12..80）。"""
    p = np.asarray(p, dtype=np.float64); hi = min(hi, p.size - 4)
    x = p - p.mean(); n = len(x)
    ac = np.correlate(x, x, mode="full")[n - 1:]; ac = ac / (ac[0] + 1e-9)
    peaks = []
    for lag in range(lo, hi):
        if ac[lag] > ac[lag - 1] and ac[lag] >= ac[lag + 1]:
            peaks.append({"lag": int(lag), "height": round(float(ac[lag]), 3)})
    ok = [p for p in peaks if p["height"] >= 0.30]
    return {"first_peak_ge_0.30": ok[0] if ok else None, "all_peaks": peaks[:6]}

rec = []
crops = {}
full = {}
prev_struct = None; prev_grid = None; prev_full_small = None; prev_label_roi = None

for n, rgb in enumerate(iter_frames(VIDEO)):
    g = gray(rgb)
    r = {"n": n, "t": round(n / FPS, 4), "meanY": round(float(g.mean()), 2),
         "dark_lt40_pct": round(float((g < 40).mean() * 100), 3),
         "light_gt200_pct": round(float((g > 200).mean() * 100), 3)}

    if n <= A_END:
        col = g.mean(axis=0)
        d = np.abs(np.diff(col))
        lo, hi = 700, 1500
        k = int(np.argmax(d[lo:hi]) + lo)
        r["divider"] = {"x": k, "strength": round(float(d[k]), 2),
                        "left_meanY": round(float(g[:, :max(1, k - 10)].mean()), 1),
                        "right_meanY": round(float(g[:, k + 10:].mean()), 1)}
        black = g < 50
        # 光圈＝开运算 r=4 后面积 >=2000 的块合并（自定）：叶片是实心大块，标题笔画/横线/小字都不到 2000 px
        opened = dilate(erode(black, 4), 4)
        big = label(opened, min_area=2000)
        r["black_big_top4"] = big[:4]
        cand = [c for c in big if c["x0"] > 600 and c["cy"] > 200]
        r["aperture_candidates"] = len(cand)
        ap = None
        if cand:
            ap = {"x0": min(c["x0"] for c in cand), "x1": max(c["x1"] for c in cand),
                  "y0": min(c["y0"] for c in cand), "y1": max(c["y1"] for c in cand),
                  "area_px": int(sum(c["area"] for c in cand)), "n_comp": len(cand)}
            ap["w"] = ap["x1"] - ap["x0"] + 1; ap["h"] = ap["y1"] - ap["y0"] + 1
            ap["cx"] = round(sum(c["cx"] * c["area"] for c in cand) / ap["area_px"], 1)
            ap["cy"] = round(sum(c["cy"] * c["area"] for c in cand) / ap["area_px"], 1)
            r["aperture_A"] = ap
            apm = np.zeros_like(black)
            for c in cand:
                apm[c["y0"]:c["y1"] + 1, c["x0"]:c["x1"] + 1] |= opened[c["y0"]:c["y1"] + 1, c["x0"]:c["x1"] + 1]
        apm = np.zeros_like(black)
        for c in big:                       # 面积 >=3000 的大块黑（光圈、左下黑三角、黑斜带）全部剔掉
            if c["area"] >= 3000:
                apm[c["y0"]:c["y1"] + 1, c["x0"]:c["x1"] + 1] |= opened[c["y0"]:c["y1"] + 1, c["x0"]:c["x1"] + 1]
        thin = black & ~dilate(apm, 14)
        thin[:, :300] = False
        r["ink_bands_A"] = row_bands(thin, gap=4, min_area=40)
        # 横线带上的三点：线带行 ±10 内、宽 3..15 的独立墨迹列段
        for bnd in r["ink_bands_A"]:
            if bnd["h"] <= 8 and bnd["w"] >= 200:
                sub = thin[max(0, bnd["y0"] - 10):bnd["y1"] + 11]
                rr = [c for c in col_runs(sub, min_w=3) if 3 <= c["w"] <= 15]
                r["line_A"] = {"y0": bnd["y0"], "y1": bnd["y1"], "x0": bnd["x0"], "x1": bnd["x1"],
                               "dots": [{"cx": round((c["x0"] + c["x1"]) / 2, 1), "w": c["w"]} for c in rr]}
                break
        st = g[100:900, 0:900].copy()
        if prev_struct is not None:
            r["phase_struct"] = phase_corr(st, prev_struct)
        prev_struct = st

    elif n <= B_END:
        col = g.mean(axis=0)
        bright = col > 150
        runs = col_runs(bright[None, :], min_w=20)
        left = [x for x in runs if x["x1"] < 900]
        right = [x for x in runs if x["x0"] > 1100]
        r["bright_bands"] = {"left": left[:3], "right": right[:3]}
        if left and right:
            r["dark_span"] = {"x0": left[-1]["x1"] + 1, "x1": right[0]["x0"] - 1,
                              "w": right[0]["x0"] - 1 - (left[-1]["x1"] + 1) + 1}
        m = g > 150
        if "dark_span" in r:
            m[:, :r["dark_span"]["x0"] + 40] = False
            m[:, r["dark_span"]["x1"] - 40:] = False
        else:
            m[:, :240] = False; m[:, 1680:] = False
        m[600:840, 300:1000] = False
        m[330:380, 420:600] = False
        comps = label(m, min_area=500)
        r["white_top5"] = comps[:5]
        big = [c for c in comps if c["area"] >= 3000]
        if big:
            u = {"x0": min(c["x0"] for c in big), "x1": max(c["x1"] for c in big),
                 "y0": min(c["y0"] for c in big), "y1": max(c["y1"] for c in big),
                 "area_px": int(sum(c["area"] for c in big)), "n_comp": len(big)}
            u["w"] = u["x1"] - u["x0"] + 1; u["h"] = u["y1"] - u["y0"] + 1
            u["cx"] = round(sum(c["cx"] * c["area"] for c in big) / u["area_px"], 1)
            u["cy"] = round(sum(c["cy"] * c["area"] for c in big) / u["area_px"], 1)
            r["aperture_B"] = u
        r["title_B"] = bbox(g[660:780, 300:900] > 150, 300, 660, (300, 660, 900, 780))
        r["sub_B"] = bbox(g[780:830, 300:900] > 150, 300, 780, (300, 780, 900, 830))
        lab = g[330:380, 420:600]
        r["boxlabel_B"] = bbox(lab > 150, 420, 330, (420, 330, 600, 380))
        if prev_label_roi is not None:
            r["boxlabel_B_diff_pct"] = round(float((np.abs(lab - prev_label_roi) > 8).mean() * 100), 3)
        prev_label_roi = lab.copy()
        band = g[780:830, 900:1700] > 150
        rows = np.nonzero(band.sum(axis=1) > 400)[0]
        if len(rows):
            yline = int(rows[0] + 780)
            r["line_B"] = {"y": yline, "row_light_px": int(band[rows[0]].sum())}
            dots = g[yline - 3:yline + 12, 1300:1700] > 150
            rr = col_runs(dots, min_w=3)
            r["dots_B"] = [{"cx": round((c["x0"] + c["x1"]) / 2 + 1300, 1), "w": c["w"]} for c in rr if c["w"] <= 20]
        mesh = g[450:850, 1450:1720]
        r["mesh_roi"] = {"meanY": round(float(mesh.mean()), 2), "sdY": round(float(mesh.std()), 2)}
        gw = g[90:330, 360:700].copy()
        r["grid_win"] = {"meanY": round(float(gw.mean()), 2), "sdY": round(float(gw.std()), 2),
                         "col_profile_sd": round(float(gw.mean(axis=0).std()), 3),
                         "row_profile_sd": round(float(gw.mean(axis=1).std()), 3),
                         "period_x": period_from_profile(gw.mean(axis=0)),
                         "period_y": period_from_profile(gw.mean(axis=1))}
        if prev_grid is not None:
            r["phase_grid"] = phase_corr(gw, prev_grid)
        prev_grid = gw
        crops["B_grid_%d" % n] = gw.astype(np.float32)

    else:
        m = g > 120
        r["bright_area_px"] = int(m.sum())
        r["bright_pct"] = round(float(m.mean() * 100), 3)
        tw = g[430:620, 700:1250]
        r["title_C_maxY"] = round(float(tw.max()), 1)
        r["title_C_gt120_px"] = int((tw > 120).sum())
        r["title_C_gt200"] = bbox(tw > 200, 700, 430, (700, 430, 1250, 620))
        r["title_C_gt120"] = bbox(g[430:620, 700:1250] > 120, 700, 430, (700, 430, 1250, 620))
        r["label_C_gt200"] = bbox(g[640:800, 700:1200] > 200, 700, 640, (700, 640, 1200, 800))
        lw2 = g[640:800, 700:1200] > 150
        lc = [c for c in label(lw2, min_area=20) if c["area"] < 3000]
        if lc:
            xs = [c["cx"] for c in lc]
            mid = (min(xs) + max(xs)) / 2.0
            def grp(cs):
                if not cs:
                    return None
                u = {"x0": min(c["x0"] for c in cs), "x1": max(c["x1"] for c in cs),
                     "y0": min(c["y0"] for c in cs), "y1": max(c["y1"] for c in cs),
                     "area_px": int(sum(c["area"] for c in cs)), "n_comp": len(cs)}
                u["w"] = u["x1"] - u["x0"] + 1; u["h"] = u["y1"] - u["y0"] + 1
                u["cx"] = round(sum(c["cx"] * c["area"] for c in cs) / u["area_px"], 1)
                u["cy"] = round(sum(c["cy"] * c["area"] for c in cs) / u["area_px"], 1)
                u["x0"] += 700; u["x1"] += 700; u["y0"] += 640; u["y1"] += 640
                u["cx"] += 700; u["cy"] += 640
                return u
            left_g = grp([c for c in lc if c["cx"] < mid])
            right_g = grp([c for c in lc if c["cx"] >= mid])
            r["label_words"] = {"left": left_g, "right": right_g}
            if left_g and right_g:
                r["label_words"]["gap_x"] = right_g["x0"] - left_g["x1"] - 1
                r["label_words"]["dy_cy"] = round(right_g["cy"] - left_g["cy"], 1)
        r["label_C_gt120"] = bbox(g[640:800, 700:1200] > 120, 700, 640, (700, 640, 1200, 800))
        crops["C_title_%d" % n] = g[430:620, 700:1250].astype(np.float32)
        mm = m.copy()
        mm[430:620, 700:1250] = False
        mm[640:800, 700:1200] = False
        comps = label(mm, min_area=3000)
        r["bright_big_top3"] = comps[:3]
        if comps:
            c0 = comps[0]
            sub = np.zeros_like(mm)
            sub[c0["y0"]:c0["y1"] + 1, c0["x0"]:c0["x1"] + 1] = mm[c0["y0"]:c0["y1"] + 1, c0["x0"]:c0["x1"] + 1]
            r["blade_C"] = dict(c0, pca=pca_angle(sub))
        r["thin_bright_px"] = int(mm.sum() - sum(c["area"] for c in comps))
        small = g[::4, ::4].copy()
        if prev_full_small is not None:
            r["phase_full"] = phase_corr(small, prev_full_small)
        prev_full_small = small

    if n in KEEP_FULL:
        full[n] = g.astype(np.float32)
    rec.append(r)

ref = crops.get("B_grid_40")
if ref is not None:
    for r in rec:
        if A_END < r["n"] <= B_END:
            c = crops["B_grid_%d" % r["n"]]
            r["grid_vs_n40"] = {"ncorr": ncorr(c, ref), "phase": phase_corr(c, ref)}

ref82 = crops.get("C_title_82")
if ref82 is not None:
    for r in rec:
        if r["n"] > B_END:
            c = crops["C_title_%d" % r["n"]]
            r["title_vs_n82"] = {"same": ncorr(c, ref82), "rot180": ncorr(c[::-1, ::-1], ref82)}

def blend_fit(n):
    a0 = full[n - 1].ravel(); b0 = full[n + 1].ravel(); y = full[n].ravel()
    M = np.vstack([a0, b0]).T
    coef, *_ = np.linalg.lstsq(M, y, rcond=None)
    res = y - M @ coef
    return {"n": n, "a": round(float(coef[0]), 4), "b": round(float(coef[1]), 4),
            "residual_rms": round(float(np.sqrt((res ** 2).mean())), 3),
            "y_rms": round(float(np.sqrt((y ** 2).mean())), 3),
            "residual_ratio": round(float(np.sqrt((res ** 2).mean()) / (np.sqrt((y ** 2).mean()) + 1e-9)), 4)}

def mad(n, m):
    d = np.abs(full[n] - full[m])
    return {"pair": [n, m], "mean_abs_diff": round(float(d.mean()), 2),
            "visible_gt8_pct": round(float((d > 8).mean() * 100), 3)}

cuts = {"blend_fit": [blend_fit(n) for n in (22, 23, 56, 57)],
        "pairs": [mad(21, 22), mad(22, 23), mad(23, 24), mad(55, 56), mad(56, 57), mad(57, 58)]}

A = [r for r in rec if r["n"] <= A_END]
a_sum = {"divider_x": [r["divider"]["x"] for r in A],
         "divider_strength": [r["divider"]["strength"] for r in A],
         "phase_struct_dx": [r.get("phase_struct", {}).get("dx") for r in A],
         "phase_struct_peak": [r.get("phase_struct", {}).get("peak") for r in A],
         "aperture_bbox": [[r["aperture_A"]["x0"], r["aperture_A"]["y0"], r["aperture_A"]["x1"], r["aperture_A"]["y1"]]
                           if "aperture_A" in r else None for r in A],
         "aperture_area": [r["aperture_A"]["area_px"] if "aperture_A" in r else None for r in A],
         "aperture_centroid": [[r["aperture_A"]["cx"], r["aperture_A"]["cy"]] if "aperture_A" in r else None for r in A],
         "ink_bands": [r.get("ink_bands_A") for r in A],
         "line_A": [r.get("line_A") for r in A]}

B = [r for r in rec if A_END < r["n"] <= B_END]
b_sum = {"dark_span": [r.get("dark_span") for r in B],
         "bright_bands": [r.get("bright_bands") for r in B],
         "aperture_bbox": [[r["aperture_B"]["x0"], r["aperture_B"]["y0"], r["aperture_B"]["x1"], r["aperture_B"]["y1"]]
                           if "aperture_B" in r else None for r in B],
         "aperture_area": [r["aperture_B"]["area_px"] if "aperture_B" in r else None for r in B],
         "aperture_centroid": [[r["aperture_B"]["cx"], r["aperture_B"]["cy"]] if "aperture_B" in r else None for r in B],
         "white_top5": [r.get("white_top5") for r in B],
         "title_bbox": [r.get("title_B") for r in B],
         "sub_bbox": [r.get("sub_B") for r in B],
         "dots": [r.get("dots_B") for r in B],
         "line_y": [r.get("line_B", {}).get("y") for r in B],
         "boxlabel_bbox": [r.get("boxlabel_B") for r in B],
         "boxlabel_diff_pct": [r.get("boxlabel_B_diff_pct") for r in B],
         "mesh_sdY": [r["mesh_roi"]["sdY"] for r in B],
         "grid_win": [r["grid_win"] for r in B],
         "grid_vs_n40_ncorr": [r.get("grid_vs_n40", {}).get("ncorr") for r in B],
         "grid_vs_n40_phase": [r.get("grid_vs_n40", {}).get("phase") for r in B]}

C = [r for r in rec if r["n"] > B_END]
c_sum = {"bright_pct": [r["bright_pct"] for r in C],
         "title_gt200": [r.get("title_C_gt200") for r in C],
         "title_maxY": [r.get("title_C_maxY") for r in C],
         "title_gt120_px": [r.get("title_C_gt120_px") for r in C],
         "label_words": [r.get("label_words") for r in C],
         "title_gt120": [r.get("title_C_gt120") for r in C],
         "label_gt200": [r.get("label_C_gt200") for r in C],
         "label_gt120": [r.get("label_C_gt120") for r in C],
         "blade": [r.get("blade_C") for r in C],
         "bright_big_top3": [r.get("bright_big_top3") for r in C],
         "thin_bright_px": [r["thin_bright_px"] for r in C],
         "title_vs_n82": [r.get("title_vs_n82") for r in C],
         "phase_full": [r.get("phase_full") for r in C]}

def first_frame(seq, pred, start=0):
    for i, v in enumerate(seq):
        if v is not None and pred(v):
            return start + i
    return None

ap = {}
# A 段
ap["A_divider"] = first_frame([r.get("divider") for r in A], lambda v: v["strength"] > 20)
ap["A_aperture"] = first_frame([r.get("aperture_A") for r in A], lambda v: v["area_px"] > 2000)
def band_of(r, lo, hi):
    for b in (r.get("ink_bands_A") or []):
        if lo <= b["h"] <= hi:
            return b
    return None
ap["A_title_band"] = first_frame([band_of(r, 55, 140) for r in A], lambda v: True)
ap["A_subtitle_band"] = first_frame([band_of(r, 14, 30) for r in A], lambda v: True)
ap["A_line_band"] = first_frame([band_of(r, 2, 8) for r in A], lambda v: v["w"] >= 200)
ap["A_label_band"] = first_frame([band_of(r, 9, 20) for r in A], lambda v: True)
# B 段
ap["B_white_aperture"] = first_frame([r.get("aperture_B") for r in B], lambda v: v["area_px"] > 5000, A_END + 1)
ap["B_title"] = first_frame([r.get("title_B") for r in B], lambda v: v["area_px"] > 500, A_END + 1)
ap["B_boxlabel"] = first_frame([r.get("boxlabel_B") for r in B], lambda v: v["area_px"] > 200, A_END + 1)
ap["B_line_dots"] = first_frame([r.get("dots_B") for r in B], lambda v: len(v) >= 3, A_END + 1)
ap["B_mesh_roi_sdY_gt_30"] = first_frame([r["mesh_roi"]["sdY"] for r in B], lambda v: v > 30, A_END + 1)
# C 段
ap["C_blade"] = first_frame([r.get("blade_C") for r in C], lambda v: v["area"] > 3000, B_END + 1)
ap["C_title"] = first_frame([r.get("title_C_gt200") for r in C], lambda v: v["area_px"] > 500, B_END + 1)
ap["C_label_right_word"] = first_frame([(r.get("label_words") or {}).get("right") for r in C], lambda v: True, B_END + 1)
ap["C_label_left_word"] = first_frame([(r.get("label_words") or {}).get("left") for r in C], lambda v: True, B_END + 1)
ap["C_outline_thin_px_gt_10000"] = first_frame([r["thin_bright_px"] for r in C], lambda v: v > 10000, B_END + 1)

out = {"video": os.path.basename(VIDEO), "frames_decoded": len(rec), "fps": FPS,
       "first_appearance_frame": ap,
       "note": "全部读数由本脚本从原片管道解码逐帧量出（实测）；量法出处见脚本头部 docstring。",
       "segments": {"A": [0, A_END], "B": [A_END + 1, B_END], "C": [B_END + 1, len(rec) - 1]},
       "cuts": cuts, "A_summary": a_sum, "B_summary": b_sum, "C_summary": c_sum, "per_frame": rec}
with open(OUT, "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=1)

def p(x):
    print(json.dumps(x, ensure_ascii=False))
print("frames", len(rec))
p(cuts)
print("A divider", a_sum["divider_x"])
print("first_appearance", json.dumps(ap, ensure_ascii=False))
print("A aperture area", a_sum["aperture_area"])
print("A aperture cands", [r.get("aperture_candidates") for r in A])
print("A title band x0", [(b["x0"], b["y0"], b["h"]) if b else None for b in [band_of(r, 55, 140) for r in A]])
print("A line band", [(b["x0"], b["x1"], b["y0"], b["h"]) if b else None for b in [band_of(r, 2, 8) for r in A]])
print("A line_A", [x for x in a_sum["line_A"] if x][:2])
print("A aperture bbox", a_sum["aperture_bbox"])
print("A line", [x for x in a_sum["line_A"] if x][:1], "n_with_line", sum(1 for x in a_sum["line_A"] if x))
print("A bands n0", a_sum["ink_bands"][0])
print("A bands n22", a_sum["ink_bands"][22])
print("B dark span w", [d["w"] if d else None for d in b_sum["dark_span"]])
print("B aperture area", b_sum["aperture_area"])
print("B aperture bbox", b_sum["aperture_bbox"])
print("B white top5 n40", b_sum["white_top5"][17])
print("B title bbox", [t["x0"] if t else None for t in b_sum["title_bbox"]])
print("B grid win", [ (g_["period_x"], g_["period_y"], g_["sdY"]) for g_ in b_sum["grid_win"] ])
print("B grid ncorr", b_sum["grid_vs_n40_ncorr"])
print("B grid phase", b_sum["grid_vs_n40_phase"])
print("B boxlabel diff", b_sum["boxlabel_diff_pct"])
print("B mesh sd", b_sum["mesh_sdY"])
print("C bright pct", c_sum["bright_pct"])
print("C title gt200", [(t["x0"], t["w"], t["h"], t.get("touches_roi")) if t else None for t in c_sum["title_gt200"]])
print("C title maxY", c_sum["title_maxY"])
print("C title gt120 px", c_sum["title_gt120_px"])
print("C label words", [(w["left"]["x0"], w["left"]["y0"], w["right"]["x0"], w["right"]["y0"], w.get("gap_x"), w.get("dy_cy")) if w and w.get("left") and w.get("right") else (w if w else None) for w in c_sum["label_words"]])
print("C blade", [(b["area"], b["pca"]) if b else None for b in c_sum["blade"]])
print("C thin bright", c_sum["thin_bright_px"])
print("C phase full", c_sum["phase_full"])
