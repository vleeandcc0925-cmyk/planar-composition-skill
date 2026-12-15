# -*- coding: utf-8 -*-
"""报数：`--report` 的 6 项 + 强调色尺子 + 换画幅重算守卫。

口径只写在本文件里，别处只引用、不复制（改口径只改这一处）：
  基准宽 480   像素类读数一律先在 480 宽缩略图上算；每处报数都带
               「尺子名＋容差＋480 宽」三件套。
  主尺 甲R     RGB 相对容差：tol = RGB 距离(强调色, 底色) × k，k=0.35。
  复核 丁R     CIELAB ΔE76 相对容差：dE = ΔE76(强调色, 底色) × k，只在浅底族用。
  满版族       只登记单点，不给区间。
  区间         只给参考范围，不给合格区间；没定就报「未定」，本版不填。
  换画幅       面积百分比对「宽高比」敏感、对等比缩放不敏感（尺寸按画高、位置按画宽）；
               宽高比一变必须重算，横版读数不能沿用。

六项（方案 4.2 里「现有能算」的第 2、3、4、5、8、9 项）：
  1 强调色面积（第 2 项）  2 镜像破口（第 3 项）  3 密度梯度（第 4 项）
  4 颜色数（第 5 项）     5 文字层级（第 8 项）  6 质感降级清单（第 9 项）
"""
import os

import numpy as np
from PIL import Image

WIDTH = 480          # 报数基准宽：所有像素类读数都在这个宽度上算
K = 0.35             # 相对容差系数（已定口径）
RULER_RGB = "甲R"    # 主尺：RGB 相对容差
RULER_LAB = "丁R"    # 浅底复核：CIELAB ΔE76 相对容差
EDGE_THR = 20        # 边缘密度阈值（照抄图索引 build_index.py:20）
DANGER_MIN_DIST = 20 # 与强调色距离小于这个值的主色，不再当作「会被误算的色」
ASPECT_TOL = 0.01    # 宽高比变化超过 1% 就算「换了画幅」

# 族内参考范围（k=0.35｜甲R｜480 宽）：**引用**阶段 3 的结案数，不是合格线。
# 改这两个数之前先改出处那份，再同步这里：
#   底座_2026-12-14\04_口径冲突待你决定.md:168（原表 口径补全_2026-12-14\02_强调色区间草案.md:258–344）
FAMILY_REF = {
    "深底": (5.735, 19.386, "甲R"),
    "浅底": (1.637, 16.867, "甲R（丁R 复核 1.700–11.800）"),
    "视频克制型": (0.502, 0.503, "甲R"),
    "满版": (0.667, 0.667, "甲R 单点"),
}

TEXTURE_KEYS = {
    "grain": {"kind", "seed", "amount", "scale"},
    "halftone": {"kind", "cell", "angle", "amount", "contrast"},
    "scanlines": {"kind", "period", "amount"},
}


# ---------- 颜色小工具 ----------

def hex2rgb(s):
    s = s.lstrip("#")
    return np.array([int(s[i:i + 2], 16) for i in (0, 2, 4)], np.float64)


def rgb2hex(c):
    return "#%02X%02X%02X" % tuple(int(max(0, min(255, round(float(v))))) for v in c)


def rgb_dist(a, b):
    a = np.asarray(a, np.float64)
    b = np.asarray(b, np.float64)
    return float(np.sqrt(((a - b) ** 2).sum()))


def lab_of(c):
    """RGB(0–255) -> CIELAB(76)，支持 (...,3) 数组。"""
    x = np.asarray(c, np.float64) / 255.0
    x = np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)
    m = np.array([[0.4124, 0.3576, 0.1805],
                  [0.2126, 0.7152, 0.0722],
                  [0.0193, 0.1192, 0.9505]])
    shp = x.shape[:-1]
    xyz = x.reshape(-1, 3) @ m.T
    xyz = xyz / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16.0 / 116.0)
    out = np.stack([116 * f[:, 1] - 16,
                    500 * (f[:, 0] - f[:, 1]),
                    200 * (f[:, 1] - f[:, 2])], axis=1)
    return out.reshape(shp + (3,))


def de76(a, b):
    la = lab_of(np.asarray(a, np.float64))
    lb = lab_of(np.asarray(b, np.float64))
    return float(np.sqrt(((la - lb) ** 2).sum()))


# ---------- 缩略图 ----------

def shrink(img, width=WIDTH):
    """把成图缩到基准宽（480），保持宽高比。img 可以是 uint8 数组或 PIL 图。"""
    im = img if isinstance(img, Image.Image) else Image.fromarray(img)
    im = im.convert("RGB")
    w, h = im.size
    sw = min(w, width)
    sh = max(1, int(round(sw * h / float(w))))
    return np.asarray(im.resize((sw, sh)), dtype=np.float64)


# ---------- 底色与族 ----------

def dominant_colors(a, topn=6, step=8):
    """按色值量化后取前几名主色（照抄口径补全 accent_relative_tol.py 的做法）。"""
    q = (a // step).astype(np.int32).reshape(-1, 3)
    key = (q[:, 0] * (256 // step) + q[:, 1]) * (256 // step) + q[:, 2]
    uniq, inv, cnt = np.unique(key, return_inverse=True, return_counts=True)
    order = np.argsort(-cnt)
    px = a.reshape(-1, 3)
    out = []
    for i in order[:topn]:
        m = inv == i
        c = px[m].mean(0)
        out.append({"hex": rgb2hex(c), "rgb": c, "share": float(cnt[i] / len(px) * 100.0)})
    return out


def bg_of(recipe, a):
    """底色：优先用配方 palette.bg（声明值）；没写就用画面主色（实测）。"""
    pal = (recipe or {}).get("palette", {})
    if pal.get("bg"):
        return np.asarray(hex2rgb(pal["bg"]), np.float64), "声明"
    top = dominant_colors(a, 1)[0]
    return top["rgb"], "实测主色"


def family_of(recipe, a, bg):
    """风格族（沿用口径补全脚本的判定，不改阈值）：
    有 timeline 的是视频 → 视频克制型；底色占比 <10% → 满版；L*<50 → 深底；否则浅底。"""
    if (recipe or {}).get("timeline"):
        return "视频克制型"
    top = dominant_colors(a, 1)[0]
    if top["share"] < 10.0:
        return "满版"
    if float(lab_of(bg)[0]) < 50.0:
        return "深底"
    return "浅底"


# ---------- 第 1 项：强调色面积（三件套） ----------

def accent_of(recipe):
    acc = ((recipe or {}).get("palette") or {}).get("accent")
    return np.asarray(hex2rgb(acc), np.float64) if acc else None


def accent_measure(a, accent, bg):
    """强调色面积（480 宽基准）。返回读数、容差、危险 k 三件东西。"""
    px = a.reshape(-1, 3)
    acc = np.asarray(accent, np.float64)
    b = np.asarray(bg, np.float64)
    d_rgb = rgb_dist(acc, b)
    d_lab = de76(acc, b)
    tol_rgb = d_rgb * K
    tol_lab = d_lab * K
    d_all = np.sqrt(((px - acc) ** 2).sum(1))
    share_rgb = float((d_all < tol_rgb).mean() * 100.0)
    share_lab = float((np.sqrt(((lab_of(px) - lab_of(acc)) ** 2).sum(1)) < tol_lab).mean() * 100.0)
    share_old = float((d_all < 60.0).mean() * 100.0)      # 旧口径：绝对容差 60（只作对照）

    danger = []
    for d in dominant_colors(a):
        if d["share"] < 0.2:
            continue
        dd = rgb_dist(d["rgb"], acc)
        if dd < DANGER_MIN_DIST:
            continue
        danger.append({"hex": d["hex"], "share": d["share"], "k": dd / max(d_rgb, 1e-9)})
    pal = {}
    fg = None
    return {
        "accent": rgb2hex(acc), "bg": rgb2hex(b), "dist_rgb": d_rgb, "dist_lab": d_lab,
        "k": K, "tol_rgb": tol_rgb, "tol_lab": tol_lab,
        "share_rgb": share_rgb, "share_lab": share_lab, "share_old": share_old,
        "danger": sorted(danger, key=lambda x: x["k"]),
        "pal": pal, "fg": fg,
    }


def triple_line(m, ruler=RULER_RGB):
    """三件套：尺子名＋容差＋480 宽。"""
    if ruler == RULER_LAB:
        return "%s（CIELAB ΔE76 相对）｜容差 %.1f（=ΔE76 %.1f × k%.2f）｜%d 宽" % (
            RULER_LAB, m["tol_lab"], m["dist_lab"], m["k"], WIDTH)
    return "%s（RGB 相对）｜容差 %.1f（=距离 %.1f × k%.2f）｜%d 宽" % (
        RULER_RGB, m["tol_rgb"], m["dist_rgb"], m["k"], WIDTH)


# ---------- 第 2 项：镜像破口（sym） ----------

def symmetry(a):
    """sym = 1 - 左右翻转后的平均灰度差/255（照抄图索引 build_index.py:21）。"""
    gl = a.mean(2)
    return float(1.0 - np.abs(gl - gl[:, ::-1]).mean() / 255.0)


# ---------- 第 3 项：密度梯度 ----------

def density(a, bg):
    """疏密：以「与底色的偏离量」为主（中心 vs 四周），边缘密度只作参照。"""
    gl = a.mean(2)
    h, w = gl.shape
    dev = np.abs(gl - float(np.asarray(bg).mean())) / 255.0
    em = np.maximum(np.abs(np.diff(gl, axis=1))[:-1, :],
                    np.abs(np.diff(gl, axis=0))[:, :-1]) > EDGE_THR
    y0, y1 = h // 4, h - h // 4
    x0, x1 = w // 4, w - w // 4
    cm = np.zeros((h, w), bool)
    cm[y0:y1, x0:x1] = True
    cme = np.zeros_like(em)
    cme[y0:max(y0, y1 - 1), x0:max(x0, x1 - 1)] = True
    return {
        "dev_center": float(dev[cm].mean()), "dev_ring": float(dev[~cm].mean()),
        "edge_center": float(em[cme].mean()), "edge_ring": float(em[~cme].mean()),
    }


# ---------- 第 4 项：颜色数（几个色相） ----------

def hue_bins(a):
    """色相桶数：高饱和像素按 30° 一桶，占该组 >=1% 的桶才算一个色相。"""
    mx = a.max(2)
    mn = a.min(2)
    d = mx - mn
    sat = np.where(mx > 0, d / np.maximum(mx, 1e-6), 0.0)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    hue = np.zeros_like(mx)
    nz = d > 0
    i = nz & (mx == r)
    hue[i] = (60 * ((g[i] - b[i]) / d[i])) % 360
    i = nz & (mx == g)
    hue[i] = 60 * ((b[i] - r[i]) / d[i]) + 120
    i = nz & (mx == b)
    hue[i] = 60 * ((r[i] - g[i]) / d[i]) + 240
    sel = (sat >= 0.20) & (mx >= 40)
    if not sel.any():
        return 0, 0.0, []
    cnt = np.bincount((hue[sel] // 30).astype(np.int32), minlength=12)
    share = cnt / cnt.sum()
    used = [(i * 30, float(v)) for i, v in enumerate(share) if v >= 0.01]
    q = (a // 24).astype(np.int32).reshape(-1, 3)
    key = (q[:, 0] * 10000 + q[:, 1] * 100 + q[:, 2])
    ncol = int(len(np.unique(key)))
    return len(used), float(sel.mean() * 100.0), used, ncol


# ---------- 第 5 项：文字层级 ----------

def text_ratio(recipe, H):
    """主字字高 ÷ 最小字高（按配方 size 值折算成像素；glyph_fill 也算文字）。"""
    sizes = []
    for layer in (recipe or {}).get("layers", []):
        if layer.get("op") in ("text", "glyph_fill"):
            p = layer.get("params", {})
            if "size" in p:
                sizes.append(float(p["size"]) * H)
    if len(sizes) < 2:
        return None, sizes
    return max(sizes) / max(min(sizes), 1e-6), sizes


# ---------- 第 6 项：质感降级清单 ----------

def degrade_list(recipe):
    """哪些质感在这一版里降级了：没实现的算子、不认识的纹理/参数/效果、找不到的字体。"""
    from .layer import OPS
    from . import ops_geom
    out = []
    for i, layer in enumerate((recipe or {}).get("layers", []), 1):
        nm = layer.get("name") or layer.get("op") or ("第 %d 层" % i)
        op = layer.get("op")
        if op not in OPS:
            out.append("第 %d 层「%s」：算子 %s 未实现 —— 这一层没画" % (i, nm, op))
            continue
        tex = layer.get("texture")
        if tex:
            kind = tex.get("kind")
            if kind not in TEXTURE_KEYS:
                out.append("第 %d 层「%s」：纹理 %s 未应用" % (i, nm, kind))
            else:
                extra = set(tex) - TEXTURE_KEYS[kind]
                if extra:
                    out.append("第 %d 层「%s」：纹理参数 %s 被忽略" % (
                        i, nm, "、".join(sorted(extra))))
        for fname in [k for k in (layer.get("fx") or {})]:
            from . import fx
            if fname not in fx.SUPPORTED:
                out.append("第 %d 层「%s」：效果 %s 未应用" % (i, nm, fname))
        p = layer.get("params", {}) or {}
        if "font" in p:
            role = p["font"]
            _fp, st = ops_geom.font_path_ex(role)
            if st == "包内兜底":
                out.append("第 %d 层「%s」：字体 %s 本机没有，用包内 %s 兜底 —— "
                           "这一层画了，但字形可能与预期不同" % (i, nm, role, os.path.basename(_fp)))
            elif st == "原样直传" and not ops_geom.font_found(role):
                out.append("第 %d 层「%s」：字体 %s 找不到 —— 这一层没画" % (i, nm, role))
    gfx = (recipe or {}).get("fx") or {}
    for fname in gfx:
        from . import fx
        if fname not in fx.SUPPORTED:
            out.append("整幅效果 %s 未应用" % fname)
    return out


# ---------- 换画幅守卫 ----------

def aspect_of(recipe):
    c = (recipe or {}).get("canvas", {})
    return float(c.get("w", 1)), float(c.get("h", 1))


def aspect_guard(recipe):
    """画幅一变就必须重算强调色面积。返回 (通过?, 一句话)。

    配方里可选写 accent_ref（本配方在哪个画幅上量过、量出来多少），例如：
        "accent_ref": {"w": 1920, "h": 1080, "area": 2.67, "ruler": "甲R"}
    没写 accent_ref 时不算失败，但要提醒「换画幅后必须重算并登记」。
    """
    w, h = aspect_of(recipe)
    ar = w / max(h, 1e-9)
    ref = (recipe or {}).get("accent_ref")
    if not ref:
        return True, ("本配方没有登记 accent_ref（画幅 %dx%d，宽高比 %.3f）："
                      "换画幅后必须重算强调色面积并重新登记，横版读数不能沿用" % (w, h, ar))
    rw, rh = float(ref.get("w", 0)), float(ref.get("h", 0))
    if rw <= 0 or rh <= 0:
        return True, "accent_ref 写法不完整（缺 w / h），本次不判画幅"
    rar = rw / rh
    if abs(ar - rar) / rar > ASPECT_TOL:
        return False, ("⛔ 画幅已变：登记的是 %dx%d（宽高比 %.3f），现在是 %dx%d（%.3f）。"
                       "强调色面积必须重算，登记值 %.2f%% 不能沿用"
                       % (rw, rh, rar, w, h, ar, float(ref.get("area", 0.0))))
    return True, ("画幅与登记一致（%dx%d，宽高比 %.3f）：面积百分比在等比缩放下不变，"
                  "登记值可以沿用（短边 %d）" % (rw, rh, rar, int(min(w, h))))


# ---------- 汇总成 6 项 ----------

def build_report(img, recipe):
    """成图 + 配方 -> 6 项读数。返回 (lines, ok)，ok=False 表示画幅守卫没通过。"""
    a = shrink(img)
    bg, bg_src = bg_of(recipe, a)
    fam = family_of(recipe, a, bg)
    acc = accent_of(recipe)
    W, H = aspect_of(recipe)
    L = []
    L.append("画幅 %dx%d（宽高比 %.3f，短边 %d）；读数基准宽 %d" % (
        int(W), int(H), W / max(H, 1e-9), int(min(W, H)), WIDTH))
    L.append("风格族：%s（底色 %s，%s）" % (fam, rgb2hex(bg), bg_src))

    # 1 强调色面积
    if acc is None:
        L.append("[1/6] 强调色面积（第 2 项）：配方 palette 没写 accent，跳过")
        m = None
    else:
        m = accent_measure(a, acc, bg)
        L.append("[1/6] 强调色面积（第 2 项）：%s 占画面 %.2f%%" % (m["accent"], m["share_rgb"]))
        L.append("      尺子 %s" % triple_line(m, RULER_RGB))
        L.append("      旧口径对照：绝对 tol=60｜%d 宽 -> %.2f%%（只用来对旧文档的读数，不要拿它判合格）"
                 % (WIDTH, m["share_old"]))
        if fam == "浅底":
            L.append("      复核 尺子 %s -> %.2f%%（浅底才做；两把差得多说明容差把别的色算进来了）"
                     % (triple_line(m, RULER_LAB), m["share_lab"]))
        if m["danger"]:
            d = m["danger"][0]
            L.append("      危险 k：k≥%.2f 会把 %s（占比 %.1f%%）算进强调色 —— 现在用的 k=%.2f 低于它"
                     % (d["k"], d["hex"], d["share"], K))
        else:
            L.append("      危险 k：主色里没有落在容差附近的其他色（安全）")
        ref = FAMILY_REF.get(fam)
        if fam == "满版":
            L.append("      区间：满版族按口径只登记单点（%.3f%%，%s｜k%.2f｜%d 宽），不给区间"
                     % (ref[0], ref[2], K, WIDTH))
        elif ref:
            L.append("      参考范围：本族 %.3f%%–%.3f%%（%s｜k%.2f｜%d 宽）—— 引用阶段 3 结案数，不是合格线"
                     % (ref[0], ref[1], ref[2], K, WIDTH))
            L.append("      合格区间：仍未定（本版不填）")
            if m["share_rgb"] < ref[0] or m["share_rgb"] > ref[1]:
                L.append("      本次读数 %.3f%% 不在该族参考范围内（只记事实，不判合格）" % m["share_rgb"])
        else:
            L.append("      区间：未定（本族没有登记参考范围）")

    # 2 镜像破口
    s = symmetry(a)
    L.append("[2/6] 镜像破口（第 3 项）：sym = %.3f" % s)
    L.append("      参考 0.80（图索引候选 >0.85 时成图不低于 0.80）—— 是参考值，不是合格线")

    # 3 密度梯度
    dn = density(a, bg)
    L.append("[3/6] 密度梯度（第 4 项）：偏离量 中心 %.4f / 四周 %.4f（%s）；"
             "边缘密度 中心 %.4f / 四周 %.4f（只作参照）" % (
                 dn["dev_center"], dn["dev_ring"],
                 "中心更密" if dn["dev_center"] > dn["dev_ring"] else "四周更密",
                 dn["edge_center"], dn["edge_ring"]))
    L.append("      阈值：按对比度分两档仍未定，本项只报数不判合格")

    # 4 颜色数
    nb, sat_share, used, ncol = hue_bins(a)
    L.append("[4/6] 颜色数（第 5 项）：色相桶 %d 个（高饱和像素占 %.1f%%）；量化唯一色 %d 种" % (
        nb, sat_share, ncol))
    if used:
        L.append("      用到的色相：%s" % "、".join("%d°(%.0f%%)" % (h, v * 100) for h, v in used))
    L.append("      合格线 ≤5 种：%s（口径：按「几个色相」算，不按唯一色数）"
             % ("在 5 以内" if nb <= 5 else "超出 5 种"))

    # 5 文字层级
    r, sizes = text_ratio(recipe, H)
    if r is None:
        L.append("[5/6] 文字层级（第 8 项）：配方里少于两层文字，不适用")
    else:
        L.append("[5/6] 文字层级（第 8 项）：主字/最小字 = %.2f 倍（%d 层文字，%.0f–%.0fpx）"
                 % (r, len(sizes), min(sizes), max(sizes)))
        L.append("      及格线 10 倍；20 倍与约 50 倍是图库实测，两条线各自成立、不互相替代")

    # 6 质感降级清单
    dg = degrade_list(recipe)
    if dg:
        L.append("[6/6] 质感降级清单（第 9 项）：%d 处降级" % len(dg))
        for x in dg:
            L.append("      - %s" % x)
    else:
        L.append("[6/6] 质感降级清单（第 9 项）：无（配方里要的算子和纹理这一版都有）")

    ok, msg = aspect_guard(recipe)
    L.append(("换画幅：%s" % msg))
    return L, ok
