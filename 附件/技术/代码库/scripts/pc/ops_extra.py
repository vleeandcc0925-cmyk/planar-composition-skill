# -*- coding: utf-8 -*-
"""补强算子：roundrect 圆角矩形、clip 任意形状裁切、glyph_fill 字里塞图、paper 纸底渐变＋纸纹。

为什么单独一个文件：现有 22 个算子（ops_geom.py / ops_image.py）一行未改，
这三个新算子只在本文件里实现，再由 layer.py 追加登记进算子表。

签名与现有算子完全一致：op_xxx(W, H, p, t=0.0) -> (H, W, 4) 的浮点数组（带透明度）。
位置、尺寸都用比例，写法和现有配方一样。

只用了现有的 Pillow 和 numpy，没有引入任何新依赖。
字形蒙版是用 Pillow 把文字直接画成蒙版（不是解析字体轮廓），所以不需要 fonttools。
"""
import math
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from .core import SS, hex2rgb
from . import ops_geom, ops_image


# ---------- 共用小工具 ----------

def _rrect_points(x0, y0, x1, y1, radii, seg=24):
    """圆角矩形的轮廓点（像素坐标）。radii 顺序固定：左上、右上、右下、左下。
    半径超过短边一半时自动收到短边一半（再大就变成胶囊形了）。"""
    lim = max(min(x1 - x0, y1 - y0) / 2.0, 0.0)
    r = [max(0.0, min(float(v), lim)) for v in radii]
    corners = [
        (x0, y0, x0 + r[0], y0 + r[0], r[0], 180.0, 270.0),
        (x1, y0, x1 - r[1], y0 + r[1], r[1], 270.0, 360.0),
        (x1, y1, x1 - r[2], y1 - r[2], r[2], 0.0, 90.0),
        (x0, y1, x0 + r[3], y1 - r[3], r[3], 90.0, 180.0),
    ]
    pts = []
    for px_, py_, cx, cy, rr, a0, a1 in corners:
        if rr <= 1e-6:
            pts.append((px_, py_))          # 半径为 0 就是直角
            continue
        for i in range(seg + 1):
            a = math.radians(a0 + (a1 - a0) * i / seg)
            pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    return pts


def _radii(v, H):
    """r 可以写一个数（四角一样），也可以写四个数 [左上, 右上, 右下, 左下]（相对画高）。"""
    if isinstance(v, (list, tuple)):
        if len(v) != 4:
            raise ValueError("圆角 r 写四个数时必须是 [左上, 右上, 右下, 左下]")
        return [float(x) * H for x in v]
    return [float(v) * H] * 4


def _corner_radii(params, H):
    """新配方 radius_h 以画高为单位。保留 r 的历史像素结果。"""
    if "radius_h" in params:
        if "r" in params:
            raise ValueError("圆角请只写 radius_h 或旧版 r 其中之一")
        return _radii(params["radius_h"], H * SS)
    return _radii(params.get("r", 0.02), H)


def _text_mask(W, H, p):
    """把文字画成 (H, W) 的 0–1 蒙版。
    字腔（O、R 的内圈）天然是 0，所以后面填图时字腔自动留出底色 —— 这就是「字腔保留纸底」。"""
    layer = Image.new("L", (W * SS, H * SS), 0)
    d = ImageDraw.Draw(layer)
    size = max(6, int(p["size"] * H))
    name = p.get("font", "arial")
    font = ImageFont.truetype(ops_geom.font_path(name), size * SS)
    x, y = p["x"] * W * SS, p["y"] * H * SS
    tr = p.get("tracking", 0.0) * size * SS
    for ch in p["text"]:
        d.text((x, y), ch, font=font, fill=255)
        x += d.textlength(ch, font=font) + tr
    return np.asarray(layer.resize((W, H), Image.BOX), dtype=np.float32) / 255.0


def _place_image(src, W, H, box, fit="cover", pan=None):
    """读图并放进 box（比例坐标 [x0, y0, x1, y1]）。
    fit="cover"   铺满这个框（超出部分被裁掉，默认）
    fit="contain" 整张完整放进去（可能留边）
    pan 是照片在框里的偏移 {"x": .., "y": ..}，单位是画高比例；
    写成字典是为了能用 tween 做「照片在字内轻微游移」（tween 的 param 写 "pan.x"）。"""
    im = Image.open(src).convert("RGBA")
    bx0, by0 = box[0] * W, box[1] * H
    bw = max(2, int(round((box[2] - box[0]) * W)))
    bh = max(2, int(round((box[3] - box[1]) * H)))
    if fit == "contain":
        k = min(bw / im.width, bh / im.height)
    else:
        k = max(bw / im.width, bh / im.height)
    nw, nh = max(1, int(round(im.width * k))), max(1, int(round(im.height * k)))
    if (nw, nh) != im.size:
        im = im.resize((nw, nh), Image.LANCZOS)
    px_ = pan.get("x", 0.0) if pan else 0.0
    py_ = pan.get("y", 0.0) if pan else 0.0
    ox = int(round(bx0 + (bw - nw) / 2.0 + px_ * H))
    oy = int(round(by0 + (bh - nh) / 2.0 + py_ * H))
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    canvas.paste(im, (ox, oy))
    return np.asarray(canvas, dtype=np.float32) / 255.0


def _content(p, W, H, box):
    """被裁的内容：给了 src 就是照片（可以再加 stops 把色相统一），没给就是纯色。
    返回 (rgb, alpha)。"""
    if p.get("src"):
        rgba = _place_image(p["src"], W, H, box, p.get("fit", "cover"), p.get("pan"))
        rgb, a = rgba[..., :3], rgba[..., 3]
        if "stops" in p:
            g = rgb.mean(2)                       # 照片转灰度后再套渐变映射 = 统一色相
            rgb = ops_image.gradient_map(g, p["stops"])
        return rgb, a
    c = np.array(hex2rgb(p.get("color", "#FFFFFF")), np.float32)
    return np.broadcast_to(c, (H, W, 3)), np.ones((H, W), np.float32)


# ---------- 1 圆角矩形 ----------

def op_roundrect(W, H, p, t=0.0):
    """圆角矩形。x,y 是左上角比例；w,h 和 radius_h 都相对画高。
    radius_h 写一个数或 [左上, 右上, 右下, 左下]。旧 r 保留原有的超采样缩放。
    只给 outline 就是描边；color 和 outline 都给就是「先填色再描边」。"""
    layer = ops_geom.new_layer(W, H)
    d = ImageDraw.Draw(layer)
    x, y = p["x"] * W, p["y"] * H
    w, h = p["w"] * H, p["h"] * H
    pts = _rrect_points(x * SS, y * SS, (x + w) * SS, (y + h) * SS, _corner_radii(p, H))
    if "color" in p:
        d.polygon(pts, fill=ops_geom.rgba(p["color"], p.get("alpha", 1.0)))
    if "outline" in p:
        sw = max(1, int(p["outline"]["w"] * H * SS))
        d.line(pts + pts[:2], fill=ops_geom.rgba(p["outline"]["color"]), width=sw, joint="curve")
    return ops_geom.finish(layer, W, H)


# ---------- 2 任意形状裁切 ----------

def _shape_mask(W, H, s, t=0.0):
    """把一个形状画成 (H, W) 的 0–1 蒙版。形状用 s["type"] 指定：
    polygon / circle / ellipse / rect / roundrect / text / op（借用任意一个现有算子的形状）。"""
    kind = s.get("type", "polygon")
    if kind == "op":
        from .layer import OPS          # 延迟导入：layer 导入本文件，模块顶部互相导入会绕圈
        name = s["name"]
        if name not in OPS:
            raise ValueError("clip 的形状引用了未知算子: %s" % name)
        return np.asarray(OPS[name](W, H, s.get("params", {}), t)[..., 3], np.float32)
    if kind == "text":
        return _text_mask(W, H, s)
    layer = Image.new("L", (W * SS, H * SS), 0)
    d = ImageDraw.Draw(layer)
    if kind == "polygon":
        d.polygon([(x * W * SS, y * H * SS) for x, y in s["points"]], fill=255)
    elif kind == "circle":
        cx, cy, r = s["cx"] * W, s["cy"] * H, s["r"] * H
        d.ellipse([(cx - r) * SS, (cy - r) * SS, (cx + r) * SS, (cy + r) * SS], fill=255)
    elif kind == "ellipse":
        cx, cy = s["cx"] * W, s["cy"] * H
        rx, ry = s["rx"] * H, s["ry"] * H
        d.ellipse([(cx - rx) * SS, (cy - ry) * SS, (cx + rx) * SS, (cy + ry) * SS], fill=255)
    elif kind == "rect":
        x, y = s["x"] * W, s["y"] * H
        w, h = s["w"] * H, s["h"] * H
        d.rectangle([x * SS, y * SS, (x + w) * SS, (y + h) * SS], fill=255)
    elif kind == "roundrect":
        x, y = s["x"] * W, s["y"] * H
        w, h = s["w"] * H, s["h"] * H
        d.polygon(_rrect_points(x * SS, y * SS, (x + w) * SS, (y + h) * SS,
                                 _corner_radii(s, H)), fill=255)
    else:
        raise ValueError("clip 不认识的形状类型: %s" % kind)
    return np.asarray(layer.resize((W, H), Image.BOX), dtype=np.float32) / 255.0


def op_clip(W, H, p, t=0.0):
    """任意形状裁切：把照片（或纯色）裁成指定形状。

    shape  写一个形状；shapes 写多个形状（多个形状取并集）
    src    照片路径；不给就用 color 纯色
    box    照片放进哪个框（比例 [x0,y0,x1,y1]，默认整幅画）
    fit    cover 铺满框（默认）/ contain 整张放进框
    pan    照片在框里的偏移 {"x":..,"y":..}，可用 tween 做游移
    stops  给了就按灰度做渐变映射（统一色相）
    feather 边缘羽化半径（相对画高，默认 0 = 硬边）
    invert  true 时保留形状外面、裁掉里面
    """
    shapes = p.get("shapes") or ([p["shape"]] if "shape" in p else [])
    if not shapes:
        raise ValueError("clip 需要 shape 或 shapes")
    m = None
    for s in shapes:
        k = _shape_mask(W, H, s, t)
        m = k if m is None else np.maximum(m, k)
    if p.get("feather", 0) > 0:
        m = np.asarray(Image.fromarray((m * 255).astype(np.uint8))
                       .filter(ImageFilter.GaussianBlur(p["feather"] * H)), np.float32) / 255.0
    if p.get("invert"):
        m = 1.0 - m
    rgb, a = _content(p, W, H, p.get("box", [0.0, 0.0, 1.0, 1.0]))
    return np.dstack([rgb, m * a * p.get("alpha", 1.0)]).astype(np.float32)


# ---------- 3 字里塞图 ----------

def op_glyph_fill(W, H, p, t=0.0):
    """字里塞图：字形当窗口，照片填在字里，字腔（O、R 的内圈）保持底色。

    text / font / size / x / y / tracking  写法和 text 算子一样
    src    照片路径；不给就用 color 纯色（那就等于普通文字）
    box    照片放进哪个框（默认自动取字形的实际占位范围）
    fit    cover 铺满字框（默认）/ contain 整张放进字框
    pan    照片在字内的偏移 {"x":..,"y":..}，可用 tween 做「照片在字内游移」
    stops  给了就按灰度做渐变映射（把照片统一成单一色相）
    """
    m = _text_mask(W, H, p)
    ys, xs = np.nonzero(m > 0.02)
    if len(xs) == 0:
        return np.zeros((H, W, 4), np.float32)
    box = p.get("box") or [xs.min() / W, ys.min() / H, (xs.max() + 1) / W, (ys.max() + 1) / H]
    rgb, a = _content(p, W, H, box)
    return np.dstack([rgb, m * a * p.get("alpha", 1.0)]).astype(np.float32)

# ---------- 4 纸底渐变 + 纸纹 ----------

def op_paper(W, H, p, t=0.0):
    """纸底渐变＋纸纹：整幅铺一层低频渐变，再压一层纤维细纹（视频5 的招牌底）。

    stops  渐变停靠点 [[0,"#RRGGBB"],[1,"#RRGGBB"]]，按位置从小到大
    dir    渐变方向（度）：0=从左到右，90=从上到下（默认）
    grain  纸纹强度（0–1，默认 0.06；0 就是纯渐变）
    fiber  纤维尺度（相对画高，默认 0.02；越大纹越粗）
    seed   随机种子（同种子必出同一张纸）
    alpha  整层不透明度（默认 1）
    """
    stops = p.get("stops") or [[0.0, p.get("color0", "#F2EDE4")],
                               [1.0, p.get("color1", "#E4DCCE")]]
    xs = np.array([s[0] for s in stops], np.float32)
    cs = np.array([hex2rgb(s[1]) for s in stops], np.float32)
    ang = math.radians(p.get("dir", 90.0))
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    u = (xx / max(W - 1, 1)) * math.cos(ang) + (yy / max(H - 1, 1)) * math.sin(ang)
    u = np.clip((u - u.min()) / max(float(u.max() - u.min()), 1e-6), 0, 1)
    rgb = np.stack([np.interp(u, xs, cs[:, c]) for c in range(3)], axis=2).astype(np.float32)
    g = float(p.get("grain", 0.06))
    if g > 0:
        rng = np.random.default_rng(int(p.get("seed", 0)))
        fib = max(float(p.get("fiber", 0.02)), 1e-3)
        sw, sh = max(2, int(W * fib * 8)), max(2, int(H * fib * 8))
        n = rng.random((sh, sw)).astype(np.float32)
        im = Image.fromarray((n * 255).astype(np.uint8)).resize((W, H), Image.BICUBIC)
        n = np.asarray(im, np.float32) / 255.0
        rgb = rgb * (1.0 - g * (1.0 - n))[..., None]
    a = np.full((H, W), p.get("alpha", 1.0), np.float32)
    return np.dstack([np.clip(rgb, 0, 1), a]).astype(np.float32)
