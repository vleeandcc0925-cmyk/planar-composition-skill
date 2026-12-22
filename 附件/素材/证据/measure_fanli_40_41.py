# -*- coding: utf-8 -*-
"""第 40、41 条反例的读数（2026-12-20 落册轮，v0.2 修取样）。

v0.1 的三处取样不当，本版修掉：
  ① 反例40 的「图标色」原来取图标外接框左上角 +2px，那一格是空的（图案第一行是 .##.##），读成色距 0；
    改成取该图标内出现次数最多的非底色。
  ② 反例41 的「alpha 估计」原来取包围盒正中，那一格压在文字上；改成取包围盒内出现次数最多的颜色（填充色）。
  ③ 反例41 的「圆角半径」原来取顶边第一行第一个非底色像素的 x，抗锯齿会把它提前；
    改成数「从顶边往下，到第一行铺满整个包围盒宽度为止」隔了几行。
  另：件数原来过滤面积 <200 就丢，件 B（1px 描边框）因此被漏掉；本版改成全部列出并标面积。
"""
import json
import os
from collections import Counter

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
EX = os.path.normpath(os.path.join(HERE, '..', '..', '示例', '反例'))


def load(name):
    return np.asarray(Image.open(os.path.join(EX, name)).convert('RGB'), dtype=np.int32)


def runs_of(mask_row):
    idx = np.flatnonzero(mask_row)
    if idx.size == 0:
        return []
    out, start, prev = [], idx[0], idx[0]
    for v in idx[1:]:
        if v != prev + 1:
            out.append((int(start), int(prev)))
            start = v
        prev = v
    out.append((int(start), int(prev)))
    return out


def components(mask):
    """run 合并的连通域（4 邻接）。返回 [(x0,y0,x1,y1,面积)]，x1/y1 为闭区间。"""
    H, W = mask.shape
    parent, boxes, prev = [], [], []
    for y in range(H):
        cur = []
        for (a, b) in runs_of(mask[y]):
            my = len(boxes)
            boxes.append([a, y, b, y, b - a + 1])
            parent.append(my)
            for (pa, pb, pid) in prev:
                if pa <= b and a <= pb:
                    ra, rb = my, pid
                    while parent[ra] != ra:
                        ra = parent[ra]
                    while parent[rb] != rb:
                        rb = parent[rb]
                    if ra != rb:
                        parent[rb] = ra
            cur.append((a, b, my))
        prev = cur
    root = []
    for i in range(len(boxes)):
        r = i
        while parent[r] != r:
            r = parent[r]
        root.append(r)
    groups = {}
    for i, r in enumerate(root):
        g = groups.setdefault(r, [10 ** 9, 10 ** 9, -1, -1, 0])
        bx = boxes[i]
        g[0] = min(g[0], bx[0]); g[1] = min(g[1], bx[1])
        g[2] = max(g[2], bx[2]); g[3] = max(g[3], bx[3])
        g[4] += bx[4]
    return [tuple(g) for g in groups.values()]


def dist(c1, c2):
    return float(np.sqrt(sum((int(a) - int(b)) ** 2 for a, b in zip(c1, c2))))


def mode_color(sub, bg):
    """区域内出现次数最多的非底色。"""
    px = sub.reshape(-1, 3)
    keep = [tuple(int(v) for v in p) for p in px if abs(int(p[0]) - int(bg[0])) + abs(int(p[1]) - int(bg[1])) + abs(int(p[2]) - int(bg[2])) > 6]
    if not keep:
        return None, 0
    c, n = Counter(keep).most_common(1)[0]
    return c, n


out = {}

# ---------------- 反例 40 ----------------
im = load('反例40_像素风图标当点元素.png')
H, W = im.shape[:2]
bg = im[2, 2]
mask = (np.abs(im - bg).sum(axis=2) > 6)
comps = [c for c in components(mask) if c[4] > 20]
comps.sort(key=lambda c: (c[1] // 40, c[0]))
icons = []
for (x0, y0, x1, y1, area) in comps:
    w, h = x1 - x0 + 1, y1 - y0 + 1
    sub = im[y0:y1 + 1, x0:x1 + 1]
    submask = mask[y0:y1 + 1, x0:x1 + 1]
    col, cnt = mode_color(sub, bg)
    icons.append({
        '外接框': [x0, y0, x1, y1],
        '宽px': w, '高px': h,
        '占画高比_按高': round(h / float(H), 5),
        '占画幅比_按外接框': round(w * h / float(W * H), 5),
        '面积px': area,
        '图标色_众数': list(col) if col else None,
        '图标色与底色RGB距离': round(dist(col, bg), 2) if col else None,
        '中行run数': len(runs_of(submask[submask.shape[0] // 2])),
    })
out['反例40'] = {
    '图': '反例40_像素风图标当点元素.png',
    '画幅': [W, H],
    '底色': [int(v) for v in bg],
    '图标件数_连通域': len(icons),
    '图标色与底色RGB距离_取众数色': icons[0]['图标色与底色RGB距离'] if icons else None,
    '图标外接框宽高中位_px': [int(np.median([i['宽px'] for i in icons])), int(np.median([i['高px'] for i in icons]))] if icons else None,
    '图标外接框占画高比_中位': round(float(np.median([i['占画高比_按高'] for i in icons])), 5) if icons else None,
    '像素格边长_按6格推算_px': round(float(np.median([i['宽px'] for i in icons])) / 6.0, 2) if icons else None,
    '图标面积合计占画幅比': round(sum(i['面积px'] for i in icons) / float(W * H), 5),
    '逐个图标': icons,
}

# ---------------- 反例 41 ----------------
im = load('反例41_拟物UI样机件.png')
H, W = im.shape[:2]
bg = im[2, 2]
diff = np.abs(im - bg).sum(axis=2)
loose = diff > 6            # 抗锯齿边缘也算：用来定包围盒
strict = diff > 158         # 覆盖率约 >=50%：用来量圆角半径


def dilate(m, k):
    out = m.copy()
    for dy in range(-k, k + 1):
        for dx in range(-k, k + 1):
            if dy == 0 and dx == 0:
                continue
            sh = np.zeros_like(m)
            ys = slice(max(0, dy), H + min(0, dy))
            xs = slice(max(0, dx), W + min(0, dx))
            yd = slice(max(0, -dy), H + min(0, -dy))
            xd = slice(max(0, -dx), W + min(0, -dx))
            sh[yd, xd] = m[ys, xs]
            out |= sh
    return out


# 1px 描边框被四角缺口切成 4 条边、字被切成单字，所以先膨胀 8px 再数连通域 = 界面件数
merged = dilate(loose, 8)
pieces = []
for (x0, y0, x1, y1, area) in sorted(components(merged), key=lambda c: (c[1], c[0])):
    if area < 500:
        continue
    sub_loose = loose[y0:y1 + 1, x0:x1 + 1]
    sub_strict = strict[y0:y1 + 1, x0:x1 + 1]
    rows = np.flatnonzero(sub_loose.any(axis=1))
    cols = np.flatnonzero(sub_loose.any(axis=0))
    bx0, bx1, by0, by1 = cols[0], cols[-1], rows[0], rows[-1]
    w, h = bx1 - bx0 + 1, by1 - by0 + 1
    box_loose = sub_loose[by0:by1 + 1, bx0:bx1 + 1]
    box_strict = sub_strict[by0:by1 + 1, bx0:bx1 + 1]
    # 圆角半径：严格掩膜下，从第一行有像素的那一行起，往下到第一行铺满整个宽度为止隔了几行
    srows = np.flatnonzero(box_strict.any(axis=1))
    radius = None
    if srows.size:
        top = srows[0]
        for k in range(top, h):
            r = box_strict[k]
            if r[0] and r[w - 1] and r.sum() >= w * 0.98:
                radius = int(k - top)
                break
    mid = box_loose[h // 2]
    mid_cov = float(mid.mean())
    mr = runs_of(mid)
    fill, fill_n = mode_color(im[y0 + by0:y0 + by1 + 1, x0 + bx0:x0 + bx1 + 1], bg)
    pieces.append({
        '包围盒': [int(x0 + bx0), int(y0 + by0), int(x0 + bx1), int(y0 + by1)],
        '宽px': int(w), '高px': int(h),
        '类别': '界面件' if (w >= 150 and h >= 60) else '件内文字组',
        '圆角半径估计_px': radius if mid_cov >= 0.9 else None,
        '四角是否缺角': {
            '左上': bool(not box_loose[0, 0]), '右上': bool(not box_loose[0, w - 1]),
            '左下': bool(not box_loose[h - 1, 0]), '右下': bool(not box_loose[h - 1, w - 1]),
        },
        '中线两端run长_px': [(mr[0][1] - mr[0][0] + 1), (mr[-1][1] - mr[-1][0] + 1)] if mr else None,
        '中线覆盖率': round(float(mid_cov), 4),
        '是否实心填充': bool(mid_cov >= 0.9),
        '众数色': list(fill) if fill else None,
        '众数色像素数': fill_n,
        '众数色与底色RGB距离': round(dist(fill, bg), 2) if fill else None,
    })

fg = np.array([0xF4, 0xF6, 0xFC], dtype=np.float64)
bga = bg.astype(np.float64)
alpha_est = None
solid = [pc for pc in pieces if pc['是否实心填充']]
if solid and solid[0]['众数色'] is not None:
    c = np.array(solid[0]['众数色'], dtype=np.float64)
    den = (fg - bga)
    if np.all(np.abs(den) > 1):
        alpha_est = round(float(np.mean((c - bga) / den)), 3)

out['反例41'] = {
    '图': '反例41_拟物UI样机件.png',
    '画幅': [W, H],
    '底色': [int(v) for v in bg],
    '件数_膨胀8px后连通域': len(pieces),
    '逐件': pieces,
    '实心件半透明alpha估计_按FG=#F4F6FC': alpha_est,
    '备注': '1px 描边框被四角缺口切成 4 条边、字被切成单字，直接数连通域会得到 21；所以先膨胀 8px 再数。渲染器没有阴影与模糊算子，实心件只有圆角与半透明，阴影/模糊那一半做不出。',
}

p = os.path.join(HERE, '反例40_41读数.json')
with open(p, 'w', encoding='utf-8') as f:
    json.dump(out, f, ensure_ascii=False, indent=1)
print('已写', p)
print('反例40：件数 %d，外接框中位 %s px，色距 %s，占画高比 %s，格边长 %s px' % (
    out['反例40']['图标件数_连通域'], out['反例40']['图标外接框宽高中位_px'],
    out['反例40']['图标色与底色RGB距离_取众数色'], out['反例40']['图标外接框占画高比_中位'],
    out['反例40']['像素格边长_按6格推算_px']))
print('反例41：件数 %d，alpha %s' % (out['反例41']['件数_膨胀8px后连通域'], out['反例41']['实心件半透明alpha估计_按FG=#F4F6FC']))
for i, pc in enumerate(out['反例41']['逐件']):
    print('  件%d 包围盒 %s 圆角 %s 四角缺角 %s 中线两端run %s 实心 %s 众数色 %s' % (
        i + 1, pc['包围盒'], pc['圆角半径估计_px'], pc['四角是否缺角'], pc['中线两端run长_px'],
        pc['是否实心填充'], pc['众数色']))
