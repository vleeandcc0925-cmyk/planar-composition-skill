# -*- coding: utf-8 -*-
"""核心：画布、颜色、坐标换算、缓动、混合模式。

所有位置和尺寸都用「画宽/画高比例」书写，这样换画布尺寸不用改参数。
"""
import numpy as np

SS = 2  # 抗锯齿超采样倍数：先画 2 倍大，再缩回来


def hex2rgb(s):
    """'#RRGGBB' -> (r, g, b)，每个分量 0–1。"""
    s = s.lstrip("#")
    return tuple(int(s[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def px(W, H, x, y):
    """比例坐标 -> 像素坐标。"""
    return (x * W, y * H)


def clamp01(u):
    return max(0.0, min(1.0, float(u)))


def ease(name, u):
    """缓动：linear 匀速 / in 慢起 / out 慢停 / inout 两头慢。u 会被夹到 0–1。"""
    u = clamp01(u)
    if name == "linear":
        return u
    if name == "in":
        return u * u
    if name == "out":
        return 1 - (1 - u) ** 2
    if name == "inout":
        return 2 * u * u if u < 0.5 else 1 - (-2 * u + 2) ** 2 / 2
    raise ValueError("未知缓动: %s" % name)


def _blend(src, dst, mode):
    """按混合模式把源色叠到目标色上（都是 0–1 的浮点数组）。"""
    if mode == "normal":
        return src
    if mode == "multiply":
        return src * dst
    if mode == "screen":
        return 1.0 - (1.0 - src) * (1.0 - dst)
    if mode == "overlay":
        return np.where(dst < 0.5, 2 * src * dst, 1 - 2 * (1 - src) * (1 - dst))
    if mode == "divide":
        return np.clip(dst / np.maximum(src, 1e-4), 0, 1)
    if mode == "color_burn":
        return np.clip(1 - (1 - dst) / np.maximum(src, 1e-4), 0, 1)
    if mode == "linear_burn":
        return np.clip(dst + src - 1, 0, 1)
    if mode == "vivid_light":
        return np.clip(np.where(src <= 0.5,
                                dst / np.maximum(2 * (1 - src), 1e-4),
                                1 - (1 - dst) / np.maximum(2 * src, 1e-4)), 0, 1)
    if mode == "hard_mix":
        return (src + dst >= 1.0).astype(np.float32)
    raise ValueError("未知混合模式: %s" % mode)


BLEND = ["normal", "multiply", "screen", "overlay", "divide", "color_burn",
         "vivid_light", "hard_mix", "linear_burn", "dissolve"]


class Canvas:
    """一张浮点画布。img 的形状是 (高, 宽, 3)，取值 0–1。"""

    def __init__(self, w, h, bg="#000000", seed=0):
        self.w, self.h = int(w), int(h)
        self.img = np.zeros((self.h, self.w, 3), np.float32)
        self.img[:] = np.array(hex2rgb(bg), np.float32)
        self.rng = np.random.default_rng(seed)

    def blend(self, rgba, mode="normal", opacity=1.0):
        """把一张带透明度的图层叠上来。rgba 形状 (高, 宽, 4)，取值 0–1。"""
        a = rgba[..., 3:4] * opacity
        src = rgba[..., :3]
        if mode == "dissolve":
            keep = (self.rng.random(a.shape) < a).astype(np.float32)
            self.img = np.where(keep > 0, src, self.img)
            return
        out = _blend(src, self.img, mode)
        self.img = ((1 - a) * self.img + a * out).astype(np.float32)

    def to_uint8(self):
        return (np.clip(self.img, 0, 1) * 255 + 0.5).astype(np.uint8)
