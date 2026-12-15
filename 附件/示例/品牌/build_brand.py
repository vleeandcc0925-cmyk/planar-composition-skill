# -*- coding: utf-8 -*-
"""品牌物料生成器：一份令牌 -> 三件物料（配方 + PNG）。

用法：
  python build_brand.py <令牌.json> <输出目录> [--tag 名称]

它做三件事：
  1. 把令牌换算成三份配方（名片 / 头像 / 横幅），写字号、颜色、间距；
  2. 调代码库 compose.render_still 出 PNG（渲染代码不在这里，在包内 附件/技术/代码库/scripts）；
  3. 打印两张表：字号换算（px / mm / pt / 跨度）与对比度（WCAG 相对亮度）。

版本：v1.0（2026-12-14）
变更记录：
  v1.0  2026-12-14  首版。为「形式-品牌」一页做小样：同一份令牌生成三件物料，
                    并按两种令牌写法（比例 / 物理单位）各跑一遍，用来量「令牌到底该存什么单位」。
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
# 渲染代码不随包：默认指向本机上 平面构成设计\scripts（从本文件往上四级到项目根）
SCRIPTS = os.environ.get("PC_SCRIPTS") or os.path.join(HERE, "..", "..", "技术", "代码库", "scripts")
sys.path.insert(0, os.path.abspath(SCRIPTS))
if not os.path.isfile(os.path.join(os.path.abspath(SCRIPTS), "compose.py")):
    raise SystemExit("找不到渲染代码：%s\n包内代码库应在 附件/技术/代码库/scripts；也可以 set PC_SCRIPTS=别的 scripts 路径。" % os.path.abspath(SCRIPTS))

from PIL import Image
import compose  # noqa: E402


def hex2rgb(s):
    s = s.lstrip("#")
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))


def lum(s):
    """WCAG 相对亮度。"""
    def f(c):
        c = c / 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = hex2rgb(s)
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def contrast(a, b):
    la, lb = lum(a), lum(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def size_frac(tok, key, H):
    """令牌 -> 字号（占画高比例）。ratio 直接用；mm 按 dpi 换算成像素再除画高。"""
    t = tok["type"]
    if t["mode"] == "ratio":
        return t[key]
    mm = t[key + "_mm"]
    px = mm * tok["dpi"] / 25.4
    return px / float(H)


def build_recipe(tok, m):
    pal = tok["palette"]
    H = m["h"]
    d = size_frac(tok, "display", H)
    r = size_frac(tok, "role", H)
    mi = size_frac(tok, "micro", H)
    layers = [
        {"name": "发丝网格", "op": "grid",
         "params": {"x": 0.04, "y": 0.10, "cols": 8, "rows": 6, "cw": 0.06, "ch": 0.06,
                    "stroke": 0.0004, "color": pal["hairline"]}},
        {"name": "强调竖条", "op": "axis",
         "params": {"x": 0.055, "y0": 0.14, "y1": 0.86, "w": 0.005, "color": pal["accent"]}},
        {"name": "强调小方块", "op": "rect",
         "params": {"x": 0.10, "y": max(0.02, m["nameY"] - 0.07), "w": 0.045, "h": 0.008,
                    "color": pal["accent"]}},
        {"name": "姓名", "op": "text",
         "params": {"text": "LEVI", "x": 0.10, "y": m["nameY"], "size": d,
                    "font": "arial-bold", "tracking": 0.01, "color": pal["fg"]}},
        {"name": "职务", "op": "text",
         "params": {"text": "PLANE COMPOSITION", "x": 0.10, "y": m["roleY"], "size": r,
                    "font": "arial", "tracking": 0.14, "color": pal["secondary"]}},
        {"name": "微字", "op": "text",
         "params": {"text": "SPEC 001 / 2026", "x": 0.10, "y": m["microY"], "size": mi,
                    "font": "arial-narrow", "tracking": 0.10, "color": pal["secondary"]}},
        {"name": "页脚", "op": "text",
         "params": {"text": "LEVI / MIT", "x": 0.10, "y": 0.88, "size": mi,
                    "font": "arial-narrow", "tracking": 0.10, "color": pal["secondary"]}},
    ]
    return {"name": "品牌 %s（%d x %d）" % (m["label"], m["w"], m["h"]),
            "canvas": {"w": m["w"], "h": m["h"]},
            "palette": {"bg": pal["bg"], "fg": pal["fg"], "accent": pal["accent"]},
            "still_t": 0.0, "layers": layers}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tokens")
    ap.add_argument("outdir")
    ap.add_argument("--tag", default="v")
    ap.add_argument("--dump", action="store_true", help="把生成的配方也写到输出目录")
    a = ap.parse_args()

    with open(a.tokens, encoding="utf-8") as f:
        tok = json.load(f)
    os.makedirs(a.outdir, exist_ok=True)
    pal = tok["palette"]
    report = {"token": a.tokens, "mode": tok["type"]["mode"], "materials": [], "contrast": {}}

    print("令牌：%s（%s 模式，每件物料 %d dpi）" % (tok["name"], tok["type"]["mode"], tok["dpi"]))
    print("")
    print("物料 | 画幅 px | 主字 px | 主字 mm | 主字 pt | 职务 px | 微字 px | 微字 pt | 字号跨度")
    print("---|---|---|---|---|---|---|---|---")
    for m in tok["materials"]:
        rec = build_recipe(tok, m)
        t = tok["type"]
        if t["mode"] == "ratio":
            dpx, rpx, mpx = t["display"] * m["h"], t["role"] * m["h"], t["micro"] * m["h"]
        else:
            dpx = t["display_mm"] * tok["dpi"] / 25.4
            rpx = t["role_mm"] * tok["dpi"] / 25.4
            mpx = t["micro_mm"] * tok["dpi"] / 25.4
        dmm, mmm = dpx / tok["dpi"] * 25.4, mpx / tok["dpi"] * 25.4
        out = os.path.join(a.outdir, "示例%s_品牌_%s_%dx%d.png" % (m.get("no", "?"), m["key"], m["w"], m["h"]))
        img = compose.render_still(rec, 0.0)
        Image.fromarray(img).save(out)
        print("%s | %dx%d | %.1f | %.2f | %.1f | %.1f | %.1f | %.1f | %.2f" % (
            m["label"], m["w"], m["h"], dpx, dmm, dmm / 25.4 * 72,
            rpx, mpx, mmm / 25.4 * 72, dpx / max(mpx, 1e-6)))
        report["materials"].append({
            "label": m["label"], "canvas": [m["w"], m["h"]],
            "display_px": round(dpx, 2), "display_mm": round(dmm, 3), "display_pt": round(dmm / 25.4 * 72, 2),
            "role_px": round(rpx, 2), "micro_px": round(mpx, 2), "micro_mm": round(mmm, 3),
            "micro_pt": round(mmm / 25.4 * 72, 2), "type_ratio": round(dpx / max(mpx, 1e-6), 2),
            "png": out})
        if a.dump:
            with open(os.path.join(a.outdir, "配方_%s.json" % m["key"]), "w", encoding="utf-8") as f:
                json.dump(rec, f, ensure_ascii=False, indent=2)

    print("")
    print("对比度（WCAG 相对亮度）：")
    pairs = [("fg", "bg"), ("secondary", "bg"), ("accent", "bg"), ("fg", "accent"), ("accent", "fg")]
    for x, y in pairs:
        c = contrast(pal[x], pal[y])
        flag = "正文 4.5:1 通过" if c >= 4.5 else ("只够大字 3:1" if c >= 3.0 else "不到 3:1")
        print("  %s(%s) on %s(%s)：%.2f:1 —— %s" % (x, pal[x], y, pal[y], c, flag))
        report["contrast"]["%s_on_%s" % (x, y)] = round(c, 2)

    rp = os.path.join(a.outdir, "品牌_测量_%s.json" % a.tag)
    with open(rp, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print("")
    print("测量结果已写入 %s" % rp)


if __name__ == "__main__":
    main()
