# -*- coding: utf-8 -*-
"""最小出片脚本：只用 Python 标准库 + ffmpeg，不用 PIL / numpy / 代码库。

存在理由：代码库 animate.py 能把配方完整渲出来，但它依赖 PIL + numpy + pc 包
（那条路见技术-动效视频.md 第 2 节）；换一台只装了 Python 和 ffmpeg 的机器就跑不了。
这个脚本证明「不装那两个库也能出片」，代价是只覆盖一小撮手法：

  覆盖：grid / rect / frame / line / line_group / axis / ring / circle
        t_in 硬切上屏（到点出现，不到不画）
  不覆盖：文字（要字体与字宽，纯标准库做不了）、照片与裁切、
          圆角（画成直角矩形）、混合模式、透明度、缓动 tween、纹理与滤镜
  分辨率：默认按 --scale 0.5 降半渲（纯 Python 逐像素，满 1920×1080 太慢）

用法：
  python motion_min.py <配方.json> <输出.mp4> [--scale 0.5] [--fps 10] [--duration 秒] [--ffmpeg 路径]
ffmpeg 查找顺序：--ffmpeg > 环境变量 PC_FFMPEG > PATH 里的 ffmpeg。
"""
import argparse
import json
import math
import os
import shutil
import subprocess
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

COVERED = ("grid", "rect", "frame", "line", "line_group", "axis", "ring", "circle")


def find_ffmpeg(explicit=None):
    if explicit:
        if not os.path.isfile(explicit):
            raise SystemExit("--ffmpeg 指向的文件不存在：%s" % explicit)
        return explicit
    env = os.environ.get("PC_FFMPEG")
    if env:
        if not os.path.isfile(env):
            raise SystemExit("PC_FFMPEG 指向的文件不存在：%s" % env)
        return env
    w = shutil.which("ffmpeg")
    if w:
        return w
    raise SystemExit("找不到 ffmpeg：用 --ffmpeg 指定，或设 PC_FFMPEG，或把它加进 PATH。")


def rgb(h):
    s = str(h).lstrip("#")
    return bytes((int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)))


class Frame(object):
    """一张 RGB24 画布。只提供本脚本要用的三个原语，别的都不做。"""

    def __init__(self, w, h, bg):
        self.w, self.h = w, h
        self.buf = bytearray(rgb(bg) * (w * h))

    def rect(self, x0, y0, x1, y1, c):
        x0 = max(0, int(round(x0))); x1 = min(self.w, int(round(x1)))
        y0 = max(0, int(round(y0))); y1 = min(self.h, int(round(y1)))
        if x1 <= x0:
            return
        row = c * (x1 - x0)
        for y in range(y0, y1):
            off = (y * self.w + x0) * 3
            self.buf[off:off + len(row)] = row

    def line(self, x0, y0, x1, y1, w, c):
        """粗线：沿线每 0.5 像素盖一个方块。线宽只取整，够用。"""
        s = max(1, int(round(w)))
        half = s / 2.0
        L = math.hypot(x1 - x0, y1 - y0)
        n = max(2, int(L * 2))
        for i in range(n + 1):
            t = i / float(n)
            x = x0 + (x1 - x0) * t
            y = y0 + (y1 - y0) * t
            self.rect(x - half, y - half, x + half, y + half, c)

    def ring(self, cx, cy, r, w, c):
        """圆环：只在半径附近那一圈里逐点判，不扫全画布。"""
        half = max(0.5, w / 2.0)
        y0 = max(0, int(cy - r - half - 1)); y1 = min(self.h, int(cy + r + half + 2))
        x0 = max(0, int(cx - r - half - 1)); x1 = min(self.w, int(cx + r + half + 2))
        r2 = r
        for y in range(y0, y1):
            dy = y + 0.5 - cy
            for x in range(x0, x1):
                dx = x + 0.5 - cx
                if abs(math.hypot(dx, dy) - r2) <= half:
                    o = (y * self.w + x) * 3
                    self.buf[o:o + 3] = c


def draw_layer(fr, layer, W, H, t):
    """把一个图层画到帧上。返回 (画了?, 说明)。"""
    op = layer.get("op")
    p = layer.get("params", {})
    if float(layer.get("t_in", 0.0)) > t:
        return False, "还没到 t_in"
    if op not in COVERED:
        return False, "不覆盖这个算子"
    c = rgb(p.get("color", "#FFFFFF"))
    if op == "grid":
        x, y, cw, ch = p["x"] * W, p["y"] * H, p["cw"] * H, p["ch"] * H
        cols, rows = int(p["cols"]), int(p["rows"])
        sw = max(0.6, float(p.get("stroke", 0.001)) * H)
        for i in range(cols + 1):
            fr.line(x + i * cw, y, x + i * cw, y + rows * ch, sw, c)
        for j in range(rows + 1):
            fr.line(x, y + j * ch, x + cols * cw, y + j * ch, sw, c)
    elif op == "rect":
        x, y, w, h = p["x"] * W, p["y"] * H, p["w"] * H, p["h"] * H
        if "outline" in p:
            sw = max(0.8, float(p["outline"]["w"]) * H)
            oc = rgb(p["outline"]["color"])
            fr.line(x, y, x + w, y, sw, oc); fr.line(x + w, y, x + w, y + h, sw, oc)
            fr.line(x + w, y + h, x, y + h, sw, oc); fr.line(x, y + h, x, y, sw, oc)
        else:
            fr.rect(x, y, x + w, y + h, c)
    elif op == "frame":
        x, y, w, h = p["x"] * W, p["y"] * H, p["w"] * H, p["h"] * H
        sw = max(0.8, float(p.get("stroke", 0.0015)) * H)
        fr.line(x, y, x + w, y, sw, c); fr.line(x + w, y, x + w, y + h, sw, c)
        fr.line(x + w, y + h, x, y + h, sw, c); fr.line(x, y + h, x, y, sw, c)
    elif op == "line":
        fr.line(p["x0"] * W, p["y0"] * H, p["x1"] * W, p["y1"] * H,
                max(0.8, float(p.get("w", 0.0015)) * H), c)
    elif op == "line_group":
        ang = math.radians(float(p["angle"]))
        ux, uy = math.cos(ang), math.sin(ang)
        L = max(W, H) * 3.0
        ws = p.get("widths", [0.0015] * len(p["x_top"]))
        for i, xt in enumerate(p["x_top"]):
            fr.line(xt * W, 0.0, xt * W + ux * L, uy * L, max(0.8, float(ws[i]) * H), c)
    elif op == "axis":
        fr.line(p["x"] * W, p.get("y0", 0.0) * H, p["x"] * W, p.get("y1", 1.0) * H,
                max(0.8, float(p.get("w", 0.0015)) * H), c)
    elif op == "ring":
        fr.ring(p["cx"] * W, p["cy"] * H, p["r"] * H,
                max(0.8, float(p.get("w", 0.002)) * H), c)
    elif op == "circle":
        if "outline" in p:
            fr.ring(p["cx"] * W, p["cy"] * H, p["r"] * H,
                    max(0.8, float(p["outline"]["w"]) * H), rgb(p["outline"]["color"]))
        else:
            fr.ring(p["cx"] * W, p["cy"] * H, p["r"] * H, p["r"] * H, c)  # 实心圆：整盘填
    return True, "画了"


def main():
    ap = argparse.ArgumentParser(description="最小出片：Python 标准库 + ffmpeg")
    ap.add_argument("recipe")
    ap.add_argument("out")
    ap.add_argument("--scale", type=float, default=0.5, help="分辨率倍数（默认 0.5）")
    ap.add_argument("--fps", type=int, default=None)
    ap.add_argument("--duration", type=float, default=None,
                    help="时长（秒）；不给就用配方的 timeline.duration，配方没写就是 5.0（与 animate.py 一致）")
    ap.add_argument("--ffmpeg", default=None)
    a = ap.parse_args()

    with open(a.recipe, encoding="utf-8") as f:
        recipe = json.load(f)
    W0, H0 = int(recipe["canvas"]["w"]), int(recipe["canvas"]["h"])
    tl = recipe.get("timeline", {})
    # 默认值与代码库 animate.py 保持一致（24fps／5.0 秒），否则配方没写时间轴时两条片时长不同，没法逐时刻比
    fps = a.fps or int(tl.get("fps", 24))
    dur = float(a.duration if a.duration is not None else tl.get("duration", 5.0))
    W, H = int(round(W0 * a.scale)), int(round(H0 * a.scale))
    ff = find_ffmpeg(a.ffmpeg)

    skipped = {}
    for layer in recipe.get("layers", []):
        if layer.get("op") not in COVERED:
            skipped.setdefault(layer.get("op"), []).append(layer.get("name", ""))

    n = int(round(dur * fps))
    cmd = [ff, "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", "%dx%d" % (W, H), "-r", str(fps), "-i", "-",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", a.out]
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i in range(n):
        t = i / float(fps)
        fr = Frame(W, H, (recipe.get("palette") or {}).get("bg", "#000000"))
        for layer in recipe.get("layers", []):
            draw_layer(fr, layer, W, H, t)
        proc.stdin.write(bytes(fr.buf))
        print("第 %d/%d 帧" % (i + 1, n), end="\r", flush=True)
    proc.stdin.close()
    proc.wait()
    print("")
    print("已输出 %s  %dx%d  %d 帧  %d fps  %.2f 秒" % (a.out, W, H, n, fps, n / float(fps)))
    print("覆盖率：本脚本只画 %s；t_in 到点硬切，不插值。" % "／".join(COVERED))
    for op, names in skipped.items():
        print("  没画 %s：%s" % (op, "、".join(names)))


if __name__ == "__main__":
    main()
