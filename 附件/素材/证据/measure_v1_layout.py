# -*- coding: utf-8 -*-
"""measure_v1_layout.py —— v1 Aperture 版面几何（骨架 / 主体 / 文字 / 界面件）。

全部读数在 1920×1080 原分辨率上量；窗口（ROI）与阈值都写死在本脚本里，
每个读数在 JSON 里带 box / 阈值，量法可复跑。
字高一律指「墨迹外接框高」（册 5 `语法-文字.md:20`：字号与字高是两个量，本片无字体元数据，字号未量出）。
"""
import sys, json, os
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from v1_common import decode_frames, gray, W, H, FPS

FRAMES = [0, 11, 22, 23, 40, 56, 57, 70, 82]

def bbox(mask, x0=0, y0=0):
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return None
    return {"x0": int(xs.min() + x0), "y0": int(ys.min() + y0), "x1": int(xs.max() + x0), "y1": int(ys.max() + y0),
            "w": int(xs.max() - xs.min() + 1), "h": int(ys.max() - ys.min() + 1),
            "area_px": int(mask.sum()), "cx": round(float(xs.mean() + x0), 1), "cy": round(float(ys.mean() + y0), 1)}

def col_runs(mask, x0=0, min_gap=1):
    cols = np.nonzero(mask.any(axis=0))[0]
    if len(cols) == 0:
        return []
    runs, s, p = [], cols[0], cols[0]
    for c in cols[1:]:
        if c - p > min_gap:
            runs.append((int(s), int(p))); s = c
        p = c
    runs.append((int(s), int(p)))
    out = []
    for a, b in runs:
        sub = mask[:, a:b + 1]
        ys = np.nonzero(sub.any(axis=1))[0]
        out.append({"x0": a + x0, "x1": b + x0, "w": b - a + 1, "y0": int(ys.min()), "y1": int(ys.max()), "h": int(ys.max() - ys.min() + 1)})
    return out

def band_angle(g, box):
    x0, y0, x1, y1 = box
    r = g[y0:y1, x0:x1]
    gx = r[:, 2:] - r[:, :-2]
    gy = r[2:, :] - r[:-2, :]
    gx = gx[1:-1, :]; gy = gy[:, 1:-1]
    mag = np.hypot(gx, gy)
    ang = (np.degrees(np.arctan2(gy, gx)) % 180.0)
    hist, edges = np.histogram(ang, bins=180, range=(0, 180), weights=mag)
    k = int(np.argmax(hist))
    grad_deg = k + 0.5
    band_deg = (grad_deg + 90.0) % 180.0
    return {"grad_peak_deg": grad_deg, "band_dir_deg_from_horizontal": round(band_deg, 1),
            "share_of_gradient_energy_pct": round(float(hist[k] / hist.sum() * 100), 2)}

def scene_a(g):
    out = {}
    # 竖向分界：x 在 1000–1400 内、y 60–300 行带上相邻列平均绝对差最大的那一列
    rows = g[60:300, :]
    d = np.abs(rows[:, 1:] - rows[:, :-1]).mean(axis=0)
    seg = d[1000:1400]
    x = int(np.argmax(seg)) + 1000
    out["vertical_division"] = {"x": x, "mean_abs_dY": round(float(seg.max()), 2),
                                "Y_left_20px": round(float(g[60:300, x - 20:x - 1].mean()), 1),
                                "Y_right_20px": round(float(g[60:300, x + 2:x + 21].mean()), 1)}
    out["band_angle_left_region"] = band_angle(g, (0, 0, 1100, 1080))
    # 叶片：Y<45，窗口避开左上黑三角
    box = (1000, 340, 1920, 1010)
    m = g[box[1]:box[3], box[0]:box[2]] < 45
    b = bbox(m, box[0], box[1])
    out["leaf"] = {"box": box, "thr": "Y<45", **(b or {"missing": True})}
    if b:
        out["leaf"]["radius_px_max"] = round(float(max(b["w"], b["h"]) / 2.0), 1)
        out["leaf"]["area_pct_of_frame"] = round(b["area_px"] / (W * H) * 100, 3)
    # 标题（右侧被叶片压住，只量未被遮住的部分）
    for name, bx, thr in (("title_Aperture", (730, 615, 1090, 745), 90),
                          ("subtitle_An_optical_study", (730, 745, 970, 795), 120),
                          ("label_01_Eight_leaves", (730, 910, 910, 960), 120)):
        m = g[bx[1]:bx[3], bx[0]:bx[2]] < thr
        b = bbox(m, bx[0], bx[1])
        out[name] = {"box": bx, "thr": "Y<%d" % thr, **(b or {"missing": True})}
        if b:
            out[name]["ink_h_px"] = b["h"]
            out[name]["glyph_runs"] = col_runs(m, bx[0])[:12]
    # 横线：y 780–840 内、x 500–1800 上 Y<140 像素最多的那一行
    band = g[780:840, 500:1800] < 140
    cnt = band.sum(axis=1)
    ly = int(np.argmax(cnt)) + 780
    rowmask = g[ly - 1:ly + 2, :] < 140
    xs = np.nonzero(rowmask.any(axis=0))[0]
    out["rule_line"] = {"y": ly, "x0": int(xs.min()), "x1": int(xs.max()), "len_px": int(xs.max() - xs.min() + 1),
                        "thickness_px": int(sum(1 for k in range(ly - 6, ly + 7) if (g[k, 500:1800] < 140).sum() > cnt.max() * 0.5))}
    # 线上三点
    m = g[ly - 16:ly + 17, 1000:1420] < 100
    dots = [r for r in col_runs(m, 1000) if 8 <= r["w"] <= 30 and 8 <= r["h"] <= 30]
    out["rule_dots"] = {"box": [1000, ly - 16, 1420, ly + 17], "thr": "Y<100", "n": len(dots),
                       "dots": [{"cx": round((r["x0"] + r["x1"]) / 2, 1), "cy": round((r["y0"] + r["y1"]) / 2 + ly - 16, 1),
                                 "w": r["w"], "h": r["h"]} for r in dots]}
    # 右端刻度簇
    m = g[ly - 16:ly + 17, 1600:1800] < 140
    runs = col_runs(m, 1600)
    out["rule_ticks"] = {"box": [1600, ly - 16, 1800, ly + 17], "n_runs": len(runs),
                         "runs": [{"x0": r["x0"], "x1": r["x1"], "h": r["h"]} for r in runs[:20]]}
    return out

def scene_b(g):
    out = {}
    colp = g[100:900, :].mean(axis=0)
    lo, hi = float(colp.min()), float(colp.max())
    mid = (lo + hi) / 2
    left = int(np.argmax(colp[200:520] < mid)) + 200
    right = int(np.argmax(colp[1400:1800] > mid)) + 1400
    out["dark_center"] = {"x_left": left, "x_right": right, "width_px": right - left,
                          "width_pct_of_frame": round((right - left) / W * 100, 2),
                          "Y_min": round(lo, 1), "Y_max": round(hi, 1), "mid": round(mid, 1)}
    box = (760, 100, 1560, 980)
    m = g[box[1]:box[3], box[0]:box[2]] > 150
    b = bbox(m, box[0], box[1])
    out["leaf"] = {"box": box, "thr": "Y>150", **(b or {"missing": True})}
    if b:
        out["leaf"]["radius_px_max"] = round(float(max(b["w"], b["h"]) / 2.0), 1)
        out["leaf"]["area_pct_of_frame"] = round(b["area_px"] / (W * H) * 100, 3)
    for name, bx, thr in (("title_Aperture_serif", (400, 660, 770, 760), 150),
                          ("label_diaphragm", (420, 778, 580, 824), 150),
                          ("label_Iris", (420, 822, 500, 858), 150)):
        m = g[bx[1]:bx[3], bx[0]:bx[2]] > thr
        b = bbox(m, bx[0], bx[1])
        out[name] = {"box": bx, "thr": "Y>%d" % thr, **(b or {"missing": True})}
        if b:
            out[name]["ink_h_px"] = b["h"]
    bx = (420, 330, 610, 385)
    m = g[bx[1]:bx[3], bx[0]:bx[2]] > 120
    b = bbox(m, bx[0], bx[1])
    out["box_label"] = {"box": bx, "thr": "Y>120（浅灰盒）", **(b or {"missing": True})}
    if b:
        sub = g[b["y0"]:b["y1"] + 1, b["x0"]:b["x1"] + 1] < 90
        t = bbox(sub, b["x0"], b["y0"])
        out["box_label"]["text"] = t or {"missing": True}
        if t:
            out["box_label"]["text_ink_h_px"] = t["h"]
    band = g[780:825, 570:1440] > 120
    cnt = band.sum(axis=1)
    ly = int(np.argmax(cnt)) + 780
    rowmask = g[ly - 1:ly + 2, :] > 120
    xs = np.nonzero(rowmask.any(axis=0))[0]
    xs = xs[(xs > 560) & (xs < 1560)]
    out["rule_line"] = {"y": ly, "x0": int(xs.min()), "x1": int(xs.max()), "len_px": int(xs.max() - xs.min() + 1),
                        "thickness_px": int(sum(1 for k in range(ly - 6, ly + 7) if (g[k, 570:1440] > 120).sum() > cnt.max() * 0.5))}
    m = g[ly - 16:ly + 17, 1420:1560] > 150
    dots = [r for r in col_runs(m, 1420) if 6 <= r["w"] <= 30 and 6 <= r["h"] <= 30]
    out["rule_dots"] = {"box": [1420, ly - 16, 1560, ly + 17], "thr": "Y>150", "n": len(dots),
                       "dots": [{"cx": round((r["x0"] + r["x1"]) / 2, 1), "cy": round((r["y0"] + r["y1"]) / 2 + ly - 16, 1),
                                 "w": r["w"], "h": r["h"]} for r in dots]}
    return out

def scene_c(g, n):
    out = {}
    bx = (780, 400, 1130, 620)
    m = g[bx[1]:bx[3], bx[0]:bx[2]] > 100
    b = bbox(m, bx[0], bx[1])
    out["title_exposure"] = {"box": bx, "thr": "Y>100", "note": "n=57/70 时斜向亮刃穿过标题窗口，读数含亮刃像素；n=82 干净", **(b or {"missing": True})}
    if b:
        out["title_exposure"]["ink_h_px"] = b["h"]
        out["title_exposure"]["glyph_runs"] = col_runs(m, bx[0])[:12]
    for name, bx2 in (("label_Sensitive", (930, 745, 1080, 795)), ("label_Light_Sensitive", (860, 675, 1070, 725))):
        m = g[bx2[1]:bx2[3], bx2[0]:bx2[2]] > 100
        b = bbox(m, bx2[0], bx2[1])
        out[name] = {"box": bx2, "thr": "Y>100", **(b or {"missing": True})}
        if b:
            out[name]["ink_h_px"] = b["h"]
    # 亮刃（n=57）与轮廓线宽（n=82）
    m = g[:, :] > 120
    b = bbox(m)
    out["bright_mask"] = {"thr": "Y>120", **(b or {"missing": True})}
    if b:
        ys, xs = np.nonzero(m)
        pts = np.stack([xs.astype(np.float64), ys.astype(np.float64)], axis=1)
        pts -= pts.mean(axis=0)
        cov = pts.T @ pts / len(pts)
        w, v = np.linalg.eigh(cov)
        vx, vy = v[:, 1]
        out["bright_mask"]["pca_angle_deg_from_horizontal"] = round(float(np.degrees(np.arctan2(-vy, vx)) % 180.0), 1)
    reg = g[100:400, 100:800] > 60
    runs = []
    for row in reg:
        xs = np.nonzero(row)[0]
        if len(xs) == 0:
            continue
        s = xs[0]; p = xs[0]
        for c in xs[1:]:
            if c - p > 1:
                runs.append(p - s + 1); s = c
            p = c
        runs.append(p - s + 1)
    runs = [r for r in runs if 1 <= r <= 20]
    if runs:
        out["outline_line_width"] = {"box": [100, 100, 800, 400], "thr": "Y>60", "n_runs": len(runs),
                                     "median_px": float(np.median(runs)), "p25_px": float(np.percentile(runs, 25)),
                                     "p75_px": float(np.percentile(runs, 75))}
    return out

def main():
    src, out = sys.argv[1], sys.argv[2]
    fr = decode_frames(src, FRAMES)
    rep = {"source": os.path.basename(src),
           "method": "1920×1080 原分辨率；窗口与阈值写死在脚本里；字高=墨迹外接框高",
           "frames": {}}
    for n in FRAMES:
        if n not in fr:
            rep["frames"][str(n)] = {"missing": True}; continue
        g = gray(fr[n])
        r = {"t": round(n / FPS, 4)}
        if n <= 22:
            r["scene"] = "A"; r.update(scene_a(g))
        elif n <= 56:
            r["scene"] = "B"; r.update(scene_b(g))
        else:
            r["scene"] = "C"; r.update(scene_c(g, n))
        rep["frames"][str(n)] = r
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(rep, fh, ensure_ascii=False, indent=1)
    for n in FRAMES:
        r = rep["frames"].get(str(n), {})
        if r.get("missing"):
            continue
        keys = [k for k in r if k not in ("t", "scene")]
        print("=== n=%d scene=%s" % (n, r.get("scene")))
        for k in keys:
            v = r[k]
            if isinstance(v, dict):
                short = {kk: vv for kk, vv in v.items() if kk not in ("glyph_runs", "runs", "dots", "text")}
                print("  %-28s %s" % (k, json.dumps(short, ensure_ascii=False)))

if __name__ == "__main__":
    main()
