# -*- coding: utf-8 -*-
"""后期：全局淡入淡出、全局颗粒、整幅效果、输出成 8 位图。"""
import numpy as np
from .core import ease
from .core import hex2rgb


def fade_factor(tl, t):
    """根据时间轴算出这一帧的整体亮度系数（淡入淡出）。"""
    f = 1.0
    fi = tl.get("fade_in", 0.0)
    fo = tl.get("fade_out", 0.0)
    d = tl.get("duration", 0.0)
    if fi > 0 and t < fi:
        f *= ease("inout", t / fi)
    if fo > 0 and d > 0 and t > d - fo:
        f *= ease("inout", (d - t) / fo)
    return f


def global_grain(img, spec, t=0.0, fps=24):
    """整幅画加一层细颗粒。boil>0 时每隔 boil 帧换一次颗粒，模拟胶片抖动。"""
    if not spec:
        return img
    seed = int(spec.get("seed", 0))
    boil = int(spec.get("boil", 0))
    if boil > 0:
        seed += int(t * fps) // boil
    rng = np.random.default_rng(seed)
    n = rng.normal(0.0, spec.get("amount", 0.04), img.shape[:2]).astype(np.float32)
    return img + n[..., None]


def finish(canvas, recipe, t=0.0):
    tl = recipe.get("timeline", {})
    img = canvas.img * fade_factor(tl, t)
    img = global_grain(img, recipe.get("global_grain"), t, tl.get("fps", 24))
    if recipe.get("fx"):
        from . import fx
        img = fx.apply(img, recipe["fx"])
    return (np.clip(img, 0, 1) * 255 + 0.5).astype(np.uint8)


def accent_area(img_uint8, accent, bg=None, tol=None):
    """强调色占画面的百分比（480 宽基准）。

    默认走**相对容差**：tol = 距离(强调色, 底色) × 0.35（口径只写在 measure.py 里）。
    bg 不给时用画面主色当底色，并把用到的底色写回返回值的第二项。
    给了 tol 就按绝对容差算（旧口径，只用来和旧读数对照，不要拿它判合格）。
    """
    from . import measure
    a = measure.shrink(img_uint8)
    px = a.reshape(-1, 3)
    acc = measure.hex2rgb(accent)
    if bg is None:
        bg_rgb, _src = measure.bg_of({}, a)
    elif isinstance(bg, str):
        bg_rgb = measure.hex2rgb(bg)
    else:
        bg_rgb = np.asarray(bg, np.float64)
    if tol is None:
        tol = measure.rgb_dist(acc, bg_rgb) * measure.K
    d = np.sqrt(((px - acc) ** 2).sum(1))
    return float((d < tol).mean() * 100.0)
