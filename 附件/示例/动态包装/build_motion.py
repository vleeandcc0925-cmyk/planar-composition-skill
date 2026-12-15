# -*- coding: utf-8 -*-
"""动态包装（B8）小样：做一层「包装」＝透明底的界面件动画，再叠到一张底片上。

跑法：python build_motion.py
输出：..\输出\动态包装_帧\RGBA_00xx.png（透明 PNG 序列）
      ..\输出\示例24…示例28（单帧透明层、两种叠加模式的合成、两个编码版本）
      本目录 _测量_动态包装.json

版本：v1.0（2026-12-14）
变更记录：
  v1.0  2026-12-14  首版。量四件事：① 0.2 秒一档的跳变在帧上成不成立；
                    ② 透明边缘有多少半透明像素；③ 普通 MP4 会不会把透明吃掉、ProRes 4444 保不保得住；
                    ④ 叠到真实底片上，包装层还读不读得出（对比度与 ΔL*）。
                    底片用包内那张「代码生成的替身照片」，不是第三方画面。
                    只调用包内代码库（附件/技术/代码库/scripts），一个字没改。
"""
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.environ.get("PC_SCRIPTS") or os.path.join(HERE, "..", "..", "技术", "代码库", "scripts")
sys.path.insert(0, os.path.abspath(SCRIPTS))

import numpy as np                      # noqa: E402
from PIL import Image                   # noqa: E402

from pc.layer import OPS                # noqa: E402
from pc import measure                  # noqa: E402

W, H = 1920, 1080
FPS = 10          # 10fps：0.2 秒一档正好 2 帧
DUR = 2.4         # 12 档
N = int(round(FPS * DUR))
BG = "#141414"
FG = "#F2F2F2"
ACCENT = "#3B4BFF"
PHOTO = os.path.abspath(os.path.join(HERE, "..", "素材", "夜景光斑.png"))
OUT = os.path.abspath(os.path.join(HERE, "..", "输出"))
SEQ = os.path.join(OUT, "动态包装_帧")


def ffmpeg_exe():
    cand = [os.environ.get("PC_FFMPEG", "")]
    cand += ["/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg", "/usr/bin/ffmpeg", "/snap/bin/ffmpeg"]
    cand.append(shutil.which("ffmpeg") or "")
    for c in cand:
        if c and os.path.isfile(c):
            return c
    raise SystemExit("找不到 ffmpeg：设 PC_FFMPEG 指向 ffmpeg 可执行文件，或把它加进 PATH")


def ffprobe_exe(ff):
    """ffprobe 一般与 ffmpeg 同目录；Windows 带 .exe，macOS／Linux 不带。"""
    d = os.path.dirname(ff)
    for name in ("ffprobe.exe", "ffprobe"):
        p = os.path.join(d, name)
        if os.path.isfile(p):
            return p
    w = shutil.which("ffprobe")
    if w:
        return w
    raise SystemExit("找不到 ffprobe：设 PC_FFPROBE 指向 ffprobe 可执行文件，或把它加进 PATH")


# ---------------- 包装层 ----------------
def hud(t):
    """按时间 t 画一层透明的界面件，返回 (H,W,4) 0–1。逐档跳变，不插值。"""
    step = int(round(t * FPS)) // 2          # 第几档（每档 2 帧）
    layers = []
    # 四角括线（册 6 表 6-B 第 5 件）：整段不动
    for (x, y) in ((0.05, 0.07), (0.93, 0.07), (0.05, 0.88), (0.93, 0.88)):
        layers.append(("line", {"x0": x, "y0": y, "x1": x + 0.022, "y1": y,
                                "w": 0.002, "color": "#8A8A8A"}))
        layers.append(("line", {"x0": x, "y0": y, "x1": x, "y1": y + 0.04,
                                "w": 0.002, "color": "#8A8A8A"}))
    # 章节头（册 6 第 1.4 条）：80×55 无填充 1px 描边 ＋ 竖分隔线 ＋ 中英双标
    layers.append(("frame", {"x": 0.052, "y": 0.075, "w": 0.074, "h": 0.051,
                             "stroke": 0.0012, "color": "#F2F2F2"}))
    layers.append(("text", {"text": "SEC", "x": 0.058, "y": 0.082, "size": 0.030,
                            "font": "arial-bold", "tracking": 0.06, "color": "#F2F2F2"}))
    layers.append(("line", {"x0": 0.096, "y0": 0.080, "x1": 0.096, "y1": 0.122,
                            "w": 0.0012, "color": "#4A4A4A"}))
    layers.append(("text", {"text": "MOTION PACKAGE", "x": 0.052, "y": 0.135, "size": 0.0105,
                            "font": "arial-narrow", "tracking": 0.20, "color": "#9A9A9A"}))
    # 时间码（册 6 第 1.4 条）：蓝方块 ＋ 数字 ＋ 次行灰字。每档换一次
    layers.append(("rect", {"x": 0.876, "y": 0.082, "w": 0.0065, "h": 0.0074, "color": ACCENT}))
    fno = step * 2
    layers.append(("text", {"text": "%02d:%02d:%02d" % (0, fno // FPS, fno % FPS),
                            "x": 0.890, "y": 0.078,
                            "size": 0.024, "font": "arial", "tracking": 0.04, "color": "#F2F2F2"}))
    layers.append(("text", {"text": "FRAME %02d / %02d" % (min(N - 1, step * 2), N),
                            "x": 0.890, "y": 0.108, "size": 0.0125, "font": "arial",
                            "tracking": 0.08, "color": "#8A8A8A"}))
    # 参数框（册 6 第 1.4 条／册 9 第 21 条）：第 3 档才开始出现
    if step >= 2:
        layers.append(("roundrect", {"x": 0.052, "y": 0.66, "w": 0.20, "h": 0.10, "r": 0.004,
                                     "outline": {"w": 0.0012, "color": "#F2F2F2"}}))
        layers.append(("text", {"text": "LAYER  /  PACKAGE", "x": 0.062, "y": 0.675,
                                "size": 0.0125, "font": "arial-narrow",
                                "tracking": 0.14, "color": "#9A9A9A"}))
        layers.append(("text", {"text": "%02d" % (step + 1), "x": 0.062, "y": 0.700,
                                "size": 0.036, "font": "arial-bold", "tracking": 0.02,
                                "color": "#F2F2F2"}))
    # 字幕条：第 6 档才开始出现（半透明底 ＋ 白字，这是包装常见的“压在实拍上”的件）
    if step >= 5:
        layers.append(("rect", {"x": 0.052, "y": 0.815, "w": 0.34, "h": 0.052,
                                "color": "#0A0A0A", "alpha": 0.55}))
        layers.append(("text", {"text": "PACKAGE OVER LIVE FOOTAGE", "x": 0.062, "y": 0.826,
                                "size": 0.020, "font": "arial-bold",
                                "tracking": 0.10, "color": FG}))
    # 强调色：整段只在右上那一小方块用
    canvas = np.zeros((H, W, 4), np.float32)
    for op, prm in layers:
        lay = OPS[op](W, H, prm, t)
        a = lay[..., 3:4]
        canvas[..., :3] = lay[..., :3] * a + canvas[..., :3] * (1 - a)
        canvas[..., 3:4] = a + canvas[..., 3:4] * (1 - a)
    return canvas


def load_photo():
    im = Image.open(PHOTO).convert("RGB")
    s = max(W / im.width, H / im.height)
    im = im.resize((int(round(im.width * s)), int(round(im.height * s))), Image.LANCZOS)
    x0 = (im.width - W) // 2
    y0 = (im.height - H) // 2
    return np.asarray(im.crop((x0, y0, x0 + W, y0 + H)), np.float32) / 255.0


def over(photo, hud_rgba, mode="normal"):
    a = hud_rgba[..., 3:4]
    src = hud_rgba[..., :3]
    if mode == "screen":
        out = 1.0 - (1.0 - src) * (1.0 - photo)
    elif mode == "overlay":
        out = np.where(photo < 0.5, 2 * src * photo, 1 - 2 * (1 - src) * (1 - photo))
    else:
        out = src
    return np.clip(a * out + (1 - a) * photo, 0, 1)


def to8(x):
    return (np.clip(x, 0, 1) * 255 + 0.5).astype(np.uint8)


def wcag(a, b):
    def L(c):
        c = np.asarray(c, np.float64) / 255.0
        c = np.where(c <= 0.03928, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
        return float(0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2])
    la, lb = L(a), L(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def main():
    os.makedirs(OUT, exist_ok=True)
    if os.path.isdir(SEQ):
        for f in os.listdir(SEQ):
            os.remove(os.path.join(SEQ, f))
    os.makedirs(SEQ, exist_ok=True)
    R = {}
    ff = ffmpeg_exe()

    # 1) 透明 PNG 序列
    frames, huds = [], []
    for i in range(N):
        h = hud(i / float(FPS))
        huds.append(h)
        Image.fromarray(to8(h), "RGBA").save(os.path.join(SEQ, "RGBA_%04d.png" % i))
        frames.append(h)
    Image.fromarray(to8(huds[12]), "RGBA").save(
        os.path.join(OUT, "示例24_动态包装_包装层单帧_透明_1920x1080.png"))

    # 2) 档内不插值 / 档间才变
    intra, inter = [], []
    for i in range(N - 1):
        d = float(np.abs(frames[i] - frames[i + 1]).mean() * 255)
        (intra if (i % 2 == 0) else inter).append(d)
    R["跳变"] = {"档内相邻帧平均差": round(float(np.mean(intra)), 4),
                "档间相邻帧平均差": round(float(np.mean(inter)), 4),
                "档内完全相同帧对数": int(sum(1 for v in intra if v < 1e-6)),
                "档内帧对数": len(intra),
                "每档帧数": 2, "fps": FPS, "档长秒": 0.2}

    # 3) 透明统计 + 边缘干净度
    a = huds[12][..., 3]
    semi = (a > 0.004) & (a < 0.996)
    vis = a > 0.004
    R["透明"] = {"全透明像素%": round(float((a <= 0.004).mean() * 100), 2),
                "全不透明像素%": round(float((a >= 0.996).mean() * 100), 3),
                "半透明像素%": round(float(semi.mean() * 100), 3),
                "半透明占可见区%（含故意半透明的字幕条底）":
                    round(float(semi.sum()) / max(1, int(vis.sum())) * 100, 2),
                "可见像素数": int(vis.sum())}
    # 第 0 档：还没有那块 0.55 半透明字幕条，此时半透明只可能来自发丝线与字的抗锯齿
    a0 = huds[0][..., 3]
    semi0 = (a0 > 0.004) & (a0 < 0.996)
    vis0 = a0 > 0.004
    R["透明_第0档（无字幕条）"] = {
        "半透明占可见区%": round(float(semi0.sum()) / max(1, int(vis0.sum())) * 100, 2),
        "全不透明占可见区%": round(float((a0 >= 0.996).sum()) / max(1, int(vis0.sum())) * 100, 2),
        "可见像素数": int(vis0.sum())}

    # 4) 编码：MP4（无透明）与 ProRes 4444（带透明）
    mp4 = os.path.join(OUT, "示例25_动态包装_2.4秒_mp4无透明.mp4")
    mov = os.path.join(OUT, "示例26_动态包装_2.4秒_prores4444_带透明.mov")
    pat = os.path.join(SEQ, "RGBA_%04d.png")
    subprocess.run([ff, "-y", "-v", "error", "-framerate", str(FPS), "-i", pat,
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", mp4], check=True)
    subprocess.run([ff, "-y", "-v", "error", "-framerate", str(FPS), "-i", pat,
                    "-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le",
                    mov], check=True)
    fp = ffprobe_exe(ff)

    def probe(f):
        o = subprocess.run([fp, "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=pix_fmt,codec_name,nb_frames,width,height",
                            "-of", "default=nw=1", f], capture_output=True, text=True).stdout
        return dict(kv.split("=", 1) for kv in o.strip().splitlines() if "=" in kv)

    R["MP4"] = probe(mp4)
    R["ProRes4444"] = probe(mov)

    # 解一帧回来比：透明区在 MP4 里变成什么，在 ProRes 里保不保得住
    tmp = os.path.join(OUT, "_解帧")
    os.makedirs(tmp, exist_ok=True)
    for src, tag in ((mp4, "mp4"), (mov, "mov")):
        subprocess.run([ff, "-y", "-v", "error", "-i", src, "-vf", "select=eq(n\\,12)",
                        "-vframes", "1", os.path.join(tmp, tag + "_12.png")], check=True)
    ref = huds[12]
    box = (60, 300, 400, 500)          # 一块确定全透明的区域
    out = {}
    for tag in ("mp4", "mov"):
        im = Image.open(os.path.join(tmp, tag + "_12.png"))
        arr = np.asarray(im, np.float32) / 255.0
        out[tag + "_模式"] = im.mode
        out[tag + "_透明区RGB均值"] = [round(float(v) * 255, 1) for v in
                                    arr[box[1]:box[3], box[0]:box[2], :3].reshape(-1, 3).mean(0)]
        if arr.shape[2] == 4:
            d = np.abs(arr[..., 3] - ref[..., 3])
            out[tag + "_alpha最大差"] = round(float(d.max()) * 255, 1)
            out[tag + "_alpha平均差"] = round(float(d.mean()) * 255, 2)
        else:
            out[tag + "_alpha最大差"] = None
    R["解帧对比"] = out

    # 5) 叠到真实底片上
    photo = load_photo()
    for mode, name in (("normal", "示例27_动态包装_合成_normal_1920x1080.png"),
                       ("screen", "示例28_动态包装_合成_screen_1920x1080.png")):
        comp = over(photo, ref, mode)
        Image.fromarray(to8(comp)).save(os.path.join(OUT, name))
        if mode == "normal":
            comp_normal = comp
    # 白字压在底片上：取字幕条里那块字的背景色
    band = comp_normal[int(0.826 * H):int(0.846 * H), int(0.062 * W):int(0.30 * W)]
    bg_local = np.median(band.reshape(-1, 3), 0) * 255
    R["叠底片_字幕条"] = {"白字对局部底": round(float(wcag([242, 242, 242], bg_local)), 2),
                        "局部底rgb": [round(float(v), 0) for v in bg_local],
                        "局部底L*": round(float(measure.lab_of(np.asarray(bg_local, np.float64))[0]), 2)}
    Lp = measure.lab_of((photo[int(0.826 * H):int(0.846 * H), int(0.062 * W):int(0.30 * W)]
                         .reshape(-1, 3).mean(0) * 255))
    R["叠底片_字幕条"]["底片原L*"] = round(float(Lp[0]), 2)
    R["叠底片_字幕条"]["压上字幕条后ΔL*"] = round(
        float(measure.lab_of(np.asarray(bg_local, np.float64))[0]) - float(Lp[0]), 2)

    small = measure.shrink(to8(comp_normal))
    acc = measure.accent_measure(small, np.asarray(measure.hex2rgb(ACCENT), np.float64),
                                 np.asarray(measure.hex2rgb(BG), np.float64))
    hb = measure.hue_bins(small)
    R["合成后强调色"] = {"读数%": round(float(acc["share_rgb"]), 3), "尺子": measure.triple_line(acc)}
    R["合成后色相桶"] = int(hb[0])
    R["帧数"] = N
    R["时长秒"] = round(N / float(FPS), 2)

    with open(os.path.join(HERE, "_测量_动态包装.json"), "w", encoding="utf-8") as f:
        json.dump(R, f, ensure_ascii=False, indent=2)
    print(json.dumps(R, ensure_ascii=False, indent=2))
    print("已写入 _测量_动态包装.json")


def write_recipe():
    """写一份给 animate.py 的配方（代码库那条出片链路）。

    注意：配方只能写 t_in，写不了 t_out（layer.py 的时间轴只有 t_in），
    所以时间码那种「一档换一次数字」在这里做不到——只做「逐档加上」。
    这一点是《形式-动态包装》第 2 节第 1 条要改写的东西，本文件照实留证。
    """
    layers = [
        {"name": "发丝网格", "op": "grid", "params": {"x": 0.05, "y": 0.08, "cols": 13, "rows": 8,
                                                  "cw": 0.072, "ch": 0.104, "stroke": 0.0004,
                                                  "color": "#232323"}},
        {"name": "四角括线-左", "op": "line", "params": {"x0": 0.05, "y0": 0.07, "x1": 0.072,
                                                     "y1": 0.07, "w": 0.002, "color": "#8A8A8A"}},
        {"name": "四角括线-左竖", "op": "line", "params": {"x0": 0.05, "y0": 0.07, "x1": 0.05,
                                                       "y1": 0.11, "w": 0.002, "color": "#8A8A8A"}},
        {"name": "章节头框", "op": "frame", "params": {"x": 0.052, "y": 0.075, "w": 0.074,
                                                   "h": 0.051, "stroke": 0.0012, "color": "#F2F2F2"}},
        {"name": "章节头字", "op": "text", "params": {"text": "SEC", "x": 0.058, "y": 0.082,
                                                  "size": 0.030, "font": "arial-bold",
                                                  "tracking": 0.06, "color": "#F2F2F2"}},
        {"name": "章节头小标", "op": "text", "params": {"text": "MOTION PACKAGE", "x": 0.052,
                                                    "y": 0.135, "size": 0.0105,
                                                    "font": "arial-narrow", "tracking": 0.20,
                                                    "color": "#9A9A9A"}},
        {"name": "时间码块", "op": "rect", "params": {"x": 0.876, "y": 0.082, "w": 0.0065,
                                                  "h": 0.0074, "color": "#3B4BFF"}},
        {"name": "时间码", "op": "text", "params": {"text": "00:00:00", "x": 0.890, "y": 0.078,
                                                "size": 0.024, "font": "arial", "tracking": 0.04,
                                                "color": "#F2F2F2"}},
        {"name": "参数框", "op": "roundrect", "t_in": 0.6,
         "params": {"x": 0.052, "y": 0.66, "w": 0.20, "h": 0.10, "r": 0.004,
                    "outline": {"w": 0.0012, "color": "#F2F2F2"}}},
        {"name": "参数框标签", "op": "text", "t_in": 0.6,
         "params": {"text": "LAYER  /  PACKAGE", "x": 0.062, "y": 0.675, "size": 0.0125,
                    "font": "arial-narrow", "tracking": 0.14, "color": "#9A9A9A"}},
        {"name": "参数框读数", "op": "text", "t_in": 0.6,
         "params": {"text": "07", "x": 0.062, "y": 0.700, "size": 0.036,
                    "font": "arial-bold", "tracking": 0.02, "color": "#F2F2F2"}},
        {"name": "字幕条底", "op": "rect", "t_in": 1.2,
         "params": {"x": 0.052, "y": 0.815, "w": 0.34, "h": 0.052, "color": "#0A0A0A",
                    "alpha": 0.55}},
        {"name": "字幕条字", "op": "text", "t_in": 1.2,
         "params": {"text": "PACKAGE OVER LIVE FOOTAGE", "x": 0.062, "y": 0.826,
                    "size": 0.020, "font": "arial-bold", "tracking": 0.10, "color": "#F2F2F2"}},
        {"name": "第四条强调块", "op": "rect", "t_in": 1.8,
         "params": {"x": 0.052, "y": 0.60, "w": 0.021, "h": 0.0074, "color": "#3B4BFF"}},
    ]
    rec = {"version": "v1.0",
           "note": "v1.0 2026-12-14 首版：动态包装（B8）用代码库 animate.py 那套时间轴写的配方。"
                   "只有 t_in，没有 t_out，所以是「逐档加上」不是「换装」。由 build_motion.py 生成。",
           "name": "示例45 动态包装（B8）：1920x1080 / 10fps / 2.4 秒",
           "canvas": {"w": W, "h": H},
           "palette": {"bg": BG, "fg": FG, "accent": ACCENT},
           "seed": 5,
           "timeline": {"fps": FPS, "duration": DUR},
           "still_t": 1.2,
           "layers": layers}
    with open(os.path.join(HERE, "..", "配方12_动态包装_1920x1080.json"), "w", encoding="utf-8") as f:
        json.dump(rec, f, ensure_ascii=False, indent=2)
    print("已写 配方12_动态包装_1920x1080.json（%d 层）" % len(layers))


if __name__ == "__main__":
    main()
    write_recipe()
