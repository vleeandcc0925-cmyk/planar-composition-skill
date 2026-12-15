# -*- coding: utf-8 -*-
# 动效对照读数：两条片放在同一把尺子下比「帧差」与「画幅/帧率」。
# 只用 ffprobe / ffmpeg（现读，不猜）+ PIL 读帧；代码库一行不改。
#
# 三件事：
#   1) 两条片的容器参数（分辨率、帧率、帧数、时长、字节）——ffprobe 现读
#   2) 档内／档间帧差：配方 t_in 划出来的每一档里取两点、跨档取两点，两条片各算一遍
#      （「跳变不插值」是否成立，看档内是不是 0；成片带 h264 压缩，0 会有极小残差）
#   3) 两条片同一时刻逐像素比（先把宿主片缩到位图片尺寸），给「最小脚本丢了什么」一个数
#
# 用法：
#   python measure_motion.py --baseline 输出\宿主_动效_animate_2.4秒.mp4 \
#       --host 输出\宿主_动效_最小_2.4秒.mp4 --recipe 配方12.json --json 动效对照.json
import argparse
import json
import os
import subprocess
import tempfile

import numpy as np
from PIL import Image


def ffprobe(ffprobe_exe, path):
    cmd = [ffprobe_exe, '-v', 'error', '-select_streams', 'v:0',
           '-show_entries', 'stream=width,height,r_frame_rate,nb_frames,duration,codec_name',
           '-show_entries', 'format=duration,size', '-of', 'json', path]
    out = subprocess.run(cmd, capture_output=True, text=True, check=True).stdout
    j = json.loads(out)
    s = j['streams'][0]
    num, den = s['r_frame_rate'].split('/')
    return {
        'px': [int(s['width']), int(s['height'])],
        'fps': round(float(num) / float(den), 3),
        'frames': int(s.get('nb_frames') or 0),
        'duration_s': round(float(j['format']['duration']), 3),
        'codec': s.get('codec_name'),
        'bytes': int(j['format']['size']),
    }


def grab(ffmpeg, path, t, dst):
    subprocess.run([ffmpeg, '-y', '-v', 'error', '-i', path, '-ss', '%.4f' % t,
                    '-frames:v', '1', dst], check=True)
    return np.asarray(Image.open(dst).convert('RGB'), dtype=np.uint8)


def diff(a, b):
    if a.shape != b.shape:
        b = np.asarray(Image.fromarray(b).resize((a.shape[1], a.shape[0]), Image.BILINEAR),
                       dtype=np.uint8)
    d = np.abs(a.astype(np.int16) - b.astype(np.int16))
    return {'diff_px_pct': round(float((d.max(2) > 0).mean() * 100.0), 3),
            'mae': round(float(d.mean()), 3),
            'max': int(d.max())}


def cuts(ffmpeg, path, t_ins, dur, tmp, tag):
    """一档里取两点（距边界 0.1 秒）；跨档取边界前后各 0.1 秒。"""
    inside, across = [], []
    for i in range(len(t_ins)):
        lo, hi = t_ins[i], (t_ins[i + 1] if i + 1 < len(t_ins) else dur)
        if hi - lo > 0.3:
            f0 = grab(ffmpeg, path, lo + 0.1, os.path.join(tmp, '%s_i%d_a.png' % (tag, i)))
            f1 = grab(ffmpeg, path, hi - 0.1, os.path.join(tmp, '%s_i%d_b.png' % (tag, i)))
            inside.append({'档': [round(lo, 2), round(hi, 2)],
                           't': [round(lo + 0.1, 2), round(hi - 0.1, 2)],
                           'diff': diff(f0, f1)})
        if i + 1 < len(t_ins):
            f0 = grab(ffmpeg, path, t_ins[i + 1] - 0.1, os.path.join(tmp, '%s_a%d_a.png' % (tag, i)))
            f1 = grab(ffmpeg, path, t_ins[i + 1] + 0.1, os.path.join(tmp, '%s_a%d_b.png' % (tag, i)))
            across.append({'跨档': round(t_ins[i + 1], 2),
                           't': [round(t_ins[i + 1] - 0.1, 2), round(t_ins[i + 1] + 0.1, 2)],
                           'diff': diff(f0, f1)})
    return inside, across


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--baseline', required=True, help='代码库 animate.py 出的片')
    ap.add_argument('--host', default=None, help='对照片（可选；不给就只量 baseline 的档内/档间）')
    ap.add_argument('--recipe', required=True)
    ap.add_argument('--json', default=None)
    ap.add_argument('--ffmpeg', default=os.environ.get('PC_FFMPEG') or 'ffmpeg')
    ap.add_argument('--ffprobe', default=os.environ.get('PC_FFPROBE') or 'ffprobe')
    a = ap.parse_args()

    with open(a.recipe, encoding='utf-8') as f:
        recipe = json.load(f)
    t_ins = sorted({float(l.get('t_in', 0.0)) for l in recipe.get('layers', [])})
    dur = float(recipe.get('timeline', {}).get('duration', 3.0))

    rec = {
        'baseline_file': os.path.basename(a.baseline),
        'host_file': os.path.basename(a.host) if a.host else None,
        'recipe': os.path.basename(a.recipe),
        'baseline': ffprobe(a.ffprobe, a.baseline),
        'host': ffprobe(a.ffprobe, a.host) if a.host else None,
        't_in': t_ins,
    }

    tmp = tempfile.mkdtemp(prefix='motion_cmp_')
    try:
        rec['inside_cut'], rec['across_cut'] = cuts(a.ffmpeg, a.baseline, t_ins, dur, tmp, 'b')
        if a.host:
            rec['inside_cut_host'], rec['across_cut_host'] = cuts(a.ffmpeg, a.host, t_ins, dur, tmp, 'h')
            pair = []
            for t in sorted(set(t_ins + [round(dur / 2, 2)])):
                if t >= dur:
                    continue
                fb = grab(a.ffmpeg, a.baseline, t, os.path.join(tmp, 'base_%.2f.png' % t))
                fh = grab(a.ffmpeg, a.host, t, os.path.join(tmp, 'host_%.2f.png' % t))
                pair.append({'t': round(t, 2), 'diff': diff(fb, fh)})
            rec['baseline_vs_host'] = pair
    finally:
        for n in os.listdir(tmp):
            os.remove(os.path.join(tmp, n))
        os.rmdir(tmp)

    print('== 容器参数（ffprobe 现读）==')
    for k in ('baseline', 'host'):
        if not rec[k]:
            continue
        v = rec[k]
        print('  %-8s %dx%d  %.3f fps  %d 帧  %.3f 秒  %d 字节  %s'
              % (k, v['px'][0], v['px'][1], v['fps'], v['frames'], v['duration_s'],
                 v['bytes'], v['codec']))
    for key, title in (('inside_cut', '档内帧差 · animate.py'),
                       ('inside_cut_host', '档内帧差 · 最小脚本')):
        if not rec.get(key):
            continue
        print('== %s（应全为 0：跳变不插值）==' % title)
        for it in rec[key]:
            print('  档 %s  t=%s  不同像素 %.3f%%  平均绝对差 %.3f'
                  % (it['档'], it['t'], it['diff']['diff_px_pct'], it['diff']['mae']))
    for key, title in (('across_cut', '档间帧差 · animate.py'),
                       ('across_cut_host', '档间帧差 · 最小脚本')):
        if not rec.get(key):
            continue
        print('== %s（跨一次上屏）==' % title)
        for it in rec[key]:
            print('  跨 %.2f 秒  t=%s  不同像素 %.3f%%  平均绝对差 %.3f'
                  % (it['跨档'], it['t'], it['diff']['diff_px_pct'], it['diff']['mae']))
    if not a.host:
        print('== 只量了一条片（没给 --host）==')
    else:
        print('== 两条片同一时刻（animate.py 片 vs 最小脚本片）==')
    for it in rec.get('baseline_vs_host', []):
        print('  t=%.2f  不同像素 %.3f%%  平均绝对差 %.3f  最大 %d'
              % (it['t'], it['diff']['diff_px_pct'], it['diff']['mae'], it['diff']['max']))

    if a.json:
        with open(a.json, 'w', encoding='utf-8') as f:
            json.dump(rec, f, ensure_ascii=False, indent=2)
        print('已写出 %s' % a.json)


if __name__ == '__main__':
    main()
