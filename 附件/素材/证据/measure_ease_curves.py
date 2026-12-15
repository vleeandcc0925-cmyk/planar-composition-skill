# -*- coding: utf-8 -*-
"""四条缓动曲线的并表量法：linear / in / out / inout 各一条片，量步长、同刻差、曲线归属。

为什么另写（不改 measure_continuous.py）：
  measure_continuous.py 只比「线性 对 inout」两条；本脚本一次收 N 条片，
  并把每条片的位移曲线跟四条理想曲线各比一遍，判它到底贴着哪条——这样「缓动真的按曲线走」
  就不靠我口头认，而是一条可复算的判定。

量什么：
  1) 容器参数（ffprobe 现读）
  2) 红块质心 (x,y) 逐帧；0.5–2.5 秒窗口内的逐帧步长（px）
  3) 与基准片（默认线性那条）同一时刻的位移差，最大多少、出现在哪一刻
  4) 曲线归属：先用「减掉平均偏移」把画法差去掉，再算与四条理想曲线的最大残差，
     残差最小那条就是这个片的曲线
  5) 窗口内逐帧相邻差（可见差 >8 的像素占比、平均绝对差）——证明每帧都在变

用法：
  python measure_ease_curves.py --baseline 线性.mp4 --film 线性=... --film in=... \
      --film out=... --film inout=... --json 缓动四曲线对照.json \
      --ffmpeg <ffmpeg.exe> --ffprobe <ffprobe.exe>
"""
import argparse
import json
import os
import shutil
import subprocess
import tempfile

import numpy as np
from PIL import Image

RED = (255, 59, 59)
TOL = 44
W = 1280
FROM, TO, T0, T1 = 0.12, 0.72, 0.5, 2.5
CURVES = ('linear', 'in', 'out', 'inout')


def ffprobe(exe, path):
    cmd = [exe, '-v', 'error', '-select_streams', 'v:0',
           '-show_entries', 'stream=width,height,r_frame_rate,nb_frames,codec_name',
           '-show_entries', 'format=duration,size', '-of', 'json', path]
    j = json.loads(subprocess.run(cmd, capture_output=True, text=True, check=True).stdout)
    s = j['streams'][0]
    num, den = s['r_frame_rate'].split('/')
    return {'px': [int(s['width']), int(s['height'])], 'fps': round(float(num) / float(den), 3),
            'frames': int(s.get('nb_frames') or 0), 'duration_s': round(float(j['format']['duration']), 3),
            'codec': s.get('codec_name'), 'bytes': int(j['format']['size'])}


def ease_of(name, u):
    u = max(0.0, min(1.0, u))
    if name == 'linear':
        return u
    if name == 'in':
        return u * u
    if name == 'out':
        return 1 - (1 - u) ** 2
    return 2 * u * u if u < 0.5 else 1 - (-2 * u + 2) ** 2 / 2


def scan(ffmpeg, path, fps, tmp):
    os.makedirs(tmp, exist_ok=True)
    subprocess.run([ffmpeg, '-y', '-v', 'error', '-i', path, '-vsync', '0',
                    os.path.join(tmp, '%03d.png')], check=True)
    files = sorted(os.path.join(tmp, n) for n in os.listdir(tmp) if n.endswith('.png'))
    rows, prev = [], None
    for i, fp in enumerate(files):
        a = np.asarray(Image.open(fp).convert('RGB'), dtype=np.uint8)
        d = (np.abs(a[:, :, 0].astype(np.int16) - RED[0])
             + np.abs(a[:, :, 1].astype(np.int16) - RED[1])
             + np.abs(a[:, :, 2].astype(np.int16) - RED[2]))
        m = d < TOL
        row = {'t': round(i / float(fps), 3)}
        if m.any():
            ys, xs = np.nonzero(m)
            row['x'] = round(float(xs.mean()) / a.shape[1], 4)
            row['y'] = round(float(ys.mean()) / a.shape[0], 4)
        if prev is not None:
            dd = np.abs(a.astype(np.int16) - prev.astype(np.int16))
            row['d8'] = round(float((dd.max(2) > 8).mean() * 100.0), 3)
            row['mae'] = round(float(dd.mean()), 3)
        rows.append(row)
        prev = a
    shutil.rmtree(tmp, ignore_errors=True)
    return rows


def pick(rows, t):
    return min(rows, key=lambda r: abs(r['t'] - t))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--film', action='append', required=True, help='名字=路径，可给多次')
    ap.add_argument('--baseline', default='linear', help='同刻对比的基准（按名字）')
    ap.add_argument('--json', default=None)
    ap.add_argument('--ffmpeg', default=os.environ.get('PC_FFMPEG') or 'ffmpeg')
    ap.add_argument('--ffprobe', default=os.environ.get('PC_FFPROBE') or 'ffprobe')
    a = ap.parse_args()

    films = []
    for f in a.film:
        name, path = f.split('=', 1)
        films.append((name, path))

    out = {'films': {}, 'baseline': a.baseline, 'window': [T0, T1]}
    data = {}
    for name, path in films:
        info = ffprobe(a.ffprobe, path)
        rows = scan(a.ffmpeg, path, info['fps'], os.path.join(tempfile.gettempdir(), 'ease_' + name))
        data[name] = rows
        win = [r for r in rows if T0 - 1e-9 <= r['t'] <= T1 + 1e-9]
        pts = [(r['t'], r['x']) for r in win if 'x' in r]
        steps = [round((pts[i + 1][1] - pts[i][1]) * W, 2) for i in range(len(pts) - 1)]
        ys = [r for r in win if 'y' in r]
        yspan = round((max(r['y'] for r in ys) - min(r['y'] for r in ys)) * 720, 2) if ys else None
        # 曲线归属：减掉平均偏移后，比四条理想曲线的最大残差
        fit = {}
        for c in CURVES:
            ideal = [(t, FROM + (TO - FROM) * ease_of(c, (t - T0) / (T1 - T0))) for t, _ in pts]
            res = np.array([(x - ix) * W for (t, x), (t2, ix) in zip(pts, ideal)])
            off = float(res.mean())
            fit[c] = round(float(np.abs(res - off).max()), 2)
        best = min(fit, key=fit.get)
        d8 = [r['d8'] for r in win if 'd8' in r]
        out['films'][name] = {
            'file': os.path.basename(path), 'container': info,
            'steps_px': {'n': len(steps), 'min': min(steps), 'max': max(steps),
                         'mean': round(float(np.mean(steps)), 2), 'std': round(float(np.std(steps)), 2)} if steps else None,
            'x_at': {str(k): pick(rows, k).get('x') for k in (0.5, 1.0, 1.5, 2.0, 2.5)},
            'net_travel_px': round((pts[-1][1] - pts[0][1]) * W, 2) if pts else None,
            'y_span_px': yspan,
            'fit_residual_px': fit, 'best_curve': best,
            'adjacent': {'n_pairs': len(d8), 'd8_min': min(d8), 'd8_max': max(d8),
                         'd8_mean': round(float(np.mean(d8)), 3)} if d8 else None,
        }

    base = data.get(a.baseline)
    if base:
        for name, rows in data.items():
            if name == a.baseline:
                continue
            dmax, dt = 0.0, None
            for r in rows:
                if 'x' not in r:
                    continue
                b = pick(base, r['t'])
                if 'x' not in b:
                    continue
                d = abs(r['x'] - b['x']) * W
                if d > dmax:
                    dmax, dt = d, r['t']
            out['films'][name]['vs_baseline'] = {'max_dx_px': round(dmax, 2), 'at_t': dt}

    print('== 容器参数（ffprobe 现读）==')
    for name in out['films']:
        c = out['films'][name]['container']
        print('  %-6s %dx%d  %.3f fps  %d 帧  %.3f 秒  %d 字节'
              % (name, c['px'][0], c['px'][1], c['fps'], c['frames'], c['duration_s'], c['bytes']))
    print('== 逐帧步长（0.5–2.5 秒）==')
    for name, f in out['films'].items():
        s = f['steps_px']
        print('  %-6s %s–%s px（均值 %s，标准差 %s）；x(1.0)=%s x(2.0)=%s；净行程 %s px'
              % (name, s['min'], s['max'], s['mean'], s['std'],
                 f['x_at']['1.0'], f['x_at']['2.0'], f['net_travel_px']))
    print('== 与 %s 同刻差 ==' % a.baseline)
    for name, f in out['films'].items():
        if 'vs_baseline' in f:
            print('  %-6s 最大 %.1f px @ t=%.3f 秒' % (name, f['vs_baseline']['max_dx_px'], f['vs_baseline']['at_t']))
    print('== 曲线归属（减掉固定偏移后的最大残差，px）==')
    for name, f in out['films'].items():
        print('  %-6s %s  → 判定 %s'
              % (name, '  '.join('%s=%.1f' % (c, f['fit_residual_px'][c]) for c in CURVES), f['best_curve']))
    print('== 逐帧相邻差（0.5–2.5 秒）==')
    for name, f in out['films'].items():
        d = f['adjacent']
        if d:
            print('  %-6s %d 对  可见差 %.3f%%–%.3f%%（均值 %.3f%%）' % (name, d['n_pairs'], d['d8_min'], d['d8_max'], d['d8_mean']))

    if a.json:
        with open(a.json, 'w', encoding='utf-8') as fh:
            json.dump(out, fh, ensure_ascii=False, indent=2)
        print('已写出 %s' % a.json)


if __name__ == '__main__':
    main()
