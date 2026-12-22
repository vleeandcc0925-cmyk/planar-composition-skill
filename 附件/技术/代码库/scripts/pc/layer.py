# -*- coding: utf-8 -*-
"""图层渲染：算子 -> 纹理 -> 显现 -> 漂移 -> 混合。"""
import copy
import os
import numpy as np
from PIL import Image
from .core import ease
from . import ops_geom, texture

try:
    from . import ops_image
except ImportError:          # 图像算子还没装进来时也能跑纯几何配方
    ops_image = None

try:
    from . import ops_extra      # 2026-12-14 追加登记：roundrect / clip / glyph_fill
                                 # 和 ops_image 一样可选：删掉这个文件，纯几何配方仍能跑
except ImportError:
    ops_extra = None

OPS = {}
for _mod in (ops_geom, ops_image, ops_extra):
    if _mod is None:
        continue
    for _k in dir(_mod):
        if _k.startswith("op_"):
            OPS[_k[3:]] = getattr(_mod, _k)

TIME_AWARE = {"dot_chain"}   # 这些算子自己就知道时间怎么变


def resolve_params(layer, t=0.0):
    """按 tween 把参数插值到当前时刻。tween 的 param 可以写 "a.b" 这种嵌套路径。"""
    p = copy.deepcopy(layer.get("params", {}))
    for tw in layer.get("tween", []):
        u = ease(tw.get("ease", "inout"), (t - tw["t0"]) / max(tw["t1"] - tw["t0"], 1e-6))
        cur = p
        keys = tw["param"].split(".")
        for k in keys[:-1]:
            cur = cur.setdefault(k, {})
        cur[keys[-1]] = tw["from"] + (tw["to"] - tw["from"]) * u
    return p


def shift_rgba(rgba, dx, dy):
    """亚像素平移（拖动慢的时候不会一格一格跳）。"""
    if abs(dx) < 1e-3 and abs(dy) < 1e-3:
        return rgba
    im = Image.fromarray((np.clip(rgba, 0, 1) * 255).astype(np.uint8), "RGBA")
    im = im.transform(im.size, Image.AFFINE, (1, 0, -dx, 0, 1, -dy), resample=Image.BICUBIC)
    return np.asarray(im, dtype=np.float32) / 255.0


def reveal_alpha(layer, W, H, t):
    """显现：fade 淡入；wipe 从 from 指定的一侧长出来。"""
    rv = layer.get("reveal")
    if not rv:
        return 1.0
    u = (t - layer.get("t_in", 0.0)) / max(rv.get("dur", 0.5), 1e-6)
    k = ease(rv.get("ease", "out"), u)
    if rv.get("mode", "fade") == "fade":
        return k
    soft = max(rv.get("soft", 0.08), 1e-4)
    frm = rv.get("from", "bottom")
    if frm in ("bottom", "top"):
        pos = np.arange(H, dtype=np.float32)[:, None] / H
    else:
        pos = np.arange(W, dtype=np.float32)[None, :] / W
    if frm in ("bottom", "left"):
        return np.clip((pos - (1 - k)) / soft, 0, 1)
    return np.clip((k - pos) / soft, 0, 1)


def mirror_x(rgba, center=0.5):
    """以 center（画宽比例）为轴左右镜像：右半边用左半边翻转过来盖住。"""
    H, W = rgba.shape[:2]
    c = max(1, min(W - 1, int(center * W)))
    out = rgba.copy()
    left = rgba[:, :c]
    out[:, c:c + left.shape[1]] = left[:, ::-1]
    return out


def resolve_paths(recipe, recipe_path):
    """把图层里的相对图片路径改成绝对路径（相对配方文件所在文件夹）。

    配方顶层写了 "allow_degrade": true 时，给每一层打上 allow_degrade，
    这样这一版没有的算子/纹理/效果会被跳过而不是报错；跳过的清单进 --report 第 6 项。
    """
    base = os.path.dirname(os.path.abspath(recipe_path))
    for layer in recipe.get("layers", []):
        src = layer.get("params", {}).get("src")
        if src and not os.path.isabs(src):
            layer["params"]["src"] = os.path.normpath(os.path.join(base, src))
        if recipe.get("allow_degrade"):
            layer.setdefault("allow_degrade", True)
    return recipe


def render_layer(canvas, layer, W, H, t=0.0, cache=None, *, offset=(0, 0), layer_index=None):
    """渲染一个图层并叠到画布上。不随时间变化的图层只算一次，结果放进 cache。"""
    opname = layer["op"]
    if opname not in OPS:
        # 只有配方写了 allow_degrade 才允许「降级跳过」；默认仍然报错，避免静默丢层。
        # 哪些层被跳过，由 measure.degrade_list 写进 --report 第 6 项。
        if not layer.get("allow_degrade"):
            raise ValueError("未知算子: %s" % opname)
        return
    # 算子本身不随时间变的话，只算一次；显现和漂移每帧再叠（很便宜）
    op_static = (not layer.get("tween")) and (opname not in TIME_AWARE)
    key = (layer_index, layer.get("name", opname), opname)
    if op_static and cache is not None and key in cache:
        rgba = cache[key]
    else:
        try:
            rgba = OPS[opname](W, H, resolve_params(layer, t), t)
        except OSError:
            # 典型情况：字体角色在本机找不到、素材文件缺失。
            # 只有 allow_degrade 时才允许跳过这一层（跳过的清单进 --report 第 6 项）。
            if not layer.get("allow_degrade"):
                raise
            return
        if "texture" in layer:
            try:
                rgba = texture.apply(rgba, layer["texture"], W, H, seed=int(layer.get("seed", 0)))
            except ValueError:
                if not layer.get("allow_degrade"):
                    raise
        if layer.get("fx"):
            from . import fx as _fx        # 图层级效果：通道错位／反相／曝光
            try:
                rgba = _fx.apply(rgba, layer["fx"])
            except ValueError:
                if not layer.get("allow_degrade"):
                    raise
        if op_static and cache is not None:
            cache[key] = rgba
    if layer.get("mirror"):
        rgba = mirror_x(rgba, layer["mirror"].get("center", 0.5))
    if layer.get("reveal"):
        a = reveal_alpha(layer, W, H, t)
        rgba = rgba.copy()
        rgba[..., 3] *= a
    if offset != (0, 0) or layer.get("drift"):
        dr = layer.get("drift") or {}
        rgba = shift_rgba(rgba, offset[0] + dr.get("vx", 0.0) * W * t,
                          offset[1] + dr.get("vy", 0.0) * H * t)
    canvas.blend(rgba, layer.get("blend", "normal"), layer.get("opacity", 1.0))
