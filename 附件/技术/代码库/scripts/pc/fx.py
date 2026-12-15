# -*- coding: utf-8 -*-
"""画面级效果：通道错位、整幅反相、曝光推移。

为什么单独一个文件：这三个是「整幅画面」的效果，不是画形状的算子，
所以不进 OPS、不算进算子数。用法有两种，写法一样：
  图层字段  {"op": "...", "fx": {"channel_shift": {"dx": 0.003}}}
  配方整幅  {"fx": {"channel_shift": {"dx": 0.003, "bx": -0.003}}}
比例一律相对画宽（dx/gx/bx）或画高（dy/gy/by），换画幅不用改数。

只用 numpy，没有新依赖；同输入必出同样结果。
"""
import numpy as np

SUPPORTED = ("channel_shift", "invert", "exposure")


def _shift_plane(plane, dx, dy, wrap=False):
    """把一个通道按像素平移。wrap=True 环绕，False 夹到边上（默认，不出现黑边）。"""
    h, w = plane.shape
    ox, oy = int(round(dx)), int(round(dy))
    if ox == 0 and oy == 0:
        return plane
    ys = np.arange(h)[:, None] - oy
    xs = np.arange(w)[None, :] - ox
    if wrap:
        ys = ys % h
        xs = xs % w
    else:
        ys = np.clip(ys, 0, h - 1)
        xs = np.clip(xs, 0, w - 1)
    return plane[ys, xs]


def channel_shift(img, spec):
    """通道错位：R / G / B 各挪一点，边缘出现彩色错位（视频5 的招牌质感）。

    dx / dy  红通道位移（画宽／画高比例）
    gx / gy  绿通道位移
    bx / by  蓝通道位移
    wrap     true 时环绕取样，默认 false（夹边）
    """
    h, w = img.shape[:2]
    wrap = bool(spec.get("wrap", False))
    planes = [img[..., 0].copy(), img[..., 1].copy(), img[..., 2].copy()]
    for i, (kx, ky) in enumerate((("dx", "dy"), ("gx", "gy"), ("bx", "by"))):
        dx = float(spec.get(kx, 0.0)) * w
        dy = float(spec.get(ky, 0.0)) * h
        if dx or dy:
            planes[i] = _shift_plane(planes[i], dx, dy, wrap)
    if len(img.shape) == 3 and img.shape[2] > 3:
        planes.append(img[..., 3])
    return np.dstack(planes).astype(np.float32)


def invert(img, spec):
    """整幅反相（只反 RGB，不动 alpha）。"""
    if len(img.shape) == 3 and img.shape[2] > 3:
        return np.dstack([1.0 - img[..., :3], img[..., 3]]).astype(np.float32)
    return (1.0 - img).astype(np.float32)


def exposure(img, spec):
    """曝光推移：ev 是档数，+1 等于亮一倍。"""
    ev = float(spec.get("ev", 0.0) if isinstance(spec, dict) else spec)
    g = 2.0 ** ev
    if len(img.shape) == 3 and img.shape[2] > 3:
        return np.dstack([np.clip(img[..., :3] * g, 0, 1), img[..., 3]]).astype(np.float32)
    return np.clip(img * g, 0, 1).astype(np.float32)


def apply(img, spec):
    """按固定顺序套用效果（顺序固定是为了同输入必出同样结果）。"""
    if not spec:
        return img
    for name in SUPPORTED:
        if name in spec:
            img = {"channel_shift": channel_shift, "invert": invert,
                   "exposure": exposure}[name](img, spec[name] if isinstance(spec[name], dict) else {"ev": spec[name]})
    unknown = [k for k in spec if k not in SUPPORTED]
    if unknown:
        raise ValueError("未知效果: %s（可用：%s）" % ("、".join(unknown), "、".join(SUPPORTED)))
    return img
