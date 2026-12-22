# -*- coding: utf-8 -*-
"""新视频2 几何与质感第二轮：字形高（连通块）、卡片包围盒（饱和度分割）、点阵、颗粒、倒影、清晰度、卡片倾角。
全部内存运算，不写图片文件。
"""
import subprocess, json, os, math
import numpy as np
from PIL import Image, ImageFilter

VID = r'13442240269518547.mp4'
FF = r'ffmpeg'
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'measure_v2_geometry2.json')
W, H, FPS = 1440, 1080, 24
cache = {}

def grab(n):
    if n in cache:
        return cache[n]
    p = subprocess.run([FF, '-v', 'error', '-i', VID, '-vf', f'select=eq(n\\,{n})', '-frames:v', '1',
                        '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True)
    a = np.frombuffer(p.stdout[:W * H * 3], np.uint8).reshape(H, W, 3)
    cache[n] = a
    return a

def lum(a):
    a = a.astype(np.float64)
    return 0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]

def sat(a):
    a = a.astype(np.float64)
    mx = a.max(2); mn = a.min(2)
    return np.where(mx > 0, (mx - mn) / np.maximum(mx, 1e-6), 0.0)

def comps(mask):
    h, w = mask.shape
    seen = np.zeros_like(mask, bool)
    out = []
    for y in range(h):
        for x in range(w):
            if mask[y, x] and not seen[y, x]:
                stack = [(y, x)]; seen[y, x] = True; pts = []
                while stack:
                    cy, cx = stack.pop(); pts.append((cy, cx))
                    for dy in (-1, 0, 1):
                        for dx in (-1, 0, 1):
                            ny, nx = cy + dy, cx + dx
                            if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and not seen[ny, nx]:
                                seen[ny, nx] = True; stack.append((ny, nx))
                ys = [p[0] for p in pts]; xs = [p[1] for p in pts]
                out.append({'面积': len(pts), 'w': max(xs) - min(xs) + 1, 'h': max(ys) - min(ys) + 1,
                            'x0': min(xs), 'y0': min(ys)})
    return out

def glyphs(n, x0, y0, x1, y1, mode, thr, name):
    a = grab(n)[y0:y1, x0:x1]
    g = lum(a)
    if mode == 'bright':
        m = g > thr
    elif mode == 'dark':
        m = g < thr
    else:
        m = g > (np.median(g) + thr)
    cs = [c for c in comps(m) if c['面积'] >= 3]
    hs = sorted(c['h'] for c in cs)
    return {'帧号': n, '时间_秒': round(n / FPS, 3), '窗口': [x0, y0, x1, y1], '规则': mode + str(thr), '名称': name,
            '连通块数': len(cs), '字形高中位px': float(np.median(hs)) if hs else 0,
            '字形高最大px': int(max(hs)) if hs else 0, '字形高最小px': int(min(hs)) if hs else 0,
            '各块高': hs}

def main():
    rep = {}
    # ---------- 字形高 ----------
    T = [
        (59, 345, 385, 530, 665, 'bright', 200, 'Kesh 的 K'),
        (59, 460, 975, 960, 1008, 'bright', 150, '底部版权小字 © Clarity'),
        (59, 130, 440, 320, 492, 'bright', 180, 'Typography'),
        (107, 620, 283, 795, 335, 'bright', 200, 'Another'),
        (107, 243, 272, 368, 315, 'bright', 190, '#Vivian'),
        (107, 140, 340, 225, 375, 'bright', 190, 'MENU'),
        (107, 945, 135, 1010, 160, 'rel', 25, '导航字 Features'),
        (107, 628, 935, 715, 995, 'bright', 150, '工具栏 123'),
        (275, 1050, 906, 1092, 930, 'bright', 150, 'Terms'),
        (275, 237, 770, 340, 800, 'bright', 150, 'Spatial UI'),
        (275, 965, 780, 1040, 800, 'bright', 150, 'Newsletter'),
        (24, 150, 100, 900, 400, 'bright', 200, 'What u say?（透视倾斜，粗测）'),
    ]
    rep['字形高'] = [glyphs(*t) for t in T]
    # ---------- 卡片包围盒（饱和度分割） ----------
    cards = []
    for n, x0, y0, x1, y1, rule, name in [
        (107, 40, 100, 560, 1040, 'sat<0.30 & lum>150', '帧107 左侧菜单面板'),
        (107, 400, 0, 1440, 860, 'sat<0.30 & lum>150', '帧107 主卡片'),
        (275, 120, 340, 530, 710, 'sat<0.35 & lum>120', '帧275 Walk 卡片'),
        (275, 540, 300, 1000, 760, 'sat<0.35 & lum>120', '帧275 天气卡片'),
    ]:
        a = grab(n)[y0:y1, x0:x1]
        s = sat(a); g = lum(a)
        if rule.startswith('sat<0.30'):
            m = (s < 0.30) & (g > 150)
        else:
            m = (s < 0.35) & (g > 120)
        ys, xs = np.where(m)
        bb = [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())] if len(xs) else None
        cards.append({'帧号': n, '时间_秒': round(n / FPS, 3), '窗口': [x0, y0, x1, y1], '规则': rule, '名称': name,
                      '包围盒_窗口内': bb,
                      '全分辨率包围盒': [bb[0] + x0, bb[1] + y0, bb[2] + x0, bb[3] + y0] if bb else None,
                      '宽px': (bb[2] - bb[0] + 1) if bb else 0, '高px': (bb[3] - bb[1] + 1) if bb else 0,
                      '面积占比%': round(float(m.mean() * 100), 3)})
    rep['卡片包围盒'] = cards
    # ---------- 卡片倾角（帧203 深色卡片上边） ----------
    a = grab(203)
    g = lum(a)
    pts = []
    for x in range(320, 900, 10):
        col = g[250:520, x]
        idx = np.where(col < 70)[0]
        if len(idx):
            pts.append((x, 250 + int(idx[0])))
    if len(pts) > 5:
        xs = np.array([p[0] for p in pts], float); ys = np.array([p[1] for p in pts], float)
        k, b = np.polyfit(xs, ys, 1)
        rep['帧203卡片上边倾角'] = {'取样列数': len(pts), '斜率': round(float(k), 4),
                                   '倾角_度': round(math.degrees(math.atan(k)), 2),
                                   '首尾点': [pts[0], pts[-1]]}
    # ---------- 点阵（放宽窗口） ----------
    a = grab(107)[600:720, 1100:1300]
    g = lum(a)
    for thr in (150, 130, 110):
        cs = [c for c in comps(g < thr) if c['面积'] >= 3]
        xs = sorted(set(round(c['x0'] + c['w'] / 2, 1) for c in cs))
        ys = sorted(set(round(c['y0'] + c['h'] / 2, 1) for c in cs))
        rep['点阵_阈值lum<%d' % thr] = {'连通块数': len(cs), '块高': sorted(c['h'] for c in cs),
                                        '中心x': xs, '中心y': ys}
    # ---------- 颗粒（干净窗口） ----------
    grain = []
    for n, x0, y0, x1, y1, name in [
        (11, 700, 700, 1300, 1000, '帧11 右下背景（无文字）'),
        (107, 20, 900, 360, 1070, '帧107 左下网格区'),
        (203, 60, 60, 500, 300, '帧203 左上背景'),
        (275, 100, 40, 700, 260, '帧275 顶部背景'),
        (347, 100, 40, 700, 260, '帧347 顶部背景'),
        (371, 100, 40, 700, 260, '帧371 顶部背景'),
    ]:
        im = Image.fromarray(grab(n)[y0:y1, x0:x1]).convert('L')
        g0 = np.asarray(im, np.float64)
        gb = np.asarray(im.filter(ImageFilter.GaussianBlur(3)), np.float64)
        res = g0 - gb
        grain.append({'帧号': n, '时间_秒': round(n / FPS, 3), '窗口': [x0, y0, x1, y1], '名称': name,
                      '残差标准差_灰阶': round(float(res.std()), 3),
                      '残差P95绝对值_灰阶': round(float(np.percentile(np.abs(res), 95)), 3)})
    rep['颗粒'] = grain
    # ---------- 清晰度（拉普拉斯方差） ----------
    sharp = []
    for n, x0, y0, x1, y1, name in [
        (275, 180, 520, 460, 600, '帧275 Walk 卡片文字（清晰）'),
        (275, 1010, 380, 1440, 690, '帧275 右侧虚焦卡片'),
        (107, 620, 283, 795, 335, '帧107 Another（清晰）'),
        (107, 1100, 560, 1300, 700, '帧107 右下点阵区'),
    ]:
        g = lum(grab(n)[y0:y1, x0:x1])
        lap = (g[1:-1, 1:-1] * 4 - g[:-2, 1:-1] - g[2:, 1:-1] - g[1:-1, :-2] - g[1:-1, 2:])
        sharp.append({'帧号': n, '时间_秒': round(n / FPS, 3), '窗口': [x0, y0, x1, y1], '名称': name,
                      '拉普拉斯方差': round(float(lap.var()), 2)})
    rep['清晰度'] = sharp
    # ---------- 倒影（帧275） ----------
    g = lum(grab(275))
    prof = [round(float(g[y, 200:450].mean()), 1) for y in range(660, 920, 10)]
    rep['帧275倒影竖向亮度剖面'] = {'x范围': [200, 450], 'y起点': 660, '步长': 10, '剖面': prof}
    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump(rep, f, ensure_ascii=False, indent=1)
    print(json.dumps(rep, ensure_ascii=False, indent=1))

if __name__ == '__main__':
    main()