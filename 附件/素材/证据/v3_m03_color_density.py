# -*- coding: utf-8 -*-
# 脚本 v3_m03_color_density.py —— 底色/强调色面积（甲R 相对容差）、色相桶、密度三把尺、对称度
# 口径来源（只读，未改）：
#   强调色甲R/丁R：口径补全_2026-12-14\scripts\accent_relative_tol.py（tol = dist(accent,bg)*k）
#   色相桶 huebins：口径补全_2026-12-14\scripts\color_count_candidates.py（sat>=0.20 且 max>=40，30 度一桶，>=1%）
#   密度三把尺：口径补全_2026-12-14\scripts\density_rulers.py（edge 门限 20；dev=灰度偏离/255；8x8 块）
#   对称度 sym：00_三条口径量法草案.md 1.2 节（1 - mean|灰度-左右翻转|/255）
# 本脚本自定：强调色选取规则（与底色 RGB 距离最大且占比>=1% 的量化色）——标「自定」。
# 采样：统一 480 宽（与口径脚本一致）。不写任何画面文件。
import json, os, sys
sys.dont_write_bytecode = True
import numpy as np
from PIL import Image

FRAMES = r"frames_1fps_v3"
OUT    = r"."
K      = 0.35
EDGE_THR = 20
NB = 8

def load(path, maxw=480):
    im = Image.open(path).convert("RGB")
    W, H = im.size
    sw = min(W, maxw)
    sh = max(1, int(sw * H / W))
    return np.asarray(im.resize((sw, sh))).astype(np.float64)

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

def dominant(px, topn=6, step=8):
    q = (px // step).astype(np.int32)
    key = (q[:, 0] * (256 // step)) * (256 // step) ** 2 + q[:, 1] * (256 // step) + q[:, 2]
    uniq, inv, cnt = np.unique(key, return_inverse=True, return_counts=True)
    order = np.argsort(-cnt)
    res = []
    for i in order[:topn]:
        m = inv == i
        c = px[m].mean(0)
        res.append({"hex": rgb2hex(c), "rgb": [round(float(v), 1) for v in c],
                    "share_pct": round(float(cnt[i] / len(px) * 100), 3)})
    return res

def hsv_split(a):
    mx = a.max(2); mn = a.min(2); d = mx - mn
    sat = np.where(mx > 0, d / np.maximum(mx, 1e-6), 0.0)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    hue = np.zeros_like(mx)
    nz = d > 0
    idx = nz & (mx == r); hue[idx] = (60 * ((g[idx] - b[idx]) / d[idx])) % 360
    idx = nz & (mx == g); hue[idx] = 60 * ((b[idx] - r[idx]) / d[idx]) + 120
    idx = nz & (mx == b); hue[idx] = 60 * ((r[idx] - g[idx]) / d[idx]) + 240
    return hue, sat

def rulers(gl, bgL):
    h, w = gl.shape
    em = np.maximum(np.abs(np.diff(gl, axis=1))[:-1, :], np.abs(np.diff(gl, axis=0))[:, :-1]) > EDGE_THR
    dev = np.abs(gl - bgL) / 255.0
    y0, y1 = h // 4, h - h // 4; x0, x1 = w // 4, w - w // 4
    cm = np.zeros((h, w), bool); cm[y0:y1, x0:x1] = True
    cme = np.zeros_like(em); cme[y0:y1 - 1, x0:x1 - 1] = True
    ec, er = float(em[cme].mean()), float(em[~cme].mean())
    # 环带用 ~cm（与 dev 同形）。口径脚本 density_rulers.py 那一行写的是 dev[~cme]，形状不匹配，本轮未采用
    dc, dr = float(dev[cm].mean()), float(dev[~cm].mean())
    bh, bw = h // NB, w // NB
    blocks = np.zeros((NB, NB), np.float64)
    for i in range(NB):
        for j in range(NB):
            blocks[i, j] = dev[i * bh:(i + 1) * bh, j * bw:(j + 1) * bw].mean()
    c = blocks[2:6, 2:6].mean()
    ring = (blocks.sum() - blocks[2:6, 2:6].sum()) / (NB * NB - 16)
    cv = float(blocks.std() / blocks.mean()) if blocks.mean() > 0 else 0.0
    return {"edge_center": round(ec, 4), "edge_ring": round(er, 4), "edge_diff": round(ec - er, 4),
            "dev_center": round(dc, 4), "dev_ring": round(dr, 4), "dev_diff": round(dc - dr, 4),
            "blk_center": round(float(c), 4), "blk_ring": round(float(ring), 4),
            "blk_diff": round(float(c - ring), 4),
            "blk_range": round(float(blocks.max() - blocks.min()), 4), "blk_cv": round(cv, 4)}

rows = []
for nm in sorted(os.listdir(FRAMES)):
    a = load(os.path.join(FRAMES, nm))
    px = a.reshape(-1, 3)
    dom = dominant(px)
    bg = np.array(dom[0]["rgb"], np.float64)
    # 自定强调色选取：与底色 RGB 距离最大、且占比 >= 1% 的量化色
    cands = [d for d in dom if d["share_pct"] >= 1.0]
    if not cands:
        cands = dom[:1]
    acc_rec = max(cands, key=lambda d: float(np.sqrt(((np.array(d["rgb"]) - bg) ** 2).sum())))
    acc = np.array(acc_rec["rgb"], np.float64)
    dist = float(np.sqrt(((acc - bg) ** 2).sum()))
    tol = dist * K
    d_px = np.sqrt(((px - acc) ** 2).sum(1))
    share_r = float((d_px < tol).mean() * 100)
    share_abs60 = float((d_px < 60).mean() * 100)
    p_lab = lab_of(px); a_lab = lab_of(acc); b_lab = lab_of(bg)
    de_bg = float(np.sqrt(((a_lab - b_lab) ** 2).sum()))
    d_lab = np.sqrt(((p_lab - a_lab) ** 2).sum(1))
    share_lab = float((d_lab < de_bg * K).mean() * 100)
    hue, sat = hsv_split(a)
    sel = (sat >= 0.20) & (a.max(2) >= 40)
    if sel.any():
        hb = (hue[sel] // 30).astype(np.int32)
        c = np.bincount(hb, minlength=12)
        sh = c / c.sum()
        hbins = int((sh >= 0.01).sum())
        hdet = [round(float(v), 3) for v in sh]
    else:
        hbins, hdet = 0, []
    gl = a.mean(2)
    border = np.concatenate([a[:, :8].reshape(-1, 3), a[:, -8:].reshape(-1, 3)])
    bgL = float(np.median(border, axis=0).mean())
    dens = rulers(gl, bgL)
    sym = float(1.0 - np.abs(gl - gl[:, ::-1]).mean() / 255.0)
    rows.append({
        "frame": nm, "t_sec": int(nm.split(".")[0]) - 1,
        "bg_hex": dom[0]["hex"], "bg_share_pct": dom[0]["share_pct"],
        "accent_hex": acc_rec["hex"], "accent_share_pct": acc_rec["share_pct"],
        "accent_rule": "自定：与底色 RGB 距离最大且占比>=1% 的量化色（读帧核对见拆解文件）",
        "dist_rgb_accent_bg": round(dist, 2), "tol_rel_k035": round(tol, 2),
        "accent_area_pct_relRGB_k035": round(share_r, 3),
        "accent_area_pct_absRGB_tol60": round(share_abs60, 3),
        "dE76_accent_bg": round(de_bg, 2),
        "accent_area_pct_relLAB_k035": round(share_lab, 3),
        "bg_lum_border": round(bgL, 1),
        "huebins": hbins, "hue_share_12": hdet,
        "highsat_share": round(float(sel.mean()), 4),
        "sym": round(sym, 4),
        "density": dens,
        "top6_dominant": dom,
    })

json.dump({"sample_width": 480, "k": K, "rows": rows},
          open(os.path.join(OUT, "v3_m03_color_density.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
L = ["v3 逐帧（1fps，17 帧）底色/强调色/色相桶/密度/对称度；采样 480 宽；k=0.35", ""]
L.append("%-9s %-8s %-8s %7s %7s %7s %7s %6s %6s %6s %7s %7s %7s" % ("frame", "bg", "accent", "dist", "tolR", "areaR%", "areaL%", "hue", "sym", "devC", "devR", "devD", "blkCV"))
for r in rows:
    d = r["density"]
    L.append("%-9s %-8s %-8s %7.1f %7.1f %7.3f %7.3f %6d %6.4f %6.4f %7.4f %7.4f %7.3f" % (
        r["frame"], r["bg_hex"], r["accent_hex"], r["dist_rgb_accent_bg"], r["tol_rel_k035"],
        r["accent_area_pct_relRGB_k035"], r["accent_area_pct_relLAB_k035"], r["huebins"], r["sym"],
        d["dev_center"], d["dev_ring"], d["dev_diff"], d["blk_cv"]))
open(os.path.join(OUT, "v3_m03_color_density.txt"), "w", encoding="utf-8").write("\n".join(L) + "\n")
print("\n".join(L))
