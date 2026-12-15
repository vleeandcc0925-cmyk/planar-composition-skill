# -*- coding: utf-8 -*-
"""图像算子：读图 -> 定位缩放 -> 抠图 -> 渐变映射 -> 描边 -> 外发光。

对应教程里的手工步骤：
  抠图（阈值/保留暗部）= 教程1「添加素材图，调整-阈值」
  渐变映射            = 教程2「渐变映射（统一更改颜色）」
  描边                = 教程1「导入ps，双击图层添加效果-描边」
  外发光              = 教程1「复制图层填充黑色-羽化」
"""
import os
import numpy as np
from PIL import Image, ImageFilter
from .core import hex2rgb


def _load_fit(src, W, H, p):
    """读图并等比缩放进 box 区域（比例坐标 [x0,y0,x1,y1]），居中摆放。
    返回 (画布, 图片实际占的区域掩膜)。掩膜用来告诉后面的抠图：框外是空白，不算主体。"""
    im = Image.open(src).convert("RGBA")
    box = p.get("box", [0.0, 0.0, 1.0, 1.0])
    tw = max(2, int((box[2] - box[0]) * W))
    th = max(2, int((box[3] - box[1]) * H))
    im.thumbnail((tw, th), Image.LANCZOS)
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ox = int(box[0] * W + (tw - im.width) / 2)
    oy = int(box[1] * H + (th - im.height) / 2)
    canvas.paste(im, (ox, oy))
    mask = np.zeros((H, W), np.float32)
    mask[max(0, oy):oy + im.height, max(0, ox):ox + im.width] = 1.0
    return canvas, mask


def gradient_map(gray, stops):
    """灰度 -> 颜色。stops 写成 [[位置0-1, "#RRGGBB"], ...]，按位置从小到大。"""
    xs = np.array([s[0] for s in stops], np.float32)
    cs = np.array([hex2rgb(s[1]) for s in stops], np.float32)
    out = np.zeros(gray.shape + (3,), np.float32)
    for c in range(3):
        out[..., c] = np.interp(gray, xs, cs[:, c])
    return out


def op_image(W, H, p, t=0.0):
    src, inside = _load_fit(p["src"], W, H, p)
    g = np.asarray(src.convert("L"), np.float32) / 255.0
    mode = p.get("cutout", "alpha")
    if mode == "threshold":
        m = (g < p.get("level", 0.5)).astype(np.float32)
    elif mode == "luma_dark":
        m = np.clip((p.get("level", 0.5) - g) / 0.15, 0, 1)
    else:
        m = np.asarray(src.split()[3], np.float32) / 255.0
    m = m * inside          # 图片框以外一律不算主体
    if "stops" in p:
        rgb = gradient_map(g, p["stops"])
    else:
        rgb = np.repeat(g[..., None], 3, 2)
    rgba = np.dstack([rgb, m]).astype(np.float32)
    if "outline" in p:
        w = int(p["outline"]["w"])
        if w % 2 == 0:
            w += 1
        dil = np.asarray(Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(w)),
                         np.float32) / 255.0
        edge = np.clip(dil - m, 0, 1)
        oc = np.array(hex2rgb(p["outline"]["color"]), np.float32)
        rgb2 = rgba[..., :3] * (1 - edge[..., None]) + oc * edge[..., None]
        rgba = np.dstack([rgb2, np.maximum(rgba[..., 3], edge)]).astype(np.float32)
    if "glow" in p:
        b = np.asarray(Image.fromarray((m * 255).astype(np.uint8))
                       .filter(ImageFilter.GaussianBlur(p["glow"]["r"])), np.float32) / 255.0
        gc = np.array(hex2rgb(p["glow"]["color"]), np.float32)
        a = rgba[..., 3:4]
        rgb3 = rgba[..., :3] * a + gc * (b[..., None] * (1 - a))
        rgba = np.dstack([rgb3, np.maximum(rgba[..., 3], b * p["glow"].get("amount", 1.0))]).astype(np.float32)
    return rgba
