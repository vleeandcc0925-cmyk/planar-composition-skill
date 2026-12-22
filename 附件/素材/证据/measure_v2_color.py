# -*- coding: utf-8 -*-
"""新视频2 逐关键帧配色测量（480 宽口径）。

量法（照抄 口径补全_2026-12-14 的两把尺子与 色相桶 口径，换成本片关键帧）：
  - 取帧：ffmpeg 按帧号取原分辨率 RGB 帧（内存管道，不落盘），PIL resize 到 480x360（PIL 默认 bicubic）
  - 底色：k-means k=6（种子 0、20 轮）最大簇的中心（自定：本片没有配方，底色按最大簇取）
  - 强调色候选：除底色簇外、占比 >=0.5% 的簇中心（自定：原口径的 accent 来自配方 palette，视频帧没有配方）
  - 甲R（主尺）：RGB 欧氏距离 < tol，tol = dist_rgb(强调色, 底色) * 0.35
  - 丁R（浅底复核）：CIELAB dE76 < de，de = dE76(强调色, 底色) * 0.35
  - 色相桶数：高饱和像素（sat>=0.20 且 max>=40）按色相 30 度一桶，桶占该组 >=1% 才计一桶
输出：measure_v2_color.json
"""
import subprocess, json, os
import numpy as np
from PIL import Image

VID = r'13442240269518547.mp4'
FF = r'ffmpeg'
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'measure_v2_color.json')
W, H, FPS = 1440, 1080, 24
K = 0.35
TIMES = [0.5, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0, 11.0, 12.0, 13.0, 14.0, 15.0]

def grab(n):
    p = subprocess.run([FF, '-v', 'error', '-i', VID, '-vf', f'select=eq(n\\,{n})', '-frames:v', '1',
                        '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True)
    b = p.stdout
    return np.frombuffer(b[:W * H * 3], np.uint8).reshape(H, W, 3)

def kmeans(px, k=6, seed=0, iters=20):
    rng = np.random.default_rng(seed)
    c = px[rng.choice(len(px), size=k, replace=False)].copy()
    for _ in range(iters):
        d = ((px[:, None, :] - c[None, :, :]) ** 2).sum(2)
        lab = d.argmin(1)
        for j in range(k):
            m = lab == j
            if m.any():
                c[j] = px[m].mean(0)
    cnt = np.bincount(lab, minlength=k)
    return cnt / cnt.sum(), c

def lab_of(rgb):
    c = np.asarray(rgb, np.float64) / 255.0
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    M = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    xyz = c.reshape(-1, 3) @ M.T
    xyz = xyz / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[:, 1] - 16, 500 * (f[:, 0] - f[:, 1]), 200 * (f[:, 1] - f[:, 2])], axis=1)

def hexs(c):
    return '#%02X%02X%02X' % tuple(int(max(0, min(255, round(v)))) for v in c)

def hsv_split(a):
    mx = a.max(2); mn = a.min(2); d = mx - mn
    sat = np.where(mx > 0, d / np.maximum(mx, 1e-6), 0.0)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    hue = np.zeros_like(mx)
    nz = d > 0
    i = nz & (mx == r); hue[i] = (60 * ((g[i] - b[i]) / d[i])) % 360
    i = nz & (mx == g); hue[i] = 60 * ((b[i] - r[i]) / d[i]) + 120
    i = nz & (mx == b); hue[i] = 60 * ((r[i] - g[i]) / d[i]) + 240
    return hue, sat

def run(t):
    n = int(round(t * FPS))
    full = grab(n)
    im = Image.fromarray(full)
    a = np.asarray(im.resize((480, 360))).astype(np.float64)
    px = a.reshape(-1, 3)
    share, cent = kmeans(px)
    order = np.argsort(-share)
    base_i = int(order[0])
    base = cent[base_i]
    base_share = float(share[base_i] * 100)
    p_lab = lab_of(px)
    accs = []
    for i in order[1:]:
        sh = float(share[i] * 100)
        if sh < 0.5:
            continue
        acc = cent[i]
        d_rgb = float(np.sqrt(((acc - base) ** 2).sum()))
        tol = d_rgb * K
        area_jia = float((np.sqrt(((px - acc) ** 2).sum(1)) < tol).mean() * 100)
        d_lab = float(np.sqrt(((lab_of(acc.reshape(1, 3))[0] - lab_of(base.reshape(1, 3))[0]) ** 2).sum()))
        de = d_lab * K
        area_ding = float((np.sqrt(((p_lab - lab_of(acc.reshape(1, 3))[0]) ** 2).sum(1)) < de).mean() * 100)
        accs.append({'簇占比%': round(sh, 3), '色值': hexs(acc), '到_底色RGB距离': round(d_rgb, 2),
                     '等效tol': round(tol, 2), '甲R面积%': round(area_jia, 4),
                     '到_底色dE76': round(d_lab, 2), '等效dE': round(de, 2), '丁R面积%': round(area_ding, 4)})
    hue, sat = hsv_split(a)
    sel = (sat >= 0.20) & (a.max(2) >= 40)
    if sel.any():
        hb = (hue[sel] // 30).astype(np.int32)
        c = np.bincount(hb, minlength=12)
        sh_h = c / c.sum()
        hbins = int((sh_h >= 0.01).sum())
        detail = {str(int(k * 30)) + '-' + str(int(k * 30 + 30)): round(float(v), 4) for k, v in enumerate(sh_h) if v >= 0.01}
    else:
        hbins, detail = 0, {}
    gray = a.mean(2)
    return {'时间_秒': t, '帧号': n,
            '底色': hexs(base), '底色簇占比%': round(base_share, 3),
            '六簇': [{'占比%': round(float(share[i] * 100), 3), '色值': hexs(cent[i])} for i in order],
            '强调色候选': accs,
            '色相桶数': hbins, '色相桶明细': detail,
            '高饱和像素占比%': round(float(sel.mean() * 100), 3),
            '近黑像素占比%_lum<16': round(float((gray < 16).mean() * 100), 3),
            '平均亮度': round(float(gray.mean()), 1),
            '底色亮度L': round(float(lab_of(base.reshape(1, 3))[0][0]), 1)}

def main():
    rows = [run(t) for t in TIMES]
    rep = {'片': '新视频2', '宽度口径': '480 宽（PIL bicubic 缩到 480x360）',
           '容差': '相对容差 k=0.35；甲R=RGB 欧氏距离；丁R=CIELAB dE76',
           '底色取法': 'k-means k=6 种子0 20轮 的最大簇中心（自定）',
           '强调色取法': '除底色簇外占比>=0.5% 的簇中心（自定；原口径 accent 来自配方 palette）',
           '关键帧': rows}
    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump(rep, f, ensure_ascii=False, indent=1)
    for r in rows:
        print('== t=%.1f 帧%d 底色%s(%.1f%%) L=%.1f 色相桶=%d 高饱和=%.1f%% 近黑=%.1f%%' % (
            r['时间_秒'], r['帧号'], r['底色'], r['底色簇占比%'], r['底色亮度L'],
            r['色相桶数'], r['高饱和像素占比%'], r['近黑像素占比%_lum<16']))
        for a in r['强调色候选']:
            print('   簇%s %6.2f%%  RGB距%7.2f tol%7.2f 甲R %7.4f%%  dE%6.2f 丁R %7.4f%%' % (
                a['色值'], a['簇占比%'], a['到_底色RGB距离'], a['等效tol'], a['甲R面积%'],
                a['到_底色dE76'], a['丁R面积%']))

if __name__ == '__main__':
    main()