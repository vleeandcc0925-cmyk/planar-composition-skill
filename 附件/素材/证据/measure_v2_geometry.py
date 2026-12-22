# -*- coding: utf-8 -*-
"""新视频2 几何与质感测量：网格周期、文字带高、卡片包围盒、点阵、色散、颗粒、整幅对称度。

全部在内存里对原分辨率帧做运算，不写任何图片文件。
"""
import subprocess, json, os
import numpy as np
from PIL import Image, ImageFilter

VID = r'13442240269518547.mp4'
FF = r'ffmpeg'
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'measure_v2_geometry.json')
W, H, FPS = 1440, 1080, 24

def grab(n):
    p = subprocess.run([FF, '-v', 'error', '-i', VID, '-vf', f'select=eq(n\\,{n})', '-frames:v', '1',
                        '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True)
    return np.frombuffer(p.stdout[:W * H * 3], np.uint8).reshape(H, W, 3)

def lum(a):
    a = a.astype(np.float64)
    return 0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]

def win(a, x0, y0, x1, y1):
    return a[y0:y1, x0:x1]

def ac_period(g, axis, lo=20, hi=300):
    g = g - g.mean()
    prof = g.mean(axis=0) if axis == 'x' else g.mean(axis=1)
    prof = prof - prof.mean()
    ac = np.correlate(prof, prof, 'full')[len(prof) - 1:]
    if ac[0] == 0:
        return []
    ac = ac / ac[0]
    peaks = []
    for i in range(lo, min(hi, len(ac) - 1)):
        if ac[i] > ac[i - 1] and ac[i] >= ac[i + 1] and ac[i] > 0.05:
            peaks.append((i, round(float(ac[i]), 3)))
    return peaks

def bands(mask_rows, min_gap=2):
    out, s = [], None
    for i, v in enumerate(mask_rows):
        if v and s is None:
            s = i
        elif not v and s is not None:
            out.append((s, i - 1, i - s)); s = None
    if s is not None:
        out.append((s, len(mask_rows) - 1, len(mask_rows) - s))
    return out

def bbox(mask):
    ys, xs = np.where(mask)
    if len(xs) == 0:
        return None
    return [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max()), int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1)]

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
                out.append({'面积': len(pts), 'x0': min(xs), 'y0': min(ys), 'x1': max(xs), 'y1': max(ys)})
    return out

def main():
    rep = {}
    # ---------- 网格周期 ----------
    grid = []
    for n, x0, y0, x1, y1, axis, note in [
        (83, 0, 0, 1440, 90, 'x', '帧83 顶部横带（卡片上方）'),
        (83, 250, 0, 420, 1000, 'y', '帧83 左侧竖带（避开左下灰三角）'),
        (107, 0, 0, 1440, 55, 'x', '帧107 顶部横带'),
        (107, 0, 0, 85, 1080, 'y', '帧107 左侧竖带'),
        (131, 0, 0, 1440, 60, 'x', '帧131 顶部横带'),
    ]:
        g = lum(win(grab(n), x0, y0, x1, y1))
        pk = ac_period(g, axis, 20, 300)
        grid.append({'帧号': n, '时间_秒': round(n / FPS, 3), '窗口': [x0, y0, x1, y1], '方向': axis,
                     '说明': note, '自相关峰(滞后px,归一化值)': pk[:6]})
    rep['网格周期'] = grid
    # ---------- 文字带高 ----------
    text = []
    for n, x0, y0, x1, y1, thr, mode, name in [
        (59, 340, 370, 1010, 690, 200, 'bright', 'Kesh（3D 大字）'),
        (59, 440, 965, 980, 1015, 180, 'bright', '底部版权小字'),
        (59, 130, 435, 325, 495, 180, 'bright', 'Typography 小字'),
        (107, 600, 275, 805, 340, 200, 'bright', 'Another'),
        (107, 940, 128, 1185, 165, 180, 'bright', '导航字 Features/Pricing/Platform'),
        (107, 240, 268, 372, 318, 190, 'bright', '#Vivian'),
        (107, 138, 338, 228, 378, 190, 'bright', 'MENU'),
        (107, 630, 935, 720, 1005, 180, 'bright', '工具栏 123'),
        (107, 1005, 583, 1090, 608, 150, 'bright', 'Get Started 小胶囊字'),
    ]:
        g = lum(win(grab(n), x0, y0, x1, y1))
        m = (g > thr) if mode == 'bright' else (g < thr)
        rows = m.sum(1) > 0
        bs = bands(rows)
        hs = [b[2] for b in bs]
        text.append({'帧号': n, '时间_秒': round(n / FPS, 3), '窗口': [x0, y0, x1, y1], '阈值': thr,
                     '名称': name, '带数': len(bs), '各带行区间': bs,
                     '最大带高px': max(hs) if hs else 0})
    rep['文字带高'] = text
    # ---------- 卡片包围盒 ----------
    cards = []
    for n, x0, y0, x1, y1, rule, name in [
        (107, 60, 120, 520, 1010, 'lum>150', '帧107 左侧菜单面板'),
        (107, 420, 0, 1440, 830, 'lum>150', '帧107 主卡片'),
        (203, 150, 250, 1300, 1080, 'lum<70', '帧203 Consumption 深色卡片（含倾斜）'),
        (275, 120, 340, 530, 710, 'lum>150', '帧275 Walk 卡片'),
    ]:
        g = lum(win(grab(n), x0, y0, x1, y1))
        m = (g > 150) if rule == 'lum>150' else (g < 70)
        bb = bbox(m)
        cards.append({'帧号': n, '时间_秒': round(n / FPS, 3), '窗口': [x0, y0, x1, y1], '规则': rule,
                      '名称': name, '包围盒_窗口内': bb,
                      '面积占比%': round(float(m.mean() * 100), 3)})
    rep['卡片包围盒'] = cards
    # ---------- 点阵 ----------
    g = lum(win(grab(107), 1120, 600, 1290, 710))
    cs = comps(g < 150)
    cs = [c for c in cs if c['面积'] >= 4]
    xs = sorted(set(round((c['x0'] + c['x1']) / 2, 1) for c in cs))
    ys = sorted(set(round((c['y0'] + c['y1']) / 2, 1) for c in cs))
    rep['点阵_帧107右下'] = {'窗口': [1120, 600, 1290, 710], '阈值': 'lum<150', '连通块数': len(cs),
                            '连通块': cs, '中心x序列': xs, '中心y序列': ys}
    # ---------- 色散（红蓝通道位移） ----------
    ca = []
    for n, x0, y0, x1, y1, name in [(203, 290, 395, 650, 470, '帧203 Consumption 标题'),
                                    (107, 240, 265, 375, 320, '帧107 #Vivian')]:
        a = win(grab(n), x0, y0, x1, y1).astype(np.float64)
        r = a[..., 0]; b = a[..., 2]
        best, bd = -2, 0
        for d in range(-8, 9):
            if d >= 0:
                x = r[:, d:]; y = b[:, :b.shape[1] - d]
            else:
                x = r[:, :d]; y = b[:, -d:]
            if x.size == 0:
                continue
            c = float(np.corrcoef(x.ravel(), y.ravel())[0, 1])
            if c > best:
                best, bd = c, d
        ca.append({'帧号': n, '时间_秒': round(n / FPS, 3), '窗口': [x0, y0, x1, y1], '名称': name,
                   '最佳位移px_R相对B': bd, '相关系数': round(best, 4)})
    rep['色散'] = ca
    # ---------- 颗粒 ----------
    grain = []
    for n, x0, y0, x1, y1, name in [(275, 100, 40, 700, 260, '帧275 顶部背景'),
                                     (11, 100, 40, 700, 260, '帧11 顶部背景'),
                                     (347, 100, 40, 700, 260, '帧347 顶部背景')]:
        a = win(grab(n), x0, y0, x1, y1)
        im = Image.fromarray(a).convert('L')
        g0 = np.asarray(im, np.float64)
        gb = np.asarray(im.filter(ImageFilter.GaussianBlur(3)), np.float64)
        res = g0 - gb
        grain.append({'帧号': n, '时间_秒': round(n / FPS, 3), '窗口': [x0, y0, x1, y1], '名称': name,
                      '残差标准差_灰阶': round(float(res.std()), 3),
                      '残差绝对值中位_灰阶': round(float(np.median(np.abs(res))), 3)})
    rep['颗粒'] = grain
    # ---------- 整幅对称度 ----------
    sym = []
    for n in [11, 35, 59, 83, 107, 131, 155, 179, 203, 227, 251, 275, 299, 322, 347, 371]:
        a = np.asarray(Image.fromarray(grab(n)).resize((480, 360))).astype(np.float64)
        g = lum(a)
        s = 1.0 - float(np.abs(g - g[:, ::-1]).mean() / 255.0)
        sym.append({'帧号': n, '时间_秒': round(n / FPS, 3), 'sym': round(s, 4)})
    rep['整幅对称度sym'] = sym
    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump(rep, f, ensure_ascii=False, indent=1)
    print(json.dumps(rep, ensure_ascii=False, indent=1))

if __name__ == '__main__':
    main()