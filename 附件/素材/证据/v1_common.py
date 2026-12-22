# -*- coding: utf-8 -*-
"""v1_common.py —— v1 Aperture 测量的公共解码模块。

所有脚本都直接从原片管道解码（ffmpeg -f rawvideo -pix_fmt rgb24），
不读任何抽帧图片文件，因此读数不受 JPEG 压缩影响，也不产生新的画面文件。
"""
import subprocess
import numpy as np

FFMPEG = r"ffmpeg"
W, H, FPS = 1920, 1080, 30

def _pipe(path, vf=None):
    cmd = [FFMPEG, "-v", "error", "-i", path, "-map", "0:v:0"]
    if vf:
        cmd += ["-vf", vf]
    cmd += ["-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    return subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

def iter_frames(path):
    """按解码顺序逐帧产出 RGB uint8 数组 (H, W, 3)。"""
    p = _pipe(path)
    n = W * H * 3
    while True:
        buf = p.stdout.read(n)
        if len(buf) < n:
            break
        yield np.frombuffer(buf, np.uint8).reshape(H, W, 3)
    p.stdout.close(); p.wait()

def decode_frames(path, idxs):
    """只解指定帧号（0 起），返回 {帧号: RGB 数组}。"""
    idxs = sorted(set(int(i) for i in idxs))
    sel = "+".join("eq(n\\,%d)" % i for i in idxs)
    p = _pipe(path, "select='" + sel + "'")
    out = {}
    n = W * H * 3
    for i in idxs:
        buf = p.stdout.read(n)
        if len(buf) < n:
            break
        out[i] = np.frombuffer(buf, np.uint8).reshape(H, W, 3)
    p.stdout.close(); p.wait()
    return out

def gray(rgb):
    """Y = 0.2126R + 0.7152G + 0.0722B，直接在 sRGB 数值上算（不线性化）。"""
    f = rgb.astype(np.float32)
    return 0.2126 * f[..., 0] + 0.7152 * f[..., 1] + 0.0722 * f[..., 2]

def hex_of(rgb):
    return "#%02X%02X%02X" % tuple(int(round(float(v))) for v in rgb)
