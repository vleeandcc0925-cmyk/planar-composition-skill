# -*- coding: utf-8 -*-
# 第四轮测量（2026-12-14）：印刷页三项「标了风险但一直没重算」的读数重算。
# 用法： python measure8.py
# 读的是包里已有的两样东西，都不重新渲染、不动代码库：
#   ① 配方  附件/示例/配方11_印刷_A5_300dpi.json
#   ② 成图  附件/示例/输出/示例12_印刷_A5_300dpi.png
# 输出：measure_report8.json（写在脚本旁边）
#
# 重算哪三项（v1.0 首版「量了五件事」，第三轮只重算了出血/标记与暗部藏字两件）：
#   A 最小线宽（发虚风险）  B RGB→CMYK 直转（假黑风险）  C 网点与网线（lpi 风险）
import os, json
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
RECIPE = os.path.abspath(os.path.join(HERE, '..', '..', '示例', '配方11_印刷_A5_300dpi.json'))
PNG = os.path.abspath(os.path.join(HERE, '..', '..', '示例', '输出', '示例12_印刷_A5_300dpi.png'))
DPI = 300.0
MM_PER_INCH = 25.4
PT_PER_INCH = 72.0


def hex2rgb(h):
    h = h.lstrip('#')
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], dtype=np.float64)


def srgb_to_lin(c):
    c = np.asarray(c, dtype=np.float64) / 255.0
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def lab_of(rgb):
    """CIELAB（D65）。自实现，不 import 代码库；用页面已登记的两个 L* 校验。"""
    lin = srgb_to_lin(rgb)
    M = np.array([[0.4124564, 0.3575761, 0.1804375],
                  [0.2126729, 0.7151522, 0.0721750],
                  [0.0193339, 0.1191920, 0.9503041]])
    xyz = M @ lin
    white = np.array([0.95047, 1.00000, 1.08883])
    t = xyz / white
    f = np.where(t > 0.008856, np.cbrt(t), 7.787 * t + 16.0 / 116.0)
    L = 116.0 * f[1] - 16.0
    a = 500.0 * (f[0] - f[1])
    b = 200.0 * (f[1] - f[2])
    return np.array([L, a, b])


def de76(p, q):
    return float(np.linalg.norm(lab_of(p) - lab_of(q)))


# ---------- A 最小线宽 ----------
def part_a():
    rec = json.load(open(RECIPE, encoding='utf-8'))
    W, H = rec['canvas']['w'], rec['canvas']['h']
    out = {'canvas_px': [W, H], 'dpi': DPI, 'from_recipe': [], 'from_png': []}
    for l in rec['layers']:
        p = l.get('params', {})
        sw = p.get('stroke', p.get('w'))
        if l['op'] in ('frame', 'line', 'axis') and isinstance(sw, (int, float)):
            px = sw * H
            out['from_recipe'].append({
                'layer': l['name'], 'op': l['op'], 'stroke_param': sw,
                'stroke_px(＝参数×画高)': round(px, 4),
                'mm@300dpi': round(px / DPI * MM_PER_INCH, 4),
                'pt@300dpi': round(px / DPI * PT_PER_INCH, 4)})
    g = np.asarray(Image.open(PNG).convert('RGB')).astype(np.float64)
    bg = hex2rgb(rec['palette']['bg'])
    # 成图上量线宽：取一条只穿过这一根线的横带，按「覆盖度之和」算等效宽度
    probes = [('裁切框左边线', 1200, 20, 50, '#6E6E6E'),
              ('裁切框右边线', 1200, W - 51, W - 20, '#6E6E6E'),
              ('竖轴', 1000, 100, 130, '#4A4A4A')]
    for label, y, x0, x1, linehex in probes:
        strip = g[y - 3:y + 4, x0:x1].mean(axis=0)          # 7 行平均，压掉颗粒
        line = hex2rgb(linehex)
        cover = np.clip((strip - bg).sum(axis=1) / max((line - bg).sum(), 1e-9), 0, None)
        eff = float(cover.sum())
        out['from_png'].append({'probe': label, 'row_y': y, 'x_range': [x0, x1], 'line_color': linehex,
                                'effective_width_px': round(eff, 3),
                                'mm@300dpi': round(eff / DPI * MM_PER_INCH, 4),
                                'pt@300dpi': round(eff / DPI * PT_PER_INCH, 4)})
    out['换算复核（页面第 2 节第 4 条写的建议值）'] = {
        '0.15mm 折 px@300dpi': round(0.15 / MM_PER_INCH * DPI, 3),
        '0.15mm 折 pt': round(0.15 / MM_PER_INCH * PT_PER_INCH, 3),
        '0.5pt 折 mm': round(0.5 / PT_PER_INCH * MM_PER_INCH, 4),
        '0.5pt 折 px@300dpi': round(0.5 / PT_PER_INCH * DPI, 3),
        '页面写「≈0.43pt」': round(0.15 / MM_PER_INCH * PT_PER_INCH, 3),
        '页面写「0.5pt＝0.176mm」': round(0.5 / PT_PER_INCH * MM_PER_INCH, 4),
    }
    return out


# ---------- B RGB→CMYK 直转 ----------
def part_b():
    img = Image.open(PNG).convert('RGB')
    W, H = img.size
    im = img.convert('CMYK')
    ca = np.asarray(im, np.float64) / 255.0
    back = np.asarray(im.convert('RGB'), np.float64)
    out = {'file': '附件/示例/输出/示例12_印刷_A5_300dpi.png',
           '转换方式': 'PIL Image.convert("CMYK")，无 ICC 描述文件',
           'pil_version': Image.__version__ if hasattr(Image, '__version__') else None,
           'solid_reference': [], 'regions': []}
    for hexs in ('#141414', '#303030', '#3B4BFF'):
        rgb = hex2rgb(hexs)
        c = np.asarray(Image.new('RGB', (8, 8), tuple(int(v) for v in rgb)).convert('CMYK'), np.float64)[0, 0] / 255.0
        out['solid_reference'].append({'hex': hexs, 'cmyk_pct': [round(float(v) * 100, 1) for v in c],
                                       'TAC_pct': round(float(c.sum()) * 100, 1),
                                       'roundtrip_rgb': [int(v) for v in np.asarray(
                                           Image.new('RGB', (8, 8), tuple(int(v) for v in rgb)).convert('CMYK').convert('RGB'))[0, 0]]})
    boxes = [('底色区（与 v1.0 同一框）', (int(0.02 * W), int(0.02 * H), int(0.10 * W), int(0.08 * H)), '#141414'),
             ('强调色块（与 v1.0 同一框）', (int(0.94 * W), int(0.66 * H), int(1.0 * W), int(0.90 * H)), '#3B4BFF'),
             ('暗部藏字色块（整块取中位）', None, '#303030')]
    for label, box, refhex in boxes:
        if box is None:
            continue
        sub = ca[box[1]:box[3], box[0]:box[2]].reshape(-1, 4)
        mean = sub.mean(0) * 100.0
        bsub = back[box[1]:box[3], box[0]:box[2]].reshape(-1, 3)
        out['regions'].append({'region': label, 'box': list(box),
                               'cmyk_mean_pct': [round(float(v), 1) for v in mean],
                               'TAC_pct': round(float(mean.sum()), 1),
                               'K_pct': round(float(mean[3]), 1),
                               'roundtrip_mean_rgb': [round(float(v), 1) for v in bsub.mean(0)],
                               'roundtrip_dE76_vs_' + refhex: round(de76(bsub.mean(0), hex2rgb(refhex)), 2)})
    out['L*_校验（自实现的 CIELAB 对不对，用页面已登记的两个数验）'] = {
        '#141414 L*': round(float(lab_of(hex2rgb('#141414'))[0]), 2), '页面登记': 6.32,
        '#303030 L*': round(float(lab_of(hex2rgb('#303030'))[0]), 2), '页面登记': 19.87,
        'ΔL*': round(float(lab_of(hex2rgb('#303030'))[0] - lab_of(hex2rgb('#141414'))[0]), 2), '页面登记': 13.55}
    return out


# ---------- C 网点与网线 ----------
def part_c():
    rec = json.load(open(RECIPE, encoding='utf-8'))
    W, H = rec['canvas']['w'], rec['canvas']['h']
    ht = [l for l in rec['layers'] if l.get('texture', {}).get('kind') == 'halftone'][0]
    cell = ht['texture']['cell']
    angle = ht['texture'].get('angle')
    out = {'halftone_layer': ht['name'], 'cell_px(配方)': cell, 'angle(配方)': angle,
           'cell_mm@300dpi': round(cell / DPI * MM_PER_INCH, 4),
           '等效网线 lpi（25.4÷cell_mm）': round(MM_PER_INCH / (cell / DPI * MM_PER_INCH), 1)}
    out['页面第 2 节第 3 条那句「133–175lpi 对应 cell 1.5–1.9px」的复算'] = {
        '133lpi → cell_mm': round(MM_PER_INCH / 133.0, 4), '133lpi → cell_px@300dpi': round(MM_PER_INCH / 133.0 / MM_PER_INCH * DPI, 3),
        '175lpi → cell_mm': round(MM_PER_INCH / 175.0, 4), '175lpi → cell_px@300dpi': round(MM_PER_INCH / 175.0 / MM_PER_INCH * DPI, 3),
        '1.5px@300dpi → lpi': round(MM_PER_INCH / (1.5 / DPI * MM_PER_INCH), 1),
        '1.9px@300dpi → lpi': round(MM_PER_INCH / (1.9 / DPI * MM_PER_INCH), 1)}
    # 成图上量：半调块区域做二维 FFT，找最强的非直流峰
    g = np.asarray(Image.open(PNG).convert('L')).astype(np.float64)
    x0, y0 = int(ht['params']['x'] * W), int(ht['params']['y'] * H)
    x1, y1 = int((ht['params']['x'] + ht['params']['w']) * W), int((ht['params']['y'] + ht['params']['h']) * H)
    crop = g[y0:y1, x0:x1]
    crop = crop - crop.mean()
    F = np.abs(np.fft.fftshift(np.fft.fft2(crop)))
    h, w = F.shape
    cy, cx = h // 2, w // 2
    F[cy - 3:cy + 4, cx - 3:cx + 4] = 0
    iy, ix = np.unravel_index(np.argmax(F), F.shape)
    fy, fx = (iy - cy) / h, (ix - cx) / w
    mag = float(np.hypot(fx, fy))
    out['from_png_fft'] = {'box': [x0, y0, x1, y1], 'crop_px': [w, h],
                           'peak_freq_cycles_per_px': [round(fx, 5), round(fy, 5)],
                           'peak_magnitude': round(mag, 5),
                           'period_px(＝1/|f|)': round(1.0 / mag, 3) if mag > 0 else None,
                           'period_mm@300dpi': round(1.0 / mag / DPI * MM_PER_INCH, 4) if mag > 0 else None,
                           '等效 lpi': round(MM_PER_INCH / (1.0 / mag / DPI * MM_PER_INCH), 1) if mag > 0 else None,
                           'angle_deg': round(float(np.degrees(np.arctan2(fy, fx))), 1),
                           'peak_height_vs_median': round(float(F.max() / (np.median(F) + 1e-9)), 1)}
    return out


rep = {'A_最小线宽': part_a(), 'B_RGB转CMYK': part_b(), 'C_网点与网线': part_c()}
print(json.dumps(rep, ensure_ascii=False, indent=1))
with open(os.path.join(HERE, 'measure_report8.json'), 'w', encoding='utf-8') as f:
    json.dump(rep, f, ensure_ascii=False, indent=1)
