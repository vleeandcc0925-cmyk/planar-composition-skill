# -*- coding: utf-8 -*-
"""几何算子：圆、拱、线、轴、线框、节点、点列、放射、网格、四角星、树、方块、云雾、文字、光楔。

每个算子签名一致：op_xxx(W, H, p, t=0.0) -> (H, W, 4) 的浮点数组（带透明度）。
p 是配方里 params 字段的内容，位置尺寸都是比例。
"""
import math
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from .core import SS, hex2rgb, ease


# ---------- 绘制基座 ----------

def new_layer(W, H):
    return Image.new("RGBA", (W * SS, H * SS), (0, 0, 0, 0))


def finish(layer, W, H):
    return np.asarray(layer.resize((W, H), Image.BOX), dtype=np.float32) / 255.0


def rgba(c, a=1.0):
    r, g, b = hex2rgb(c)
    return (int(round(r * 255)), int(round(g * 255)), int(round(b * 255)), int(round(a * 255)))


def _ellipse_box(cx, cy, r):
    return [(cx - r) * SS, (cy - r) * SS, (cx + r) * SS, (cy + r) * SS]


# ---------- 面 ----------

def op_poly(W, H, p, t=0.0):
    """任意多边形（填充）。points 是比例坐标列表 [[x,y],...]。"""
    layer = new_layer(W, H)
    d = ImageDraw.Draw(layer)
    pts = [(x * W * SS, y * H * SS) for x, y in p["points"]]
    d.polygon(pts, fill=rgba(p.get("color", "#FFFFFF"), p.get("alpha", 1.0)))
    return finish(layer, W, H)


def op_rect(W, H, p, t=0.0):
    """矩形。x,y 是左上角比例；w,h 是相对画高的比例。"""
    layer = new_layer(W, H)
    d = ImageDraw.Draw(layer)
    x, y = p["x"] * W, p["y"] * H
    w, h = p["w"] * H, p["h"] * H
    box = [x * SS, y * SS, (x + w) * SS, (y + h) * SS]
    if "outline" in p:
        sw = max(1, int(p["outline"]["w"] * H * SS))
        d.rectangle(box, outline=rgba(p["outline"]["color"]), width=sw)
    else:
        d.rectangle(box, fill=rgba(p.get("color", "#FFFFFF"), p.get("alpha", 1.0)))
    return finish(layer, W, H)


def op_ellipse(W, H, p, t=0.0):
    """椭圆（描边或填充）。rx, ry 相对画高。"""
    layer = new_layer(W, H)
    d = ImageDraw.Draw(layer)
    cx, cy = p["cx"] * W, p["cy"] * H
    rx, ry = p["rx"] * H, p["ry"] * H
    box = [(cx - rx) * SS, (cy - ry) * SS, (cx + rx) * SS, (cy + ry) * SS]
    if "outline" in p:
        sw = max(1, int(p["outline"]["w"] * H * SS))
        d.ellipse(box, outline=rgba(p["outline"]["color"]), width=sw)
    else:
        d.ellipse(box, fill=rgba(p.get("color", "#FFFFFF"), p.get("alpha", 1.0)))
    return finish(layer, W, H)


def op_circle(W, H, p, t=0.0):
    """实心圆。r 是相对画高的比例。给 outline 就变成描边圆。"""
    layer = new_layer(W, H)
    d = ImageDraw.Draw(layer)
    box = _ellipse_box(p["cx"] * W, p["cy"] * H, p["r"] * H)
    if "grad" in p:
        # 径向渐变填充：中心 c0，边缘 c1（配合半调纹理可以做出网点渐变）
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        cx, cy, r = p["cx"] * W, p["cy"] * H, p["r"] * H
        k = np.clip(np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / r, 0, 1)[..., None]
        c0 = np.array(hex2rgb(p["grad"]["c0"]), np.float32)
        c1 = np.array(hex2rgb(p["grad"]["c1"]), np.float32)
        rgb = c0 * (1 - k) + c1 * k
        a = np.clip((r - np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)) / 1.5, 0, 1)
        return np.dstack([rgb, a]).astype(np.float32)
    if "outline" in p:
        sw = max(1, int(p["outline"]["w"] * H * SS))
        d.ellipse(box, outline=rgba(p["outline"]["color"]), width=sw)
    else:
        d.ellipse(box, fill=rgba(p.get("color", "#FFFFFF"), p.get("alpha", 1.0)))
    return finish(layer, W, H)


def op_ring(W, H, p, t=0.0):
    """描边圆环（同心圆的基本单位）。w 是线宽比例。"""
    layer = new_layer(W, H)
    d = ImageDraw.Draw(layer)
    box = _ellipse_box(p["cx"] * W, p["cy"] * H, p["r"] * H)
    sw = max(1, int(p.get("w", 0.002) * H * SS))
    d.ellipse(box, outline=rgba(p.get("color", "#FFFFFF")), width=sw)
    return finish(layer, W, H)


def op_arch(W, H, p, t=0.0):
    """拱：一个大圆只保留 base 线以上的部分。base 默认 1（画面底边）。"""
    layer = new_layer(W, H)
    d = ImageDraw.Draw(layer)
    box = _ellipse_box(p["cx"] * W, p["cy"] * H, p["r"] * H)
    if "outline" in p:
        sw = max(1, int(p["outline"]["w"] * H * SS))
        d.ellipse(box, outline=rgba(p["outline"]["color"]), width=sw)
    else:
        d.ellipse(box, fill=rgba(p.get("color", "#FFFFFF"), p.get("alpha", 1.0)))
    base = p.get("base", 1.0) * H
    d.rectangle([0, base * SS, W * SS, H * SS], fill=(0, 0, 0, 0))
    return finish(layer, W, H)


# ---------- 线 ----------

def op_line(W, H, p, t=0.0):
    """一条直线。dash=[实,空] 时画虚线，长度单位是画高比例。"""
    layer = new_layer(W, H)
    d = ImageDraw.Draw(layer)
    x0, y0 = p["x0"] * W, p["y0"] * H
    x1, y1 = p["x1"] * W, p["y1"] * H
    w = max(1, int(p.get("w", 0.0015) * H * SS))
    c = rgba(p.get("color", "#FFFFFF"))
    if "dash" in p:
        on, off = p["dash"][0] * H, p["dash"][1] * H
        L = math.hypot(x1 - x0, y1 - y0)
        ux, uy = (x1 - x0) / L, (y1 - y0) / L
        s = 0.0
        while s < L:
            e = min(s + on, L)
            d.line([(x0 + ux * s) * SS, (y0 + uy * s) * SS,
                    (x0 + ux * e) * SS, (y0 + uy * e) * SS], fill=c, width=w)
            s += on + off
    else:
        d.line([x0 * SS, y0 * SS, x1 * SS, y1 * SS], fill=c, width=w)
    return finish(layer, W, H)


def op_line_group(W, H, p, t=0.0):
    """一组平行斜线。每条线从上边缘的 x_top[i] 进入画面，向右下倾斜 angle 度。
    widths 可以给每条线单独设粗细（这就是「间距 1:2、最右一条更粗」的写法）。"""
    layer = new_layer(W, H)
    d = ImageDraw.Draw(layer)
    ang = math.radians(p["angle"])
    ux, uy = math.cos(ang), math.sin(ang)
    c = rgba(p.get("color", "#FFFFFF"))
    xs = p["x_top"]
    ws = p.get("widths", [0.0015] * len(xs))
    L = max(W, H) * 3
    for i, xt in enumerate(xs):
        w = max(1, int(ws[i] * H * SS))
        x0, y0 = xt * W, 0.0
        d.line([x0 * SS, y0 * SS, (x0 + ux * L) * SS, (y0 + uy * L) * SS], fill=c, width=w)
    return finish(layer, W, H)


def op_axis(W, H, p, t=0.0):
    """垂直轴线。"""
    layer = new_layer(W, H)
    d = ImageDraw.Draw(layer)
    x = p["x"] * W
    y0, y1 = p.get("y0", 0.0) * H, p.get("y1", 1.0) * H
    w = max(1, int(p.get("w", 0.0015) * H * SS))
    c = rgba(p.get("color", "#FFFFFF"))
    if "dash" in p:
        on, off = p["dash"][0] * H, p["dash"][1] * H
        s = y0
        while s < y1:
            d.line([x * SS, s * SS, x * SS, min(s + on, y1) * SS], fill=c, width=w)
            s += on + off
    else:
        d.line([x * SS, y0 * SS, x * SS, y1 * SS], fill=c, width=w)
    return finish(layer, W, H)


def op_frame(W, H, p, t=0.0):
    """线框（空心矩形）。x,y 左上角比例；w,h 相对画高。"""
    layer = new_layer(W, H)
    d = ImageDraw.Draw(layer)
    x, y = p["x"] * W, p["y"] * H
    w, h = p["w"] * H, p["h"] * H
    sw = max(1, int(p.get("stroke", 0.0015) * H * SS))
    d.rectangle([x * SS, y * SS, (x + w) * SS, (y + h) * SS],
                outline=rgba(p.get("color", "#FFFFFF")), width=sw)
    return finish(layer, W, H)


def op_grid(W, H, p, t=0.0):
    """网格线。"""
    layer = new_layer(W, H)
    d = ImageDraw.Draw(layer)
    x, y = p["x"] * W, p["y"] * H
    cw, ch = p["cw"] * H, p["ch"] * H
    cols, rows = int(p["cols"]), int(p["rows"])
    sw = max(1, int(p.get("stroke", 0.001) * H * SS))
    c = rgba(p.get("color", "#FFFFFF"))
    for i in range(cols + 1):
        d.line([(x + i * cw) * SS, y * SS, (x + i * cw) * SS, (y + rows * ch) * SS], fill=c, width=sw)
    for j in range(rows + 1):
        d.line([x * SS, (y + j * ch) * SS, (x + cols * cw) * SS, (y + j * ch) * SS], fill=c, width=sw)
    return finish(layer, W, H)


def op_radial(W, H, p, t=0.0):
    """放射线：从一个中心向四周发散。a0/a1 是角度范围（度）。"""
    layer = new_layer(W, H)
    d = ImageDraw.Draw(layer)
    cx, cy = p["cx"] * W, p["cy"] * H
    r0, r1 = p.get("r0", 0.0) * H, p["r1"] * H
    n = int(p["count"])
    a0, a1 = p.get("a0", 0.0), p.get("a1", 360.0)
    w = max(1, int(p.get("w", 0.0015) * H * SS))
    c = rgba(p.get("color", "#FFFFFF"))
    for i in range(n):
        deg = a0 + (a1 - a0) * i / max(n - 1, 1)
        a = math.radians(deg)
        d.line([(cx + math.cos(a) * r0) * SS, (cy + math.sin(a) * r0) * SS,
                (cx + math.cos(a) * r1) * SS, (cy + math.sin(a) * r1) * SS], fill=c, width=w)
    return finish(layer, W, H)


# ---------- 点 ----------

def op_node(W, H, p, t=0.0):
    """节点：落在交点、端点上的小圆点、小方块、菱形。"""
    layer = new_layer(W, H)
    d = ImageDraw.Draw(layer)
    for n in p["nodes"]:
        x, y, s = n["x"] * W, n["y"] * H, n["size"] * H
        c = rgba(n.get("color", p.get("color", "#FFFFFF")))
        shape = n.get("shape", "circle")
        box = [(x - s / 2) * SS, (y - s / 2) * SS, (x + s / 2) * SS, (y + s / 2) * SS]
        if shape == "circle":
            d.ellipse(box, fill=c)
        elif shape == "ring":
            d.ellipse(box, outline=c, width=max(1, int(s * 0.18 * SS)))
        elif shape == "square":
            d.rectangle(box, fill=c)
        elif shape == "hollow-square":
            d.rectangle(box, outline=c, width=max(1, int(s * 0.16 * SS)))
        elif shape == "diamond":
            d.polygon([(x * SS, (y - s / 2) * SS), ((x + s / 2) * SS, y * SS),
                       (x * SS, (y + s / 2) * SS), ((x - s / 2) * SS, y * SS)], fill=c)
    return finish(layer, W, H)


def _path_points(p, W, H, n):
    """把路径（折线或圆弧）按弧长等距重采样成 n 个点。"""
    if "arc" in p:
        a = p["arc"]
        cx, cy, r = a["cx"] * W, a["cy"] * H, a["r"] * H
        a0, a1 = math.radians(a["a0"]), math.radians(a["a1"])
        return [(cx + r * math.cos(a0 + (a1 - a0) * i / max(n - 1, 1)),
                 cy + r * math.sin(a0 + (a1 - a0) * i / max(n - 1, 1))) for i in range(n)]
    pts = [(x * W, y * H) for x, y in p["path"]]
    seg = [math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]) for i in range(len(pts) - 1)]
    total = sum(seg)
    out = []
    for i in range(n):
        target = total * i / max(n - 1, 1)
        acc = 0.0
        for j, s in enumerate(seg):
            if acc + s >= target or j == len(seg) - 1:
                u = (target - acc) / s if s > 0 else 0.0
                out.append((pts[j][0] + (pts[j + 1][0] - pts[j][0]) * u,
                            pts[j][1] + (pts[j + 1][1] - pts[j][1]) * u))
                break
            acc += s
    return out


def op_dot_chain(W, H, p, t=0.0):
    """点列：重复 + 渐变。沿路径排一串点，尺寸从 size0 递减到 size1，
    每个点比前一个晚 interval 秒出现（这就是视频里那串蓝色半圆点）。"""
    n = int(p.get("count", 10))
    pts = _path_points(p, W, H, n)
    s0, s1 = p["size0"] * H, p["size1"] * H
    t0, iv = p.get("t0", 0.0), p.get("interval", 0.2)
    pop = p.get("pop", 0.15)
    c = rgba(p.get("color", "#FFFFFF"))
    half = p.get("shape", "disc") == "half"
    ang = p.get("clip_angle", 180)
    layer = new_layer(W, H)
    d = ImageDraw.Draw(layer)
    for i in range(n):
        u = i / max(n - 1, 1)
        x, y = pts[i]
        r = (s0 + (s1 - s0) * u) / 2
        k = ease("out", (t - (t0 + i * iv)) / pop)
        if k <= 0:
            continue
        r *= k
        box = [(x - r) * SS, (y - r) * SS, (x + r) * SS, (y + r) * SS]
        if half:
            d.chord(box, ang, ang + 180, fill=c)
        else:
            d.ellipse(box, fill=c)
    return finish(layer, W, H)


def op_bird(W, H, p, t=0.0):
    """飞鸟剪影：身体 + 两只翅膀 + 头。size 是翼展（相对画高）。flip=true 时左右翻转。"""
    layer = new_layer(W, H)
    d = ImageDraw.Draw(layer)
    wing = [(-0.06, 0.00), (-0.50, -0.30), (-0.30, -0.04), (-0.46, 0.06), (-0.16, 0.04)]
    for b in p["birds"]:
        x, y, s = b["x"] * W, b["y"] * H, b["size"] * H
        k = -1.0 if b.get("flip") else 1.0
        c = rgba(b.get("color", p.get("color", "#FFFFFF")))
        d.polygon([((x + k * ax * s) * SS, (y + ay * s) * SS) for ax, ay in wing], fill=c)
        d.polygon([((x - k * ax * s) * SS, (y + ay * s) * SS) for ax, ay in wing], fill=c)
        d.ellipse([(x - 0.14 * s) * SS, (y - 0.02 * s) * SS, (x + 0.14 * s) * SS, (y + 0.12 * s) * SS], fill=c)
        d.ellipse([(x + k * 0.14 * s - 0.05 * s) * SS, (y - 0.06 * s) * SS,
                   (x + k * 0.14 * s + 0.05 * s) * SS, (y + 0.04 * s) * SS], fill=c)
    return finish(layer, W, H)


def op_star4(W, H, p, t=0.0):
    """四角星。"""
    layer = new_layer(W, H)
    d = ImageDraw.Draw(layer)
    for s in p["stars"]:
        x, y, r = s["x"] * W, s["y"] * H, s["r"] * H
        k = s.get("inner", 0.18)
        pts = []
        for i in range(8):
            a = math.radians(i * 45 - 90)
            rr = r if i % 2 == 0 else r * k
            pts.append(((x + math.cos(a) * rr) * SS, (y + math.sin(a) * rr) * SS))
        d.polygon(pts, fill=rgba(s.get("color", p.get("color", "#FFFFFF"))))
    return finish(layer, W, H)


# ---------- 有机形（纯代码生成） ----------

def op_tree(W, H, p, t=0.0):
    """枯树剪影：递归分叉，带一点随机弯曲，固定种子保证每次一样。
    h 是总高度比例；w 是树干粗细比例；depth 越大枝杈越多。"""
    layer = new_layer(W, H)
    d = ImageDraw.Draw(layer)
    rng = np.random.default_rng(int(p.get("seed", 1)))
    c = rgba(p.get("color", "#FFFFFF"))
    depth = int(p.get("depth", 7))
    spread = p.get("spread", 0.5)
    shrink = p.get("shrink", 0.74)
    wdecay = p.get("wdecay", 0.74)
    gnarl = p.get("gnarl", 0.25)
    w0 = max(1.0, p.get("w", 0.012) * H)

    def branch(x, y, ang, length, width, level):
        segs = 3
        for _ in range(segs):
            ang += (rng.random() - 0.5) * gnarl
            step = length / segs
            x1 = x + math.cos(ang) * step
            y1 = y + math.sin(ang) * step
            ww = max(1, int(width * SS))
            d.line([x * SS, y * SS, x1 * SS, y1 * SS], fill=c, width=ww)
            r = width / 2
            d.ellipse([(x1 - r) * SS, (y1 - r) * SS, (x1 + r) * SS, (y1 + r) * SS], fill=c)
            x, y = x1, y1
            width *= 0.92
        if level <= 0:
            return
        n = 2 if rng.random() < 0.7 else 3
        for i in range(n):
            da = (rng.random() - 0.5) * 2 * spread + (i - (n - 1) / 2) * 0.4
            branch(x, y, ang + da, length * shrink * (0.85 + 0.3 * rng.random()),
                   width * wdecay, level - 1)

    branch(p["x"] * W, p["y"] * H, -math.pi / 2 + p.get("lean", 0.0),
           p["h"] * H * 0.30, w0, depth)
    return finish(layer, W, H)


def op_blocks(W, H, p, t=0.0):
    """方块群：随机矩形。align=bottom 时全部落在区域底边上（像一排建筑）。"""
    layer = new_layer(W, H)
    d = ImageDraw.Draw(layer)
    rng = np.random.default_rng(int(p.get("seed", 1)))
    x0, y0 = p["region"][0] * W, p["region"][1] * H
    x1, y1 = p["region"][2] * W, p["region"][3] * H
    cols = p.get("colors", ["#FFFFFF"])
    for _ in range(int(p["count"])):
        w = rng.uniform(p.get("wmin", 0.01), p.get("wmax", 0.05)) * H
        h = rng.uniform(p.get("hmin", 0.02), p.get("hmax", 0.12)) * H
        x = rng.uniform(x0, max(x0, x1 - w))
        y = (y1 - h) if p.get("align") == "bottom" else rng.uniform(y0, max(y0, y1 - h))
        c = rgba(cols[int(rng.integers(len(cols)))], p.get("alpha", 1.0))
        d.rectangle([x * SS, y * SS, (x + w) * SS, (y + h) * SS], fill=c)
    return finish(layer, W, H)


def op_smudge(W, H, p, t=0.0):
    """云雾状噪声斑：低频噪声，用来做「秩序里的噪声」。"""
    rng = np.random.default_rng(int(p.get("seed", 1)))
    sc = p.get("scale", 0.08)
    sw, sh = max(2, int(W * sc)), max(2, int(H * sc))
    n = rng.random((sh, sw)).astype(np.float32)
    im = Image.fromarray((n * 255).astype(np.uint8)).resize((W, H), Image.BICUBIC)
    a = np.asarray(im, np.float32) / 255.0
    a = np.clip((a - p.get("floor", 0.45)) / max(p.get("gain", 0.4), 1e-4), 0, 1)
    if "region" in p:
        r = p["region"]
        f = max(p.get("feather", 0.06), 1e-4)      # 区域边缘羽化，避免出现硬边
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        u, v = xx / W, yy / H
        m = (np.clip((u - r[0]) / f, 0, 1) * np.clip((r[2] - u) / f, 0, 1) *
             np.clip((v - r[1]) / f, 0, 1) * np.clip((r[3] - v) / f, 0, 1))
        a = a * m
    rgb = np.array(hex2rgb(p.get("color", "#FFFFFF")), np.float32)
    return np.dstack([np.broadcast_to(rgb, (H, W, 3)), a * p.get("opacity", 1.0)]).astype(np.float32)


# ---------- 文字 ----------

FONTS = {
    "arial": "arial.ttf", "arial-bold": "arialbd.ttf", "arial-narrow": "ARIALN.TTF",
    "times": "times.ttf", "times-bold": "timesbd.ttf", "times-italic": "timesi.ttf",
    "georgia": "georgia.ttf", "georgia-italic": "georgiai.ttf",
    "hei": "simhei.ttf", "song": "simsun.ttc", "yahei": "msyh.ttc",
}

# 字体角色化的候选表。候选顺序就是优先级，查找顺序见 font_dirs()：
#   环境变量 PC_FONT_<角色>  >  PC_FONT_DIR  >  包内 fonts\  >  系统字体目录  >  用户字体目录
# 中文三个角色（hei／song／yahei）**首选包内自带的 OFL 字体**，这样换机器、
# 拿到没有中文字体的机器上都不会变方框，公开版也不按系统字体文件名调用。
# 拉丁角色（arial／times 等）仍先找系统字体——示例配方用的是这套，换掉会改变成图外观，
# 属于设计改动，留给阶段 5 定；系统里真没有时才退到包内 OFL 字体。
FONT_CANDIDATES = {
    "hei": ["NotoSansSC-Regular.otf", "simhei.ttf", "SourceHanSansSC-Regular.otf"],
    "yahei": ["NotoSansSC-Regular.otf", "msyh.ttc"],
    "song": ["NotoSerifSC-Regular.otf", "simsun.ttc", "SourceHanSerifSC-Regular.otf"],
}
FONT_OFL = {
    "hei": "NotoSansSC-Regular.otf",
    "song": "NotoSerifSC-Regular.otf",
    "yahei": "NotoSansSC-Regular.otf",
}
OFL_FALLBACK = "NotoSansSC-Regular.otf"      # 任何角色都找不到字体时的最后兜底


def package_font_dir():
    """包内自带的字体目录（平面构成设计\fonts\），随包分发，不装进系统。"""
    here = os.path.dirname(os.path.abspath(__file__))       # …\scripts\pc
    root = os.path.dirname(os.path.dirname(here))           # …\平面构成设计
    return os.path.join(root, "fonts")


def _posix_font_dirs():
    """macOS / Linux 的常见字体目录。追加在最后：Windows 上这些路径都不存在，
    原有查找顺序与结果一个字不变。"""
    home = os.path.expanduser("~")
    return [
        "/System/Library/Fonts",
        "/Library/Fonts",
        os.path.join(home, "Library", "Fonts"),
        "/usr/share/fonts",
        "/usr/local/share/fonts",
        os.path.join(home, ".local", "share", "fonts"),
        os.path.join(home, ".fonts"),
    ]


def font_dirs():
    """去哪儿找字体文件：PC_FONT_DIR > 包内 fonts 目录 > 系统字体目录 > 用户字体目录
    （Windows 目录在前，macOS／Linux 目录追加在最后）。"""
    dirs = []
    env = os.environ.get("PC_FONT_DIR")
    if env:
        dirs.append(env)
    pkg = package_font_dir()
    if os.path.isdir(pkg):
        dirs.append(pkg)
    dirs.append(os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))
    local = os.environ.get("LOCALAPPDATA")
    if local:
        dirs.append(os.path.join(local, "Microsoft", "Windows", "Fonts"))
    dirs.extend(_posix_font_dirs())
    return [d for d in dirs if d]


def _candidates(name):
    """角色 -> 候选文件名列表。拉丁角色先找系统字体，最后兜底包内 OFL 字体。"""
    return FONT_CANDIDATES.get(name, [FONTS.get(name, name), OFL_FALLBACK])


def font_path(name):
    """字体角色 -> 交给 PIL 的字体路径（font_path_ex 的第一项）。"""
    return font_path_ex(name)[0]


def font_path_ex(name):
    """字体角色 -> (路径, 状态)。状态用来报「降级」：

    "env"        环境变量直接指定
    "候选命中"    候选表里排在前面的那个字体真找到了
    "包内兜底"    这个角色的首选字体本机没有，退到包内 OFL 字体（字形可能与预期不同，要报）
    "原样直传"    哪儿都没找到，原样交给 PIL（它再找不到就会报错）

    优先级：PC_FONT_<角色> > PC_FONT_DIR > 包内 fonts > 系统字体目录 > 用户字体目录。
    没设环境变量、首选字体又在系统目录里时，返回值与改造前完全一样（出图逐字节不变）。
    换机器或换字体的办法：set PC_FONT_HEI=D:/fonts/NotoSansSC-Regular.otf
    """
    key = "PC_FONT_" + name.upper().replace("-", "_")
    env = os.environ.get(key)
    if env:
        if not os.path.isfile(env):
            raise SystemExit("%s 指向的字体不存在：%s" % (key, env))
        return env, "env"
    cands = _candidates(name)
    sys_dirs = _system_font_dirs()
    for i, f in enumerate(cands):         # 先比候选先后，再比目录先后：
        for d in font_dirs():             # "首选文件名优先"不能被"目录优先"打乱
            p = os.path.join(d, f)
            if os.path.isfile(p):
                # 系统字体目录里的首选文件名：交回裸文件名，与改造前逐字节一致
                if f == cands[0] and os.path.normcase(d) in sys_dirs:
                    return f, "候选命中"
                # 命中的是最后那个 OFL 兜底、而它不是这个角色的首选 → 算降级
                if f == OFL_FALLBACK and cands[0] != OFL_FALLBACK:
                    return p, "包内兜底"
                return p, "候选命中"
    return FONTS.get(name, name), "原样直传"


def _system_font_dirs():
    """PIL 自己能按裸文件名找到的目录（Windows 系统字体目录 + 用户字体目录）。"""
    dirs = [os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")]
    local = os.environ.get("LOCALAPPDATA")
    if local:
        dirs.append(os.path.join(local, "Microsoft", "Windows", "Fonts"))
    return set(os.path.normcase(d) for d in dirs)


def font_found(name):
    """这个字体角色在本机找不找得到（报「质感降级清单」用）。"""
    key = "PC_FONT_" + name.upper().replace("-", "_")
    env = os.environ.get(key)
    if env:
        return os.path.isfile(env)
    for f in _candidates(name):
        for d in font_dirs():
            if os.path.isfile(os.path.join(d, f)):
                return True
    if font_path_ex(name)[1] != "原样直传":
        return True
    try:
        ImageFont.truetype(FONTS.get(name, name), 12)
        return True
    except Exception:
        return False


def op_text(W, H, p, t=0.0):
    """文字。tracking 是字距（相对字号的比例），宽字距大写就靠它。"""
    layer = new_layer(W, H)
    d = ImageDraw.Draw(layer)
    size = max(6, int(p["size"] * H))
    name = p.get("font", "arial")
    font = ImageFont.truetype(font_path(name), size * SS)
    c = rgba(p.get("color", "#FFFFFF"))
    x, y = p["x"] * W * SS, p["y"] * H * SS
    tr = p.get("tracking", 0.0) * size * SS
    for ch in p["text"]:
        d.text((x, y), ch, font=font, fill=c)
        x += d.textlength(ch, font=font) + tr
    return finish(layer, W, H)


# ---------- 光 ----------

def op_wedge(W, H, p, t=0.0):
    """光楔：一侧亮、另一侧暗的斜向光。edge 越大亮区越小；配合 tween 让 edge 变小就是「光扫过」。
    dir 是光来的方向（度）：0=从右来，90=从下来，180=从左来。"""
    a = math.radians(p.get("dir", 0.0))
    sx, sy = math.cos(a), math.sin(a)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    d = (xx / W) * sx + (yy / H) * sy
    soft = max(p.get("soft", 0.08), 1e-4)
    al = np.clip((d - p.get("edge", 0.7)) / soft, 0, 1)
    rgb = np.array(hex2rgb(p.get("color", "#FFFFFF")), np.float32)
    return np.dstack([np.broadcast_to(rgb, (H, W, 3)), al * p.get("opacity", 1.0)]).astype(np.float32)
