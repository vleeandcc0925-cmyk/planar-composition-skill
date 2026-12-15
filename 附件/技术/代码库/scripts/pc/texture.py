# -*- coding: utf-8 -*-
"""纹理：颗粒、半调网点、扫描线。纹理只作用在图层自己的范围内（相当于剪辑蒙版）。"""
import math
import numpy as np
from PIL import Image


def grain(W, H, seed, amount=0.2, scale=1.0):
    """颗粒：返回 (H,W) 的系数，范围 1-amount 到 1，乘到图层上。"""
    rng = np.random.default_rng(seed)
    n = rng.random((H, W)).astype(np.float32)
    if scale > 1:
        n = np.asarray(Image.fromarray((n * 255).astype(np.uint8))
                       .resize((max(2, int(W / scale)), max(2, int(H / scale))), Image.BILINEAR)
                       .resize((W, H), Image.BILINEAR), dtype=np.float32) / 255.0
    return 1.0 - amount * (1.0 - n)


def halftone(lum, cell=8, angle=45.0, contrast=1.0):
    """半调网点：越暗的地方网点越大。返回 (H,W) 的 0–1 掩膜，1 表示有墨点。"""
    H, W = lum.shape
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    a = math.radians(angle)
    u = (xx * math.cos(a) + yy * math.sin(a)) / cell
    v = (-xx * math.sin(a) + yy * math.cos(a)) / cell
    du = u - np.floor(u) - 0.5
    dv = v - np.floor(v) - 0.5
    dist = np.sqrt(du * du + dv * dv)
    r = np.clip((1.0 - lum) * 0.72 * contrast, 0, 0.72)
    return np.clip((r - dist) / 0.08 + 0.5, 0, 1)


def apply(rgba, spec, W, H, seed=0):
    """把纹理加到图层上，返回新的 (H,W,4) 数组。"""
    kind = spec.get("kind")
    rgb = rgba[..., :3]
    if kind == "grain":
        g = grain(W, H, seed + int(spec.get("seed", 0)), spec.get("amount", 0.2), spec.get("scale", 1.0))
        rgb = rgb * g[..., None]
    elif kind == "halftone":
        m = halftone(rgb.mean(2), spec.get("cell", 8), spec.get("angle", 45.0), spec.get("contrast", 1.0))
        rgb = rgb * (1 - spec.get("amount", 0.6) * m)[..., None]   # 有墨点的地方压暗
    elif kind == "scanlines":
        per = max(2, int(spec.get("period", 3)))
        rows = ((np.arange(H) // per) % 2).astype(np.float32)
        rgb = rgb * (1 - spec.get("amount", 0.3) * rows)[:, None, None]
    else:
        raise ValueError("未知纹理: %s" % kind)
    return np.dstack([rgb, rgba[..., 3]]).astype(np.float32)
