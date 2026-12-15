# -*- coding: utf-8 -*-
"""连续运动与缓动的量法：把「动得连不连续」「缓动有没有生效」变成读数。

为什么另写一个（不改 measure_motion.py）：
  measure_motion.py 量的是「档内 / 档间」——那是为 t_in 硬切写的。
  本脚本量的是 tween 那条连续曲线：逐帧步长、位移曲线、缓动对比、显现与点列。

量什么（全部现读，不猜）：
  1) 容器参数：ffprobe
  2) 逐帧相邻差：0.5–2.5 秒窗口内每两帧之间的可见差（差>8）与平均绝对差
  3) 滑块位移曲线：红块的质心 x 随时间；与「理想直线 / 理想 inout 曲线」的最大偏差
  4) 缓动对比：两条片同一时刻的位移差，最大值与出现时刻
  5) 逐帧步长：窗口内每帧走了多少像素——线性该接近常数，缓动该两头小中间大
  6) 显现：淡入块（琥珀色）与擦入条（蓝）的覆盖比例随时间
  7) 漂移：绿环质心 x 的速度（像素/秒）
  8) 点列：品红点数随时间（点是一个一个出现的）

用法：
  python measure_continuous.py \
    --linear 输出\宿主_动效_连续运动_线性_24fps_3秒.mp4 \
    --eased  输出\宿主_动效_连续运动_缓动_24fps_3秒.mp4 \
    --json 连续运动对照.json --ffmpeg <ffmpeg.exe> --ffprobe <ffprobe.exe>
"""
import argparse
import json
import os
import shutil
import subprocess
import tempfile

import numpy as np
from PIL import Image

W_EXPECT, H_EXPECT = 1280, 720
RED = (255, 59, 59)
WHITE = (242, 242, 242)
AMBER = (255, 196, 0)
BLUE = (59, 75, 255)
MAGENTA = (224, 64, 251)
GREEN = (0, 196, 70)
TOL = 44          # L1 色差容差（成片有 h264 压缩，纯色会被轻微改动）
BG = np.array([14, 14, 14], dtype=np.int16)        # 配方底色 #0E0E0E
AMBER_BOX = (0.115, 0.265, 0.595, 0.655)            # 淡入块所在区域（比例坐标 x0,x1,y0,y1）
BLUE_BOX = (0.115, 0.425, 0.695, 0.735)             # 擦入条所在区域


def ffprobe(exe, path):
    cmd = [exe, '-v', 'error', '-select_streams', 'v:0',
           '-show_entries', 'stream=width,height,r_frame_rate,nb_frames,codec_name',
           '-show_entries', 'format=duration,size', '-of', 'json', path]
    j = json.loads(subprocess.run(cmd, capture_output=True, text=True, check=True).stdout)
    s = j['streams'][0]
    num, den = s['r_frame_rate'].split('/')
    return {'px': [int(s['width']), int(s['height'])],
            'fps': round(float(num) / float(den), 3),
            'frames': int(s.get('nb_frames') or 0),
            'duration_s': round(float(j['format']['duration']), 3),
            'codec': s.get('codec_name'),
            'bytes': int(j['format']['size'])}


def extract(ffmpeg, path, dst):
    os.makedirs(dst, exist_ok=True)
    subprocess.run([ffmpeg, '-y', '-v', 'error', '-i', path, '-vsync', '0',
                    os.path.join(dst, '%03d.png')], check=True)
    return sorted(os.path.join(dst, n) for n in os.listdir(dst) if n.endswith('.png'))


def mask_of(a, rgb, tol=TOL):
    d = (np.abs(a[:, :, 0].astype(np.int16) - rgb[0])
         + np.abs(a[:, :, 1].astype(np.int16) - rgb[1])
         + np.abs(a[:, :, 2].astype(np.int16) - rgb[2]))
    return d < tol


def ease_inout(u):
    u = max(0.0, min(1.0, u))
    return 2 * u * u if u < 0.5 else 1 - (-2 * u + 2) ** 2 / 2


def scan(paths, fps):
    """逐帧读：颜色统计 + 相邻帧差。一次只留一帧在内存里。"""
    rows = []
    prev = None
    for i, fp in enumerate(paths):
        a = np.asarray(Image.open(fp).convert('RGB'), dtype=np.uint8)
        H, W = a.shape[:2]
        t = i / float(fps)
        row = {'t': round(t, 3), 'i': i}
        # 红滑块
        m = mask_of(a, RED)
        if m.any():
            xs = np.nonzero(m)[1]
            row['red_x'] = round(float(xs.mean()) / W, 4)
            row['red_n'] = int(m.sum())
        # 白缩放块（只取 y 在 0.44–0.54 的横条，避开标题文字）
        band = a[int(0.44 * H):int(0.54 * H)]
        mw = mask_of(band, WHITE)
        if mw.any():
            xs = np.nonzero(mw)[1]
            row['white_w'] = round(float(xs.max() - xs.min() + 1) / W, 4)
            row['white_x0'] = round(float(xs.min()) / W, 4)
        # 淡入块与擦入条：按区域统计（纯色覆盖率会被 alpha 渐变卡成台阶，不能当代理）
        for tag, (x0, x1, y0, y1) in (('amber', AMBER_BOX), ('blue', BLUE_BOX)):
            sub = a[int(y0 * H):int(y1 * H), int(x0 * W):int(x1 * W)].astype(np.int16)
            d = np.abs(sub - BG).max(2)
            row[tag + '_cov'] = round(float((d > 8).mean() * 100.0), 2)
            row[tag + '_mean_d'] = round(float(d.mean()), 2)
        # 绿漂移环
        mg = mask_of(a, GREEN)
        if mg.any():
            xs = np.nonzero(mg)[1]
            row['green_x'] = round(float(xs.mean()) / W, 4)
        # 品红点列
        row['magenta_px'] = int(mask_of(a, MAGENTA).sum())
        # 相邻帧差
        if prev is not None:
            d = np.abs(a.astype(np.int16) - prev.astype(np.int16))
            row['d8_pct'] = round(float((d.max(2) > 8).mean() * 100.0), 3)
            row['mae'] = round(float(d.mean()), 3)
        rows.append(row)
        prev = a
    return rows


def pick(rows, t):
    return min(rows, key=lambda r: abs(r['t'] - t))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--linear', required=True, help='线性那支片')
    ap.add_argument('--eased', required=True, help='缓动那支片')
    ap.add_argument('--json', default=None)
    ap.add_argument('--ffmpeg', default=os.environ.get('PC_FFMPEG') or 'ffmpeg')
    ap.add_argument('--ffprobe', default=os.environ.get('PC_FFPROBE') or 'ffprobe')
    a = ap.parse_args()

    info = {'linear_file': os.path.basename(a.linear), 'eased_file': os.path.basename(a.eased)}
    info['linear'] = ffprobe(a.ffprobe, a.linear)
    info['eased'] = ffprobe(a.ffprobe, a.eased)
    fps = info['linear']['fps']

    tmp = tempfile.mkdtemp(prefix='cont_')
    try:
        L = scan(extract(a.ffmpeg, a.linear, os.path.join(tmp, 'L')), fps)
        E = scan(extract(a.ffmpeg, a.eased, os.path.join(tmp, 'E')), fps)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # 1) 逐帧相邻差：窗口 0.5–2.5 秒（位移那段）
    win = [r for r in L if 0.5 - 1e-9 <= r['t'] <= 2.5 + 1e-9 and 'd8_pct' in r]
    winE = [r for r in E if 0.5 - 1e-9 <= r['t'] <= 2.5 + 1e-9 and 'd8_pct' in r]
    info['adjacent_in_window'] = {
        'linear': {'n_pairs': len(win),
                   'd8_min': min(r['d8_pct'] for r in win), 'd8_max': max(r['d8_pct'] for r in win),
                   'd8_mean': round(float(np.mean([r['d8_pct'] for r in win])), 3),
                   'mae_mean': round(float(np.mean([r['mae'] for r in win])), 3)},
        'eased': {'n_pairs': len(winE),
                  'd8_min': min(r['d8_pct'] for r in winE), 'd8_max': max(r['d8_pct'] for r in winE),
                  'd8_mean': round(float(np.mean([r['d8_pct'] for r in winE])), 3),
                  'mae_mean': round(float(np.mean([r['mae'] for r in winE])), 3)},
    }

    # 2) 位移曲线：每帧步长 + 与理想曲线的偏差
    def curve(rows, label):
        pts = [(r['t'], r['red_x']) for r in rows if 'red_x' in r]
        win = [(t, x) for t, x in pts if 0.5 - 1e-9 <= t <= 2.5 + 1e-9]
        steps = [round((win[i + 1][1] - win[i][1]) * W_EXPECT, 2) for i in range(len(win) - 1)]
        ideal_lin = {t: 0.12 + 0.60 * max(0.0, min(1.0, (t - 0.5) / 2.0)) for t, _ in pts}
        ideal_io = {t: 0.12 + 0.60 * ease_inout((t - 0.5) / 2.0) for t, _ in pts}
        e_lin = max(abs(x - ideal_lin[t]) for t, x in pts)
        e_io = max(abs(x - ideal_io[t]) for t, x in pts)
        own = [(x - ideal_lin[t]) for t, x in pts] if label.startswith('线性') else [(x - ideal_io[t]) for t, x in pts]
        return {
            'label': label,
            'samples': [{'t': t, 'red_x': round(x, 4)} for t, x in pts if abs(t * 4 - round(t * 4)) < 1e-9],
            'steps_px': {'n': len(steps), 'min': round(min(steps), 2), 'max': round(max(steps), 2),
                         'mean': round(float(np.mean(steps)), 2) if steps else None,
                         'std': round(float(np.std(steps)), 2) if steps else None},
            'max_err_vs_linear_curve': round(e_lin, 4),
            'max_err_vs_inout_curve': round(e_io, 4),
            'own_curve_const_offset_px': round(float(np.mean(own)) * W_EXPECT, 2),
            'own_curve_residual_px': {'mean_abs': round(float(np.mean(np.abs(own))) * W_EXPECT, 2),
                                      'max_abs': round(float(np.max(np.abs(own))) * W_EXPECT, 2)},
            'x_at_0p5': pick(rows, 0.5).get('red_x'),
            'x_at_1p0': pick(rows, 1.0).get('red_x'),
            'x_at_2p0': pick(rows, 2.0).get('red_x'),
            'x_at_2p5': pick(rows, 2.5).get('red_x'),
            'net_travel_px': round(((pick(rows, 2.5).get('red_x') or 0) - (pick(rows, 0.5).get('red_x') or 0)) * W_EXPECT, 2),
        }

    info['stroke'] = curve(L, '线性')
    info['stroke_eased'] = curve(E, '缓动 inout')

    # 3) 缓动对比：两条片同一时刻的位移差
    dmax, dmax_t = 0.0, None
    diffs = []
    for rl in L:
        if 'red_x' not in rl:
            continue
        re_ = pick(E, rl['t'])
        if 'red_x' not in re_:
            continue
        d = abs(rl['red_x'] - re_['red_x']) * W_EXPECT
        diffs.append({'t': rl['t'], 'dx_px': round(d, 2)})
        if d > dmax:
            dmax, dmax_t = d, rl['t']
    info['linear_vs_eased'] = {'max_dx_px': round(dmax, 2), 'at_t': dmax_t,
                               'samples': [d for d in diffs if abs(d['t'] * 2 - round(d['t'] * 2)) < 1e-9]}

    # 4) 显现：琥珀块覆盖比例 / 蓝条擦入进度
    grid = [round(1.8 + 0.1 * k, 1) for k in range(13)]        # 1.8 → 3.0 秒，每 0.1 秒取最近的一帧
    info['reveal_fade'] = [{'t': g, 'cover_pct': pick(L, g)['amber_cov'], 'mean_delta': pick(L, g)['amber_mean_d']}
                           for g in grid]
    info['reveal_wipe'] = [{'t': g, 'cover_pct': pick(L, g)['blue_cov'], 'mean_delta': pick(L, g)['blue_mean_d']}
                           for g in grid]

    # 5) 漂移速度与点列增长
    g0, g1 = pick(L, 0.0), pick(L, 3.0)
    info['drift'] = {'green_x_t0': g0.get('green_x'), 'green_x_t3': g1.get('green_x'),
                     'px_per_s': round(((g1.get('green_x') or 0) - (g0.get('green_x') or 0)) * W_EXPECT / 3.0, 2)}
    info['dot_chain'] = [{'t': round(0.25 * k, 2), 'magenta_px': pick(L, 0.25 * k)['magenta_px']}
                         for k in range(13)]

    # 打印
    print('== 容器参数（ffprobe 现读）==')
    for k in ('linear', 'eased'):
        v = info[k]
        print('  %-6s %dx%d  %.3f fps  %d 帧  %.3f 秒  %d 字节' %
              (k, v['px'][0], v['px'][1], v['fps'], v['frames'], v['duration_s'], v['bytes']))
    print('== 逐帧相邻差（0.5–2.5 秒，%d 对帧）==' % len(win))
    for k in ('linear', 'eased'):
        w = info['adjacent_in_window'][k]
        print('  %-6s 可见差 %.2f%%–%.2f%%（均值 %.2f%%）  平均绝对差 %.3f'
              % (k, w['d8_min'], w['d8_max'], w['d8_mean'], w['mae_mean']))
    print('== 位移曲线 ==')
    for k, cn in (('stroke', '线性'), ('stroke_eased', '缓动')):
        s = info[k]
        print('  %s：步长 %.1f–%.1f px/帧（均值 %.1f，标准差 %.2f）；对直线最大偏差 %.3f、对 inout 最大偏差 %.3f；x(1.0)=%s x(2.0)=%s'
              % (cn, s['steps_px']['min'], s['steps_px']['max'], s['steps_px']['mean'], s['steps_px']['std'],
                 s['max_err_vs_linear_curve'], s['max_err_vs_inout_curve'], s['x_at_1p0'], s['x_at_2p0']))
    print('== 缓动对比：两条片同一时刻位移差 ==')
    print('  最大 %.1f px，出现在 t=%.3f 秒' % (info['linear_vs_eased']['max_dx_px'], info['linear_vs_eased']['at_t']))
    print('== 显现·淡入块（区域内与底色差>8 的面积% / 平均差值）==')
    print('  ' + '  '.join('t=%.1f:%s%%/%.1f' % (r['t'], r['cover_pct'], r['mean_delta']) for r in info['reveal_fade']))
    print('== 显现·擦入条（同上）==')
    print('  ' + '  '.join('t=%.1f:%s%%/%.1f' % (r['t'], r['cover_pct'], r['mean_delta']) for r in info['reveal_wipe']))
    print('== 漂移与点列 ==')
    print('  绿环 x：%.4f → %.4f（%.2f px/秒，设定 76.80）' %
          (info['drift']['green_x_t0'], info['drift']['green_x_t3'], info['drift']['px_per_s']))
    print('  品红点数：' + '  '.join('t=%.1f:%d' % (r['t'], r['magenta_px']) for r in info['dot_chain']))

    if a.json:
        with open(a.json, 'w', encoding='utf-8') as f:
            json.dump(info, f, ensure_ascii=False, indent=2)
        print('已写出 %s' % a.json)


if __name__ == '__main__':
    main()
