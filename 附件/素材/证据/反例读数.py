# -*- coding: utf-8 -*-
# 反例读数：对 39 张反例跑一遍可量的读数，写 反例读数.json 与 .txt。
# 只量「能稳地量」的东西；量不了的照实写「目视」，不硬凑数字。
# 本文件是包内副本（2026-12-14 从 复盘查漏_2026-12-14\反例渲染\反例读数.py 搬入）。
# 与原件只差三处路径：HERE/PKG/SRC 改成包内相对、代码库改成默认用包内 附件/技术/代码库/scripts（PC_SCRIPTS 可覆盖）、找不到就报「未找到」退出。
# 读数与算法一字未改；实跑复算过，产出与原件 反例读数.json 逐字节相同。
import glob
import json
import os
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))                 # 本脚本所在：附件/素材/证据
PKG = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))    # 平面构成设计_skill 根
SRC = os.path.join(PKG, '附件', '示例', '反例')                  # 39 张反例图与 拼帧表.json 都在包内

# 代码库已在包内：默认用 附件/技术/代码库/scripts，环境变量 PC_SCRIPTS 可覆盖。
# 找不到就照实报「未找到」，退出码 2——不写死任何一台机器的路径。
CODE = os.environ.get('PC_SCRIPTS') or os.path.join(PKG, '附件', '技术', '代码库', 'scripts')
if not os.path.isdir(CODE):
    sys.stderr.write(r'未找到代码库 scripts（包内应在 附件\技术\代码库\scripts）。'
                     '把环境变量 PC_SCRIPTS 指到别的 scripts 目录再跑；本脚本只做读数，不改代码。\n')
    sys.exit(2)
sys.path.insert(0, CODE)
try:
    from pc import measure  # 复用代码库口径：480 宽基准、甲R 相对容差 k=0.35、色相桶、对称度、密度
except ImportError:
    sys.stderr.write('代码库在 ' + CODE + ' 里找不到 pc.measure：口径模块不随包，'
                     '确认 PC_SCRIPTS 指到了含 pc 包的 scripts 目录。\n')
    sys.exit(2)
FRAME_W, GAP = 960, 6


def slices(im, n):
    """把拼帧图按帧切回来"""
    if n == 1:
        return [im]
    return [im.crop((i * (FRAME_W + GAP), 0, i * (FRAME_W + GAP) + FRAME_W, im.size[1] - 22)) for i in range(n)]


def lum(a):
    return a.mean(2)


def bbox(mask):
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return None
    return [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]


def band_shift(a0, a1, y0, y1):
    """两条水平带之间做一维互相关，返回水平位移（像素）"""
    p0 = lum(a0[y0:y1]).mean(0)
    p1 = lum(a1[y0:y1]).mean(0)
    p0 = p0 - p0.mean()
    p1 = p1 - p1.mean()
    n = len(p0)
    best, bestv = 0, -1e18
    for s in range(-300, 301):
        if s >= 0:
            v = float((p0[:n - s] * p1[s:]).sum())
        else:
            v = float((p0[-s:] * p1[:n + s]).sum())
        if v > bestv:
            best, bestv = s, v
    return best


def period_x(a, y0, y1, lo=1, hi=80):
    """估计横向明暗周期的中位值（用于扫描线、半调网点）"""
    p = lum(a[y0:y1]).mean(0)
    p = p - p.mean()
    ac = np.correlate(p, p, mode="full")[len(p) - 1:]
    ac = ac / max(ac[0], 1e-9)
    for k in range(lo, min(hi, len(ac) - 1)):
        if ac[k] > ac[k - 1] and ac[k] >= ac[k + 1] and ac[k] > 0.05:
            return k, float(ac[k])
    return None, 0.0


def period_y(a, x0, x1, lo=1, hi=80):
    p = lum(a[:, x0:x1]).mean(1)
    p = p - p.mean()
    ac = np.correlate(p, p, mode="full")[len(p) - 1:]
    ac = ac / max(ac[0], 1e-9)
    for k in range(lo, min(hi, len(ac) - 1)):
        if ac[k] > ac[k - 1] and ac[k] >= ac[k + 1] and ac[k] > 0.05:
            return k, float(ac[k])
    return None, 0.0


def ray_count(a, cx, cy, r):
    """沿半径 r 的圆扫一圈，数亮的段数（放射线条数）"""
    ang = np.linspace(0, 2 * np.pi, 2000, endpoint=False)
    xs = np.clip((cx + r * np.cos(ang)).astype(int), 0, a.shape[1] - 1)
    ys = np.clip((cy + r * np.sin(ang)).astype(int), 0, a.shape[0] - 1)
    v = lum(a)[ys, xs] > 60
    return int(((v[1:] != v[:-1]).sum() + 1) // 2)


def generic(img, rec):
    arr = np.asarray(img)
    a = measure.shrink(img)
    bg, _src = measure.bg_of(rec, a)
    acc = measure.accent_of(rec)
    out = {"尺寸": [int(arr.shape[1]), int(arr.shape[0])]}
    if acc is not None:
        m = measure.accent_measure(a, acc, bg)
        out["强调色面积%"] = round(m["share_rgb"], 2)
        out["强调色容差"] = round(m["tol_rgb"], 1)
    hb = measure.hue_bins(a)      # 注意：没有高饱和像素时它只返回 3 个值（代码库现状，本轮不改代码）
    if len(hb) == 4:
        nb, satpct, _used, ncol = hb
    else:
        nb, satpct, ncol = hb[0], hb[1], 0
    out["色相桶数"] = nb
    out["高饱和像素%"] = round(satpct, 2)
    out["颜色数(24除)"] = ncol
    out["对称度"] = round(measure.symmetry(a), 4)
    d = measure.density(a, bg)
    out["中心偏离"] = round(d["dev_center"], 4)
    out["四周偏离"] = round(d["dev_ring"], 4)
    g = lum(arr.astype(np.float32))
    out["平均亮度"] = round(float(g.mean()), 1)
    out["P99亮度"] = round(float(np.percentile(g, 99)), 1)
    out["最高亮度"] = round(float(g.max()), 1)
    out["白像素%"] = round(float((g >= 245).mean() * 100), 2)
    out["黑像素%"] = round(float((g <= 10).mean() * 100), 2)
    return out


def special(iid, frames, img):
    """逐条的专项读数。返回 dict；做不了的就不写。"""
    r = {}
    a = [np.asarray(f, np.float32) for f in frames]
    g0 = lum(a[0])
    if iid == "01":
        for k, f in enumerate(a):
            py_, cy_ = period_y(f, 40, 120)
            r["扫描线周期_px_帧%d" % (k + 1)] = py_
        # 线框的线宽：取左边框那一列横切
        row = lum(a[0])[270, :70]
        r["边框线宽_px_帧1"] = int((row > 120).sum())
        row2 = lum(a[1])[270, :70]
        r["边框线宽_px_帧2"] = int((row2 > 120).sum()) if len(a) > 1 else None
    if iid == "02":
        for k, f in enumerate(a):
            r["白像素%_帧%d" % (k + 1)] = round(float((lum(f) >= 245).mean() * 100), 2)
    if iid == "05":
        r["放射线条数"] = ray_count(a[0], 480, 270, 120)
    if iid == "10":
        # 藏字与底色的亮度差（按配方色值算 8 位均值）
        tb = 0x3A, 0x3A, 0x3E
        tt = 0x4E, 0x4E, 0x52
        mb, mt = sum(tb) / 3, sum(tt) / 3
        r["藏字亮度差%"] = round((mt - mb) / mb * 100, 1)
    if iid == "12":
        y_, c = period_y(a[0], 380, 580, 1, 60)
        r["点阵周期_px"] = y_
        r["自相关峰"] = round(c, 3)
    if iid == "15":
        base = (np.abs(g0 - g0[2, 2]).max(1) > 8)[:, None]
        mask = np.abs(g0 - g0[2, 2]) > 8
        r["内容bbox"] = bbox(mask)
    if iid == "18":
        r["P99亮度"] = round(float(np.percentile(g0, 99)), 1)
    if iid == "31":
        bar = g0[230:290, 250:650]
        r["条内亮度"] = round(float(bar.mean()), 1)
        r["底色亮度"] = round(float(g0[10:40, 10:200].mean()), 1)
        r["亮度差"] = round(r["条内亮度"] - r["底色亮度"], 1)
        txt = g0[230:300, :] > 200
        bb = bbox(txt)
        r["白字bbox"] = bb
        r["条右端"] = 650
    if iid in ("33", "36"):
        w = (g0 >= 245)
        ys, xs = np.nonzero(w)
        r["白区像素"] = int(len(xs))
        r["白区质心"] = [int(xs.mean()), int(ys.mean())]
        r["白区bbox"] = bbox(w)
        if iid == "33":
            r["太阳中心"] = [480, 270]
    if iid == "34":
        # 黑圆边缘：沿半径方向 5px 内的亮度落差（硬边一次跳完）
        row = g0[270, :]
        prof = row[250:400]
        d = np.abs(np.diff(prof))
        r["边缘最大落差"] = int(d.max())
        r["落差>100的像素数"] = int((d > 100).sum())
    if iid in ("07", "13"):
        if len(a) > 1:
            r["上部带位移_px"] = band_shift(a[0], a[1], 120, 220)
            r["中部带位移_px"] = band_shift(a[0], a[1], 240, 320)
            r["下部带位移_px"] = band_shift(a[0], a[1], 380, 460)
    return r


def main():
    with open(os.path.join(SRC, "拼帧表.json"), encoding="utf-8") as f:
        table = json.load(f)
    rep = {}
    lines = []
    for iid in sorted(table):
        sp = table[iid]
        path = os.path.join(SRC, sp["img"])
        im = Image.open(path).convert("RGB")
        fr = slices(im, len(sp["frames"]))
        rec_path = os.path.join(SRC, "配方", sp["recipe"])
        with open(rec_path, encoding="utf-8") as f:
            rec = json.load(f)
        g = generic(fr[0], rec)
        g["帧数"] = len(fr)
        try:
            g.update(special(iid, fr, im))
        except Exception as e:      # 专项量法失败就记下来，不编数
            g["专项读数失败"] = str(e)
        rep[iid] = {"图": sp["img"], "读数": g}
        lines.append("%s %s" % (iid, json.dumps(g, ensure_ascii=False)))
    with open(os.path.join(HERE, "反例读数.json"), "w", encoding="utf-8") as f:
        json.dump(rep, f, ensure_ascii=False, indent=1)
    with open(os.path.join(HERE, "反例读数.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
