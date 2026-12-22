# -*- coding: utf-8 -*-
"""measure_v1_detail.py —— v1 Aperture 细化测量（分界、斜带角、点阵、方格网、旋转网格、文字、界面件）。

凡照搬包内既有量法的，都在读数里写明出处；凡本脚本自定的量法，标「自定」。
字高＝墨迹外接框高（册 5 `语法-文字.md:20`）；本片无字体元数据，字号未量出。
"""
import sys, json, os
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from v1_common import decode_frames, gray, W, H, FPS

FRAMES = [0, 22, 23, 40, 56, 57, 70, 82]

def erode(m):
    out = m.copy()
    out[1:, :] &= m[:-1, :]; out[:-1, :] &= m[1:, :]
    out[:, 1:] &= m[:, :-1]; out[:, :-1] &= m[:, 1:]
    return out

def dilate(m):
    out = m.copy()
    out[1:, :] |= m[:-1, :]; out[:-1, :] |= m[1:, :]
    out[:, 1:] |= m[:, :-1]; out[:, :-1] |= m[:, 1:]
    return out

def opening(m):
    return dilate(erode(m))

def bbox(mask, x0=0, y0=0):
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return None
    return {"x0": int(xs.min() + x0), "y0": int(ys.min() + y0), "x1": int(xs.max() + x0), "y1": int(ys.max() + y0),
            "w": int(xs.max() - xs.min() + 1), "h": int(ys.max() - ys.min() + 1),
            "area_px": int(mask.sum()), "cx": round(float(xs.mean() + x0), 1), "cy": round(float(ys.mean() + y0), 1)}

def col_runs(mask, x0=0):
    cols = np.nonzero(mask.any(axis=0))[0]
    if len(cols) == 0:
        return []
    runs, s, p = [], cols[0], cols[0]
    for c in cols[1:]:
        if c - p > 1:
            runs.append((int(s), int(p))); s = c
        p = c
    runs.append((int(s), int(p)))
    out = []
    for a, b in runs:
        ys = np.nonzero(mask[:, a:b + 1].any(axis=1))[0]
        out.append({"x0": a + x0, "x1": b + x0, "w": b - a + 1, "y0": int(ys.min()), "y1": int(ys.max()), "h": int(ys.max() - ys.min() + 1)})
    return out

def acf2d(win, max_lag=60):
    x = win - win.mean()
    h, w = x.shape
    f = np.fft.rfft2(x, s=(2 * h, 2 * w))
    ac = np.fft.irfft2(np.abs(f) ** 2)[:h, :w]
    ac = ac / (ac[0, 0] + 1e-9)
    return ac

def dot_pitch(g, box, lo=4, hi=60):
    x0, y0, x1, y1 = box
    w = g[y0:y1, x0:x1]
    ac = acf2d(w, hi)
    sub = ac[lo:hi, lo:hi]
    iy, ix = np.unravel_index(np.argmax(sub), sub.shape)
    peak = float(sub[iy, ix]); dy, dx = int(iy + lo), int(ix + lo)
    axis_x = [round(float(ac[0, k]), 3) for k in range(lo, min(hi, 40))]
    best_x = int(np.argmax(ac[0, lo:hi]) + lo); best_y = int(np.argmax(ac[lo:hi, 0]) + lo)
    return {"box": list(box), "peak2d": {"dx": dx, "dy": dy, "height": round(peak, 3)},
            "best_lag_x": best_x, "acf_x_at_best": round(float(ac[0, best_x]), 3),
            "best_lag_y": best_y, "acf_y_at_best": round(float(ac[best_y, 0]), 3)}

def period_from_profile(p, lo=12, hi=80):
    p = np.asarray(p, dtype=np.float64); hi = min(hi, p.size - 4)
    x = p - p.mean(); n = len(x)
    ac = np.correlate(x, x, mode="full")[n - 1:]; ac = ac / (ac[0] + 1e-9)
    peaks = []
    for lag in range(lo, hi):
        if ac[lag] > ac[lag - 1] and ac[lag] >= ac[lag + 1]:
            peaks.append((round(float(ac[lag]), 3), lag))
    peaks.sort(reverse=True)
    return peaks[:3]

def line_positions(prof, min_prom=1.0):
    prof = np.asarray(prof, dtype=np.float64)
    b = np.convolve(prof, np.ones(9) / 9.0, mode="same")
    d = prof - b
    return [i for i in range(1, len(d) - 1) if d[i] > min_prom and d[i] >= d[i - 1] and d[i] > d[i + 1]]

def grid_measure(g, box):
    x0, y0, x1, y1 = box
    r = g[y0:y1, x0:x1]
    colp, rowp = r.mean(axis=0), r.mean(axis=1)
    v = line_positions(colp, 1.0); h = line_positions(rowp, 1.0)
    def sp(p):
        if len(p) < 4:
            return None
        s = np.diff(p)
        return {"n_lines": len(p), "median_spacing_px": round(float(np.median(s)), 2), "gaps_px": [int(v) for v in s[:14]]}
    return {"box": list(box), "mean_gray": round(float(r.mean()), 1),
            "vertical_peaks": period_from_profile(colp), "horizontal_peaks": period_from_profile(rowp),
            "vertical_line_spacing": sp(v), "horizontal_line_spacing": sp(h),
            "vertical_line_positions": [int(v) + x0 for v in v[:20]], "horizontal_line_positions": [int(v) + y0 for v in h[:20]]}

def band_angle(g, box, scale=4):
    x0, y0, x1, y1 = box
    r = g[y0:y1, x0:x1]
    hh, ww = r.shape[0] // scale, r.shape[1] // scale
    r = r[:hh * scale, :ww * scale].reshape(hh, scale, ww, scale).mean(axis=(1, 3))
    gx = r[:, 2:] - r[:, :-2]; gy = r[2:, :] - r[:-2, :]
    gx = gx[1:-1, :]; gy = gy[:, 1:-1]
    mag = np.hypot(gx, gy)
    ang = np.degrees(np.arctan2(gy, gx)) % 180.0
    hist, _ = np.histogram(ang, bins=180, range=(0, 180), weights=mag)
    order = np.argsort(-hist)[:3]
    peaks = []
    for k in order:
        grad = k + 0.5
        peaks.append({"grad_deg": grad, "line_dir_deg_from_horizontal": round((grad + 90.0) % 180.0, 1),
                      "share_pct": round(float(hist[k] / hist.sum() * 100), 2)})
    return {"box": list(box), "downscale": scale, "top_peaks": peaks}

def rotated_period(g, box, line_dir_deg, lo=8, hi=140):
    x0, y0, x1, y1 = box
    r = g[y0:y1, x0:x1]
    yy, xx = np.mgrid[0:r.shape[0], 0:r.shape[1]]
    phi = np.radians(line_dir_deg + 90.0)
    u = xx * np.cos(phi) + yy * np.sin(phi)
    u = u - u.min()
    nb = int(u.max()) + 1
    idx = u.astype(int)
    s = np.bincount(idx.ravel(), weights=r.ravel(), minlength=nb)
    c = np.bincount(idx.ravel(), minlength=nb)
    prof = s / np.maximum(c, 1)
    peaks = period_from_profile(prof, lo, hi)
    return {"box": list(box), "line_dir_deg": line_dir_deg, "profile_len": nb, "peaks": peaks}

def text_in(g, box, thr, dark=True, open_=True):
    x0, y0, x1, y1 = box
    m = (g[y0:y1, x0:x1] < thr) if dark else (g[y0:y1, x0:x1] > thr)
    if open_:
        m = opening(m)
    b = bbox(m, x0, y0)
    if not b:
        return {"box": list(box), "thr": thr, "missing": True}
    b["box"] = list(box); b["thr"] = thr; b["opening_3x3"] = bool(open_)
    b["ink_h_px"] = b["h"]
    b["glyph_runs"] = col_runs(m, x0)[:14]
    return b

def main():
    src, out = sys.argv[1], sys.argv[2]
    fr = decode_frames(src, FRAMES)
    rep = {"source": os.path.basename(src),
           "method_note": "分界＝相邻列平均绝对差最大处；斜带角＝4 倍降采样后的梯度方向直方图；点阵＝二维自相关；方格网＝照包内 measure6/7 的一维自相关＋数线；旋转网格＝自定（按线方向投影后做一维自相关）；字高＝墨迹外接框高（3×3 开运算去发丝线）",
           "frames": {}}
    for n in FRAMES:
        if n not in fr:
            rep["frames"][str(n)] = {"missing": True}; continue
        g = gray(fr[n]); r = {"t": round(n / FPS, 4)}
        if n in (0, 22):
            r["scene"] = "A"
            rows = g[60:300, :]
            d = np.abs(rows[:, 1:] - rows[:, :-1]).mean(axis=0)
            seg = d[700:1500]; x = int(np.argmax(seg)) + 700
            r["vertical_division"] = {"x": x, "mean_abs_dY": round(float(seg.max()), 2),
                                      "Y_left_20px": round(float(g[60:300, x - 20:x - 1].mean()), 1),
                                      "Y_right_20px": round(float(g[60:300, x + 2:x + 21].mean()), 1)}
            r["band_angle_left"] = band_angle(g, (0, 0, max(x - 60, 200), 1080))
            if n == 0:
                r["dot_pitch"] = dot_pitch(g, (60, 620, 460, 1020))
                r["title"] = text_in(g, (735, 625, 1180, 740), 90)
                r["subtitle"] = text_in(g, (735, 745, 970, 795), 120)
                r["label"] = text_in(g, (735, 915, 910, 960), 120)
                r["rule"] = {"roi": [500, 790, 1800, 830]}
                band = g[790:830, 500:1800] < 140; cnt = band.sum(axis=1); ly = int(np.argmax(cnt)) + 790
                xs = np.nonzero((g[ly - 1:ly + 2, :] < 140).any(axis=0))[0]
                r["rule"].update({"y": ly, "x0": int(xs.min()), "x1": int(xs.max()), "len_px": int(xs.max() - xs.min() + 1),
                                  "thickness_px": int(sum(1 for k in range(ly - 6, ly + 7) if (g[k, 500:1800] < 140).sum() > cnt.max() * 0.5))})
                m = g[ly - 16:ly + 17, 1000:1420] < 100
                dots = [q for q in col_runs(m, 1000) if 6 <= q["w"] <= 30 and 6 <= q["h"] <= 30]
                r["rule"]["dots"] = [{"cx": round((q["x0"] + q["x1"]) / 2, 1), "cy": round((q["y0"] + q["y1"]) / 2 + ly - 16, 1), "w": q["w"], "h": q["h"]} for q in dots]
                m = g[ly - 16:ly + 17, 1600:1800] < 140
                r["rule"]["tick_runs"] = col_runs(m, 1600)[:20]
            else:
                r["dot_pitch"] = dot_pitch(g, (100, 650, 500, 1050))
                r["title"] = text_in(g, (615, 455, 1075, 580), 90)
                r["subtitle"] = text_in(g, (615, 580, 830, 625), 120)
                r["label"] = text_in(g, (615, 750, 780, 795), 120)
                band = g[625:670, 400:1700] < 140; cnt = band.sum(axis=1); ly = int(np.argmax(cnt)) + 625
                xs = np.nonzero((g[ly - 1:ly + 2, :] < 140).any(axis=0))[0]
                r["rule"] = {"roi": [400, 625, 1700, 670], "y": ly, "x0": int(xs.min()), "x1": int(xs.max()),
                             "len_px": int(xs.max() - xs.min() + 1),
                             "thickness_px": int(sum(1 for k in range(ly - 6, ly + 7) if (g[k, 400:1700] < 140).sum() > cnt.max() * 0.5))}
                m = g[ly - 16:ly + 17, 1000:1420] < 100
                dots = [q for q in col_runs(m, 1000) if 6 <= q["w"] <= 30 and 6 <= q["h"] <= 30]
                r["rule"]["dots"] = [{"cx": round((q["x0"] + q["x1"]) / 2, 1), "cy": round((q["y0"] + q["y1"]) / 2 + ly - 16, 1), "w": q["w"], "h": q["h"]} for q in dots]
        elif n in (23, 40, 56):
            r["scene"] = "B"
            rows = g[100:900, :]
            d = np.abs(rows[:, 1:] - rows[:, :-1]).mean(axis=0)
            xl = int(np.argmax(d[150:600])) + 150; xr = int(np.argmax(d[1300:1800])) + 1300
            r["dark_center"] = {"x_left": xl, "x_right": xr, "width_px": xr - xl, "width_pct_of_frame": round((xr - xl) / W * 100, 2),
                                "edge_strength_left": round(float(d[xl]), 2), "edge_strength_right": round(float(d[xr]), 2)}
            r["grid_clean_windows"] = [grid_measure(g, (360, 90, 700, 330)), grid_measure(g, (1300, 90, 1560, 330))]
            m = (g > 150)
            m[:, :xl + 10] = False; m[:, xr - 10:] = False
            for bx in ((410, 660, 770, 770), (410, 780, 600, 830), (410, 822, 520, 865), (410, 325, 620, 390), (560, 792, 1560, 812), (1410, 780, 1550, 822)):
                m[bx[1]:bx[3], bx[0]:bx[2]] = False
            b = bbox(m)
            r["leaf"] = {"thr": "Y>150，暗区内、剔除文字与界面件窗口后", **(b or {"missing": True})}
            if b:
                r["leaf"]["radius_px_max"] = round(max(b["w"], b["h"]) / 2.0, 1)
                r["leaf"]["area_pct_of_frame"] = round(b["area_px"] / (W * H) * 100, 3)
            r["title"] = text_in(g, (400, 660, 770, 765), 150, dark=False)
            r["label_diaphragm"] = text_in(g, (420, 780, 600, 825), 150, dark=False)
            r["label_Iris"] = text_in(g, (420, 824, 520, 860), 150, dark=False)
            r["box_label"] = text_in(g, (420, 330, 620, 385), 120, dark=False, open_=False)
            if not r["box_label"].get("missing"):
                bb = r["box_label"]
                sub = g[bb["y0"]:bb["y1"] + 1, bb["x0"]:bb["x1"] + 1] < 90
                t = bbox(sub, bb["x0"], bb["y0"])
                r["box_label"]["text"] = t or {"missing": True}
            band = g[790:815, 560:1440] > 120; cnt = band.sum(axis=1); ly = int(np.argmax(cnt)) + 790
            xs = np.nonzero((g[ly - 1:ly + 2, :] > 120).any(axis=0))[0]; xs = xs[(xs > 560) & (xs < 1560)]
            r["rule"] = {"y": ly, "x0": int(xs.min()), "x1": int(xs.max()), "len_px": int(xs.max() - xs.min() + 1),
                         "thickness_px": int(sum(1 for k in range(ly - 6, ly + 7) if (g[k, 560:1440] > 120).sum() > cnt.max() * 0.5))}
            m = g[ly - 16:ly + 17, 1420:1560] > 150
            dots = [q for q in col_runs(m, 1420) if 6 <= q["w"] <= 30 and 6 <= q["h"] <= 30]
            r["rule"]["dots"] = [{"cx": round((q["x0"] + q["x1"]) / 2, 1), "cy": round((q["y0"] + q["y1"]) / 2 + ly - 16, 1), "w": q["w"], "h": q["h"]} for q in dots]
            r["mesh_local"] = dot_pitch(g, (1260, 520, 1560, 820), lo=4, hi=40)
        else:
            r["scene"] = "C"
            r["grid_angle"] = band_angle(g, (0, 0, 700, 1080)) if n == 57 else band_angle(g, (1200, 0, 1920, 1080))
            if n == 57:
                r["rotated_period"] = [rotated_period(g, (0, 0, 700, 1080), p["line_dir_deg_from_horizontal"]) for p in r["grid_angle"]["top_peaks"][:2]]
                m = g > 120; b = bbox(m)
                r["blade"] = {"thr": "Y>120", **(b or {"missing": True})}
                if b:
                    ys, xs = np.nonzero(m); pts = np.stack([xs.astype(np.float64), ys.astype(np.float64)], 1); pts -= pts.mean(0)
                    wv, vv = np.linalg.eigh(pts.T @ pts / len(pts)); vx, vy = vv[:, 1]
                    r["blade"]["pca_angle_deg_from_horizontal"] = round(float(np.degrees(np.arctan2(-vy, vx)) % 180.0), 1)
                r["label_Sensitive"] = text_in(g, (930, 745, 1080, 795), 100, dark=False)
            if n == 82:
                r["title"] = text_in(g, (805, 465, 1105, 590), 100, dark=False, open_=False)
                r["label_Light_Sensitive"] = text_in(g, (860, 675, 1070, 725), 100, dark=False)
                reg = g[100:400, 100:800] > 60; runs = []
                for row in reg:
                    xs = np.nonzero(row)[0]
                    if len(xs) == 0: continue
                    s = xs[0]; p = xs[0]
                    for c in xs[1:]:
                        if c - p > 1: runs.append(p - s + 1); s = c
                        p = c
                    runs.append(p - s + 1)
                runs = [q for q in runs if 1 <= q <= 20]
                r["outline_line_width"] = {"box": [100, 100, 800, 400], "thr": "Y>60", "n_runs": len(runs),
                                           "median_px": float(np.median(runs)), "p25_px": float(np.percentile(runs, 25)), "p75_px": float(np.percentile(runs, 75))}
        rep["frames"][str(n)] = r
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(rep, fh, ensure_ascii=False, indent=1)
    for n in FRAMES:
        r = rep["frames"].get(str(n), {})
        if r.get("missing"): continue
        print("=== n=%d scene=%s" % (n, r.get("scene")))
        for k, v in r.items():
            if k in ("t", "scene"): continue
            if isinstance(v, dict):
                short = {kk: vv for kk, vv in v.items() if kk not in ("glyph_runs", "tick_runs", "vertical_line_positions", "horizontal_line_positions")}
                print("  %-22s %s" % (k, json.dumps(short, ensure_ascii=False)[:600]))
            else:
                print("  %-22s %s" % (k, json.dumps(v, ensure_ascii=False)[:400]))

if __name__ == "__main__":
    main()
