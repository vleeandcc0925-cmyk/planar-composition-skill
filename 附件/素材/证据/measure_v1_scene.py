# -*- coding: utf-8 -*-
"""measure_v1_scene.py —— v1 Aperture 逐帧场景与切点测量

量法（全部写死在本脚本里，改动即改读数）：
  * 解码：ffmpeg -f rawvideo -pix_fmt rgb24 管道读入，不落盘任何画面文件。
  * 帧率：容器标称 30 fps；本脚本按解码顺序给帧号 n，时间 t = n / 30 秒。
  * 亮度：Y = 0.2126 R + 0.7152 G + 0.0722 B（直接在 sRGB 数值上算，不做线性化）。
  * 暗像素占比：Y < 64 的像素比例；亮像素占比：Y > 200；中灰：其余。
  * 相邻帧可见差(>8)：与上一帧逐像素比 max(|dR|,|dG|,|dB|) > 8 的像素占比（百分数）。
  * 相邻帧平均绝对差：全部像素 max(|dR|,|dG|,|dB|) 的均值（0–255）。
  * 切点判据（自定）：可见差(>8) >= 60% 记为硬切候选；30%–60% 记为大幅变化候选。
"""
import json, subprocess, sys, os
import numpy as np

FFMPEG = r"ffmpeg"
W, H, FPS = 1920, 1080, 30

def frames(path):
    cmd = [FFMPEG, "-v", "error", "-i", path, "-map", "0:v:0", "-fps_mode", "passthrough",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    n = W * H * 3
    while True:
        buf = p.stdout.read(n)
        if len(buf) < n:
            break
        yield np.frombuffer(buf, np.uint8).reshape(H, W, 3)
    p.stdout.close(); p.wait()

def main():
    src = sys.argv[1]
    out = sys.argv[2]
    rows = []
    prev = None
    for i, f in enumerate(frames(src)):
        fi = f.astype(np.int16)
        y = (0.2126 * fi[..., 0] + 0.7152 * fi[..., 1] + 0.0722 * fi[..., 2])
        row = {
            "n": i, "t": round(i / FPS, 4),
            "meanY": round(float(y.mean()), 3),
            "dark_pct": round(float((y < 64).mean() * 100), 3),
            "light_pct": round(float((y > 200).mean() * 100), 3),
            "mid_pct": round(float(((y >= 64) & (y <= 200)).mean() * 100), 3),
        }
        if prev is not None:
            d = np.abs(fi - prev).max(axis=2)
            row["vis_diff_gt8_pct"] = round(float((d > 8).mean() * 100), 3)
            row["mean_abs_diff"] = round(float(d.mean()), 3)
        rows.append(row)
        prev = fi
    cuts = [r for r in rows if r.get("vis_diff_gt8_pct", 0) >= 60]
    big = [r for r in rows if 30 <= r.get("vis_diff_gt8_pct", 0) < 60]
    rep = {
        "source": os.path.basename(src),
        "method": "见脚本 docstring；解码帧数按实际解出的算",
        "decoded_frames": len(rows),
        "fps": FPS, "width": W, "height": H,
        "hard_cut_candidates": [{"n": r["n"], "t": r["t"], "vis_diff_gt8_pct": r["vis_diff_gt8_pct"]} for r in cuts],
        "big_change_candidates": [{"n": r["n"], "t": r["t"], "vis_diff_gt8_pct": r["vis_diff_gt8_pct"]} for r in big],
        "frames": rows,
    }
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(rep, fh, ensure_ascii=False, indent=1)
    print("decoded", len(rows))
    print("hard cuts", [(r["n"], r["t"], r["vis_diff_gt8_pct"]) for r in cuts])
    print("big changes", [(r["n"], r["t"], r["vis_diff_gt8_pct"]) for r in big])

if __name__ == "__main__":
    main()
