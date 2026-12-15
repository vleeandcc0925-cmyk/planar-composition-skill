# -*- coding: utf-8 -*-
"""卡点：从音频算节拍格，再把「切点」对到格上——不许自己造节拍。

怎么算（全部可从音频复算，不引入第三方库）：
  1) 读 WAV（标准库 wave，16 位 PCM）→ 单声道浮点
  2) 20 ms 窗、10 ms 跳：短时能量 → 取对数 → 正向差分 = 起音强度（onset strength）
  3) 自相关找主周期（0.2–1.5 秒范围）→ BPM
  4) 相位：在一个周期内扫偏移，取「格点上的起音强度之和」最大的那个偏移
  5) 节拍格 = 首格 + k×周期
  6) 两种切点来源都能对：
       --recipe  配方里的 t_in（>0 的那些）→ 与格点的距离
       --film    成片上实测（逐帧相邻差找台阶）→ 与格点的距离（这才叫「片子上落在格上」）
     距离同时给毫秒与帧（按 --fps，默认 24）

用法：
  python measure_beat_grid.py --audio audio.wav --json 卡点对照.json
  python measure_beat_grid.py --audio audio.wav --recipe 配方.json --film 片.mp4 \
      --json 卡点对照.json --ffmpeg <ffmpeg.exe> --fps 24 --window 3.0
"""
import argparse
import json
import math
import os
import shutil
import subprocess
import tempfile
import wave

import numpy as np
from PIL import Image

HOP = 0.010
WIN = 0.020
LO_LAG, HI_LAG = 0.20, 1.50


def read_wav(path):
    with wave.open(path, 'rb') as w:
        sr = w.getframerate()
        ch = w.getnchannels()
        sw = w.getsampwidth()
        raw = w.readframes(w.getnframes())
    if sw != 2:
        raise SystemExit('只处理 16 位 PCM，这个文件是 %d 字节采样' % sw)
    a = np.frombuffer(raw, dtype='<i2').astype(np.float32) / 32768.0
    if ch > 1:
        a = a.reshape(-1, ch).mean(1)
    return a, sr


def onset_env(a, sr):
    hop = int(sr * HOP)
    win = int(sr * WIN)
    n = 1 + max(0, (len(a) - win) // hop)
    e = np.empty(n, dtype=np.float32)
    for i in range(n):
        seg = a[i * hop:i * hop + win]
        e[i] = float(np.mean(seg * seg)) + 1e-10
    le = np.log(e)
    d = np.diff(le, prepend=le[0])
    return np.clip(d, 0, None)


def tempo_and_phase(o):
    """自相关求周期，再扫相位。返回 (period, offset, bpm, 自相关峰值/均值)。"""
    x = o - o.mean()
    ac = np.correlate(x, x, mode='full')[len(x) - 1:]
    lo, hi = int(LO_LAG / HOP), int(HI_LAG / HOP)
    seg = ac[lo:hi]
    k = int(np.argmax(seg)) + lo
    period = k * HOP
    # 抛物线插值，避免周期被量化到 10 ms
    if 0 < k < len(ac) - 1:
        y0, y1, y2 = ac[k - 1], ac[k], ac[k + 1]
        den = (y0 - 2 * y1 + y2)
        if abs(den) > 1e-12:
            period = (k + 0.5 * (y0 - y2) / den) * HOP
    peak = float(ac[k] / (ac[0] + 1e-12))
    period = float(period)
    best_off, best_score = 0.0, -1.0
    steps = max(1, int(period / HOP))
    for s in range(steps):
        off = s * HOP
        idx = np.arange(int(off / HOP), len(o), max(1, int(round(period / HOP))))
        score = float(o[idx].sum())
        if score > best_score:
            best_off, best_score = off, score
    return period, float(best_off), float(60.0 / period), peak


def grid_times(period, offset, dur):
    t = offset
    while t < 0:
        t += period
    out = []
    while t <= dur + 1e-9:
        out.append(round(t, 4))
        t += period
    return out


def cut_from_recipe(path):
    with open(path, encoding='utf-8') as f:
        rec = json.load(f)
    ts = sorted({float(l.get('t_in', 0.0)) for l in rec.get('layers', []) if float(l.get('t_in', 0.0)) > 0})
    return ts


def cut_from_film(ffmpeg, path, fps):
    tmp = tempfile.mkdtemp(prefix='beat_')
    try:
        subprocess.run([ffmpeg, '-y', '-v', 'error', '-i', path, '-vsync', '0',
                        os.path.join(tmp, '%03d.png')], check=True)
        files = sorted(os.path.join(tmp, n) for n in os.listdir(tmp) if n.endswith('.png'))
        prev, d8 = None, []
        for fp in files:
            a = np.asarray(Image.open(fp).convert('RGB'), dtype=np.int16)
            if prev is not None:
                d = np.abs(a - prev)
                d8.append(float((d.max(2) > 8).mean() * 100.0))
            prev = a
        d8 = np.array(d8)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    med = float(np.median(d8)) if len(d8) else 0.0
    thr = max(0.05, med * 2.5)          # 台阶判定：超过 0.05% 且高于中位数的 2.5 倍
    idx = [i + 1 for i, v in enumerate(d8) if v >= thr]   # d8[i] = 第 i+1 帧对第 i 帧
    cuts, merged = [], []
    for i in idx:
        if merged and i - merged[-1] <= 1:
            merged[-1] = i
        else:
            merged.append(i)
    for i in merged:
        cuts.append(round(i / fps, 4))
    return cuts, {'threshold_pct': round(thr, 3), 'median_pct': round(med, 3), 'n_steps': len(merged)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--audio', required=True)
    ap.add_argument('--recipe', default=None)
    ap.add_argument('--film', default=None)
    ap.add_argument('--fps', type=float, default=24.0)
    ap.add_argument('--window', type=float, default=None, help='只看前 N 秒的格点（默认整段）')
    ap.add_argument('--json', default=None)
    ap.add_argument('--ffmpeg', default=os.environ.get('PC_FFMPEG') or 'ffmpeg')
    a = ap.parse_args()

    sig, sr = read_wav(a.audio)
    dur = len(sig) / float(sr)
    o = onset_env(sig, sr)
    period, offset, bpm, peak = tempo_and_phase(o)
    win = a.window if a.window else dur
    grid = grid_times(period, offset, win)

    rec = {'audio': os.path.basename(a.audio), 'audio_s': round(dur, 3), 'sr': sr,
           'hop_s': HOP, 'win_s': WIN,
           'period_s': round(period, 4), 'bpm': round(bpm, 2), 'phase_s': round(offset, 4),
           'autocorr_peak': round(peak, 4), 'grid': grid,
           'fps': a.fps, 'window_s': win}

    def to_grid(cuts):
        rows = []
        for c in cuts:
            d = min(abs(c - g) for g in grid) if grid else None
            rows.append({'cut_s': round(c, 4),
                         'nearest_grid_s': min(grid, key=lambda g: abs(c - g)) if grid else None,
                         'dist_ms': round(d * 1000, 1) if d is not None else None,
                         'dist_frames': round(d * a.fps, 2) if d is not None else None,
                         'on_grid_2frames': bool(d is not None and d * a.fps <= 2.0)})
        return rows

    if a.recipe:
        rec['cuts_recipe'] = to_grid(cut_from_recipe(a.recipe))
    if a.film:
        cuts, meta = cut_from_film(a.ffmpeg, a.film, a.fps)
        rec['cuts_film'] = to_grid(cuts)
        rec['film_step_meta'] = meta

    print('== 音频 ==')
    print('  %s  %.3f 秒  采样率 %d Hz' % (rec['audio'], rec['audio_s'], sr))
    print('== 节拍格（自相关＋相位扫描，没有人为设定）==')
    print('  周期 %.4f 秒 → %.2f BPM；相位 %.3f 秒；自相关峰 %.3f' % (period, bpm, offset, peak))
    print('  前 %d 个格点：%s' % (len(grid), '  '.join('%.3f' % g for g in grid[:14])))
    for key, label in (('cuts_recipe', '配方 t_in'), ('cuts_film', '成片实测切点')):
        if key not in rec:
            continue
        print('== %s 对格点 ==' % label)
        for r in rec[key]:
            print('  %.3f 秒 → 最近格点 %s：%s ms（%.2f 帧）%s'
                  % (r['cut_s'], r['nearest_grid_s'], r['dist_ms'], r['dist_frames'],
                     '≤2 帧 ✓' if r['on_grid_2frames'] else '>2 帧 ✗'))
        ds = [r['dist_ms'] for r in rec[key]]
        if ds:
            print('  最大 %s ms，平均 %s ms' % (max(ds), round(float(np.mean(ds)), 1)))
    if 'film_step_meta' in rec:
        print('== 成片台阶判定 ==')
        print('  逐帧差中位数 %.3f%%，判定阈值 %.3f%%，检出台阶 %d 处'
              % (rec['film_step_meta']['median_pct'], rec['film_step_meta']['threshold_pct'],
                 rec['film_step_meta']['n_steps']))

    if a.json:
        with open(a.json, 'w', encoding='utf-8') as f:
            json.dump(rec, f, ensure_ascii=False, indent=2)
        print('已写出 %s' % a.json)


if __name__ == '__main__':
    main()
