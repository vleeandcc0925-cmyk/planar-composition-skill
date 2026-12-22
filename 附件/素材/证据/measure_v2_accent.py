# -*- coding: utf-8 -*-
"""新视频2 强调色面积（480 宽、相对容差 k=0.35、甲R 主尺 / 丁R 浅底复核）与色相桶数。

取帧：与既有 1fps 抽帧对齐的 16 个帧号（measure_v2_frames.json 给出，偏差 +11 帧 ≈ +0.458 秒）。
底色两把口径并列：
  A  k-means k=6（种子 0、20 轮）最大簇中心
  B  画面外圈 4% 边框带像素的逐通道中位数（自定；本片底色是渐变，最大簇法在渐变上不稳）
强调色：画面自述的四个色值（2.458 秒那一帧色卡上的文字 #E1E12F / #C6FF34 / #8A2BE2 / #F4F6FC），
        先用绝对容差 40 的占比核验它确实出现在画面里（核验口径，不是面积口径），再按甲R/丁R 报面积。
"""
import subprocess, json, os
import numpy as np
from PIL import Image

VID = r'13442240269518547.mp4'
FF = r'ffmpeg'
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'measure_v2_accent.json')
W, H, FPS = 1440, 1080, 24
K = 0.35
FRAMES = [11, 35, 59, 83, 107, 131, 155, 179, 203, 227, 251, 275, 299, 322, 347, 371]
PAL = {'#E1E12F': (225, 225, 47), '#C6FF34': (198, 255, 52), '#8A2BE2': (138, 43, 226), '#F4F6FC': (244, 246, 252)}

def grab(n):
    p = subprocess.run([FF, '-v', 'error', '-i', VID, '-vf', f'select=eq(n\\,{n})', '-frames:v', '1',
                        '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True)
    return np.frombuffer(p.stdout[:W * H * 3], np.uint8).reshape(H, W, 3)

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

def border_median(a):
    h, w, _ = a.shape
    b = max(1, int(round(w * 0.04)))
    m = np.zeros((h, w), bool)
    m[:b, :] = True; m[-b:, :] = True; m[:, :b] = True; m[:, -b:] = True
    return np.median(a[m], axis=0)

def run(n):
    full = grab(n)
    a = np.asarray(Image.fromarray(full).resize((480, 360))).astype(np.float64)
    px = a.reshape(-1, 3)
    share, cent = kmeans(px)
    bgA = cent[int(np.argmax(share))]
    bgB = border_median(a)
    p_lab = lab_of(px)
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
    rows = []
    for name, rgb in PAL.items():
        acc = np.array(rgb, np.float64)
        d = np.sqrt(((px - acc) ** 2).sum(1))
        m = d < 40
        pres = float(m.mean() * 100)
        item = {'色值': name, '核验占比%_绝对容差40': round(pres, 4)}
        if pres > 0.01:
            ys, xs = np.where(m.reshape(360, 480))
            item['核验像素中位色'] = hexs(np.median(px[m], axis=0))
            item['核验包围盒_480宽'] = [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]
            item['核验包围盒_原分辨率'] = [int(xs.min() * 3), int(ys.min() * 3), int(xs.max() * 3), int(ys.max() * 3)]
        for tag, bg in (('A_最大簇', bgA), ('B_边框中位', bgB)):
            d_rgb = float(np.sqrt(((acc - bg) ** 2).sum()))
            tol = d_rgb * K
            jia = float((d < tol).mean() * 100)
            d_lab = float(np.sqrt(((lab_of(acc.reshape(1, 3))[0] - lab_of(bg.reshape(1, 3))[0]) ** 2).sum()))
            de = d_lab * K
            ding = float((np.sqrt(((p_lab - lab_of(acc.reshape(1, 3))[0]) ** 2).sum(1)) < de).mean() * 100)
            item['底色' + tag] = hexs(bg)
            item['RGB距_' + tag] = round(d_rgb, 2)
            item['等效tol_' + tag] = round(tol, 2)
            item['甲R面积%_' + tag] = round(jia, 4)
            item['dE76_' + tag] = round(d_lab, 2)
            item['等效dE_' + tag] = round(de, 2)
            item['丁R面积%_' + tag] = round(ding, 4)
        rows.append(item)
    return {'帧号': n, '时间_秒': round(n / FPS, 3), '底色A_最大簇': hexs(bgA), '底色A簇占比%': round(float(share.max() * 100), 3),
            '底色B_边框中位': hexs(bgB), '色相桶数': hbins, '色相桶明细': detail,
            '高饱和像素占比%': round(float(sel.mean() * 100), 3), '强调色': rows}

def main():
    out = [run(n) for n in FRAMES]
    rep = {'片': '新视频2', '宽度口径': '480 宽（PIL 默认 bicubic 缩到 480x360）', '容差': '相对容差 k=0.35',
           '主尺': '甲R = RGB 欧氏距离', '复核尺': '丁R = CIELAB dE76（只在浅底帧作复核）',
           '底色口径A': 'k-means k=6 种子0 20轮 最大簇中心（自定）',
           '底色口径B': '外圈 4% 边框带逐通道中位数（自定）',
           '强调色来源': '画面自述色卡文字（读帧）+ 绝对容差 40 核验（实测）',
           '帧': out}
    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump(rep, f, ensure_ascii=False, indent=1)
    for r in out:
        print('== 帧%d t=%.3f 底色A=%s(%.1f%%) 底色B=%s 色相桶=%d 高饱和=%.1f%%' % (
            r['帧号'], r['时间_秒'], r['底色A_最大簇'], r['底色A簇占比%'], r['底色B_边框中位'],
            r['色相桶数'], r['高饱和像素占比%']))
        for it in r['强调色']:
            if it['核验占比%_绝对容差40'] <= 0.01:
                print('   %s 未出现（核验占比 %.4f%%）' % (it['色值'], it['核验占比%_绝对容差40']))
                continue
            print('   %s 核验%.3f%% 中位色%s | A: 甲R %.3f%% (tol %.1f) 丁R %.3f%% | B: 甲R %.3f%% (tol %.1f) 丁R %.3f%%' % (
                it['色值'], it['核验占比%_绝对容差40'], it.get('核验像素中位色', '-'),
                it['甲R面积%_A_最大簇'], it['等效tol_A_最大簇'], it['丁R面积%_A_最大簇'],
                it['甲R面积%_B_边框中位'], it['等效tol_B_边框中位'], it['丁R面积%_B_边框中位']))

if __name__ == '__main__':
    main()