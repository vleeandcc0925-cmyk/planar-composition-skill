# -*- coding: utf-8 -*-
"""显示列表 -> 静态 SVG。两种文字模式：

  --text text   文字留成 <text> + <tspan>，在 Illustrator / Figma / 浏览器里还能改字
                （但字形取决于打开的人装没装这个字体；没有就按 fallback 列表退）
  --text paths  把每个字的轮廓转成 <path>（用 fontTools 读字体，不装字体也能看，
                代价是文字不再是文字）

两种模式共用同一份排版：字的位置由 host_dl.py 用 PIL 逐字累加算出来，
paths 模式只是把「同一个字的轮廓」贴到同一个位置上，所以两条路的字对得齐。

依赖：Python + Pillow（量字宽）；paths 模式另需 fontTools（本机有）。
浏览器栅格化：见技术-SVG.md 第 2 节的一行命令。

用法：
  python svg_export.py <配方.json> <输出.svg> [--text text|paths] [--font-dir D] [--t 秒]
"""
import argparse
import json
import os
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import host_dl  # noqa: E402


def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


def glyph_paths(item, font_dir, scale_cache):
    """把一个文字图元的所有字转成一条 path 的 d（像素坐标，y 向下）。"""
    from fontTools.ttLib import TTFont
    from fontTools.pens.svgPathPen import SVGPathPen
    from fontTools.pens.transformPen import TransformPen

    path, status = host_dl.resolve_font(item["font_role"], font_dir)
    key = (path, item["size"])
    if key not in scale_cache:
        kw = {}
        if path.lower().endswith(".ttc"):
            kw["fontNumber"] = 0
        f = TTFont(path, **kw)
        upm = f["head"].unitsPerEm
        scale_cache[key] = (f, upm)
    f, upm = scale_cache[key]
    gs = f.getGlyphSet()
    cmap = f.getBestCmap()
    s = float(item["size"]) / upm
    parts = []
    for ch in item["chars"]:
        gname = cmap.get(ord(ch["c"]))
        if not gname:
            continue
        pen = SVGPathPen(gs)
        # 字形坐标 y 向上，SVG 的 y 向下：纵向取负，再把基线挪到 baseline
        tp = TransformPen(pen, (s, 0, 0, -s, ch["x"], item["baseline"]))
        gs[gname].draw(tp)
        d = pen.getCommands()
        if d:
            parts.append(d)
    return " ".join(parts), os.path.basename(path), status


def item_svg(it, mode, font_dir, cache):
    a = float(it.get("alpha", 1.0))
    op = "" if a >= 0.999 else ' fill-opacity="%.3f"' % a

    if it["t"] == "line":
        dash = ""
        if it.get("dash"):
            dash = ' stroke-dasharray="%.2f %.2f"' % (it["dash"][0], it["dash"][1])
        return ('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="%s" stroke-width="%.2f"%s%s/>'
                % (it["x0"], it["y0"], it["x1"], it["y1"], it["color"], it["w"], dash,
                   "" if a >= 0.999 else ' stroke-opacity="%.3f"' % a))

    if it["t"] == "ring":
        return ('<circle cx="%.2f" cy="%.2f" r="%.2f" fill="none" stroke="%s" stroke-width="%.2f"%s/>'
                % (it["cx"], it["cy"], it["r"], it["color"], it["w"],
                   "" if a >= 0.999 else ' stroke-opacity="%.3f"' % a))

    if it["t"] == "disc":
        return '<circle cx="%.2f" cy="%.2f" r="%.2f" fill="%s"%s/>' % (
            it["cx"], it["cy"], it["r"], it["color"], op)

    if it["t"] == "rect":
        fill = it.get("color") or "none"
        st = ""
        if it.get("stroke_w"):
            st = ' stroke="%s" stroke-width="%.2f"' % (it["stroke_color"], it["stroke_w"])
        return '<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" fill="%s"%s%s/>' % (
            it["x"], it["y"], it["w"], it["h"], fill, st, op)

    if it["t"] == "ellipse":
        fill = it.get("color") or "none"
        st = ""
        if it.get("stroke_w"):
            st = ' stroke="%s" stroke-width="%.2f"' % (it["stroke_color"], it["stroke_w"])
        return '<ellipse cx="%.2f" cy="%.2f" rx="%.2f" ry="%.2f" fill="%s"%s%s/>' % (
            it["cx"], it["cy"], it["rx"], it["ry"], fill, st, op)

    if it["t"] == "path":
        fill = it.get("color") or "none"
        st = ""
        if it.get("stroke_w"):
            st = ' stroke="%s" stroke-width="%.2f" stroke-linejoin="round"' % (
                it["stroke_color"], it["stroke_w"])
        return '<path d="%s" fill="%s"%s%s/>' % (it["d"], fill, st, op)

    if it["t"] == "text":
        if mode == "paths":
            d, fname, st = glyph_paths(it, font_dir, cache)
            if not d:
                return "<!-- 文字「%s」没有可用字形，跳过 -->" % esc("".join(c["c"] for c in it["chars"]))
            return '<path d="%s" fill="%s"%s data-from="%s"/>' % (d, it["color"], op, esc(fname))
        fam = it["family"]
        stack = '"%s", "Microsoft YaHei", "PingFang SC", "Noto Sans SC", sans-serif' % fam
        spans = "".join('<tspan x="%.2f">%s</tspan>' % (c["x"], esc(c["c"])) for c in it["chars"])
        return ('<text y="%.2f" font-family=\'%s\' font-size="%d" font-weight="%d"%s fill="%s"%s'
                ' xml:space="preserve">%s</text>'
                % (it["baseline"], stack, it["size"], it["weight"],
                   ' font-style="italic"' if it["italic"] else "", it["color"], op, spans))

    return "<!-- 未知图元 %s -->" % esc(it.get("t"))


def main():
    ap = argparse.ArgumentParser(description="配方 -> 静态 SVG")
    ap.add_argument("recipe")
    ap.add_argument("out")
    ap.add_argument("--text", choices=["text", "paths"], default="paths",
                    help="文字模式：text 可改字 / paths 不依赖字体（默认）")
    ap.add_argument("--font-dir", default=None)
    ap.add_argument("--t", type=float, default=None)
    a = ap.parse_args()

    with open(a.recipe, encoding="utf-8") as f:
        recipe = json.load(f)
    dl = host_dl.build(recipe, a.t, a.font_dir)
    W, H = dl["canvas"]
    cache = {}
    body = "\n".join("  " + item_svg(it, a.text, a.font_dir, cache) for it in dl["items"])
    head = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<!-- 由 附件/技术/代码/svg_export.py 生成；文字模式=%s；来源配方=%s；t=%.2fs -->\n'
        '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" '
        'shape-rendering="geometricPrecision">\n'
        '  <title>%s</title>\n'
        '  <rect x="0" y="0" width="%d" height="%d" fill="%s"/>\n'
        % (a.text, os.path.basename(a.recipe), dl["still_t"], W, H, W, H,
           esc(dl["source"] or os.path.basename(a.recipe)), W, H, dl["bg"]))
    svg = head + body + "\n</svg>\n"
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(svg)
    print("已输出 %s  %dx%d  图元 %d  文字模式=%s  字节 %d"
          % (a.out, W, H, len(dl["items"]), a.text, len(svg.encode("utf-8"))))
    if dl["skipped"]:
        for s in dl["skipped"]:
            print("  跳过 第 %d 层「%s」（%s）：%s" % (s["层"], s["name"], s["op"], s["why"]))


if __name__ == "__main__":
    main()
