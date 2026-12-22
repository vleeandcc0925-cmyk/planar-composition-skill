# -*- coding: utf-8 -*-
"""measure_v1_grid.py —— v1 Aperture 网格/点阵周期。

主量法**照搬**包内 `附件/素材/证据/measure6.py`／`measure7.py` 的口径（只调用其算法，本脚本不改包内任何文件）：
  * 窗口内取列均值剖面（竖线周期）与行均值剖面（横线周期）；
  * 剖面去均值 → 归一化自相关 → 在滞后 [12, 80) 内取局部峰，按峰高降序取前 3；
  * 合格读数 = 第一峰峰高 ≥ 0.30 且滞后 < 60；
  * 铺窗方式照 measure7.py：4×4 个 480×270 窗口铺满 1920×1080，不靠人眼挑窗口。
旁证（同样照 measure7.py）：整幅列/行均值剖面数线位置，报相邻线间距中位数。

用法： python measure_v1_grid.py <原片.mp4> <输出.json>
"""
import sys, json, os
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from v1_common import decode_frames, gray, W, H, FPS

FRAMES = [0, 11, 22, 23, 40, 56, 57, 70, 82]
SCENE = {0: "A", 11: "A", 22: "A", 23: "B", 40: "B", 56: "B", 57: "C", 70: "C", 82: "C"}
TW, TH = 480, 270
COLS, ROWS = 4, 4

def period_from_profile(p, lo=12, hi=80):
    p = np.asarray(p, dtype=np.float64)
    hi = min(hi, p.size - 4)
    x = p - p.mean()
    n = len(x)
    ac = np.correlate(x, x, mode="full")[n - 1:]
    ac = ac / (ac[0] + 1e-9)
    peaks = []
    for lag in range(lo, hi):
        if ac[lag] > ac[lag - 1] and ac[lag] >= ac[lag + 1]:
            peaks.append((round(float(ac[lag]), 3), lag))
    peaks.sort(reverse=True)
    return peaks[:3]

def line_positions(prof, min_prom=1.0):
    prof = np.asarray(prof, dtype=np.float64)
    base = np.convolve(prof, np.ones(9) / 9.0, mode="same")
    d = prof - base
    return [i for i in range(1, len(d) - 1) if d[i] > min_prom and d[i] >= d[i - 1] and d[i] > d[i + 1]]

def line_spacing(prof, min_prom=1.0):
    pos = line_positions(prof, min_prom)
    if len(pos) < 4:
        return None
    s = np.diff(pos)
    return {"n_lines": len(pos), "median_spacing_px": round(float(np.median(s)), 2),
            "mean_spacing_px": round(float(s.mean()), 2), "first_gaps_px": [int(v) for v in s[:12]]}

def measure(g, box):
    x0, y0, x1, y1 = box
    x1, y1 = min(x1, g.shape[1]), min(y1, g.shape[0])
    r = g[y0:y1, x0:x1]
    colp, rowp = r.mean(axis=0), r.mean(axis=1)
    return {"box": [x0, y0, x1, y1], "mean_gray": round(float(r.mean()), 1), "std": round(float(r.std()), 1),
            "vertical_lines": period_from_profile(colp), "horizontal_lines": period_from_profile(rowp),
            "crosscheck_vertical_spacing": line_spacing(colp), "crosscheck_horizontal_spacing": line_spacing(rowp)}

def tiles():
    return [(c * TW, r * TH, (c + 1) * TW, (r + 1) * TH) for r in range(ROWS) for c in range(COLS)]

def main():
    src, out = sys.argv[1], sys.argv[2]
    fr = decode_frames(src, FRAMES)
    rep = {"source": os.path.basename(src),
           "method": "主量法照搬包内 measure6.py/measure7.py：列/行均值剖面一维自相关，峰范围 12–80；合格＝第一峰峰高≥0.30 且滞后<60；4×4 个 480×270 窗口铺满",
           "crosscheck_note": "旁证＝整幅数线位置报相邻线间距中位数（照 measure7.py），只用来判断读到的到底是什么",
           "window": {"w": TW, "h": TH, "cols": COLS, "rows": ROWS},
           "frames": {}}
    for n in FRAMES:
        if n not in fr:
            rep["frames"][str(n)] = {"missing": True}
            continue
        g = gray(fr[n])
        ms = [measure(g, b) for b in tiles()]
        qual = []
        for m in ms:
            for key in ("vertical_lines", "horizontal_lines"):
                top = m[key][0] if m[key] else None
                if top and top[0] >= 0.30 and top[1] < 60:
                    qual.append({"box": m["box"], "dir": key, "peak": top[0], "lag": top[1]})
        lags = [q["lag"] for q in qual]
        colp, rowp = g.mean(axis=0), g.mean(axis=1)
        rep["frames"][str(n)] = {
            "scene": SCENE[n], "t": round(n / FPS, 4),
            "windows": ms, "qualified": qual, "n_qualified": len(qual),
            "lags": lags, "lag_set": sorted(set(lags)),
            "median_lag": (sorted(lags)[len(lags) // 2] if lags else None),
            "share_of_canvas_width_pct": (round(sorted(lags)[len(lags) // 2] / W * 100, 2) if lags else None),
            "fullframe_lines": {"vertical": line_spacing(colp, 3.0), "horizontal": line_spacing(rowp, 3.0)},
        }
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(rep, fh, ensure_ascii=False, indent=1)
    for n in FRAMES:
        f = rep["frames"].get(str(n), {})
        if f.get("missing"):
            print(n, "missing"); continue
        print("n=%d scene=%s n_qual=%d lags=%s median=%s fullV=%s fullH=%s" % (
            n, f["scene"], f["n_qualified"], f["lag_set"], f["median_lag"],
            (f["fullframe_lines"]["vertical"] or {}).get("median_spacing_px"),
            (f["fullframe_lines"]["horizontal"] or {}).get("median_spacing_px")))

if __name__ == "__main__":
    main()
