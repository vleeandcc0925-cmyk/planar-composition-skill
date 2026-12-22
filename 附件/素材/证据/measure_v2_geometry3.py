# -*- coding: utf-8 -*-
"""新视频2 第三轮：干净窗口颗粒、卡片扫描线宽高、点阵复查、两处文字重测。"""
import subprocess, json, os
import numpy as np
from PIL import Image, ImageFilter

VID = r'13442240269518547.mp4'
FF = r'ffmpeg'
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'measure_v2_geometry3.json')
W, H, FPS = 1440, 1080, 24
cache = {}

def grab(n):
    if n in cache: return cache[n]
    p = subprocess.run([FF, '-v', 'error', '-i', VID, '-vf', f'select=eq(n\\,{n})', '-frames:v', '1',
                        '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True)
    a = np.frombuffer(p.stdout[:W * H * 3], np.uint8).reshape(H, W, 3)
    cache[n] = a; return a

def lum(a):
    a = a.astype(np.float64); return 0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]

def sat(a):
    a = a.astype(np.float64); mx = a.max(2); mn = a.min(2)
    return np.where(mx > 0, (mx - mn) / np.maximum(mx, 1e-6), 0.0)

def runs(mask):
    out, s = [], None
    for i, v in enumerate(mask):
        if v and s is None: s = i
        elif not v and s is not None:
            out.append([s, i - 1, i - s]); s = None
    if s is not None: out.append([s, len(mask) - 1, len(mask) - s])
    return out

def comps(mask):
    h, w = mask.shape; seen = np.zeros_like(mask, bool); out = []
    for y in range(h):
        for x in range(w):
            if mask[y, x] and not seen[y, x]:
                st = [(y, x)]; seen[y, x] = True; pts = []
                while st:
                    cy, cx = st.pop(); pts.append((cy, cx))
                    for dy in (-1, 0, 1):
                        for dx in (-1, 0, 1):
                            ny, nx = cy + dy, cx + dx
                            if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and not seen[ny, nx]:
                                seen[ny, nx] = True; st.append((ny, nx))
                ys = [p[0] for p in pts]; xs = [p[1] for p in pts]
                out.append({'面积': len(pts), 'w': max(xs) - min(xs) + 1, 'h': max(ys) - min(ys) + 1, 'x0': min(xs), 'y0': min(ys)})
    return out

def main():
    rep = {}
    grain = []
    for n, x0, y0, x1, y1, name in [
        (11, 700, 300, 1300, 600, '帧11 右中背景'),
        (35, 700, 300, 1300, 600, '帧35 右中背景'),
        (203, 60, 60, 500, 300, '帧203 左上背景'),
        (275, 600, 40, 1000, 150, '帧275 顶部背景（避开返回按钮与 JOIN US）'),
        (347, 100, 40, 700, 260, '帧347 顶部背景'),
        (371, 100, 40, 700, 260, '帧371 顶部背景'),
    ]:
        im = Image.fromarray(grab(n)[y0:y1, x0:x1]).convert('L')
        g0 = np.asarray(im, np.float64); gb = np.asarray(im.filter(ImageFilter.GaussianBlur(3)), np.float64)
        res = g0 - gb
        grain.append({'帧号': n, '时间_秒': round(n / FPS, 3), '窗口': [x0, y0, x1, y1], '名称': name,
                      '残差标准差_灰阶': round(float(res.std()), 3), '残差P95_灰阶': round(float(np.percentile(np.abs(res), 95)), 3)})
    rep['颗粒_干净窗口'] = grain
    scan = []
    for n, y, x0, x1, rule, name in [
        (107, 400, 380, 1440, 'sat<0.30&lum>150', '帧107 主卡片 横向扫描线 y=400'),
        (107, 600, 40, 560, 'sat<0.30&lum>150', '帧107 菜单面板 横向扫描线 y=600'),
        (275, 550, 100, 560, 'sat<0.35&lum>120', '帧275 Walk 卡片 横向扫描线 y=550'),
        (275, 550, 520, 1020, 'sat<0.35&lum>120', '帧275 天气卡片 横向扫描线 y=550'),
        (203, 600, 100, 1400, 'lum<70', '帧203 Consumption 卡片 横向扫描线 y=600'),
    ]:
        a = grab(n)[y:y + 1, x0:x1]; s = sat(a)[0]; g = lum(a)[0]
        m = (s < 0.30) & (g > 150) if rule.startswith('sat<0.30') else ((s < 0.35) & (g > 120) if rule.startswith('sat<0.35') else (g < 70))
        rs = runs(m)
        scan.append({'帧号': n, '扫描线y': y, 'x范围': [x0, x1], '规则': rule, '名称': name, '连续段': rs,
                     '最长段px': max([r[2] for r in rs]) if rs else 0})
    for n, x, y0, y1, rule, name in [
        (107, 900, 0, 900, 'sat<0.30&lum>150', '帧107 主卡片 纵向扫描线 x=900'),
        (107, 300, 100, 1050, 'sat<0.30&lum>150', '帧107 菜单面板 纵向扫描线 x=300'),
        (275, 300, 330, 720, 'sat<0.35&lum>120', '帧275 Walk 卡片 纵向扫描线 x=300'),
        (275, 750, 300, 780, 'sat<0.35&lum>120', '帧275 天气卡片 纵向扫描线 x=750'),
        (203, 700, 200, 1080, 'lum<70', '帧203 Consumption 卡片 纵向扫描线 x=700'),
    ]:
        a = grab(n)[y0:y1, x:x + 1]; s = sat(a)[:, 0]; g = lum(a)[:, 0]
        m = (s < 0.30) & (g > 150) if rule.startswith('sat<0.30') else ((s < 0.35) & (g > 120) if rule.startswith('sat<0.35') else (g < 70))
        rs = runs(m)
        scan.append({'帧号': n, '扫描线x': x, 'y范围': [y0, y1], '规则': rule, '名称': name, '连续段': rs,
                     '最长段px': max([r[2] for r in rs]) if rs else 0})
    rep['卡片扫描线'] = scan
    a = grab(107)[560:760, 1080:1340]; g = lum(a)
    med = float(np.median(g))
    for thr in (med - 12, med - 20):
        cs = [c for c in comps(g < thr) if c['面积'] >= 3]
        rep['点阵_相对阈值_中位减%d' % int(med - thr)] = {'窗口': [1080, 560, 1340, 760], '窗口中位亮度': round(med, 1),
            '连通块数': len(cs), '块高': sorted(c['h'] for c in cs),
            '中心x': sorted(set(round(c['x0'] + c['w'] / 2, 1) for c in cs)),
            '中心y': sorted(set(round(c['y0'] + c['h'] / 2, 1) for c in cs))}
    txt = []
    for n, x0, y0, x1, y1, mode, thr, name in [
        (107, 940, 130, 1180, 165, 'rel', 18, '帧107 导航字 Features/Pricing/Platform'),
        (24, 100, 60, 1340, 520, 'rel', 40, '帧24 What u say? 场景（相对阈值）'),
        (35, 100, 60, 1340, 520, 'rel', 40, '帧35 What u say? 场景（相对阈值）'),
        (275, 230, 765, 345, 805, 'rel', 18, '帧275 Spatial UI 小字'),
    ]:
        a = grab(n)[y0:y1, x0:x1]; g = lum(a); med = float(np.median(g))
        m = g > (med + thr)
        cs = [c for c in comps(m) if c['面积'] >= 3]
        hs = sorted(c['h'] for c in cs)
        txt.append({'帧号': n, '时间_秒': round(n / FPS, 3), '窗口': [x0, y0, x1, y1], '规则': 'rel+%d' % thr,
                    '窗口中位亮度': round(med, 1), '名称': name, '连通块数': len(cs),
                    '字形高最大px': int(max(hs)) if hs else 0, '字形高中位px': float(np.median(hs)) if hs else 0,
                    '各块高': hs[:40]})
    rep['文字重测'] = txt
    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump(rep, f, ensure_ascii=False, indent=1)
    print(json.dumps(rep, ensure_ascii=False, indent=1))

if __name__ == '__main__':
    main()