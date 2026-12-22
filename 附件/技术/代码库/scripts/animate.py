# -*- coding: utf-8 -*-
"""动效渲染：把配方按时间轴逐帧渲染，编码成 MP4。

用法：
  python animate.py <配方.json> <输出.mp4>            渲染整段视频
  python animate.py <配方.json> --preview 1.5,6,11   只渲染几帧预览（存成 PNG）
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PIL import Image
from pc.core import Canvas
from pc.layer import render_layer, resolve_paths
from pc.motion import layers_at
from pc import post

# 常见安装位置（只是省事用，不写死任何一台机器的路径）；真正的兜底是下面的 PATH 查找。
# Windows 上装好 ffmpeg 后一般在 PATH 里，shutil.which 能直接找到，不需要在这里列。
FFMPEG_CANDIDATES = [
    "/opt/homebrew/bin/ffmpeg",   # macOS（Apple Silicon 的 Homebrew）
    "/usr/local/bin/ffmpeg",      # macOS（Intel 的 Homebrew）／部分 Linux
    "/usr/bin/ffmpeg",            # Linux 发行版自带
    "/snap/bin/ffmpeg",           # Ubuntu snap
]


def find_ffmpeg():
    """找 ffmpeg：环境变量 PC_FFMPEG > 常见安装位置 > PATH（Windows／macOS／Linux 通用）。

    换机器时最省事的办法：把 ffmpeg 装进 PATH，或设 PC_FFMPEG 指向它的可执行文件。
    """
    env = os.environ.get("PC_FFMPEG")
    if env:
        if not os.path.isfile(env):
            raise SystemExit("PC_FFMPEG 指向的文件不存在：%s" % env)
        return env
    for c in FFMPEG_CANDIDATES:
        if os.path.isfile(c):
            return c
    w = shutil.which("ffmpeg")
    if w:
        return w
    raise SystemExit("找不到 ffmpeg：设 PC_FFMPEG 指向 ffmpeg 可执行文件，或把它加进 PATH。")


def render_frame(recipe, t, cache):
    W, H = recipe["canvas"]["w"], recipe["canvas"]["h"]
    c = Canvas(W, H, recipe["palette"]["bg"], seed=int(recipe.get("seed", 0)))
    for index, layer, delta in layers_at(recipe, W, H, t):
        render_layer(c, layer, W, H, t, cache, offset=delta, layer_index=index)
    return post.finish(c, recipe, t)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("recipe")
    ap.add_argument("out", nargs="?")
    ap.add_argument("--preview", default="")
    ap.add_argument("--out-dir", default=None)
    ap.add_argument("--report", action="store_true", help="出片前先打印自检 6 项")
    ap.add_argument("--report-t", type=float, default=None, help="报告取哪一刻（默认 still_t）")
    a = ap.parse_args()
    with open(a.recipe, encoding="utf-8") as f:
        recipe = resolve_paths(json.load(f), a.recipe)
    tl = recipe.get("timeline", {})
    fps = int(tl.get("fps", 24))
    dur = float(tl.get("duration", 5.0))
    W, H = recipe["canvas"]["w"], recipe["canvas"]["h"]
    cache = {}

    if a.preview:
        outdir = a.out_dir or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(a.recipe))), "out")
        os.makedirs(outdir, exist_ok=True)
        for ts in a.preview.split(","):
            t = float(ts)
            img = render_frame(recipe, t, cache)
            p = os.path.join(outdir, "预览_%05.2fs.png" % t)
            Image.fromarray(img).save(p)
            print("已输出 %s" % p)
        return

    if a.report:
        from pc import measure
        tr = a.report_t if a.report_t is not None else float(recipe.get("still_t", dur / 2.0))
        lines, ok = measure.build_report(render_frame(recipe, tr, cache), recipe)
        print("")
        print("======= --report（6 项，读数基准宽 %d，取 t=%.2fs）=======" % (measure.WIDTH, tr))
        for ln in lines:
            print(ln)
        print("======================================================")
        if not ok:
            raise SystemExit("断言失败：换画幅必须重算强调色面积（见上面「换画幅」一行）。")

    if not a.out:
        raise SystemExit("要渲染视频请给出输出文件名，例如：animate.py 配方.json 输出.mp4")
    ff = find_ffmpeg()
    n = int(round(dur * fps))
    cmd = [ff, "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", "%dx%d" % (W, H), "-r", str(fps), "-i", "-",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", a.out]
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    t0 = time.time()
    for i in range(n):
        img = render_frame(recipe, i / float(fps), cache)
        proc.stdin.write(img.tobytes())
        if i % 24 == 0:
            print("第 %d/%d 帧  已用 %.1f 秒" % (i, n, time.time() - t0), flush=True)
    proc.stdin.close()
    proc.wait()
    print("已输出 %s  共 %d 帧  用时 %.1f 秒" % (a.out, n, time.time() - t0))


if __name__ == "__main__":
    main()
