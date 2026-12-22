# -*- coding: utf-8 -*-
r"""2026-12-20 四支新视频整片测量（本轮新增脚本；未改任何既有脚本）。

用途：按规则文件 v2.8 第 1.1 节第 3 步「整片测量」，给四支新视频出可复算的数。
只读原片；不写任何画面进包；输出只有 JSON 与 TXT（数值与文字）。

量法（每一条都在报告里写清脚本名、阈值、图宽、容差）：
  1 帧解码      ffmpeg rawvideo 管道，原分辨率 rgb24，逐帧流式处理（不落盘）。
  2 报数宽度    一律缩到 **480 宽**（PIL resize，LANCZOS）后算配色类指标；
                网格周期与黑边在**原分辨率**上算（周期是像素量，缩放会改数）。
  3 底色        量化到 16 级一格（a//16），取占比最大的那一格，格内像素均值当底色。
  4 强调色候选  在占比 >=0.2% 的量化格里，取「饱和度最高且与底色 RGB 距离 >=40」的一格；
                **这条挑选规则是本轮自定**（册 2 只写「实测最显眼的饱和色」，没给挑选算法）。
                同时把前 3 个候选都报出来，供「两种口径并存」时并排看。
  5 强调色面积  主尺 **甲R**：RGB 欧氏距离 < tol，tol = 强调色到底色的 RGB 距离 x **0.35**；
                报数三件套 = 甲R｜k=0.35（等效 tol）｜480 宽。
                浅底（底色灰度均值 >=128，**这条浅底判据本轮自定**）另算 **丁R**（CIELAB ΔE76，
                同样 k=0.35）作复核。
  6 主体颜色数  **色相桶数**：高饱和像素（饱和度 >=0.20 且最大值 >=40），色相 30 度一桶，
                桶占该组 >=1% 才计一桶（照抄 口径补全_2026-12-14\scripts\color_count_candidates.py 候选 5）。
  7 帧差与切点  相邻帧灰度平均绝对差（480 宽）；切点判据 **本轮自定**：
                帧差 > 中位数的 6 倍 且 > 12 灰阶。
  8 网格周期    原分辨率灰度，行/列均值剖面去趋势后自相关，取 8–400 像素内第一个
                归一化自相关峰 >=0.35 的周期；峰位置即周期。**峰值阈值 0.35 本轮自定**。
  9 黑边        原分辨率，上/下/左/右连续「整行/整列均值 <16 且标准差 <6」的条数。
"""
import sys, os, json, subprocess
sys.dont_write_bytecode = True

import numpy as np
from PIL import Image

FFMPEG = r"ffmpeg"
FFPROBE = r"ffprobe"

OUT_DIR = os.path.dirname(os.path.abspath(__file__))

VIDEOS = [
    ("v1", "APERTURE", r"13442240059996129.mp4"),
    ("v2", "YUKINAI3", r"13442240269518547.mp4"),
    ("v3", "PIXEL", r"13442240306497374.mp4"),
    ("v4", "FUTURE", r"13442239960614053.mp4"),
]

K = 0.35
SAMPLE_EVERY = 0.5          # 配色类指标每 0.5 秒取一帧
GRID_MIN, GRID_MAX = 8, 400
GRID_PEAK = 0.35


def probe(path):
    r = subprocess.run([FFPROBE, "-v", "error", "-select_streams", "v:0", "-count_frames",
                        "-show_entries", "stream=width,height,r_frame_rate,nb_read_frames,duration,codec_name",
                        "-of", "json", path], capture_output=True, text=True, encoding="utf-8", errors="replace")
    try:
        s = json.loads(r.stdout)["streams"][0]
    except Exception:
        s = {}
    num, den = (s.get("r_frame_rate", "0/1").split("/") + ["1"])[:2]
    fps = float(num) / float(den) if float(den) else 0.0
    return {"width": s.get("width"), "height": s.get("height"), "fps": round(fps, 3),
            "nb_read_frames": s.get("nb_read_frames"), "duration": s.get("duration"),
            "codec": s.get("codec_name"), "stderr_tail": (r.stderr or "")[-400:]}


def frames(path, w, h):
    p = subprocess.Popen([FFMPEG, "-v", "error", "-i", path, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    n = w * h * 3
    while True:
        buf = p.stdout.read(n)
        if len(buf) < n:
            break
        yield np.frombuffer(buf, np.uint8).reshape(h, w, 3)
    p.stdout.close()
    p.wait()


def to480(a):
    h, w = a.shape[:2]
    if w == 480:
        return a
    nh = max(1, int(round(480 * h / w)))
    return np.asarray(Image.fromarray(a).resize((480, nh), Image.LANCZOS))


def lab(a):
    c = a.astype(np.float32) / 255.0
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    M = np.array([[0.4124, 0.3576, 0.1805],
                  [0.2126, 0.7152, 0.0722],
                  [0.0193, 0.1192, 0.9505]], np.float32)
    xyz = c.reshape(-1, 3) @ M.T
    xyz /= np.array([0.95047, 1.0, 1.08883], np.float32)
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[:, 1] - 16, 500 * (f[:, 0] - f[:, 1]), 200 * (f[:, 1] - f[:, 2])], axis=1)


def color_stats(a):
    """a: 480 宽 RGB uint8。返回底色、强调色候选、面积、色相桶数。"""
    f = a.astype(np.float32)
    px = f.reshape(-1, 3)
    q = (f // 16).astype(np.int32).reshape(-1, 3)
    key = q[:, 0] * 4096 + q[:, 1] * 64 + q[:, 2]
    uniq, cnt = np.unique(key, return_counts=True)
    share = cnt / cnt.sum()
    order = np.argsort(share)[::-1]
    top = []
    for i in order[:12]:
        m = key == uniq[i]
        col = px[m].mean(0)
        mx, mn = col.max(), col.min()
        sat = float((mx - mn) / mx) if mx > 0 else 0.0
        top.append({"hex": "#%02X%02X%02X" % tuple(int(round(v)) for v in col),
                    "share_pct": round(float(share[i] * 100), 3),
                    "sat": round(sat, 3), "rgb": [int(round(v)) for v in col]})
    bg = top[0]
    bgc = np.array(bg["rgb"], np.float32)
    cands = []
    for t in top:
        if t["share_pct"] < 0.2:
            continue
        c = np.array(t["rgb"], np.float32)
        if float(np.sqrt(((c - bgc) ** 2).sum())) < 40:
            continue
        cands.append(t)
    cands.sort(key=lambda t: (-t["sat"], -t["share_pct"]))
    out = {"bg": bg, "top_colors": top[:6], "accent_candidates": cands[:3]}
    if cands:
        acc = np.array(cands[0]["rgb"], np.float32)
        dist = float(np.sqrt(((acc - bgc) ** 2).sum()))
        tol = dist * K
        d = np.sqrt(((px - acc) ** 2).sum(1))
        out["accent"] = cands[0]["hex"]
        out["accent_dist_to_bg"] = round(dist, 2)
        out["tol_equiv"] = round(tol, 2)
        out["accent_area_pct"] = round(float((d < tol).mean() * 100), 4)
        if float(bgc.mean()) >= 128:
            pl = lab(f)
            cl = lab(acc.reshape(1, 3))[0]
            dl = np.sqrt(((pl - cl) ** 2).sum(1))
            delab = float(np.sqrt(((lab(bgc.reshape(1, 3))[0] - cl) ** 2).sum()))
            out["ding_area_pct"] = round(float((dl < delab * K).mean() * 100), 4)
            out["ding_tol_equiv"] = round(delab * K, 2)
    # 色相桶数
    mx = f.max(2)
    mn = f.min(2)
    dd = mx - mn
    sat = np.where(mx > 0, dd / np.maximum(mx, 1e-6), 0.0)
    sel = (sat >= 0.20) & (mx >= 40)
    if sel.any():
        r, g, b = f[..., 0], f[..., 1], f[..., 2]
        hue = np.zeros_like(mx)
        nz = dd > 0
        idx = nz & (mx == r)
        hue[idx] = (60 * ((g[idx] - b[idx]) / dd[idx])) % 360
        idx = nz & (mx == g)
        hue[idx] = 60 * ((b[idx] - r[idx]) / dd[idx]) + 120
        idx = nz & (mx == b)
        hue[idx] = 60 * ((r[idx] - g[idx]) / dd[idx]) + 240
        hb = (hue[sel] // 30).astype(np.int32)
        c = np.bincount(hb, minlength=12)
        sh = c / c.sum()
        out["hue_bins"] = int((sh >= 0.01).sum())
        out["hue_share"] = [round(float(v), 4) for v in sh]
        out["high_sat_pct"] = round(float(sel.mean() * 100), 3)
    else:
        out["hue_bins"] = 0
        out["hue_share"] = []
        out["high_sat_pct"] = 0.0
    return out


def grid_period(gray):
    """gray: 原分辨率灰度 float32。返回 (行周期, 列周期, 峰强度)。"""
    res = {}
    for name, prof in (("row", gray.mean(1)), ("col", gray.mean(0))):
        p = prof - prof.mean()
        if p.std() < 1e-6:
            res[name] = None
            continue
        ac = np.correlate(p, p, mode="full")[len(p) - 1:]
        ac = ac / ac[0]
        best = None
        for lag in range(GRID_MIN, min(GRID_MAX, len(ac) - 1)):
            if ac[lag] >= GRID_PEAK and ac[lag] >= ac[lag - 1] and ac[lag] >= ac[lag + 1]:
                best = (lag, float(ac[lag]))
                break
        res[name] = best
    return res


def letterbox(a):
    g = a.astype(np.float32).mean(2)
    h, w = g.shape
    def run_(lines):
        n = 0
        for ln in lines:
            if ln.mean() < 16 and ln.std() < 6:
                n += 1
            else:
                break
        return n
    return {"top": run_(g), "bottom": run_(g[::-1]), "left": run_(g.T), "right": run_(g.T[::-1]),
            "w": w, "h": h}


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    report = {"脚本": "measure_v20261220.py", "口径": {
        "报数宽度": "480 宽（PIL LANCZOS）",
        "强调色主尺": "甲R｜k=0.35｜480 宽",
        "浅底复核尺": "丁R（CIELAB ΔE76）｜k=0.35｜480 宽；浅底判据＝底色灰度均值>=128（自定）",
        "强调色挑选规则": "占比>=0.2% 的量化格中饱和度最高且与底色 RGB 距离>=40 者（自定）",
        "主体颜色数": "色相桶数（饱和度>=0.20 且最大值>=40；30 度一桶；桶占该组>=1% 才计）",
        "切点判据": "帧差 > 中位数 x6 且 >12 灰阶（自定）",
        "网格周期": "原分辨率；行/列均值剖面自相关；8-400 像素内第一个归一化峰>=0.35（峰值阈值自定）",
        "黑边": "原分辨率；整行/列均值<16 且标准差<6",
    }, "videos": []}

    for tag, name, path in VIDEOS:
        info = probe(path)
        w, h = info["width"], info["height"]
        fps = info["fps"] or 30.0
        step = max(1, int(round(fps * SAMPLE_EVERY)))
        rec = {"tag": tag, "name": name, "probe": info, "frames_decoded": 0,
               "samples": [], "diff": [], "cuts": [], "grid": [], "letterbox": []}
        prev = None
        idx = 0
        for fr in frames(path, w, h):
            rec["frames_decoded"] += 1
            small = to480(fr)
            g480 = small.astype(np.float32).mean(2)
            if prev is not None:
                rec["diff"].append(round(float(np.abs(g480 - prev).mean()), 3))
            prev = g480
            if idx % step == 0:
                t = round(idx / fps, 3)
                st = color_stats(small)
                st["t"] = t
                st["frame_index"] = idx
                rec["samples"].append(st)
                gp = grid_period(fr.astype(np.float32).mean(2))
                rec["grid"].append({"t": t, "frame_index": idx, "row": gp["row"], "col": gp["col"]})
                rec["letterbox"].append({"t": t, **letterbox(fr)})
            idx += 1
        d = np.array(rec["diff"], np.float32) if rec["diff"] else np.zeros(1, np.float32)
        med = float(np.median(d))
        thr = max(med * 6, 12.0)
        for i, v in enumerate(rec["diff"]):
            if v > thr:
                rec["cuts"].append({"frame_index": i + 1, "t": round((i + 1) / fps, 3), "diff": v})
        rec["diff_median"] = round(med, 3)
        rec["diff_threshold"] = round(thr, 3)
        rec["diff_max"] = round(float(d.max()), 3)
        # 汇总：强调色面积区间（只对量出来的帧）
        areas = [s["accent_area_pct"] for s in rec["samples"] if "accent_area_pct" in s]
        rec["accent_area_range"] = [min(areas), max(areas)] if areas else None
        rec["accent_area_n"] = len(areas)
        rec["hue_bins_range"] = sorted({s["hue_bins"] for s in rec["samples"]})
        report["videos"].append(rec)
        print("done", tag, rec["frames_decoded"], "frames; cuts", len(rec["cuts"]))

    with open(os.path.join(OUT_DIR, "measure_v20261220_report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    print("report written")


if __name__ == "__main__":
    main()
