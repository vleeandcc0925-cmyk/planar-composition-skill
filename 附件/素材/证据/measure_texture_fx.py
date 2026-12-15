# -*- coding: utf-8 -*-
"""纹理与通道错位「进动效」之后的三件事：有没有、稳不稳、错位多少。

为什么另写：
  measure_hosts.py 比的是「宿主成图 vs 位图静帧」；这里要的是同一份配方
  「开了 texture/fx」与「关了 texture/fx」比，再拿成片两帧比「逐帧稳不稳」。
  三件事三把尺子，硬塞进旧脚本会读成两回事。

量什么：
  1) 强度：开了纹理/fx 的成片帧 对 关了的那一帧 → 全幅可见差、平均绝对差、最大差
  2) 逐帧稳定：同一条成片 t=1.0 与 t=1.5 两帧 → 画面本该完全一样（没有 tween、没有 t_in）
     → 每个纹理块、圆环带、全幅各算一次「可见差(>8)」与平均绝对差（≈0 就是稳，不闪）
  3) 纹理质感：每个方块内亮度的标准差（有纹理应远大于没有）；扫描线另算行方向起伏
  4) 通道错位：圆环所在行的 R 与 B 通道剖面做互相关，量出错位多少像素
     （配方设定 dx=0.004、bx=-0.004 → 各挪 5 px，相对错位 10 px）

用法：
  python measure_texture_fx.py --film-a 帧_纹理_t100.png --film-b 帧_纹理_t150.png \
      --twin 预览_关_01.00s.png --json 纹理与通道错位对照.json
"""
import argparse
import json
import os

import numpy as np
from PIL import Image

CX, CY, R, STROKE = 0.50, 0.62, 0.14, 0.006          # 与配方「错位圆环」一致（比例）
# 按配方的写法记（x, y, w, h）——注意 rect 的 w/h 是按**画高**折算的，
# 所以像素宽 = w * H（不是 w * W）。取样时四边各缩进 6 px，避开描边与抗锯齿。
BOXES = {'颗粒块': (0.08, 0.22, 0.22, 0.18), '半调块': (0.34, 0.22, 0.22, 0.18),
         '扫描线块': (0.60, 0.22, 0.22, 0.18)}
SET_DX_PX = round(0.004 * 1280)
SET_BX_PX = round(-0.004 * 1280)


def load(path):
    return np.asarray(Image.open(path).convert('RGB'), dtype=np.float32)


def diff8(a, b):
    d = np.abs(a - b)
    return {'diff8_pct': round(float((d.max(2) > 8).mean() * 100.0), 3),
            'mae': round(float(d.mean()), 3), 'max': int(d.max())}


def box_slice(shape, box):
    """配方坐标 (x, y, w, h) → 像素切片；w/h 按画高折算，四边各缩 6 px。"""
    H, W = shape[:2]
    x, y, w, h = box
    x0 = int(x * W) + 6
    x1 = int(x * W + w * H) - 6
    y0 = int(y * H) + 6
    y1 = int(y * H + h * H) - 6
    return (slice(y0, y1), slice(x0, x1))


def ring_masks(shape):
    H, W = shape[:2]
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    dist = np.sqrt((xx - CX * W) ** 2 + (yy - CY * H) ** 2)
    r = R * H
    stroke = STROKE * H
    band = np.abs(dist - r) <= max(2.0, stroke * 0.8)
    inner = dist <= r - max(6.0, stroke * 2.0)
    return band, inner


def luma(a):
    return a.mean(2)


def channel_ink(A, T):
    """环带里「关掉那帧有墨」的像素上，逐通道看开了 fx 之后还剩多少。

    为什么不用「边缘位移几像素」量：channel_shift 只挪颜色通道、不挪 alpha。
    描边只有 4 px 宽时，R 被挪出蒙版后直接归零（实测左边缘 R=B=0、G=241），
    所以「位移 5 px」在细描边上量不出来；能量准的是「这个通道的墨还剩百分之几」。
    """
    band, _ = ring_masks(A.shape)
    ink = band & (T.mean(2) > 128)
    out = {}
    for ch, name in ((0, 'R'), (1, 'G'), (2, 'B')):
        on = float(A[..., ch][ink].mean())
        off = float(T[..., ch][ink].mean())
        out[name] = {'mean_on': round(on, 1), 'mean_off': round(off, 1),
                     'keep_pct': round(100.0 * on / off, 1) if off > 0 else None}
    return out, int(ink.sum())


def edges_on_row(a, y):
    """圆环那一行：逐通道找左右两条边的过阈位置（阈值 = 底与环的中点）。

    互相关在「圆环左右两条边同时存在」时会互相抵消（左边差 +10、右边差 +10，
    整段错位对不上任何单一 lag），本项目实测到 lag=0 的假结果，所以改成直接定位边缘。
    """
    H, W = a.shape[:2]
    x0, x1 = int((CX - R - 0.15) * W), int((CX + R + 0.15) * W)
    out = {}
    for ch, name in ((0, 'R'), (1, 'G'), (2, 'B')):
        prof = a[y, x0:x1, ch]
        lo, hi = float(prof.min()), float(prof.max())
        thr = lo + (hi - lo) * 0.5
        idx = np.nonzero(prof > thr)[0]
        if len(idx) == 0:
            out[name] = {'left': None, 'right': None}
            continue
        out[name] = {'left': int(idx[0] + x0), 'right': int(idx[-1] + x0)}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--film-a', required=True, help='成片帧 t=1.0')
    ap.add_argument('--film-b', required=True, help='成片帧 t=1.5')
    ap.add_argument('--twin', required=True, help='关掉 texture/fx 的同一刻帧')
    ap.add_argument('--json', default=None)
    a = ap.parse_args()

    A, B, T = load(a.film_a), load(a.film_b), load(a.twin)
    if A.shape != T.shape:
        raise SystemExit('两帧尺寸不一致：%s vs %s' % (A.shape, T.shape))
    band, inner = ring_masks(A.shape)

    rec = {'files': {'film_a': os.path.basename(a.film_a), 'film_b': os.path.basename(a.film_b),
                     'twin': os.path.basename(a.twin)},
           'shape': [int(A.shape[1]), int(A.shape[0])],
           'set_shift_px': {'dx': SET_DX_PX, 'bx': SET_BX_PX, 'relative': SET_DX_PX - SET_BX_PX},
           'overall_film_vs_twin': diff8(A, T),
           'stability_film_t100_vs_t150': diff8(A, B),
           'textures': {}, 'ring': {}}

    for name, box in BOXES.items():
        sl = box_slice(A.shape, box)
        rec['textures'][name] = {
            'std_luma_on': round(float(luma(A)[sl].std()), 3),
            'std_luma_off': round(float(luma(T)[sl].std()), 3),
            'mae_vs_twin': round(float(np.abs(A[sl] - T[sl]).mean()), 3),
            'stability_diff8_pct': round(float((np.abs(A[sl] - B[sl]).max(2) > 8).mean() * 100.0), 3),
            'stability_mae': round(float(np.abs(A[sl] - B[sl]).mean()), 3),
        }

    rec['ring']['band_mae_vs_twin'] = round(float(np.abs(A - T).mean(2)[band].mean()), 3)
    rec['ring']['inner_mae_vs_twin'] = round(float(np.abs(A - T).mean(2)[inner].mean()), 3)
    rec['ring']['band_stability_mae'] = round(float(np.abs(A - B).mean(2)[band].mean()), 3)
    rec['ring']['inner_stability_mae'] = round(float(np.abs(A - B).mean(2)[inner].mean()), 3)
    ink, n_ink = channel_ink(A, T)
    rec['ring']['channel_keep'] = ink
    rec['ring']['ink_px'] = n_ink

    print('== 强度：成片帧（开纹理/fx）对 关掉的那一帧 ==')
    o = rec['overall_film_vs_twin']
    print('  可见差(>8) %.3f%%  平均绝对差 %.3f  最大差 %d' % (o['diff8_pct'], o['mae'], o['max']))
    print('== 逐帧稳定：同一条成片 t=1.0 对 t=1.5（本该一样）==')
    s = rec['stability_film_t100_vs_t150']
    print('  全幅 可见差 %.3f%%  平均绝对差 %.3f  最大差 %d' % (s['diff8_pct'], s['mae'], s['max']))
    print('== 三种纹理 ==')
    for name, m in rec['textures'].items():
        print('  %-6s 亮度标准差 开=%s 关=%s；对关掉那帧平均差 %s；逐帧差 %.3f%%/%s'
              % (name, m['std_luma_on'], m['std_luma_off'], m['mae_vs_twin'],
                 m['stability_diff8_pct'], m['stability_mae']))
    print('== 通道错位 ==')
    r = rec['ring']
    print('  环带平均差 %s（关掉那帧）/ 环内 %s；逐帧 环带 %s / 环内 %s'
          % (r['band_mae_vs_twin'], r['inner_mae_vs_twin'], r['band_stability_mae'], r['inner_stability_mae']))
    print('  环带里有墨的像素 %d 个，逐通道保留率（开／关）：' % r['ink_px'])
    for name, v in r['channel_keep'].items():
        print('    %s 通道 开=%s 关=%s → 保留 %s%%' % (name, v['mean_on'], v['mean_off'], v['keep_pct']))
    print('  配方设定：R 右挪 %d px、B 左挪 %d px（相对 %d px）——细描边上量不到这个位移，见上面的保留率'
          % (SET_DX_PX, abs(SET_BX_PX), rec['set_shift_px']['relative']))

    if a.json:
        with open(a.json, 'w', encoding='utf-8') as f:
            json.dump(rec, f, ensure_ascii=False, indent=2)
        print('已写出 %s' % a.json)


if __name__ == '__main__':
    main()
