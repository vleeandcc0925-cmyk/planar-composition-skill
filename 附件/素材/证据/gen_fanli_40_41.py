# -*- coding: utf-8 -*-
"""生成第 40、41 条反例的配方 JSON（2026-12-20 落册轮）。

为什么要有这个脚本：第 40 条（像素风图标当点元素）的反例要画 12 个像素风图标，
每个图标由 6x6 的方格拼成，逐格写成图层太啰嗦，所以用脚本把 ASCII 图案展开成 rect 图层。
第 41 条（拟物 UI 样机件）的反例只要 3 件界面件，直接手写。

产出：附件/示例/反例/配方/反例40_像素风图标当点元素.json
      附件/示例/反例/配方/反例41_拟物UI样机件.json
本脚本只写这两个新文件，不改任何既有配方、不改代码库。
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, '..', '..', '示例', '反例', '配方'))

W, H = 960, 540

# ---------- 第 40 条 ----------
CELL = 0.025            # 像素格边长，相对画高（= 13.5 px）
BG40 = '#101018'
ICON40 = '#1C1C26'      # 与底色只差 22 的 RGB 距离，故意读不出

SHAPES = {
    'apple': ['.##.##', '######', '######', '######', '.####.', '..##..'],
    'coin':  ['.####.', '##..##', '##..##', '##..##', '##..##', '.####.'],
    'gem':   ['..##..', '.####.', '######', '.####.', '..##..', '..##..'],
}


def icon_layers(shape, x0, y0, tag):
    """把 6x6 的 ASCII 图案按行合并成若干个 rect 图层。x 用画宽比例，y/w/h 用画高比例。"""
    out = []
    for j, row in enumerate(SHAPES[shape]):
        i = 0
        while i < len(row):
            if row[i] != '#':
                i += 1
                continue
            k = i
            while k < len(row) and row[k] == '#':
                k += 1
            out.append({
                'name': '%s_r%d_%d' % (tag, j, i),
                'op': 'rect',
                'params': {
                    'x': round(x0 + i * CELL * H / W, 6),
                    'y': round(y0 + j * CELL, 6),
                    'w': round((k - i) * CELL, 6),
                    'h': round(CELL, 6),
                    'color': ICON40,
                    'alpha': 1.0,
                },
            })
            i = k
    return out


layers40 = []
cols, rows = 4, 3
order = ['apple', 'coin', 'gem']
n = 0
for r in range(rows):
    for c in range(cols):
        shape = order[n % 3]
        x0 = 0.10 + c * 0.20
        y0 = 0.14 + r * 0.26
        layers40 += icon_layers(shape, x0, y0, 'ic%02d' % n)
        n += 1

recipe40 = {
    'name': '反例40 图标件数过多、外接框落到面的量级、与底色几乎同色',
    'canvas': {'w': W, 'h': H},
    'palette': {'bg': BG40, 'fg': '#F2F2F2', 'accent': ICON40},
    'still_t': 0.0,
    'layers': layers40,
}

# ---------- 第 41 条 ----------
BG41 = '#1E1E2F'
FG41 = '#F4F6FC'

layers41 = [
    {'name': '件A_拟物_圆角半透明', 'op': 'roundrect',
     'params': {'x': 0.09, 'y': 0.20, 'w': 0.40, 'h': 0.34, 'r': 0.030,
                'color': FG41, 'alpha': 0.72}},
    {'name': '件A_字', 'op': 'text',
     'params': {'text': 'SKEUOMORPH', 'size': 0.040, 'x': 0.115, 'y': 0.335,
                'font': 'hei', 'tracking': 0.0, 'color': '#1E1E2F'}},
    {'name': '件B_工程感_直角框', 'op': 'rect',
     'params': {'x': 0.42, 'y': 0.20, 'w': 0.40, 'h': 0.34,
                'outline': {'w': 0.00185, 'color': FG41}}},
    # 缺口矩形比框边向外多出 0.004（画宽）／0.004（画高），否则右上、右下两角只盖住一半
    {'name': '件B_缺口左上', 'op': 'rect',
     'params': {'x': 0.42 - 0.004, 'y': 0.20 - 0.004, 'w': 0.022, 'h': 0.022, 'color': BG41}},
    {'name': '件B_缺口右上', 'op': 'rect',
     'params': {'x': 0.42 + 0.40 * H / W - 0.018 * H / W, 'y': 0.20 - 0.004,
                'w': 0.022, 'h': 0.022, 'color': BG41}},
    {'name': '件B_缺口左下', 'op': 'rect',
     'params': {'x': 0.42 - 0.004, 'y': 0.20 + 0.34 - 0.018, 'w': 0.022, 'h': 0.022, 'color': BG41}},
    {'name': '件B_缺口右下', 'op': 'rect',
     'params': {'x': 0.42 + 0.40 * H / W - 0.018 * H / W, 'y': 0.20 + 0.34 - 0.018,
                'w': 0.022, 'h': 0.022, 'color': BG41}},
    {'name': '件B_字', 'op': 'text',
     'params': {'text': 'FLAT 1PX', 'size': 0.040, 'x': 0.445, 'y': 0.335,
                'font': 'hei', 'tracking': 0.0, 'color': FG41}},
    {'name': '件C_工程感_直角框', 'op': 'rect',
     'params': {'x': 0.26, 'y': 0.62, 'w': 0.40, 'h': 0.22,
                'outline': {'w': 0.00185, 'color': FG41}}},
    {'name': '件C_字', 'op': 'text',
     'params': {'text': 'MIXED FAMILY', 'size': 0.040, 'x': 0.285, 'y': 0.71,
                'font': 'hei', 'tracking': 0.0, 'color': FG41}},
]

recipe41 = {
    'name': '反例41 拟物族与工程感族混用（圆角半透明 + 1px 直角缺口框）',
    'canvas': {'w': W, 'h': H},
    'palette': {'bg': BG41, 'fg': FG41, 'accent': '#8A2BE2'},
    'still_t': 0.0,
    'layers': layers41,
}

os.makedirs(OUT, exist_ok=True)
p40 = os.path.join(OUT, '反例40_像素风图标当点元素.json')
p41 = os.path.join(OUT, '反例41_拟物UI样机件.json')
with open(p40, 'w', encoding='utf-8') as f:
    json.dump(recipe40, f, ensure_ascii=False, indent=1)
with open(p41, 'w', encoding='utf-8') as f:
    json.dump(recipe41, f, ensure_ascii=False, indent=1)
print('已写 %s（图层 %d 个）' % (p40, len(layers40)))
print('已写 %s（图层 %d 个）' % (p41, len(layers41)))
