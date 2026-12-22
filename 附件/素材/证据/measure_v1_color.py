# -*- coding: utf-8 -*-
"""measure_v1_color.py —— v1 Aperture 底色 / 强调色面积 / 色相桶数。

口径来源（包内语言层，本脚本只照做）：
  * 册 2 `语法-色彩与明暗.md:119` 报数宽度：一律在 480 宽缩略图上算；
  * 册 2 `:139` 容差 = 强调色到底色的距离 × 0.35；
  * 册 2 `:140` 主尺甲R = RGB 欧氏距离；`:141` 丁R（CIELAB）只做浅底复核；
  * 册 2 `:142` 报数三件套 = 尺子名 + 容差 + 480 宽；
  * 册 2 `:94` 主体颜色数 = 色相桶数（高饱和像素：饱和度≥0.20 且最大值≥40；色相 30° 一桶；桶内像素占该组 ≥1% 才计）。

本脚本自定、需在读数里一并记住的三处（口径没写死，属自定）：
  ① 缩略图重采样用 PIL LANCZOS；
  ② 底色 = 16 级量化（每通道 v//16*16+8）后像素最多的那一格，取格内像素均值作底色值；
  ③ 强调色候选 = 占比 ≥1% 的量化格里、离底色 RGB 距离最远的那一格（口径没规定「怎么挑强调色」）。
"""
import sys, json, os
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from v1_common import decode_frames, hex_of, W, H, FPS

FRAMES = [0, 11, 22, 23, 40, 56, 57, 70, 82]
SCENE = {0: "A", 11: "A", 22: "A", 23: "B", 40: "B", 56: "B", 57: "C", 70: "C", 82: "C"}
K = 0.35

def srgb_to_lab(rgb):
    c = rgb.astype(np.float64) / 255.0
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    m = np.array([[0.4124564, 0.3575761, 0.1804375],
                  [0.2126729, 0.7151522, 0.0721750],
                  [0.0193339, 0.1191920, 0.9503041]])
    xyz = c @ m.T
    white = np.array([0.95047, 1.0, 1.08883])
    t = xyz / white
    t = np.where(t > 0.008856, np.cbrt(t), 7.787 * t + 16.0 / 116.0)
    L = 116.0 * t[..., 1] - 16.0
    a = 500.0 * (t[..., 0] - t[..., 1])
    b = 200.0 * (t[..., 1] - t[..., 2])
    return np.stack([L, a, b], axis=-1)

def analyse(rgb):
    im = Image.fromarray(rgb).resize((480, 270), Image.LANCZOS)
    th = np.asarray(im).astype(np.float64)
    flat = th.reshape(-1, 3)
    q = (flat // 16).astype(np.int64)
    key = q[:, 0] * 256 + q[:, 1] * 16 + q[:, 2]
    uniq, inv, cnt = np.unique(key, return_inverse=True, return_counts=True)
    share = cnt / cnt.sum()
    order = np.argsort(-share)
    bg_i = order[0]
    bg = flat[inv == bg_i].mean(axis=0)
    cand = [i for i in order if share[i] >= 0.01]
    dists = {i: float(np.linalg.norm(flat[inv == i].mean(axis=0) - bg)) for i in cand}
    ac_i = max(cand, key=lambda i: dists[i])
    ac = flat[inv == ac_i].mean(axis=0)
    D = float(np.linalg.norm(ac - bg))
    tol = K * D
    d_ac = np.linalg.norm(flat - ac, axis=1)
    area_jiaR = float((d_ac <= tol).mean() * 100)
    lab = srgb_to_lab(flat)
    lab_bg = srgb_to_lab(bg.reshape(1, 3))[0]
    lab_ac = srgb_to_lab(ac.reshape(1, 3))[0]
    dE = float(np.linalg.norm(lab_ac - lab_bg))
    tolE = K * dE
    dE_ac = np.linalg.norm(lab - lab_ac, axis=1)
    area_dingR = float((dE_ac <= tolE).mean() * 100)
    mx = flat.max(axis=1); mn = flat.min(axis=1)
    sat = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1e-9), 0.0)
    hs = (sat >= 0.20) & (mx >= 40)
    hs_share = float(hs.mean() * 100)
    buckets = []
    if hs.sum() > 0:
        r, g, b = flat[hs, 0], flat[hs, 1], flat[hs, 2]
        mxv, mnv = mx[hs], mn[hs]
        d = np.maximum(mxv - mnv, 1e-9)
        hue = np.where(mxv == r, ((g - b) / d) % 6, np.where(mxv == g, (b - r) / d + 2, (r - g) / d + 4)) * 60.0
        hb = np.floor(hue / 30.0).astype(int) % 12
        for k in range(12):
            s = float((hb == k).mean() * 100)
            if s >= 1.0:
                buckets.append({"bucket": k, "hue_range_deg": [k * 30, (k + 1) * 30], "share_of_highsat_pct": round(s, 3)})
    y = 0.2126 * flat[:, 0] + 0.7152 * flat[:, 1] + 0.0722 * flat[:, 2]
    return {
        "thumb": "480x270 (PIL LANCZOS)",
        "bg_hex": hex_of(bg), "bg_share_pct": round(float(share[bg_i] * 100), 3),
        "accent_candidate_hex": hex_of(ac), "accent_candidate_bin_share_pct": round(float(share[ac_i] * 100), 3),
        "D_rgb": round(D, 3), "tol_rgb": round(tol, 3),
        "accent_area_jiaR_pct": round(area_jiaR, 4),
        "jiaR_triple": "甲R｜k=0.35（等效 tol=%.1f）｜480 宽｜%.4f%%" % (tol, area_jiaR),
        "dE_bg_accent": round(dE, 3), "tol_dE": round(tolE, 3),
        "accent_area_dingR_pct": round(area_dingR, 4),
        "dingR_triple": "丁R｜k=0.35（等效 tol=%.2f）｜480 宽｜%.4f%%" % (tolE, area_dingR),
        "highsat_pixel_share_pct": round(hs_share, 4),
        "hue_buckets": buckets, "hue_bucket_count": len(buckets),
        "gray": {"meanY": round(float(y.mean()), 2), "stdY": round(float(y.std()), 2),
                 "near_black_pct": round(float((y < 16).mean() * 100), 3),
                 "near_white_pct": round(float((y > 240).mean() * 100), 3),
                 "p05": round(float(np.percentile(y, 5)), 1), "p95": round(float(np.percentile(y, 95)), 1)},
        "top_bins": [{"hex": hex_of(flat[inv == i].mean(axis=0)), "share_pct": round(float(share[i] * 100), 3)} for i in order[:6]],
    }

def main():
    src, out = sys.argv[1], sys.argv[2]
    fr = decode_frames(src, FRAMES)
    rep = {"source": os.path.basename(src),
           "method": "480 宽缩略图（PIL LANCZOS）；底色=16 级量化众数格；强调色候选=占比≥1% 且离底色最远的格；甲R=RGB 欧氏距离；丁R=CIELAB ΔE；k=0.35",
           "self_defined": ["缩略图重采样用 LANCZOS", "底色取 16 级量化众数格", "强调色候选的挑选规则"],
           "frames": {}}
    for n in FRAMES:
        if n not in fr:
            rep["frames"][str(n)] = {"missing": True}; continue
        r = analyse(fr[n])
        r["scene"] = SCENE[n]; r["t"] = round(n / FPS, 4)
        rep["frames"][str(n)] = r
        print("n=%d scene=%s bg=%s(%.2f%%) accent=%s D=%.1f tol=%.1f 甲R=%.4f%% 丁R=%.4f%% 桶=%d 高饱和=%.4f%%" % (
            n, SCENE[n], r["bg_hex"], r["bg_share_pct"], r["accent_candidate_hex"], r["D_rgb"], r["tol_rgb"],
            r["accent_area_jiaR_pct"], r["accent_area_dingR_pct"], r["hue_bucket_count"], r["highsat_pixel_share_pct"]))
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(rep, fh, ensure_ascii=False, indent=1)

if __name__ == "__main__":
    main()
