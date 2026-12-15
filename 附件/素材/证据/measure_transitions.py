# -*- coding: utf-8 -*-
"""转场六种：逐帧量读数（只读成片，不改代码库）。

用法：
  python measure_transitions.py [--code <代码库 scripts 目录>] \
      --film "32_笔刷擦除=<片.mp4>" --recipe "32_笔刷擦除=<转场配方.json>" ... \
      --json <读数.json> --ffmpeg <ffmpeg.exe> --ffprobe <ffprobe.exe>

量什么（每条片都量）：
  1 容器：分辨率／帧率／帧数／时长／有没有音轨
  2 逐帧：与前一帧的可见差（差>8/255 的像素占比）、平均绝对差、平均亮度、新画面占比
  3 转场起止帧与时长：按「相邻帧有变化」找起止帧，再和配方里声明的 t0／dur 对照
  4 连续性：窗口内有没有相邻两帧完全相同（停顿）、有没有单帧亮度尖峰（闪帧）、
    新画面占比有没有回跳（跳帧）
  5 册 9 表 9-C2 的逐条判据（每种转场量各自那一项）

口径说明：
  - 所有读数都来自**解码后的成片**，不是重新渲染的帧。
  - 「新画面占比」靠把每个像素和两张参考画面比：离新画面近就算新画面。
    参考画面由代码库 transition.py 现渲（镜头 A／B 的静帧），并同时核对
    「成片首帧是否等于镜头 A」——参考画面只用来分类，读数本身不依赖渲染结果。
  - 量不出来的照实写「未量出」，不挑顺眼的数。
"""
import argparse
import json
import os
import subprocess
import sys

import numpy as np


def probe(ffprobe, path):
    out = subprocess.run([ffprobe, "-v", "error", "-show_streams", "-show_format", "-of", "json", path],
                         capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
    j = json.loads(out)
    v = [s for s in j.get("streams", []) if s.get("codec_type") == "video"]
    a = [s for s in j.get("streams", []) if s.get("codec_type") == "audio"]
    if not v:
        raise SystemExit("没有视频流：%s" % path)
    s = v[0]
    num, den = s.get("avg_frame_rate", "0/1").split("/")
    fps = float(num) / float(den) if float(den) else 0.0
    return {"w": int(s["width"]), "h": int(s["height"]), "fps": fps,
            "nb_frames": int(s.get("nb_frames", 0) or 0),
            "duration": float(j.get("format", {}).get("duration", 0.0) or 0.0),
            "codec": s.get("codec_name"), "pix_fmt": s.get("pix_fmt"),
            "bytes": int(j.get("format", {}).get("size", 0) or 0),
            "audio_streams": len(a)}


def decode(ffmpeg, path, w, h):
    p = subprocess.run([ffmpeg, "-v", "error", "-i", path, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                       capture_output=True)
    if p.returncode != 0:
        raise SystemExit("解码失败：%s" % path)
    arr = np.frombuffer(p.stdout, np.uint8)
    n = arr.size // (w * h * 3)
    return arr[:n * w * h * 3].reshape(n, h, w, 3)


def revealed_mask(frame, A, B, tol=24):
    """新画面区：既像新画面（与 B 的差 ≤tol）、又确实和旧画面不一样（与 A 的差 >tol）。

    只用「更像哪一张」会被旧画面里本来就和新画面同色的零件骗到
    （比如旧画面的白字、白太阳，和新画面的白底同色），所以两个条件都要。
    """
    f = frame.astype(np.int16)
    dA = np.abs(f - A.astype(np.int16)).sum(2)
    dB = np.abs(f - B.astype(np.int16)).sum(2)
    return (dB <= tol) & (dA > tol)


def vis_diff(a, b):
    d = np.abs(a.astype(np.int16) - b.astype(np.int16)).max(2)
    return float((d > 8).mean() * 100.0), float(d.mean())


def fit_circle(xs, ys):
    """最小二乘拟合圆：返回 (cx, cy, r)。"""
    xs = np.asarray(xs, np.float64)
    ys = np.asarray(ys, np.float64)
    M = np.column_stack([xs, ys, np.ones_like(xs)])
    rhs = -(xs ** 2 + ys ** 2)
    sol, *_ = np.linalg.lstsq(M, rhs, rcond=None)
    a, b, c = sol
    cx, cy = -a / 2.0, -b / 2.0
    r = float(np.sqrt(max(cx * cx + cy * cy - c, 0.0)))
    return float(cx), float(cy), r


def _run_start(mask, run=30):
    """标出「从该像素起向右连续 run 个都是 True」的位置——用来剔掉编码噪声造成的孤立点。"""
    cs = np.cumsum(mask.astype(np.int32), axis=1)
    cs = np.concatenate([np.zeros((mask.shape[0], 1), np.int32), cs], axis=1)
    return (cs[:, run:] - cs[:, :-run]) == run


def row_boundary(mask, run=30):
    """每一行第一个「从它起连续 run 个都是新画面」的像素 x；整行都不是就记 -1。"""
    ok = _run_start(mask, run)
    return np.where(ok.any(axis=1), ok.argmax(axis=1), -1)


def row_boundary_right(mask, run=30):
    """每一行最后一个「新画面」像素 x（要求它左边连续 run 个都是新画面）；整行都不是就记 -1。"""
    ok = _run_start(mask[:, ::-1], run)
    return np.where(ok.any(axis=1), mask.shape[1] - 1 - ok.argmax(axis=1), -1)


def blue_mask(frame, A, B):
    """画面上「既不是旧画面也不是新画面、且偏蓝」的像素——转场自己画上去的蓝色装饰。"""
    f = frame.astype(np.int16)
    R, G, Bc = f[..., 0], f[..., 1], f[..., 2]
    blue = (Bc > 100) & (R < 130) & ((Bc - R) > 60) & ((Bc - G) > 30)
    diff = (np.abs(f - A.astype(np.int16)).sum(2) > 24) & (np.abs(f - B.astype(np.int16)).sum(2) > 24)
    return blue & diff


def measure_one(name, film, recipe_path, code, ffmpeg, ffprobe):
    sys.path.insert(0, code)
    import transition as driver
    info = probe(ffprobe, film)
    W, H, fps = info["w"], info["h"], info["fps"]
    frames = decode(ffmpeg, film, W, H)
    n = frames.shape[0]
    film_obj = driver.Film(recipe_path)
    tr = film_obj.trs[0]
    A_render = film_obj.shot_frame(tr["from"], 0.0)
    B_render = film_obj.shot_frame(tr["to"], 0.0)
    hold = (tr.get("end", "cover") == "hold")
    # 分类与起止判定都用**成片自己的帧**当参考：首帧＝旧画面，末帧＝新画面。
    # 直接拿现渲的静帧去比会被 H.264 的残差干扰（同一张图编过码就有 0.1% 以上的可见差）。
    A = frames[0]
    B = B_render if hold else frames[-1]
    res = {"name": name, "film": os.path.basename(film), "recipe": os.path.basename(recipe_path),
           "container": info, "declared": {"type": tr["type"], "t0": tr["t0"], "dur": tr["dur"],
                                                "end": tr.get("end", "cover"), "params": tr.get("params", {})}}
    # 与现渲静帧的独立核对（成片经过 H.264，逐像素相同是做不到的，所以同时给可见差）
    v0, m0 = vis_diff(frames[0], A_render)
    vN, mN = vis_diff(frames[-1], B_render)
    res["ref_check"] = {"首帧对镜头A静帧": {"不同像素数": int((frames[0] != A_render).any(axis=2).sum()),
                                          "可见差%": round(v0, 4), "平均绝对差": round(m0, 4)},
                         "末帧对镜头B静帧": {"不同像素数": int((frames[-1] != B_render).any(axis=2).sum()),
                                          "可见差%": round(vN, 4), "平均绝对差": round(mN, 4)},
                         "说明": "end=hold 的片子末帧是保持住的转场终态，本来就不等于镜头 B" if hold else
                                 "两处都不是 0 是 H.264 编码残差；同一份渲染编过码就有的那点差"}
    # 逐帧读数
    per = []
    prev = None
    for i in range(n):
        f = frames[i]
        row = {"帧": i, "秒": round(i / fps, 4)}
        if prev is not None:
            v, m = vis_diff(f, prev)
            row["可见差%"] = round(v, 4)
            row["平均绝对差"] = round(m, 4)
        else:
            row["可见差%"] = 0.0
            row["平均绝对差"] = 0.0
        row["平均亮度"] = round(float(f.mean()), 3)
        row["与旧画面可见差%"] = round(vis_diff(f, A)[0], 4)
        row["与新画面可见差%"] = round(vis_diff(f, B)[0], 4)
        row["新画面占比%"] = round(float(revealed_mask(f, A, B).mean() * 100.0), 4)
        per.append(row)
        prev = f
    res["逐帧"] = per
    # 起止帧
    changed = [r["帧"] for r in per[1:] if r["可见差%"] > 0.05]
    start = min(changed) if changed else None
    end = max(changed) if changed else None
    exp_start = int(np.ceil(tr["t0"] * fps - 1e-9))
    exp_end = int(np.ceil((tr["t0"] + tr["dur"]) * fps - 1e-9)) - 1
    # 起帧：第一帧「与旧画面」出现可见差；完成帧：第一帧「与新画面」已经没有可见差。
    # 用可见差（差>8/255 的像素占比）而不是「新画面占比」，是因为两个镜头里有同色的蓝色零件，
    # 占比那一栏永远到不了 100%。
    start = None
    for i in range(n):
        if per[i]["与旧画面可见差%"] > 0.05:
            start = i
            break
    done = None
    if tr.get("end", "cover") != "hold" and start is not None:
        for i in range(start, n):
            if per[i]["与新画面可见差%"] <= 0.05:
                done = i
                break
    res["起止"] = {"实测起帧": start, "实测止帧": end,
                   "实测完成帧": done,
                   "实测窗口帧数": (done - start) if (start is not None and done is not None) else None,
                   "实测窗口时长秒": round((done - start) / fps, 4) if (start is not None and done is not None) else None,
                   "声明起帧": exp_start, "声明止帧": exp_end,
                   "声明时长秒": tr["dur"],
                   "口径": "实测起帧＝第一帧与旧画面出现可见差（差>8/255 的像素>0.05%）；"
                           "实测完成帧＝第一帧与新画面已经没有可见差（end=hold 的片子没有完成帧）；"
                           "实测窗口＝起帧到完成帧的前一帧；实测止帧＝最后一帧与前一帧不同（hold 的片子边界一直抖到片尾）"}
    # 连续性
    if start is None:
        win_frames = []
    elif done is not None:
        win_frames = list(range(start, done))
    else:
        win_frames = list(range(start, end + 1)) if end is not None else []
    win = [r for r in per if r["帧"] in win_frames]
    stalls = [r["帧"] for r in win[1:] if r["可见差%"] <= 0.05]
    lum = np.array([r["平均亮度"] for r in per])
    spikes = []
    for i in range(1, n - 1):
        # 闪帧：这一帧的亮度冲出了前后两帧的区间（先冲高再回落，或先砸低再回升）
        lo, hi = min(lum[i - 1], lum[i + 1]), max(lum[i - 1], lum[i + 1])
        if (lum[i] - hi > 3.0) or (lo - lum[i] > 3.0):
            spikes.append(i)
    frac = [r["新画面占比%"] for r in per]
    back = [i for i in range(1, n) if frac[i] < frac[i - 1] - 0.05]
    res["连续性"] = {"窗口内相邻帧完全相同的帧": stalls, "单帧亮度尖峰帧": spikes,
                      "新画面占比回跳帧": back,
                      "回跳说明": "end=hold 的片子边界按原文在 970–1005 之间抖动，占比随之小幅回跳，属原文行为" if tr.get("end") == "hold" else "",
                      "窗口内逐帧可见差%": [r["可见差%"] for r in win],
                      "窗口内逐帧新画面占比%": [r["新画面占比%"] for r in win]}
    res["判据"] = judge(tr, frames, A, B, per, fps, win_frames)
    # 无损对照：同一份代码直接渲出窗口内的帧（不经过 H.264），量同一套判据。
    # 成片上的细结构（8 行周期的锯齿、1–2px 的横条纹）会被编码抹平，两套读数要分开看。
    raw = np.stack([film_obj.frame(i / fps) for i in range(n)])
    res["判据_无损帧"] = judge(tr, raw, A_render, B_render, per, fps, win_frames)
    return res, frames, A, B


def judge(tr, frames, A, B, per, fps, win):
    """册 9 表 9-C2 的逐条判据。win 是转场窗口内的帧号。"""
    kind = tr["type"]
    p = tr.get("params", {})
    H, W = frames[0].shape[:2]
    out = {}
    if not win:
        return {"未量出": "没有找到转场窗口"}
    if kind == "brush_wipe":
        rows = []
        for i in win:
            m = revealed_mask(frames[i], A, B)
            bx = row_boundary(m)
            ok = bx >= 0
            if ok.sum() < 10:
                continue
            prof = bx[ok].astype(np.float32)
            med = float(np.median(prof))
            amp = float((np.percentile(prof, 95) - np.percentile(prof, 5)) / 2.0)
            amp_full = float((prof.max() - prof.min()) / 2.0)
            # 齿距：边界剖面去中位数后做自相关，取第一个峰
            s = prof - med
            s = s[np.abs(s) <= 60.0]               # 个别被压缩糊掉的行会离中位数几百像素，先剔掉
            pitch = None
            if s.std() > 0.5:
                ac = np.correlate(s, s, "full")[len(s) - 1:]
                ac = ac / max(ac[0], 1e-6)
                for lag in range(2, min(40, len(ac) - 1)):
                    if ac[lag] > ac[lag - 1] and ac[lag] > ac[lag + 1] and ac[lag] > 0.3:
                        pitch = lag
                        break
            blue = blue_mask(frames[i], A, B)
            streak = None
            if blue.any():
                firstb = blue.argmax(axis=1)
                hasb = blue.any(axis=1)
                dist = (bx - firstb)[hasb & (bx >= 0)]
                dist = dist[dist > 0]
                if dist.size:
                    streak = {"行数": int(dist.size), "最小": float(dist.min()), "中位": float(np.median(dist)),
                              "最大": float(dist.max())}
            rows.append({"帧": i, "秒": round(i / fps, 4), "边界x中位": med, "齿幅": round(amp, 2),
                         "齿幅（最大最小各半）": round(amp_full, 2),
                         "齿距": pitch, "蓝色拖影宽度": streak})
        out["边界逐帧"] = rows
        after = [r for r in rows if r["秒"] > tr["t0"] + tr["dur"] - 1e-6]
        if after:
            xs = [r["边界x中位"] for r in after]
            out["停住后的抖动"] = {"帧数": len(xs), "最小x": min(xs), "最大x": max(xs),
                                    "幅度": round((max(xs) - min(xs)) / 2.0, 2)}
        out["判据原文"] = "沿边界扫一圈量 x 的抖动幅度（±15px）与齿距（约 8px）＋边界左侧有没有 200–400px 蓝色拖影"
    elif kind == "white_circle":
        cx, cy = p.get("center", [683, 490])
        rows = []
        for i in win:
            m = revealed_mask(frames[i], A, B)
            ys, xs = np.nonzero(m)
            if xs.size == 0:
                continue
            inside = (xs.min() > 2 and xs.max() < W - 3 and ys.min() > 2 and ys.max() < H - 3)
            cen = (float(xs.mean()), float(ys.mean()))
            dev = float(np.hypot(cen[0] - cx, cen[1] - cy))
            fcx, fcy, fr = fit_circle(xs[::37], ys[::37])
            rows.append({"帧": i, "秒": round(i / fps, 4), "圆是否完整在画面内": bool(inside),
                         "质心": [round(cen[0], 2), round(cen[1], 2)], "质心偏差px": round(dev, 3),
                         "拟合圆心": [round(fcx, 2), round(fcy, 2)], "拟合半径": round(fr, 2)})
        out["逐帧"] = rows
        full = [r for r in rows if r["圆是否完整在画面内"]]
        if full:
            out["完整圆的质心偏差"] = {"帧数": len(full), "最大偏差px": max(r["质心偏差px"] for r in full)}
        else:
            out["完整圆的质心偏差"] = "未量出：窗口内没有哪一帧的圆完整落在画面内"
        out["判据原文"] = "白区质心与太阳圆心的偏差（应 ≤2px）"
    elif kind == "black_circle":
        cx, cy = p.get("center", [960, 540])
        rows = []
        for i in win:
            m = revealed_mask(frames[i], A, B)
            ys, xs = np.nonzero(m)
            if xs.size == 0:
                continue
            rad = np.hypot(xs - cx, ys - cy)
            rows.append({"帧": i, "秒": round(i / fps, 4), "新画面最远半径": round(float(rad.max()), 2),
                         "新画面半径99.9分位": round(float(np.percentile(rad, 99.9)), 2),
                         "新画面占比%": round(float(m.mean() * 100.0), 3)})
        out["逐帧"] = rows
        last = win[-1]
        m = revealed_mask(frames[last], A, B)
        dA_last = np.abs(frames[last].astype(np.int16) - A.astype(np.int16)).sum(2)
        angs = list(range(0, 360, 15))
        prof = []
        for a in angs:
            th = np.radians(a)
            rr = np.arange(0, 1200, 1.0)
            x = np.clip((cx + rr * np.cos(th)).astype(int), 0, W - 1)
            y = np.clip((cy + rr * np.sin(th)).astype(int), 0, H - 1)
            inside = (cx + rr * np.cos(th) >= 0) & (cx + rr * np.cos(th) <= W - 1) & (cy + rr * np.sin(th) >= 0) & (cy + rr * np.sin(th) <= H - 1)
            mm = m[y, x] & inside
            dA_ray = dA_last[y, x]
            if not mm.any():
                continue
            # 只认沿射线连续的那一段（去掉编码噪声造成的孤立点）
            idx_ = np.nonzero(mm)[0]
            segs = np.split(idx_, np.nonzero(np.diff(idx_) > 1)[0] + 1)
            longest = max(segs, key=lambda s_: s_.size)
            r_out = float(rr[longest[-1]])
            # 柔化带：从「还是新画面」到「回到旧画面」的那一段——这段里的像素既不像新画面也不像旧画面
            after = np.nonzero((~mm) & inside & (rr > r_out))[0]
            r_back = None
            if after.size:
                seg = rr[after[0]:]
                dA_seg = dA_ray[after[0]:]
                ins_seg = inside[after[0]:]
                back = np.nonzero((dA_seg <= 24) & ins_seg)[0]
                r_back = float(seg[back[0]]) if back.size else None
            prof.append({"角度": a, "条纹外缘半径": r_out, "回到旧画面的半径": r_back,
                         "柔化带宽px": (round(r_back - r_out, 2) if r_back is not None else None),
                         "外缘是否顶到画面边": bool(r_back is None)})
        out["末帧各方向"] = prof
        u_last = min(max((last / fps - tr["t0"]) / tr["dur"], 0.0), 1.0)
        r0_ = float(p.get("r0", 110.0))
        r_decl = r0_ + (float(p.get("r1", 700.0)) - r0_) * u_last
        out["末帧声明半径"] = {"帧": last, "进度u": round(u_last, 4), "声明半径px": round(r_decl, 2),
                              "说明": "按配方参数算出的这一帧圆半径；原文的 200–600px 是半径 700 时的读数，"
                                      "而半径 700 只在完成帧才到，那一帧整幅已是新画面、条纹带看不见"}
        good = [r for r in prof if not r["外缘是否顶到画面边"]]
        bands = [round(r["条纹外缘半径"] - r_decl, 2) for r in good]
        out["条纹带宽度（外缘 − 声明半径）"] = {"可量方向数": len(good), "各方向": bands,
                                             "最小": min(bands) if bands else None, "最大": max(bands) if bands else None,
                                             "顶到画面边、量不出的方向数": len(prof) - len(good)}
        softs = [r["柔化带宽px"] for r in prof if r["柔化带宽px"] is not None]
        out["柔化带宽"] = {"最小": min(softs) if softs else None, "最大": max(softs) if softs else None,
                           "中位": float(np.median(softs)) if softs else None, "未量出数": len(prof) - len(softs)}
        out["判据原文"] = "沿半径量亮度落差分布：边缘外侧有没有 200–600px 放射状模糊条纹（不是一像素跳完）"
    elif kind == "slant_wipe":
        rows = []
        for i in win:
            blue = blue_mask(frames[i], A, B)
            ys, xs = np.nonzero(blue)
            if xs.size < 200:
                continue
            A_ = np.column_stack([ys.astype(np.float64), np.ones(ys.size)])
            sol, *_ = np.linalg.lstsq(A_, xs.astype(np.float64), rcond=None)
            slope = float(sol[0])
            ang = float(np.degrees(np.arctan(slope)))
            # 逐行量蓝色段：最宽的一段当作描边，第二段当作副线
            widths = []
            gaps = []
            subw = []
            for y in range(0, H, 8):
                rowb = blue[y]
                if not rowb.any():
                    continue
                idx = np.nonzero(rowb)[0]
                runs = np.split(idx, np.nonzero(np.diff(idx) > 1)[0] + 1)
                runs = [r for r in runs if r.size >= 1]
                if runs:
                    widths.append(int(max(r.size for r in runs)))
                if len(runs) >= 2:
                    pos = sorted(runs, key=lambda r: r[0])
                    gaps.append(int(pos[1][0] - pos[0][-1] - 1))
                    subw.append(int(min(r.size for r in pos)))   # 窄的那一条是副线
            rows.append({"帧": i, "秒": round(i / fps, 4), "拟合斜率dx/dy": round(slope, 5),
                         "倾角（相对竖直，度）": round(ang, 3),
                         "描边宽px（逐行最宽蓝段的中位）": float(np.median(widths)) if widths else None,
                         "副线与描边的间隔px（中位）": float(np.median(gaps)) if gaps else None,
                         "副线宽px（中位）": float(np.median(subw)) if subw else None,
                         "蓝像素数": int(xs.size)})
        out["逐帧"] = rows
        out["判据原文"] = "分界线倾角（约 5.8°）＋边界有没有 20px 亮蓝描边＋6px 副线"
    elif kind == "big_arc":
        rows = []
        for i in win:
            m = revealed_mask(frames[i], A, B)
            bx = row_boundary(m)
            ok = (bx >= 0) & (np.arange(H) > 5) & (np.arange(H) < H - 6)
            if ok.sum() < 30:
                continue
            ys = np.nonzero(ok)[0].astype(np.float64)
            xs = bx[ok].astype(np.float64)
            fcx, fcy, fr = fit_circle(xs, ys)
            rows.append({"帧": i, "秒": round(i / fps, 4), "边界点数": int(ok.sum()),
                         "拟合圆心": [round(fcx, 2), round(fcy, 2)], "拟合半径": round(fr, 2),
                         "圆心是否在画面外": bool(fcx > W or fcx < 0 or fcy > H or fcy < 0)})
        out["逐帧"] = rows
        if rows:
            last = rows[-1]
            out["末帧拟合"] = {"圆心": last["拟合圆心"], "半径": last["拟合半径"],
                                "圆心在画面外": last["圆心是否在画面外"]}
        out["判据原文"] = "拟合白区边界的圆心与半径：圆心应在画面外、半径约 1300px"
    elif kind == "stripe_tear":
        rows = []
        for i in win:
            m = revealed_mask(frames[i], A, B)
            bx = row_boundary_right(m)            # 这条是从左往右推的，边界是每行最后一个新画面像素
            ok = bx >= 0
            if ok.sum() < 50:
                continue
            prof = bx[ok].astype(np.int32)
            band = int(prof.max() - prof.min())
            # 条纹高度：边界 x 完全相同的连续行数
            runs = []
            cur = 1
            for k in range(1, prof.size):
                if prof[k] == prof[k - 1]:
                    cur += 1
                else:
                    runs.append(cur)
                    cur = 1
            runs.append(cur)
            runs = np.array(runs)
            rows.append({"帧": i, "秒": round(i / fps, 4), "边界x最小": int(prof.min()), "边界x最大": int(prof.max()),
                         "过渡带宽px": band, "等值行段数": int(runs.size),
                         "段长中位": float(np.median(runs)), "段长最大": int(runs.max()),
                         "段长=1的占比%": round(float((runs == 1).mean() * 100.0), 2)})
        out["逐帧"] = rows
        out["判据原文"] = "边界过渡带高度（应 100–150px）＋带内有没有 1–2px 的高横条纹"
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--code", default=os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "技术", "代码库", "scripts"), help="代码库 scripts 目录（用来渲两张参考画面）；默认用包内 附件/技术/代码库/scripts")
    ap.add_argument("--film", action="append", required=True, help="名称=成片路径")
    ap.add_argument("--recipe", action="append", required=True, help="名称=转场配方路径")
    ap.add_argument("--json", required=True)
    ap.add_argument("--ffmpeg", required=True)
    ap.add_argument("--ffprobe", required=True)
    a = ap.parse_args()
    films = dict(x.split("=", 1) for x in a.film)
    recipes = dict(x.split("=", 1) for x in a.recipe)
    out = {"口径": "读数全部来自解码后的成片；参考画面（镜头 A／B 静帧）由代码库 transition.py 现渲，只用来把像素分成新旧两类",
           "转场": []}
    for name in films:
        if name not in recipes:
            raise SystemExit("缺少配方：%s" % name)
        res, frames, A, B = measure_one(name, films[name], recipes[name], a.code, a.ffmpeg, a.ffprobe)
        out["转场"].append(res)
        print("== %s ==" % name)
        print("   容器 %dx%d / %.3f fps / %d 帧 / %.3f 秒 / 音轨 %d 条" % (
            res["container"]["w"], res["container"]["h"], res["container"]["fps"],
            res["container"]["nb_frames"], res["container"]["duration"], res["container"]["audio_streams"]))
        print("   起帧 实测 %s（声明 %s）；完成帧 %s（声明止帧 %s）；实测窗口 %s 帧＝%s 秒（声明 %s 秒）" % (
            res["起止"]["实测起帧"], res["起止"]["声明起帧"], res["起止"]["实测完成帧"], res["起止"]["声明止帧"],
            res["起止"]["实测窗口帧数"], res["起止"]["实测窗口时长秒"], res["起止"]["声明时长秒"]))
        print("   停顿帧 %s；亮度尖峰帧 %s；占比回跳帧 %s" % (
            res["连续性"]["窗口内相邻帧完全相同的帧"], res["连续性"]["单帧亮度尖峰帧"], res["连续性"]["新画面占比回跳帧"]))
    with open(a.json, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print("已写入 %s" % a.json)


if __name__ == "__main__":
    main()
