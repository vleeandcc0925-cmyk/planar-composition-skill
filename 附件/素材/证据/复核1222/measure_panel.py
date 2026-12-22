"""复测第 41 条的单帧样本。python measure_panel.py 原片.mp4 [输出.json]"""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path

import numpy as np

SHA = '5838a47cdcab061e78b8b4056592c295d06ea6b66a45b1210b6c9e128d7ab673'


def peak(profile, lo, hi):
    """在 [lo, hi) 内找两侧各 1px 的 RGB 欧氏距离最大处。"""
    grad = np.linalg.norm(profile[lo+1:hi+1] - profile[lo-1:hi-1], axis=1)
    return lo + int(grad.argmax())


def radius(img, x, y, sx, sy):
    """给定两条直边交点及朝内方向。遍历半径，取圆弧两侧色差均值最大者。"""
    r = np.arange(25, 96)[:, None]
    theta = np.deg2rad(np.arange(10, 81))
    sides = []
    for d in (-2, 2):
        u = np.rint(x + sx * (r - (r + d) * np.cos(theta))).astype(int)
        v = np.rint(y + sy * (r - (r + d) * np.sin(theta))).astype(int)
        sides.append(img[v, u])
    score = np.linalg.norm(sides[1] - sides[0], axis=2).mean(axis=1)
    return int(r[score.argmax(), 0])


def measure(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA:
        raise ValueError('仅适用 13442240269518547.mp4 原件，其他版本需重定采样窗。')
    data = subprocess.check_output([
        'ffmpeg', '-v', 'error', '-i', str(path), '-map', '0:v:0',
        '-vf', r'select=eq(n\,288)', '-frames:v', '1', '-pix_fmt', 'rgb24',
        '-f', 'rawvideo', '-'])
    img = np.frombuffer(data, np.uint8).reshape(1080, 1440, 3).astype(float)
    x = img[390:670].mean(axis=0)
    y = img[:, 145:365].mean(axis=1)
    left, l, r, right = [peak(x, *w) for w in [(28, 44), (47, 59), (451, 468), (472, 484)]]
    top, t, b, bottom, reflection = [peak(y, *w) for w in [
        (310, 325), (327, 345), (737, 751), (752, 769), (778, 800)]]
    radii = [radius(img, *corner) for corner in [
        (l, t, 1, 1), (r, t, -1, 1), (r, b, -1, -1), (l, b, 1, -1)]]
    return {
        '片源': '13442240269518547.mp4', 'sha256': SHA,
        '对象': '1440×1080，24 fps，零基第 288 帧（12 s），左侧 22° 天气卡',
        '实测_边缘': {
            '量法': '左上原点，RGB24。沿 y[390,670) 均值得横剖面，沿 x[145,365) 均值得纵剖面。人工窗口内 ±1px 色差峰坐标，尺寸为峰间距。',
            '外框_左上右下px': [left, top, right, bottom],
            '外框_宽高px': [right-left, bottom-top],
            '内屏_左上右下px': [l, t, r, b],
            '内屏_宽高px': [r-l, b-t],
            '边距_左上右下px': [l-left, t-top, right-r, bottom-b],
            '下方亮带上缘峰_y_px': reflection,
            '亮带距外框底峰px': reflection-bottom,
            '亮带距内屏底峰px': reflection-b,
            '纵剖面RGB均值_非透明度': {str(n): round(float(y[n].mean()), 1)
                                  for n in [798, 818, 838]}
        },
        '实测_内屏圆弧拟合': {
            '量法': '整数半径 25–95px，弧角 10–80° 每度采样，内外各 2px 最近邻 RGB 色差均值最大。仅拟合内屏。',
            '左上起顺时针px': radii,
            '中位px': float(np.median(radii)),
            '中位除以内屏宽': round(float(np.median(radii)) / (r-l), 4)
        },
        '读帧': '下方亮带与卡片底边对齐，呈倒影效果。',
        '限制': '合成帧峰位与拟合半径受渐变、压缩及抗锯齿影响。不能还原设计稿参数、透明度、模糊半径、倒影衰减率或阴影强度。单帧不设合格阈值。'
    }


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('video', type=Path)
    parser.add_argument('out', type=Path, nargs='?')
    args = parser.parse_args()
    result = json.dumps(measure(args.video), indent=2, ensure_ascii=False)
    if args.out:
        with args.out.open('x', encoding='utf-8') as out:
            out.write(result + '\n')
    else:
        print(result)
