# -*- coding: utf-8 -*-
"""拼帧：按《拼帧表.json》渲染 39 条反例，需要后处理的在这里做。

用法（在 附件/示例/反例 目录下）：
    set PC_SCRIPTS=<包根>/附件/技术/代码库/scripts（包内默认已能找到，一般不用设）
    python 拼帧.py

它做三件事：
  1. 逐条调用包内 代码库/scripts/compose.py 渲染静帧到 _帧\
  2. 按 拼帧表.json 里的 post 说明做后处理（整体缩放／横向拉伸／与纯色混合）
  3. 多帧的横向拼成一张并写时间标签（标签只用 ASCII，避免依赖字体文件）

为什么同一条要出好几帧：有些反例违反的是「时间上的做法」（比如用渐变代替跳变），
单帧看不出，只能把几帧并排。表里 frames 有几帧，就拼几帧。

只用 Pillow，没有新依赖。
"""
import json
import os
import subprocess
import sys

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "_帧")
SCRIPTS = os.environ.get("PC_SCRIPTS") or os.path.join(HERE, "..", "..", "技术", "代码库", "scripts")
PY = sys.executable
LABEL_H = 22


def load(path):
    return Image.open(path).convert("RGB")


def post_scale(im, s, anchor="center"):
    """整体等比缩放：anchor=center 以画面中心为锚点；anchor=tl 以左上角为锚点。"""
    w, h = im.size
    nw, nh = max(1, int(round(w * s))), max(1, int(round(h * s)))
    sc = im.resize((nw, nh), Image.LANCZOS)
    if s >= 1:
        # 放大的部分按锚点裁回原尺寸：中心锚点裁中间，左上锚点裁左上
        if anchor == "center":
            left, top = (nw - w) // 2, (nh - h) // 2
        else:
            left, top = 0, 0
        return sc.crop((left, top, left + w, top + h))
    # 缩小：贴到锚点上，空出来的地方留底色（用左上角像素当底色）
    bgc = im.getpixel((2, 2))
    out = Image.new("RGB", (w, h), bgc)
    if anchor == "center":
        out.paste(sc, ((w - nw) // 2, (h - nh) // 2))
    else:
        out.paste(sc, (0, 0))
    return out


def post_stretch(im, k):
    """横向拉伸（纵向不动）：模拟「卡片和字没分层，拉伸把字一起拉长」。"""
    w, h = im.size
    nw = int(round(w * k))
    sc = im.resize((nw, h), Image.LANCZOS)
    left = (nw - w) // 2
    return sc.crop((left, 0, left + w, h))


def post_blend(im, a, color=(255, 255, 255)):
    """整幅与一个纯色按比例 a 混合：a 从 0 到 1 连续变就是渐变，跳着变才是闪。"""
    lay = Image.new("RGB", im.size, color)
    return Image.blend(im, lay, a)


def apply_post(im, spec):
    """spec 写成 "scale:2.0" / "scale_tl:0.6" / "stretch:1.7" / "blend:0.5" 这种短串。"""
    if not spec:
        return im
    name, _, arg = spec.partition(":")
    if name == "scale":
        return post_scale(im, float(arg), "center")
    if name == "scale_tl":
        return post_scale(im, float(arg), "tl")
    if name == "stretch":
        return post_stretch(im, float(arg))
    if name == "blend":
        return post_blend(im, float(arg))
    raise ValueError("不认识的 post: %s" % spec)


def join(frames, labels, path):
    """几帧横着并排，每帧下面一条黑底白字的时间标签。"""
    if len(frames) == 1:
        frames[0].save(path)
        return
    w, h = frames[0].size
    gap = 6
    out = Image.new("RGB", (w * len(frames) + gap * (len(frames) - 1), h + LABEL_H), (0, 0, 0))
    d = ImageDraw.Draw(out)
    for i, (f, lb) in enumerate(zip(frames, labels)):
        x = i * (w + gap)
        out.paste(f, (x, 0))
        d.text((x + 4, h + 4), lb, fill=(235, 235, 235))
    out.save(path)


def frame_path(iid, k):
    return os.path.join(RAW, "%s_f%d.png" % (iid, k))


def render_frame(recipe, iid, k, t):
    out = frame_path(iid, k)
    cmd = [PY, os.path.join(SCRIPTS, "compose.py"), recipe, out, "--t", "%.3f" % t]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        print(r.stdout)
        print(r.stderr)
        raise SystemExit("渲染失败：%s（t=%.3f）" % (recipe, t))
    return load(out)


def main():
    with open(os.path.join(HERE, "拼帧表.json"), encoding="utf-8") as f:
        table = json.load(f)
    os.makedirs(RAW, exist_ok=True)
    n = 0
    for iid in sorted(table):
        spec = table[iid]
        img = spec["img"]
        recipe = os.path.join(HERE, "配方", spec["recipe"])
        frames, labels = [], []
        for k, fr in enumerate(spec["frames"]):
            im = render_frame(recipe, iid, k, float(fr.get("t", 0.0)))
            im = apply_post(im, fr.get("post"))
            frames.append(im)
            labels.append(fr.get("label", "t=%.2f" % float(fr.get("t", 0.0))))
        out = os.path.join(HERE, img)
        join(frames, labels, out)
        n += 1
        print("[%2d] %s  %s" % (n, iid, os.path.basename(out)))

    print("")
    print("完成：%d 条反例，%d 张成图，图在 %s" % (len(table), n, HERE))


if __name__ == "__main__":
    main()
