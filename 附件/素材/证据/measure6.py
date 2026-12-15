# -*- coding: utf-8 -*-
# 第三轮测量（2026-12-14）：B 段（I NEED YOU）场景 A 波浪带的网格周期，复算「32 px」。
# 用法： python measure6.py <抽帧目录>      帧名 a_t4_6.png / a_t4_8.png / a_t12_0.png / a_t12_3.png
#   抽帧命令（原片 13441683271229799.mp4，1920x1080 24fps）：
#   ffmpeg -ss 4.6 -i 原片 -frames:v 1 -y a_t4_6.png   （同法取 4.8 / 12.0 / 12.3）
# 输出：measure_report6.json（写在脚本旁边）
import os, sys, json
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
FRAMES = sys.argv[1] if len(sys.argv) > 1 else os.environ.get('PC_FRAMES', r'<改成你的抽帧目录>')
NAMES = ['a_t4_6.png', 'a_t4_8.png', 'a_t12_0.png', 'a_t12_3.png']
BOXES = [(660,850,1140,930), (660,940,1140,1020), (700,300,860,420), (980,180,1150,300)]

def period_from_profile(p, lo=12, hi=80):
    p = np.asarray(p, dtype=np.float64)
    hi = min(hi, p.size - 4)
    x = p - p.mean()
    n = len(x)
    ac = np.correlate(x, x, mode='full')[n-1:]
    ac = ac / (ac[0] + 1e-9)
    peaks = []
    for lag in range(lo, hi):
        if ac[lag] > ac[lag-1] and ac[lag] >= ac[lag+1]:
            peaks.append((round(float(ac[lag]),3), lag))
    peaks.sort(reverse=True)
    return peaks[:3]

def measure(path, box):
    g = np.asarray(Image.open(path).convert('L')).astype(np.float32)
    x0,y0,x1,y1 = box
    x1, y1 = min(x1, g.shape[1]), min(y1, g.shape[0])
    r = g[y0:y1, x0:x1]
    return {'box':[x0,y0,x1,y1], 'mean_gray': round(float(r.mean()),1), 'std': round(float(r.std()),1),
            'vertical_lines': period_from_profile(r.mean(axis=0)),
            'horizontal_lines': period_from_profile(r.mean(axis=1))}

rep = {'frames_dir': FRAMES, 'frames': {}}
for n in NAMES:
    p = os.path.join(FRAMES, n)
    if not os.path.exists(p):
        continue
    rep['frames'][n] = [measure(p, b) for b in BOXES]

lags = []
for n, ms in rep['frames'].items():
    for m in ms:
        for key in ('vertical_lines','horizontal_lines'):
            top = m[key][0] if m[key] else None
            if top and top[0] >= 0.30 and top[1] < 60:
                lags.append(top[1])
rep['summary'] = {'qualified_readings': len(lags),
                  'lags': lags,
                  'median_lag': (sorted(lags)[len(lags)//2] if lags else None),
                  'share_of_canvas_width_pct': (round(sorted(lags)[len(lags)//2]/1920*100, 2) if lags else None)}
print(json.dumps(rep, ensure_ascii=False, indent=1))
with open(os.path.join(HERE,'measure_report6.json'),'w',encoding='utf-8') as f:
    json.dump(rep, f, ensure_ascii=False, indent=1)