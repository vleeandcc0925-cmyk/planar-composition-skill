# -*- coding: utf-8 -*-
# 第四轮测量（2026-12-14）：B 段（I NEED YOU）其余场景的网格周期，用 measure6.py 同一套量法。
# 用法： python measure7.py <抽帧目录>
#   抽帧命令（原片 13441683271229799.mp4，1920x1080 24fps，26.208 秒 629 帧）：
#   ffmpeg -ss <秒> -i 原片 -frames:v 1 -y <名字>.png
#   本轮抽了 21 帧，帧名与时间见 SCENES 表（抽帧目录在项目里，不进包：第三方画面）。
# 输出：measure_report7.json（写在脚本旁边）
#
# 主量法与 measure6.py 完全一致，只改「窗口怎么取」：
#   measure6.py 用 4 个手工窗口量场景 A；本脚本对每一帧铺 4×4＝16 个 480×270 的窗口，
#   铺满整幅 1920×1080，不靠人眼挑窗口（避免「挑一个顺眼的窗口」）。
#   每个窗口：列均值剖面 → 竖线周期；行均值剖面 → 横线周期；自相关取 12–80 像素内的峰。
#   合格口径与 measure6.py 相同：只数每条剖面排名第一的峰，须同时满足
#   「峰高 ≥ 0.30」与「滞后 < 60」。
#
# 旁证（不改主量法、只用来判断「读到的到底是什么」）：
#   ① GRID_WINDOWS：在「画面里确有网格」的那几帧里，取几块干净的网格区（框写在表里），
#      同样用主量法量一遍，并另数网格线位置报相邻线间距；
#   ② FULLFRAME_LINES：对整幅的列/行均值剖面数线位置，报间距中位数（周期超出 12–80
#      搜索范围时，主量法量不出，只有这条能看出格子有多大）。
#   主量法在「背景是平滑渐变＋颗粒」的窗口上会给出假峰（自相关被慢变趋势抬着），
#   旁证与目视核对一起用来把「真网格」和「假峰」分开。
import os, sys, json
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
FRAMES = sys.argv[1] if len(sys.argv) > 1 else os.environ.get('PC_FRAMES', r'<改成你的抽帧目录>')

# 帧名 → （拆解文档里的场景名, 秒, 第几遍, 目视核对：这一帧里有没有细线网格）
SCENES = [
    ('a1_t4_6',   '场景 A（对照，第三轮已量过）', 4.6,  1, '有：波浪带内部细线方格'),
    ('b1_t5_7',   '场景 B', 5.7,  1, '无：黑底三张卡片，只有暗角与颗粒'),
    ('c1_t6_25',  '场景 C', 6.25, 1, '无：椭圆、四角星与几条长细线'),
    ('d1_t6_8',   '场景 D', 6.8,  1, '无：淡紫底＋画板，背景是斜向模糊光带'),
    ('e1_t7_15',  '场景 E（巨型字母）', 7.15, 1, '有：字母后面整幅细线网格，格子很大'),
    ('e1_t7_2',   '场景 E→F 过渡（Else But You 倾斜版）', 7.2, 1, '有：整幅细线网格，格子比 F 定格时大'),
    ('f1_t7_7',   '场景 F', 7.7,  1, '有：画面中央一块细线方格区'),
    ('g1_t8_25',  '场景 G', 8.25, 1, '无：玫瑰线'),
    ('h1_t8_7',   '场景 H', 8.7,  1, '无细线网格：是蓝色方阵（单元 102／节距 130×142）'),
    ('i1_t9_1',   '场景 I', 9.1,  1, '无：方框＋两个渐变球'),
    ('j1_t9_8',   '场景 J-1 刻度环', 9.8, 1, '无网格：是同心圆与刻度环'),
    ('j2_t11_0',  '场景 J-2 白盘', 11.0, 1, '无：白盘＋玫瑰线＋点线弧'),
    ('b2_t13_1',  '场景 B', 13.1, 2, '无'),
    ('c2_t13_65', '场景 C', 13.65, 2, '无'),
    ('d2_t14_25', '场景 D', 14.25, 2, '无'),
    ('e2_t14_55', '场景 E→F 过渡（Else But You 倾斜版）', 14.55, 2, '有：整幅细线网格，格子比 F 定格时大'),
    ('f2_t15_0',  '场景 F', 15.0, 2, '有：画面中央一块细线方格区'),
    ('g2_t15_55', '场景 G', 15.55, 2, '无'),
    ('h2_t16_05', '场景 H', 16.05, 2, '无细线网格（方阵）'),
    ('i2_t16_65', '场景 I', 16.65, 2, '无'),
    ('j3_t18_0',  '场景 J（第二遍）', 18.0, 2, '无'),
]

# 旁证①：画面里确有网格的帧，取几块干净网格区（框＝x0,y0,x1,y1）
GRID_WINDOWS = {
    'a1_t4_6':   [('波浪带内', (700, 300, 860, 420))],
    'f1_t7_7':   [('网格区左上', (620, 180, 860, 300)), ('网格区底部', (620, 800, 860, 880)),
                  ('网格区右上', (1000, 180, 1180, 300))],
    'f2_t15_0':  [('网格区左上', (620, 180, 860, 300)), ('网格区底部', (620, 800, 860, 880))],
    'e1_t7_2':   [('网格区左中', (400, 300, 640, 480)), ('网格区左下', (400, 700, 640, 880))],
    'e2_t14_55': [('网格区左中', (400, 300, 640, 480)), ('网格区左下', (400, 700, 640, 880))],
    'e1_t7_15':  [('字母间隙（左上）', (0, 0, 480, 270)), ('字母间隙（右下）', (1440, 810, 1920, 1080))],
}

# 旁证②：整幅数线位置（周期超出 12–80 时只有这条能看出格子多大）
FULLFRAME_LINES = ['a1_t4_6', 'e1_t7_15', 'e1_t7_2', 'f1_t7_7', 'e2_t14_55', 'f2_t15_0']

TW, TH = 480, 270          # 窗口尺寸
COLS, ROWS = 4, 4          # 4×4 铺满 1920×1080


def period_from_profile(p, lo=12, hi=80):
    """与 measure6.py 同一段：去均值 → 归一化自相关 → 取 [lo, hi) 内的局部峰，按峰高降序取前 3。"""
    p = np.asarray(p, dtype=np.float64)
    hi = min(hi, p.size - 4)
    x = p - p.mean()
    n = len(x)
    ac = np.correlate(x, x, mode='full')[n - 1:]
    ac = ac / (ac[0] + 1e-9)
    peaks = []
    for lag in range(lo, hi):
        if ac[lag] > ac[lag - 1] and ac[lag] >= ac[lag + 1]:
            peaks.append((round(float(ac[lag]), 3), lag))
    peaks.sort(reverse=True)
    return peaks[:3]


def line_positions(prof, min_prom=1.0):
    prof = np.asarray(prof, dtype=np.float64)
    base = np.convolve(prof, np.ones(9) / 9.0, mode='same')
    d = prof - base
    return [i for i in range(1, len(d) - 1)
            if d[i] > min_prom and d[i] >= d[i - 1] and d[i] > d[i + 1]]


def line_spacing(prof, min_prom=1.0):
    """旁证：数网格线位置，报相邻线间距的中位数（像素）。线少于 4 条就报 None。"""
    pos = line_positions(prof, min_prom)
    if len(pos) < 4:
        return None
    s = np.diff(pos)
    return {'n_lines': len(pos), 'median_spacing_px': round(float(np.median(s)), 2),
            'mean_spacing_px': round(float(s.mean()), 2),
            'first_gaps_px': [int(v) for v in s[:12]]}


def gray_of(path):
    return np.asarray(Image.open(path).convert('L')).astype(np.float32)


def measure(g, box):
    x0, y0, x1, y1 = box
    x1, y1 = min(x1, g.shape[1]), min(y1, g.shape[0])
    r = g[y0:y1, x0:x1]
    colp, rowp = r.mean(axis=0), r.mean(axis=1)
    return {'box': [x0, y0, x1, y1], 'mean_gray': round(float(r.mean()), 1), 'std': round(float(r.std()), 1),
            'vertical_lines': period_from_profile(colp),
            'horizontal_lines': period_from_profile(rowp),
            'crosscheck_vertical_spacing': line_spacing(colp),
            'crosscheck_horizontal_spacing': line_spacing(rowp)}


def tiles():
    return [(c * TW, r * TH, (c + 1) * TW, (r + 1) * TH) for r in range(ROWS) for c in range(COLS)]


rep = {'frames_dir': FRAMES,
       'window': {'w': TW, 'h': TH, 'cols': COLS, 'rows': ROWS},
       'method': '与 measure6.py 相同：列/行均值剖面的一维自相关，峰范围 12–80；合格＝第一峰峰高≥0.30 且滞后<60',
       'crosscheck_note': '旁证只用来判断「读到的到底是什么」，不改主量法口径；整幅数线位置那一项在周期超出 12–80 时是唯一能看出格子大小的办法',
       'frames': {}, 'grid_windows': {}, 'fullframe_lines': {}, 'summary': {}}

for name, scene, sec, rnd, grid_note in SCENES:
    p = os.path.join(FRAMES, name + '.png')
    if not os.path.exists(p):
        rep['frames'][name] = {'missing': True, 'scene': scene, 'sec': sec}
        continue
    g = gray_of(p)
    ms = [measure(g, b) for b in tiles()]
    qual = []
    for m in ms:
        for key in ('vertical_lines', 'horizontal_lines'):
            top = m[key][0] if m[key] else None
            if top and top[0] >= 0.30 and top[1] < 60:
                qual.append({'box': m['box'], 'dir': key, 'peak': top[0], 'lag': top[1]})
    lags = [q['lag'] for q in qual]
    rep['frames'][name] = {'scene': scene, 'sec': sec, 'pass': rnd, 'grid_visible': grid_note,
                           'windows': ms, 'qualified': qual,
                           'n_qualified': len(qual), 'lags': lags, 'lag_set': sorted(set(lags)),
                           'median_lag': (sorted(lags)[len(lags) // 2] if lags else None),
                           'share_of_canvas_width_pct': (round(sorted(lags)[len(lags) // 2] / 1920 * 100, 2) if lags else None)}
    if name in GRID_WINDOWS:
        rep['grid_windows'][name] = [{'label': lab, **measure(g, box)} for lab, box in GRID_WINDOWS[name]]
    if name in FULLFRAME_LINES:
        colp, rowp = g.mean(axis=0), g.mean(axis=1)
        rep['fullframe_lines'][name] = {'vertical': line_spacing(colp, 3.0), 'horizontal': line_spacing(rowp, 3.0),
                                        'vertical_positions_px': [int(v) for v in line_positions(colp, 3.0)],
                                        'horizontal_positions_px': [int(v) for v in line_positions(rowp, 3.0)]}

by_scene = {}
for name, scene, sec, rnd, grid_note in SCENES:
    f = rep['frames'].get(name, {})
    if f.get('missing'):
        continue
    by_scene.setdefault(scene, {'frames': [], 'lags': [], 'grid_visible': grid_note})
    by_scene[scene]['frames'].append(name)
    by_scene[scene]['lags'].extend(f['lags'])
for k, v in by_scene.items():
    lags = v['lags']
    v['n_qualified'] = len(lags)
    v['lag_set'] = sorted(set(lags))
    v['median_lag'] = (sorted(lags)[len(lags) // 2] if lags else None)
    v['share_of_canvas_width_pct'] = (round(sorted(lags)[len(lags) // 2] / 1920 * 100, 2) if lags else None)
rep['summary'] = by_scene

print(json.dumps({'summary': by_scene, 'grid_windows': rep['grid_windows'],
                  'fullframe_lines': rep['fullframe_lines']}, ensure_ascii=False, indent=1))
with open(os.path.join(HERE, 'measure_report7.json'), 'w', encoding='utf-8') as f:
    json.dump(rep, f, ensure_ascii=False, indent=1)
