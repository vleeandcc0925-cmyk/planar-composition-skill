# -*- coding: utf-8 -*-
"""配方 -> 显示列表（display list）。SVG 与浏览器两个后端都吃这一份中间结构。

为什么要有这一层：位图版的 26 个算子是「算子在 PIL 上画」，SVG 与浏览器要的是
「几何描述」。这一层把配方翻译成一份与渲染器无关的图元清单（全部换算成像素坐标），
SVG 写成 <path>/<line>/<text>，浏览器写成 Canvas 调用——两条路共用同一份几何，
差异只出在后端，不会各写一套导致两边对不上。

覆盖范围（本版）：grid / ring / axis / line / line_group / rect / roundrect / frame /
text / circle / ellipse / poly。其余算子（glyph_fill / clip / node / dot_chain /
radial / star4 / bird / tree / blocks / smudge / wedge / paper 等）**不覆盖**，
遇到时跳过并记账，不静默丢层。

坐标口径与代码库 pc/ops_geom.py 一致（一行没改，只照它的算法重写一遍）：
  x、y 是画宽 / 画高的比例；w、h、圆角 r、线宽、字号都相对**画高**。
文字：字号 = max(6, size × 画高)，字距 = tracking × 字号，逐字累加步进。
量字宽用 PIL（与位图版同一个字体文件、同样开 2 倍超采样），这样两条路的排版一致。

用法：
  python host_dl.py <配方.json> --report           # 只打印「翻译了什么、跳过什么」
  python host_dl.py <配方.json> --out 显示列表.json
字体：中文角色要能找到 Noto Sans SC。按这个顺序找：
  PC_FONT_<角色> > PC_FONT_DIR > --font-dir > 代码库 fonts（PC_SCRIPTS 上一级；包内在 附件/技术/代码库/fonts）> 系统字体目录
"""
import argparse
import json
import os
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

from PIL import ImageFont

SS = 2  # 与代码库 pc/core.py 一致的抗锯齿超采样倍数；这里只用来量字的步进

# 字体角色 -> 候选文件名（照抄代码库 pc/ops_geom.py 的 FONT_CANDIDATES / FONTS，
# 不改内容；本文件不 import 代码库，这样拿到包的人只装 PIL 也能跑）
FONT_ROLES = {
    "arial": ["arial.ttf"], "arial-bold": ["arialbd.ttf"], "arial-narrow": ["ARIALN.TTF"],
    "times": ["times.ttf"], "times-bold": ["timesbd.ttf"], "times-italic": ["timesi.ttf"],
    "georgia": ["georgia.ttf"], "georgia-italic": ["georgiai.ttf"],
    "hei": ["NotoSansSC-Regular.otf", "simhei.ttf"],
    "song": ["NotoSerifSC-Regular.otf", "simsun.ttc"],
    "yahei": ["NotoSansSC-Regular.otf", "msyh.ttc"],
}
OFL_FALLBACK = "NotoSansSC-Regular.otf"

# 本版覆盖的算子（其余一律跳过并记账）
SUPPORTED = {"grid", "ring", "axis", "line", "line_group", "rect", "roundrect",
             "frame", "text", "circle", "ellipse", "poly"}
# 图层级里本版不处理的键（静态单帧用不到；动效靠 motion_min.py / 代码库 animate.py）
IGNORED_LAYER_KEYS = {"tween", "reveal", "drift", "mirror", "texture", "fx"}


# ---------- 颜色与字体 ----------

def color(c, default="#FFFFFF"):
    """'#RRGGBB' 原样返回（统一大写 6 位）；写错就退回默认色。"""
    if not c:
        return default
    s = str(c).lstrip("#")
    return "#" + s.upper() if len(s) == 6 else default


def font_dirs(extra=None):
    """去哪儿找字体文件。返回存在的目录列表（顺序就是优先级）。"""
    ds = []
    env_role_dir = os.environ.get("PC_FONT_DIR")
    if env_role_dir:
        ds.append(env_role_dir)
    if extra:
        ds.append(extra)
    ps = os.environ.get("PC_SCRIPTS")
    if ps:
        ds.append(os.path.join(os.path.dirname(os.path.abspath(ps.rstrip("\\/"))), "fonts"))
    ds.append(os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))
    local = os.environ.get("LOCALAPPDATA")
    if local:
        ds.append(os.path.join(local, "Microsoft", "Windows", "Fonts"))
    # macOS / Linux 的常见字体目录，追加在最后；下面会按 isdir 过滤，Windows 上不影响结果
    home = os.path.expanduser("~")
    ds += ["/System/Library/Fonts", "/Library/Fonts", os.path.join(home, "Library", "Fonts"),
           "/usr/share/fonts", "/usr/local/share/fonts",
           os.path.join(home, ".local", "share", "fonts"), os.path.join(home, ".fonts")]
    out, seen = [], set()
    for d in ds:
        if d and os.path.isdir(d):
            k = os.path.normcase(os.path.abspath(d))
            if k not in seen:
                seen.add(k)
                out.append(d)
    return out


def resolve_font(role, extra_dir=None):
    """字体角色 -> (文件路径, 状态)。状态：env / 候选命中 / 包内兜底。

    找不到时直接报中文错误并停下，不静默换成别的字体——换字体会改字形，
    那就不是「同配方同画面」了，得让写配方的人知道。
    """
    key = "PC_FONT_" + role.upper().replace("-", "_")
    env = os.environ.get(key)
    if env:
        if not os.path.isfile(env):
            raise SystemExit("%s 指向的字体不存在：%s" % (key, env))
        return env, "env"
    cands = FONT_ROLES.get(role, [role]) + [OFL_FALLBACK]
    dirs = font_dirs(extra_dir)
    for i, f in enumerate(cands):
        for d in dirs:
            p = os.path.join(d, f)
            if os.path.isfile(p):
                if f == OFL_FALLBACK and cands[0] != OFL_FALLBACK:
                    return p, "包内兜底"
                return p, "候选命中"
    raise SystemExit(
        "找不到字体角色「%s」需要的文件（候选：%s）。\n"
        "已在这些目录里找过：\n  %s\n"
        "办法：把 --font-dir 指到放字体的目录，或设 PC_FONT_DIR；"
        "也可以用 PC_FONT_%s 直接指定一个字体文件。"
        % (role, "、".join(cands), "\n  ".join(dirs) or "（没有可用目录）",
           role.upper().replace("-", "_")))


# ---------- 圆角矩形路径 ----------

def rrect_path(x, y, w, h, radii):
    """圆角矩形 -> SVG path 的 d 字符串（像素坐标）。浏览器用 new Path2D(d) 直接吃。

    radii 是 [左上, 右上, 右下, 左下]，像素；超出半宽半高会被夹住。
    """
    lim = min(w, h) / 2.0
    rs = [max(0.0, min(float(r), lim)) for r in radii]
    d = ["M %.2f %.2f" % (x + rs[0], y), "L %.2f %.2f" % (x + w - rs[1], y)]
    if rs[1] > 0:
        d.append("A %.2f %.2f 0 0 1 %.2f %.2f" % (rs[1], rs[1], x + w, y + rs[1]))
    d.append("L %.2f %.2f" % (x + w, y + h - rs[2]))
    if rs[2] > 0:
        d.append("A %.2f %.2f 0 0 1 %.2f %.2f" % (rs[2], rs[2], x + w - rs[2], y + h))
    d.append("L %.2f %.2f" % (x + rs[3], y + h))
    if rs[3] > 0:
        d.append("A %.2f %.2f 0 0 1 %.2f %.2f" % (rs[3], rs[3], x, y + h - rs[3]))
    d.append("L %.2f %.2f" % (x, y + rs[0]))
    if rs[0] > 0:
        d.append("A %.2f %.2f 0 0 1 %.2f %.2f" % (rs[0], rs[0], x + rs[0], y))
    d.append("Z")
    return " ".join(d)


def _radii(v, H):
    if isinstance(v, (list, tuple)):
        if len(v) == 4:
            return [float(x) * H for x in v]
        return [float(v[0]) * H] * 4
    return [float(v) * H] * 4


# ---------- 文字排版 ----------

def layout_text(p, W, H, font_dir=None):
    """按位图版的算法逐字排版：字号 = max(6, size×画高)，步进 = 字宽 + 字距。

    返回 (item, 状态)。item 里的 chars 是每个字的左上角 x 与同一行基线 y。
    """
    role = p.get("font", "arial")
    path, status = resolve_font(role, font_dir)
    size = max(6, int(p["size"] * H))
    f = ImageFont.truetype(path, size * SS)
    ascent, descent = f.getmetrics()
    tr = float(p.get("tracking", 0.0)) * size * SS
    x = p["x"] * W * SS
    chars = []
    for ch in p["text"]:
        chars.append({"c": ch, "x": round(x / SS, 2)})
        x += f.getlength(ch) + tr
    fam, style = f.getname()
    item = {
        "t": "text", "chars": chars, "baseline": round((p["y"] * H * SS + ascent) / SS, 2),
        "size": size, "family": fam,
        "weight": 700 if "bold" in style.lower() else 400,
        "italic": "italic" in style.lower() or "oblique" in style.lower(),
        "tracking": round(tr / SS, 2), "color": color(p.get("color")),
        "alpha": float(p.get("alpha", 1.0)),
        "font_role": role, "font_file": os.path.basename(path),
        "advance": round((x - p["x"] * W * SS) / SS, 2),
    }
    return item, {"角色": role, "字体状态": status, "字体文件": os.path.basename(path)}


# ---------- 算子 -> 图元 ----------

def build(recipe, still_t=None, font_dir=None):
    """配方 -> 显示列表。返回 dict（可直接 json 序列化）。"""
    W, H = int(recipe["canvas"]["w"]), int(recipe["canvas"]["h"])
    t = float(recipe.get("still_t", 0.0) if still_t is None else still_t)
    items, skipped, notes, fonts = [], [], [], []

    for idx, layer in enumerate(recipe.get("layers", []), 1):
        op = layer.get("op")
        name = layer.get("name") or op or ("第 %d 层" % idx)
        if float(layer.get("t_in", 0.0)) > t:
            skipped.append({"层": idx, "name": name, "op": op, "why": "t_in 还没到（t=%.2fs）" % t})
            continue
        if op not in SUPPORTED:
            skipped.append({"层": idx, "name": name, "op": op, "why": "本版不覆盖这个算子"})
            continue
        for k in IGNORED_LAYER_KEYS:
            if k in layer:
                notes.append("第 %d 层「%s」：%s 没处理（只出静态单帧）" % (idx, name, k))
        blend = layer.get("blend", "normal")
        if blend != "normal":
            notes.append("第 %d 层「%s」：混合模式 %s 没实现，按 normal 叠" % (idx, name, blend))
        a = float(layer.get("opacity", 1.0)) * float(layer.get("params", {}).get("alpha", 1.0))
        p = layer.get("params", {})
        got = None

        if op == "grid":
            x, y = p["x"] * W, p["y"] * H
            cw, ch = p["cw"] * H, p["ch"] * H
            cols, rows = int(p["cols"]), int(p["rows"])
            sw = max(float(p.get("stroke", 0.001)) * H, 0.35)
            c = color(p.get("color"))
            got = [{"t": "line", "x0": x + i * cw, "y0": y, "x1": x + i * cw, "y1": y + rows * ch,
                    "w": sw, "color": c, "alpha": a} for i in range(cols + 1)]
            got += [{"t": "line", "x0": x, "y0": y + j * ch, "x1": x + cols * cw, "y1": y + j * ch,
                     "w": sw, "color": c, "alpha": a} for j in range(rows + 1)]

        elif op == "ring":
            got = [{"t": "ring", "cx": p["cx"] * W, "cy": p["cy"] * H, "r": p["r"] * H,
                    "w": max(float(p.get("w", 0.002)) * H, 0.35),
                    "color": color(p.get("color")), "alpha": a}]

        elif op == "axis":
            x = p["x"] * W
            got = [{"t": "line", "x0": x, "y0": p.get("y0", 0.0) * H, "x1": x,
                    "y1": p.get("y1", 1.0) * H, "w": max(float(p.get("w", 0.0015)) * H, 0.35),
                    "color": color(p.get("color")), "alpha": a,
                    "dash": [p["dash"][0] * H, p["dash"][1] * H] if "dash" in p else None}]

        elif op == "line":
            got = [{"t": "line", "x0": p["x0"] * W, "y0": p["y0"] * H,
                    "x1": p["x1"] * W, "y1": p["y1"] * H,
                    "w": max(float(p.get("w", 0.0015)) * H, 0.35),
                    "color": color(p.get("color")), "alpha": a,
                    "dash": [p["dash"][0] * H, p["dash"][1] * H] if "dash" in p else None}]

        elif op == "line_group":
            import math
            ang = math.radians(float(p["angle"]))
            ux, uy = math.cos(ang), math.sin(ang)
            L = max(W, H) * 3.0
            ws = p.get("widths", [0.0015] * len(p["x_top"]))
            got = []
            for i, xt in enumerate(p["x_top"]):
                x0 = xt * W
                got.append({"t": "line", "x0": x0, "y0": 0.0, "x1": x0 + ux * L, "y1": uy * L,
                            "w": max(float(ws[i]) * H, 0.35),
                            "color": color(p.get("color")), "alpha": a, "dash": None})

        elif op == "rect":
            x, y = p["x"] * W, p["y"] * H
            w, h = p["w"] * H, p["h"] * H
            if "outline" in p:
                got = [{"t": "rect", "x": x, "y": y, "w": w, "h": h, "color": None,
                        "stroke_w": max(float(p["outline"]["w"]) * H, 0.35),
                        "stroke_color": color(p["outline"]["color"]), "alpha": a}]
            else:
                got = [{"t": "rect", "x": x, "y": y, "w": w, "h": h, "color": color(p.get("color")),
                        "stroke_w": 0, "stroke_color": None, "alpha": a}]

        elif op == "frame":
            got = [{"t": "rect", "x": p["x"] * W, "y": p["y"] * H, "w": p["w"] * H, "h": p["h"] * H,
                    "color": None, "stroke_w": max(float(p.get("stroke", 0.0015)) * H, 0.35),
                    "stroke_color": color(p.get("color")), "alpha": a}]

        elif op == "roundrect":
            x, y = p["x"] * W, p["y"] * H
            w, h = p["w"] * H, p["h"] * H
            d = rrect_path(x, y, w, h, _radii(p.get("r", 0.02), H))
            got = [{"t": "path", "d": d, "color": color(p["color"]) if "color" in p else None,
                    "alpha": a,
                    "stroke_w": max(float(p["outline"]["w"]) * H, 0.35) if "outline" in p else 0,
                    "stroke_color": color(p["outline"]["color"]) if "outline" in p else None}]

        elif op == "circle":
            cx, cy, r = p["cx"] * W, p["cy"] * H, p["r"] * H
            if "outline" in p:
                got = [{"t": "ring", "cx": cx, "cy": cy, "r": r,
                        "w": max(float(p["outline"]["w"]) * H, 0.35),
                        "color": color(p["outline"]["color"]), "alpha": a}]
            else:
                got = [{"t": "disc", "cx": cx, "cy": cy, "r": r, "color": color(p.get("color")),
                        "alpha": a}]

        elif op == "ellipse":
            cx, cy = p["cx"] * W, p["cy"] * H
            rx, ry = p["rx"] * H, p["ry"] * H
            if "outline" in p:
                got = [{"t": "ellipse", "cx": cx, "cy": cy, "rx": rx, "ry": ry, "color": None,
                        "stroke_w": max(float(p["outline"]["w"]) * H, 0.35),
                        "stroke_color": color(p["outline"]["color"]), "alpha": a}]
            else:
                got = [{"t": "ellipse", "cx": cx, "cy": cy, "rx": rx, "ry": ry,
                        "color": color(p.get("color")), "stroke_w": 0, "stroke_color": None,
                        "alpha": a}]

        elif op == "poly":
            pts = [[float(q[0]) * W, float(q[1]) * H] for q in p["points"]]
            d = "M " + " L ".join("%.2f %.2f" % (q[0], q[1]) for q in pts) + " Z"
            got = [{"t": "path", "d": d, "color": color(p.get("color")), "alpha": a,
                    "stroke_w": 0, "stroke_color": None}]

        elif op == "text":
            item, info = layout_text(p, W, H, font_dir)
            item["alpha"] = a
            fonts.append(info)
            got = [item]

        if got:
            for g in got:
                g["layer"] = name
            items.extend(got)

    decl = (recipe.get("palette") or {})
    return {
        "source": recipe.get("name", ""),
        "canvas": [W, H],
        "bg": color(decl.get("bg"), "#000000"),
        "fg": color(decl.get("fg")),
        "accent": color(decl.get("accent")),
        "still_t": t,
        "items": items,
        "skipped": skipped,
        "notes": notes,
        "fonts": fonts,
        "ops_supported": sorted(SUPPORTED),
    }


def main():
    ap = argparse.ArgumentParser(description="配方 -> 显示列表（SVG / 浏览器共用）")
    ap.add_argument("recipe")
    ap.add_argument("--out", default=None, help="把显示列表写成 JSON")
    ap.add_argument("--t", type=float, default=None, help="取哪一刻（默认配方 still_t）")
    ap.add_argument("--font-dir", default=None, help="字体目录（中文角色需要）")
    ap.add_argument("--report", action="store_true", help="打印翻译结果与跳过清单")
    a = ap.parse_args()
    with open(a.recipe, encoding="utf-8") as f:
        recipe = json.load(f)
    dl = build(recipe, a.t, a.font_dir)
    if a.out:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(dl, f, ensure_ascii=False, indent=2)
        print("已写出显示列表 %s（%d 个图元）" % (a.out, len(dl["items"])))
    if a.report or not a.out:
        print("配方：%s  %dx%d  t=%.2fs" % (dl["source"], dl["canvas"][0], dl["canvas"][1], dl["still_t"]))
        print("图元 %d 个；覆盖算子：%s" % (len(dl["items"]), "、".join(dl["ops_supported"])))
        for s in dl["skipped"]:
            print("  跳过 第 %d 层「%s」（%s）：%s" % (s["层"], s["name"], s["op"], s["why"]))
        for n in dl["notes"]:
            print("  注意 %s" % n)
        for f in dl["fonts"]:
            print("  字体 %s -> %s（%s）" % (f["角色"], f["字体文件"], f["字体状态"]))


if __name__ == "__main__":
    main()
