# -*- coding: utf-8 -*-
"""新视频2：① 既有 1fps 抽帧与源片帧号对齐核验 ② ffmpeg scene 检测两档 ③ 亮度极值帧。
不写任何图片文件；抽帧目录只读。
"""
import subprocess, json, os
import numpy as np
from PIL import Image

VID = r'13442240269518547.mp4'
FF = r'ffmpeg'
FR = r'frames_1fps_v2'
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'measure_v2_frames.json')
W, H, FPS = 1440, 1080, 24
SW, SH = 48, 36

def all_small():
    p = subprocess.run([FF, '-v', 'error', '-i', VID, '-vf', f'scale={SW}:{SH}', '-f', 'rawvideo', '-pix_fmt', 'gray', '-'],
                       capture_output=True)
    b = p.stdout
    n = len(b) // (SW * SH)
    return np.frombuffer(b[:n * SW * SH], np.uint8).reshape(n, SH, SW).astype(np.float32)

def scene(th):
    p = subprocess.run([FF, '-hide_banner', '-i', VID, '-vf', f"select='gt(scene,{th})',showinfo", '-f', 'null', '-'],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    ts = []
    for line in (p.stderr or '').splitlines():
        if 'pts_time:' in line:
            try:
                ts.append(round(float(line.split('pts_time:')[1].split()[0]), 3))
            except Exception:
                pass
    return ts

def main():
    small = all_small()
    n = len(small)
    files = sorted(f for f in os.listdir(FR) if f.lower().endswith('.jpg'))
    align = []
    for k, f in enumerate(files):
        a = np.asarray(Image.open(os.path.join(FR, f)).convert('L').resize((SW, SH)), np.float32)
        lo = max(0, 24 * k - 12); hi = min(n - 1, 24 * k + 12)
        best, bn = 1e9, -1
        for i in range(lo, hi + 1):
            e = float(np.abs(a - small[i]).mean())
            if e < best:
                best, bn = e, i
        align.append({'抽帧文件': f, '序号': k + 1, '最接近帧号': bn, '时间_秒': round(bn / FPS, 3),
                      '平均绝对差': round(best, 3), '与24k的偏差_帧': bn - 24 * k})
    mean_b = small.reshape(n, -1).mean(1)
    dark = [i for i in range(n) if mean_b[i] < 5]
    bright = [i for i in range(n) if mean_b[i] > 200]
    rep = {'帧数': n,
           '抽帧对齐': align,
           'scene检测_阈值0.30_秒': scene('0.30'),
           'scene检测_阈值0.10_秒': scene('0.10'),
           '近全黑帧_平均亮度<5': [round(i / FPS, 3) for i in dark],
           '近全白帧_平均亮度>200': [round(i / FPS, 3) for i in bright],
           '平均亮度_最大_秒': round(int(mean_b.argmax()) / FPS, 3), '平均亮度_最大': round(float(mean_b.max()), 1),
           '平均亮度_最小_秒': round(int(mean_b.argmin()) / FPS, 3), '平均亮度_最小': round(float(mean_b.min()), 1)}
    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump(rep, f, ensure_ascii=False, indent=1)
    print(json.dumps(rep, ensure_ascii=False, indent=1))

if __name__ == '__main__':
    main()