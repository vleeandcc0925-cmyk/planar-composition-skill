# -*- coding: utf-8 -*-
"""静帧合成：python compose.py <配方.json> <输出.png> [--t 秒] [--report]

--t        指定取时间轴上的哪一刻（配方没有时间轴时不需要）
--report  打印自检 6 项（强调色面积／镜像破口／密度梯度／颜色数／文字层级／质感降级清单）
--no-guard 出图但跳过「换画幅必须重算」的断言（默认会断言，失败退出码 1）
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PIL import Image
from pc.core import Canvas
from pc.layer import render_layer, resolve_paths
from pc.motion import layers_at
from pc import post, measure


def render_still(recipe, t=0.0):
    W, H = recipe["canvas"]["w"], recipe["canvas"]["h"]
    c = Canvas(W, H, recipe["palette"]["bg"], seed=int(recipe.get("seed", 0)))
    cache = {}
    for index, layer, delta in layers_at(recipe, W, H, t):
        render_layer(c, layer, W, H, t, cache, offset=delta, layer_index=index)
    return post.finish(c, recipe, t)


def print_report(img, recipe):
    """打印 6 项读数；返回「换画幅守卫」是否通过。"""
    lines, ok = measure.build_report(img, recipe)
    print("")
    print("=============== --report（6 项，读数基准宽 %d）===============" % measure.WIDTH)
    for ln in lines:
        print(ln)
    print("=========================================================")
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("recipe")
    ap.add_argument("out")
    ap.add_argument("--t", type=float, default=None)
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--no-guard", action="store_true")
    a = ap.parse_args()
    with open(a.recipe, encoding="utf-8") as f:
        recipe = resolve_paths(json.load(f), a.recipe)
    tl = recipe.get("timeline", {})
    t = a.t if a.t is not None else float(recipe.get("still_t", 0.0))
    img = render_still(recipe, t)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    Image.fromarray(img).save(a.out)
    print("已输出 %s  %dx%d  t=%.2fs" % (a.out, img.shape[1], img.shape[0], t))
    if a.report:
        ok = print_report(img, recipe)
        if not ok and not a.no_guard:
            print("")
            print("断言失败：换画幅必须重算强调色面积。改完重跑，或加 --no-guard 只出图不判。")
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
