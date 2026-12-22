# -*- coding: utf-8 -*-
"""新视频2（1440x1080 / 24fps / 384 帧 / 16.000 秒）整片测量：帧差、切点、静止段、亮度。

量法（自定，照抄 RUNNING 的帧差口径但换成本片分辨率）：
  - 逐帧从 ffmpeg 管道读原分辨率 1440x1080 灰度帧（不落盘、不写任何图片文件）
  - 帧差 = 相邻两帧逐像素平均绝对差（0-255）
  - 判据阈值沿用 视频手法拆解_RUNNING.md 的写法：>60 记「跳变」、5-10 记「几乎不动」
  - 静止段判据沿用 语言层/语法-时间与节奏.md 第 1.7 条：帧差 <1.2 持续 >=0.4 秒
  - 切点另用 ffmpeg 自带 scene 检测（阈值 0.30 与 0.10 两档）交叉核对
输出：measure_v2_stats.json
"""
import subprocess, json, os, sys
import numpy as np

VID = r'13442240269518547.mp4'
FF = r'ffmpeg'
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'measure_v2_stats.json')
W, H, FPS = 1440, 1080, 24

def frames_gray():
    p = subprocess.Popen([FF, '-v', 'error', '-i', VID, '-f', 'rawvideo', '-pix_fmt', 'gray', '-'],
                         stdout=subprocess.PIPE)
    n = W * H
    while True:
        b = p.stdout.read(n)
        if len(b) < n:
            break
        yield np.frombuffer(b, np.uint8).reshape(H, W)
    p.wait()

def main():
    prev = None
    diffs, means = [], []
    for f in frames_gray():
        means.append(float(f.mean()))
        if prev is None:
            diffs.append(0.0)
        else:
            diffs.append(float(np.abs(f.astype(np.int16) - prev.astype(np.int16)).mean()))
        prev = f
    n = len(diffs)
    diffs = np.array(diffs); means = np.array(means)
    jump = [i for i in range(1, n) if diffs[i] > 60]
    still = [i for i in range(1, n) if diffs[i] < 1.2]
    # 静止段：连续 still 帧 >= 0.4 秒（10 帧）
    segs, s = [], None
    for i in range(1, n):
        if diffs[i] < 1.2:
            if s is None: s = i
        else:
            if s is not None and i - s >= 10: segs.append([s, i - 1])
            s = None
    if s is not None and n - s >= 10: segs.append([s, n - 1])
    # 几乎不动（5-10）
    almost = [i for i in range(1, n) if 5 <= diffs[i] <= 10]
    # scene 检测两档
    sc = {}
    for th in ('0.30', '0.10'):
        p = subprocess.run([FF, '-v', 'error', '-i', VID, '-vf', f"select='gt(scene,{th})',showinfo",
                            '-f', 'null', '-'], capture_output=True, text=True, encoding='utf-8', errors='replace')
        ts = []
        for line in (p.stderr or '').splitlines():
            if 'pts_time:' in line:
                try:
                    ts.append(round(float(line.split('pts_time:')[1].split()[0]), 3))
                except Exception:
                    pass
        sc[th] = ts
    rep = {
        '片': os.path.basename(VID),
        '量法': '原分辨率 1440x1080 灰度、相邻帧逐像素平均绝对差（0-255）；>60 记跳变、5-10 记几乎不动；静止段＝帧差<1.2 连续>=10 帧(0.417 秒)',
        '帧数': n, '帧率': FPS, '时长_秒': round(n / FPS, 3),
        '帧差_最大': round(float(diffs.max()), 3), '帧差_中位': round(float(np.median(diffs[1:])), 3),
        '帧差_最小': round(float(diffs[1:].min()), 3),
        '跳变帧数_gt60': len(jump),
        '跳变时间_秒': [round(i / FPS, 3) for i in jump],
        '跳变帧差值': {str(round(i / FPS, 3)): round(float(diffs[i]), 2) for i in jump},
        '几乎不动帧数_5到10': len(almost),
        '静止段_帧区间': segs,
        '静止段_秒': [[round(a / FPS, 3), round(b / FPS, 3)] for a, b in segs],
        '平均亮度_每0.5秒': {str(round(i / FPS, 2)): round(float(means[i]), 1) for i in range(0, n, 12)},
        '平均亮度_最大': round(float(means.max()), 1), '平均亮度_最小': round(float(means.min()), 1),
        'scene检测_阈值0.30_秒': sc['0.30'],
        'scene检测_阈值0.10_秒': sc['0.10'],
        '逐帧帧差': [round(float(v), 2) for v in diffs],
    }
    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump(rep, f, ensure_ascii=False, indent=1)
    show = {k: v for k, v in rep.items() if k != '逐帧帧差'}
    print(json.dumps(show, ensure_ascii=False, indent=1))

if __name__ == '__main__':
    main()