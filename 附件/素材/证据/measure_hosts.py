# -*- coding: utf-8 -*-
# 宿主对照读数：把「同配方、不同宿主」的两张成图放在同一把尺子下量。
# 口径一行不改：全部调代码库 pc/measure.py（480 宽基准、甲R 相对容差 k=0.35、镜像对称度）。
# 本脚本只做三件事：① 调口径模块取强调色面积与对称度；② 两张图逐像素比对；
#                   ③ 把配方里的文字层级（主字÷最小字）一起记上。
# 代码库已在包内（附件/技术/代码库/scripts）：默认直接用，环境变量 PC_SCRIPTS 可覆盖；都找不到就报「未找到」退出（退出码 2）。
#
# 用法（一条命令一组）：
#   python measure_hosts.py --label "SVG 图文卡" --recipe 配方3.json \
#       --bitmap 输出\示例5_图文卡_1440x1440.png --host 输出\宿主_SVG_图文卡_1440x1440.png
#   加 --json 宿主对照.json 就把这一组并进同名文件（同 label 覆盖旧值），其余组保留。
import argparse
import json
import os
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))       # 平面构成设计_skill 根
CODE = os.environ.get('PC_SCRIPTS') or os.path.join(PKG, '附件', '技术', '代码库', 'scripts')
if not os.path.isdir(CODE):
    sys.stderr.write('未找到代码库 scripts（包内应在 附件\\技术\\代码库\\scripts）。把 PC_SCRIPTS 指到别的 scripts 目录再跑；'
                     '本脚本只做读数，不改代码。\n')
    sys.exit(2)
sys.path.insert(0, CODE)
try:
    from pc import measure
except ImportError:
    sys.stderr.write('代码库在 %s 里找不到 pc.measure：确认 PC_SCRIPTS 指到了含 pc 包的 scripts 目录。\n' % CODE)
    sys.exit(2)


def load(p):
    return np.asarray(Image.open(p).convert('RGB'), dtype=np.uint8)


def accent_of(img, recipe):
    """强调色面积：按代码库口径在 480 宽上算（返回读数与三件套）。"""
    acc = measure.accent_of(recipe)
    bg, _src = measure.bg_of(recipe, img)
    a = measure.shrink(img, measure.WIDTH)
    m = measure.accent_measure(a, acc, bg)
    return {
        'share_pct': round(m['share_rgb'], 3),
        'triple': measure.triple_line(m, measure.RULER_RGB),
        'tol': round(m['tol_rgb'], 1),
    }


def diff(bitmap, host):
    """两张图逐像素比。尺寸不同时先把宿主图缩到位图尺寸（双线性）。"""
    if host.shape != bitmap.shape:
        im = Image.fromarray(host).resize((bitmap.shape[1], bitmap.shape[0]), Image.BILINEAR)
        host = np.asarray(im, dtype=np.uint8)
    d = np.abs(bitmap.astype(np.int16) - host.astype(np.int16))
    per_px = d.max(2)
    return {
        'diff_px_pct': round(float((per_px > 0).mean() * 100.0), 3),      # 有任何一通道不同的像素占比
        'diff8_px_pct': round(float((per_px > 8).mean() * 100.0), 3),     # 肉眼可见的差（>8/255）
        'mae': round(float(d.mean()), 3),                                 # 平均绝对差（0–255）
        'max': int(per_px.max()),
    }


def contrast(fg, bg):
    def lin(c):
        c = c / 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    def L(hexs):
        s = hexs.lstrip('#')
        r, g, b = (int(s[i:i + 2], 16) for i in (0, 2, 4))
        return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)
    a, b = L(fg), L(bg)
    hi, lo = max(a, b), min(a, b)
    return round((hi + 0.05) / (lo + 0.05), 2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--label', required=True)
    ap.add_argument('--recipe', required=True)
    ap.add_argument('--bitmap', required=True, help='位图 Python 版成图（对照基线）')
    ap.add_argument('--host', required=True, help='被测宿主的成图（SVG 栅格化 / 浏览器截图）')
    ap.add_argument('--json', default=None, help='把这一组并进这个 JSON 文件')
    ap.add_argument('--crop', default=None,
                    help='只比某一块区域，写四个 0–1 的比例 x0,y0,x1,y1（例如只看中文那行字）')
    a = ap.parse_args()

    with open(a.recipe, encoding='utf-8') as f:
        recipe = json.load(f)
    W, H = int(recipe['canvas']['w']), int(recipe['canvas']['h'])
    bm, hs = load(a.bitmap), load(a.host)
    crop = None
    if a.crop:
        f = [float(v) for v in a.crop.split(',')]
        bmh, bmw = bm.shape[:2]
        box = (int(f[0] * bmw), int(f[1] * bmh), int(f[2] * bmw), int(f[3] * bmh))
        bm = bm[box[1]:box[3], box[0]:box[2]]
        hh, hw = hs.shape[:2]
        hbox = (int(f[0] * hw), int(f[1] * hh), int(f[2] * hw), int(f[3] * hh))
        hs = hs[hbox[1]:hbox[3], hbox[0]:hbox[2]]
        crop = [round(v, 3) for v in f]
    ratio, sizes = measure.text_ratio(recipe, H)

    rec = {
        'label': a.label,
        'recipe': os.path.basename(a.recipe),
        'canvas': [W, H],
        'bitmap_px': [int(bm.shape[1]), int(bm.shape[0])],
        'host_px': [int(hs.shape[1]), int(hs.shape[0])],
        # 只比区域时不报强调色与对称度：裁一小块之后这两个读数没有意义，照实置空
        'accent_bitmap': None if crop else accent_of(bm, recipe),
        'accent_host': None if crop else accent_of(hs, recipe),
        'symmetry_bitmap': None if crop else round(measure.symmetry(bm), 4),
        'symmetry_host': None if crop else round(measure.symmetry(hs), 4),
        'text_span_recipe': None if ratio is None else round(ratio, 2),
        'text_sizes_px': [round(s, 1) for s in sizes],
        'diff': diff(bm, hs),
        'crop': crop,
    }
    pal = recipe.get('palette') or {}
    if pal.get('fg') and pal.get('bg'):
        rec['contrast_fg_bg'] = contrast(pal['fg'], pal['bg'])
    if pal.get('accent') and pal.get('bg'):
        rec['contrast_accent_bg'] = contrast(pal['accent'], pal['bg'])

    print('== %s ==' % a.label)
    if not crop:
        print('  强调色 位图 %.3f%%（%s）' % (rec['accent_bitmap']['share_pct'], rec['accent_bitmap']['triple']))
        print('  强调色 宿主 %.3f%%（%s）' % (rec['accent_host']['share_pct'], rec['accent_host']['triple']))
        print('  对称度 位图 %.4f / 宿主 %.4f' % (rec['symmetry_bitmap'], rec['symmetry_host']))
    if crop:
        print('  （只比区域 %s）' % crop)
    print('  像素差：不同 %.3f%%　可见差(>8) %.3f%%　平均绝对差 %.3f　最大 %d'
          % (rec['diff']['diff_px_pct'], rec['diff']['diff8_px_pct'], rec['diff']['mae'], rec['diff']['max']))
    if ratio:
        print('  字号跨度（配方推导）%.2f：%s' % (ratio, rec['text_sizes_px']))

    if a.json:
        all_ = {}
        if os.path.isfile(a.json):
            with open(a.json, encoding='utf-8') as f:
                all_ = json.load(f)
        all_[a.label] = rec
        with open(a.json, 'w', encoding='utf-8') as f:
            json.dump(all_, f, ensure_ascii=False, indent=2)
        print('  已并入 %s（共 %d 组）' % (a.json, len(all_)))


if __name__ == '__main__':
    main()
