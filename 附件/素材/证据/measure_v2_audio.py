# -*- coding: utf-8 -*-
"""新视频2 音轨：起音检测、节拍自相关、切点贴拍。

口径照抄 语言层/语法-时间与节奏.md 第 2 节「起音」一行：单声道、窗 1024、跳 256、谱通量＋自适应中值阈值；
采样率取 22050 Hz，帧移 256 样本 ≈ 11.6 毫秒。本片 24 fps，2 帧 = 83.3 毫秒（RUNNING 是 30 fps，2 帧 = 66.7 毫秒）。
"""
import subprocess, json, os
import numpy as np

VID = r'13442240269518547.mp4'
FF = r'ffmpeg'
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'measure_v2_audio.json')
SR, WIN, HOP, FPS = 22050, 1024, 256, 24

def pcm():
    p = subprocess.run([FF, '-v', 'error', '-i', VID, '-ac', '1', '-ar', str(SR), '-f', 's16le', '-'], capture_output=True)
    return np.frombuffer(p.stdout, np.int16).astype(np.float64) / 32768.0

def main():
    x = pcm()
    dur = len(x) / SR
    nfr = 1 + (len(x) - WIN) // HOP
    w = np.hanning(WIN)
    flux = np.zeros(nfr)
    prev = None
    for i in range(nfr):
        seg = x[i * HOP:i * HOP + WIN] * w
        mag = np.log1p(np.abs(np.fft.rfft(seg)))
        if prev is not None:
            d = mag - prev
            flux[i] = float(np.maximum(d, 0).sum())
        prev = mag
    times = np.arange(nfr) * HOP / SR + WIN / (2 * SR)
    med = np.array([np.median(flux[max(0, i - 20):i + 21]) for i in range(nfr)])
    thr = med * 1.5 + 0.05 * flux.std()
    on = [i for i in range(1, nfr - 1) if flux[i] > thr[i] and flux[i] >= flux[i - 1] and flux[i] >= flux[i + 1]]
    on_t = [round(float(times[i]), 3) for i in on]
    env = flux - flux.mean()
    ac = np.correlate(env, env, 'full')[len(env) - 1:]
    ac = ac / ac[0]
    lo = int(0.29 * SR / HOP); hi = int(1.20 * SR / HOP)
    pk = [(round(i * HOP / SR, 4), round(float(ac[i]), 3)) for i in range(lo, min(hi, len(ac) - 1)) if ac[i] > ac[i - 1] and ac[i] >= ac[i + 1]]
    pk = sorted(pk, key=lambda t: -t[1])[:6]
    cuts30 = [0.833, 1.0, 2.125, 5.458, 8.167, 8.25, 13.792, 13.833, 13.875]
    cuts60 = [0.833, 0.875, 0.917, 1.0, 5.458, 8.167, 8.208, 8.25, 13.792, 13.833, 13.875]
    def align(cuts):
        if not on_t: return {'切点数': len(cuts), '说明': '未检出起音'}
        d = []
        for c in cuts:
            j = min(on_t, key=lambda t: abs(t - c))
            d.append(round((c - j) * 1000, 1))
        ad = [abs(v) for v in d]
        return {'切点数': len(cuts), '偏差毫秒': d, '中位绝对偏差毫秒': round(float(np.median(ad)), 1),
                '不超过2帧83.3毫秒的刀数': sum(1 for v in ad if v <= 83.3)}
    rep = {'采样率': SR, '窗': WIN, '跳': HOP, '帧移毫秒': round(HOP / SR * 1000, 2),
           '音轨时长_秒': round(dur, 3), '起音数': len(on_t), '起音时间_秒': on_t,
           '起音间隔中位_秒': round(float(np.median(np.diff(on_t))), 4) if len(on_t) > 1 else None,
           '自相关峰(周期秒,值)': pk,
           '切点贴拍_scene0.30': align(cuts30), '切点贴拍_帧差gt60': align(cuts60)}
    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump(rep, f, ensure_ascii=False, indent=1)
    print(json.dumps(rep, ensure_ascii=False, indent=1))

if __name__ == '__main__':
    main()