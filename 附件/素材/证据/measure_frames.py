import os, json
import numpy as np
from PIL import Image

# 换机器要改这里：抽帧目录（视频按 1 fps 抽出的帧，文件名形如 001.jpg）
# 也可以不改编代码，先设环境变量 PC_FRAMES=你的抽帧目录，再跑本脚本。
# 本机原来的值是 <素材根>\构成拆解\frames_1fps，照抄回去即可
ROOT = os.environ.get('PC_FRAMES', r'<改成你的抽帧目录，例如 D:\你的项目根\构成拆解\frames_1fps>')
def load(n):
    return np.asarray(Image.open(os.path.join(ROOT, '%03d.jpg' % n)).convert('RGB')).astype(np.float32)

def palette(img, k=6):
    small = Image.fromarray(img.astype(np.uint8)).resize((320, 180), Image.BILINEAR)
    q = small.quantize(colors=k, method=Image.MEDIANCUT)
    pal = q.getpalette()[: k * 3]
    counts = np.bincount(np.asarray(q).ravel(), minlength=k)
    out = []
    for i in np.argsort(-counts):
        r, g, b = pal[i * 3: i * 3 + 3]
        out.append('#%02X%02X%02X %.1f%%' % (r, g, b, 100.0 * counts[i] / counts.sum()))
    return out

def grid_period(img, x0, y0, x1, y1, label):
    g = img[y0:y1, x0:x1].mean(axis=2)
    g = g - g.mean()
    win = np.outer(np.hanning(g.shape[0]), np.hanning(g.shape[1]))
    F = np.abs(np.fft.rfft2(g * win))
    F[0:2, 0:2] = 0
    h, w = F.shape
    fy = np.fft.fftfreq(g.shape[0])[:, None]
    fx = np.fft.rfftfreq(g.shape[1])[None, :]
    flat = np.argsort(-F.ravel())[:6]
    res = []
    for idx in flat:
        iy, ix = np.unravel_index(idx, F.shape)
        px = 1.0 / abs(fx[0, ix]) if fx[0, ix] != 0 else None
        py = 1.0 / abs(fy[iy, 0]) if fy[iy, 0] != 0 else None
        res.append({'px_period': None if px is None else round(px, 1), 'py_period': None if py is None else round(py, 1), 'mag': round(float(F[iy, ix]), 1)})
    return {'region': [x0, y0, x1, y1], 'peaks': res}

report = {}
for n, tag in [(9, 'dark_ch01_8s'), (26, 'light_ch02_25s'), (5, 'opening_4s'), (47, 'dark_red_alert_46s'), (58, 'light_panel_57s'), (83, 'light_ch05_82s'), (87, 'dark_ending_86s')]:
    img = load(n)
    report[tag] = {'palette': palette(img)}

# grid period, dark and light, in quiet regions
d = load(9)
report['grid_dark'] = grid_period(d, 1150, 620, 1850, 1000, 'dark')
report['grid_dark2'] = grid_period(d, 60, 620, 700, 1000, 'dark')
l = load(26)
report['grid_light'] = grid_period(l, 1100, 640, 1800, 1000, 'light')
report['grid_light2'] = grid_period(l, 700, 620, 1250, 980, 'light')

# globe: blue mask, bbox, halftone pitch
img = load(9)
r, g, b = img[..., 0], img[..., 1], img[..., 2]
blue = (b > 140) & (b > r + 60) & (b > g + 30)
ys, xs = np.nonzero(blue)
if len(xs):
    x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    report['globe'] = {'bbox': [int(x0), int(y0), int(x1), int(y1)], 'center': [round(float(cx), 1), round(float(cy), 1)], 'diameter': [int(x1 - x0), int(y1 - y0)],
                       'blue_median_hex': '#%02X%02X%02X' % tuple(int(v) for v in np.median(img[blue], axis=0)),
                       'blue_share_pct': round(100.0 * blue.mean(), 2)}
    patch = img[int(cy) - 128: int(cy) + 128, int(cx) - 128: int(cx) + 128].mean(axis=2)
    patch = patch - patch.mean()
    F = np.abs(np.fft.rfft2(patch * np.outer(np.hanning(256), np.hanning(256))))
    F[0:3, 0:3] = 0
    fy = np.fft.fftfreq(256)[:, None]
    fx = np.fft.rfftfreq(256)[None, :]
    rad = np.sqrt(fx ** 2 + fy ** 2)
    sel = (rad > 0.02) & (rad < 0.45)
    idx = np.argsort(-(F * sel).ravel())[:5]
    pk = []
    for i in idx:
        iy, ix = np.unravel_index(i, F.shape)
        pk.append({'period_px': round(1.0 / float(rad[iy, ix]), 2), 'mag': round(float(F[iy, ix]), 1)})
    report['globe_halftone_peaks'] = pk

# title text bbox (white on dark, opening frame)
img = load(5)
g5 = img.mean(axis=2)
reg = g5[280:520, 90:760]
wm = reg > 200
ys, xs = np.nonzero(wm)
if len(xs):
    report['title_bbox_opening'] = {'x0': int(xs.min() + 90), 'y0': int(ys.min() + 280), 'x1': int(xs.max() + 90), 'y1': int(ys.max() + 280),
                                    'height_px': int(ys.max() - ys.min()), 'width_px': int(xs.max() - xs.min())}
    colsum = wm.sum(axis=0)
    runs = []
    inrun = False
    for i, v in enumerate(colsum):
        if v > 0 and not inrun:
            s = i; inrun = True
        elif v == 0 and inrun:
            runs.append((s + 90, i + 90)); inrun = False
    report['title_char_runs'] = runs[:12]

# subtitle bar geometry (dark frame, bottom center)
img = load(9)
g9 = img.mean(axis=2)
band = g9[900:1040, 500:1420]
m = (band > 25) & (band < 75)
rows = np.nonzero(m.sum(axis=1) > 200)[0]
cols = np.nonzero(m.sum(axis=0) > 20)[0]
if len(rows) and len(cols):
    report['subtitle_bar'] = {'y0': int(rows.min() + 900), 'y1': int(rows.max() + 900), 'x0': int(cols.min() + 500), 'x1': int(cols.max() + 500),
                              'height_px': int(rows.max() - rows.min()), 'width_px': int(cols.max() - cols.min()), 'bar_gray': round(float(np.median(band[m])), 1)}

# opening wipe boundary: per-row x where luminance crosses 128
img = load(5)
g5 = img.mean(axis=2)
edge = []
for y in range(0, 1080, 60):
    row = g5[y]
    xs = np.nonzero(row > 128)[0]
    edge.append((y, int(xs.min()) if len(xs) else -1))
report['wipe_edge_x_by_y'] = edge
col = g5[:, 1000]
report['wipe_col1000_lum_samples'] = [round(float(col[y]), 1) for y in range(0, 1080, 90)]

# sun: black disc + radial streak count (light frame 26)
img = load(26)
g26 = img.mean(axis=2)
dark = g26 < 60
ys, xs = np.nonzero(dark)
if len(xs):
    # take the densest blob by median
    cx, cy = float(np.median(xs)), float(np.median(ys))
    rr = np.sqrt((xs - cx) ** 2 + (ys - cy) ** 2)
    R = float(np.percentile(rr, 90))
    report['sun'] = {'center': [round(cx, 1), round(cy, 1)], 'radius_est': round(R, 1)}
    ang = np.arctan2(ys - cy, xs - cx)
    ring = (rr > R * 1.15) & (rr < R * 1.6)
    hist, _ = np.histogram(ang[ring], bins=720, range=(-np.pi, np.pi))
    prof = np.abs(np.fft.rfft(hist - hist.mean()))
    top = np.argsort(-prof[1:60])[:6] + 1
    report['sun_streak_harmonics'] = [(int(k), round(float(prof[k]), 1)) for k in top]
    blue = (img[..., 2] > 150) & (img[..., 2] > img[..., 0] + 50)
    rb = np.sqrt((np.nonzero(blue)[1] - cx) ** 2 + (np.nonzero(blue)[0] - cy) ** 2)
    report['sun_glow_extent_px'] = {'p50': round(float(np.percentile(rb, 50)), 1), 'p90': round(float(np.percentile(rb, 90)), 1), 'p99': round(float(np.percentile(rb, 99)), 1), 'max': round(float(rb.max()), 1)}

print(json.dumps(report, ensure_ascii=False, indent=1))
# 输出写在脚本旁边（不写回项目里的 构成拆解\ 目录）
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'measure_report.json')
json.dump(report, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)