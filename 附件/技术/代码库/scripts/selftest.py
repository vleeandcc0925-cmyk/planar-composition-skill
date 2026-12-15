# -*- coding: utf-8 -*-
"""自检：直接运行即可，python selftest.py"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np
from pc.core import Canvas, hex2rgb, px, ease
from pc.layer import OPS, resolve_params, reveal_alpha

# 1 混合模式
c = Canvas(10, 10, "#000000")
c.blend(np.ones((10, 10, 4), np.float32), "screen")
assert abs(c.img.mean() - 1.0) < 1e-5, "screen 叠白应为白"
c2 = Canvas(10, 10, "#808080")
c2.blend(np.dstack([np.full((10, 10, 3), 0.5, np.float32), np.ones((10, 10, 1), np.float32)]), "multiply")
assert abs(c2.img.mean() - 0.5 * 128 / 255) < 0.01, "multiply 应为两色相乘"

# 2 坐标换算对上树图实测圆心 (1043.4, 549.8)
x, y = px(1920, 987, 0.543, 0.557)
assert abs(x - 1042.6) < 1 and abs(y - 549.8) < 1, (x, y)

# 3 缓动
assert ease("inout", 0.5) == 0.5 and ease("linear", 0.3) == 0.3 and ease("out", 1.0) == 1.0

# 4 主圆几何面积：直径 0.736 画高，画布 1920x987
W, H = 1920, 987
r = 0.368 * H
geo = math.pi * r * r / (W * H) * 100
assert 21.0 < geo < 22.5, geo

# 5 点列：尺寸递减、逐个出现
p = {"path": [[0.45, 0.91], [0.50, 0.70], [0.48, 0.45]], "count": 8,
     "size0": 0.055, "size1": 0.033, "t0": 1.0, "interval": 0.2, "color": "#1A1AFF"}
a0 = OPS["dot_chain"](W, H, p, 1.05)
a1 = OPS["dot_chain"](W, H, p, 3.0)
n0 = int((a0[..., 3] > 0.5).sum())
n1 = int((a1[..., 3] > 0.5).sum())
assert 0 < n0 < n1, (n0, n1)

# 6 tween 插值
layer = {"op": "wedge", "params": {"edge": 0.9},
         "tween": [{"param": "edge", "from": 0.9, "to": 0.4, "t0": 2.0, "t1": 11.0, "ease": "linear"}]}
assert abs(resolve_params(layer, 2.0)["edge"] - 0.9) < 1e-6
assert abs(resolve_params(layer, 6.5)["edge"] - 0.65) < 1e-6
assert abs(resolve_params(layer, 99.0)["edge"] - 0.4) < 1e-6

# 7 显现：t_in 之前完全不可见
lv = {"op": "rect", "t_in": 2.0, "reveal": {"mode": "fade", "dur": 1.0}}
assert reveal_alpha(lv, 100, 100, 1.9) == 0.0
assert reveal_alpha(lv, 100, 100, 3.5) == 1.0

# 8 算子齐全
need = ["rect", "poly", "circle", "ring", "arch", "ellipse", "line", "line_group", "axis", "frame", "grid",
        "radial", "node", "dot_chain", "star4", "bird", "tree", "blocks", "smudge", "text", "wedge", "image"]
missing = [k for k in need if k not in OPS]
assert not missing, missing

# 9 强调色尺子：相对容差 = 距离 × k，报数基准宽 480
from pc import measure
assert measure.WIDTH == 480, measure.WIDTH
assert abs(measure.K - 0.35) < 1e-12, measure.K
_acc, _bg = measure.hex2rgb("#1A1AFF"), measure.hex2rgb("#000000")
_m = measure.accent_measure(np.zeros((4, 4, 3), np.float64), _acc, _bg)
assert abs(_m["tol_rgb"] - measure.rgb_dist(_acc, _bg) * 0.35) < 1e-9, _m["tol_rgb"]

# 10 换画幅守卫：登记的是竖版，拿横版去量必须判失败
ok_bad, msg_bad = measure.aspect_guard({"canvas": {"w": 1920, "h": 1080},
                                        "accent_ref": {"w": 1080, "h": 1920, "area": 5.38}})
assert ok_bad is False, msg_bad
ok_ok, msg_ok = measure.aspect_guard({"canvas": {"w": 1080, "h": 1920},
                                      "accent_ref": {"w": 540, "h": 960, "area": 5.38}})
assert ok_ok is True, msg_ok          # 同宽高比、只是尺寸变小：面积百分比不变，可以沿用

# 11 通道错位：位移为 0 时画面逐像素不变；反相两次回到原样
from pc import fx
_r = np.random.default_rng(0).random((16, 24, 3)).astype(np.float32)
assert np.allclose(fx.apply(_r, {"channel_shift": {"dx": 0.0}}), _r)
assert np.allclose(fx.apply(fx.apply(_r, {"invert": {}}), {"invert": {}}), _r, atol=1e-6)
assert not np.allclose(fx.apply(_r, {"channel_shift": {"dx": 0.05}}), _r)

# 12 新零件登记：纸底渐变算子在，图层效果表里有通道错位
assert "paper" in OPS, "paper 没登记进算子表"
assert "channel_shift" in fx.SUPPORTED

# 13 字体角色化：角色能解析到本机字体（没设环境变量时解析结果和改造前一样）
from pc import ops_geom
assert ops_geom.font_path("hei") and ops_geom.font_found("hei"), "字体角色解析异常"

print("自检通过：混合模式、坐标换算、缓动、主圆面积 %.1f%%、点列、tween、显现、%d 个算子、"
      "相对容差 k=%.2f@%d 宽、换画幅守卫、通道错位/纸底" % (geo, len(OPS), measure.K, measure.WIDTH))
