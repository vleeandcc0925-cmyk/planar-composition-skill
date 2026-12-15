import os, json
import numpy as np
from PIL import Image

# 换机器要改这里：抽帧目录（视频按 1 fps 抽出的帧，文件名形如 001.jpg）
# 也可以不改编代码，先设环境变量 PC_FRAMES=你的抽帧目录，再跑本脚本。
# 本机原来的值是 <素材根>\构成拆解\frames_1fps，照抄回去即可
ROOT = os.environ.get('PC_FRAMES', r'<改成你的抽帧目录，例如 D:\你的项目根\构成拆解\frames_1fps>')
def load(n):
    return np.asarray(Image.open(os.path.join(ROOT, '%03d.jpg' % n)).convert('RGB')).astype(np.float32)
def G(img):
    return img.mean(axis=2)
rep = {}

# ---- dark grid pitch: clean band, find line positions ----
img = load(9); g = G(img)
def line_positions(profile, thr):
    idx = np.nonzero(profile > thr)[0]
    groups = []; s = None; prev = None
    for i in idx:
        if s is None: s = i
        elif i - prev > 2: groups.append((s, prev)); s = i
        prev = i
    if s is not None: groups.append((s, prev))
    return groups
band = g[820:1000, 1350:1900].mean(axis=0)
hp = band - np.convolve(np.pad(band, 10, mode='edge'), np.ones(21) / 21, mode='valid')
grp = line_positions(hp, hp.std() * 1.2)
centers = [((a + b) / 2.0) for a, b in grp]
diffs = np.diff(centers)
rep['dark_grid'] = {'band': 'y820-1000, x1350-1900', 'n_lines': len(centers), 'line_width_px': [int(b - a + 1) for a, b in grp][:12],
                    'spacing_px': [round(float(d), 1) for d in diffs][:20], 'median_spacing': round(float(np.median(diffs)), 1) if len(diffs) else None,
                    'line_contrast_gray': round(float(hp.max() - hp.min()), 2), 'bg_gray': round(float(np.median(band)), 2)}
bandv = g[120:330, 1330:1700].mean(axis=1)
hpv = bandv - np.convolve(np.pad(bandv, 10, mode='edge'), np.ones(21) / 21, mode='valid')
grpv = line_positions(hpv, hpv.std() * 1.2)
cv = [((a + b) / 2.0) for a, b in grpv]
dv = np.diff(cv)
rep['dark_grid_rows'] = {'band': 'x1330-1700, y120-330', 'n_lines': len(cv), 'spacing_px': [round(float(d), 1) for d in dv][:20], 'median_spacing': round(float(np.median(dv)), 1) if len(dv) else None}

# ---- globe geometry (dark frame 9) ----
win = img[300:720, 560:1000]
b, r_, g_ = win[..., 2], win[..., 0], win[..., 1]
blue = (b > 140) & (b > r_ + 60) & (b > g_ + 30)
ys, xs = np.nonzero(blue)
rep['globe'] = {'center': [round(float(xs.mean() + 560), 1), round(float(ys.mean() + 300), 1)],
                'x_range': [int(xs.min() + 560), int(xs.max() + 560)], 'y_range': [int(ys.min() + 300), int(ys.max() + 300)],
                'diameter_x': int(xs.max() - xs.min()), 'diameter_y': int(ys.max() - ys.min()),
                'blue_median_hex': '#%02X%02X%02X' % tuple(int(v) for v in np.median(win[blue], axis=0)),
                'blue_bright_hex': '#%02X%02X%02X' % tuple(int(v) for v in np.percentile(win[blue], 90, axis=0)),
                'blue_dark_hex': '#%02X%02X%02X' % tuple(int(v) for v in np.percentile(win[blue], 10, axis=0))}
cx, cy = int(xs.mean()), int(ys.mean())
# halftone: white dots on blue, patch inside globe
pg = G(win)[cy - 70: cy + 70, cx - 90: cx - 10]
wm = pg > 200
rep['globe_white_dots'] = {'patch': 'inside globe, left of centre', 'white_share': round(float(wm.mean()), 3)}
# dot pitch via autocorrelation of the white-dot mask
m = wm.astype(np.float32); m = m - m.mean()
F = np.abs(np.fft.rfft2(m, s=(256, 256)))
fy = np.fft.fftfreq(256)[:, None]; fx = np.fft.rfftfreq(256)[None, :]
rad = np.sqrt(fx ** 2 + fy ** 2)
sel = (rad > 0.04) & (rad < 0.5)
idx = np.argsort(-(F * sel).ravel())[:4]
rep['globe_dot_pitch'] = []
for i in idx:
    iy, ix = np.unravel_index(i, F.shape)
    rep['globe_dot_pitch'].append({'period_px': round(1.0 / float(rad[iy, ix]), 2), 'fx': round(float(fx[0, ix]), 4), 'fy': round(float(fy[iy, 0]), 4)})
# dot size: connected runs along a row
row = wm[wm.shape[0] // 2]
runs = []; s = None
for i, v in enumerate(row):
    if v and s is None: s = i
    if not v and s is not None: runs.append(i - s); s = None
rep['globe_dot_runs_px'] = runs[:20]
# glow extent beyond globe edge: blue-ish brightness along +x from centre
gx = win[cy, :, 2]
rep['globe_glow_profile_x'] = [round(float(gx[i]), 1) for i in range(0, 440, 20)]

# ---- sun geometry (light frame 26) ----
img = load(26); g26 = G(img)
win = g26[380:660, 560:860]
dark = win < 60
ys, xs = np.nonzero(dark)
rep['sun'] = {'center': [round(float(xs.mean() + 560), 1), round(float(ys.mean() + 380), 1)],
               'x_range': [int(xs.min() + 560), int(xs.max() + 560)], 'y_range': [int(ys.min() + 380), int(ys.max() + 380)],
               'diameter_x': int(xs.max() - xs.min()), 'diameter_y': int(ys.max() - ys.min()),
               'disc_hex': '#%02X%02X%02X' % tuple(int(v) for v in np.median(img[380:660, 560:860][dark], axis=0))}
scx, scy = float(xs.mean() + 560), float(ys.mean() + 380)
R = float((xs.max() - xs.min()) / 2.0)
yy, xx = np.mgrid[0:1080, 0:1920]
rad2 = np.sqrt((xx - scx) ** 2 + (yy - scy) ** 2)
ang = np.arctan2(yy - scy, xx - scx)
prof = []
for r0 in range(0, 400, 25):
    m2 = (rad2 >= r0) & (rad2 < r0 + 25)
    prof.append((r0, round(float(img[..., 2][m2].mean()), 1), round(float(g26[m2].mean()), 1), round(float((img[..., 2][m2] > 150).mean()), 3)))
rep['sun_radial'] = {'legend': 'r0, mean_blue, mean_gray, blue_share', 'rows': prof}
ring = (rad2 > R * 1.25) & (rad2 < R * 1.9)
hist, _ = np.histogram(ang[ring], bins=1440, range=(-np.pi, np.pi), weights=img[..., 2][ring])
cnt, _ = np.histogram(ang[ring], bins=1440, range=(-np.pi, np.pi))
pa = hist / np.maximum(cnt, 1); pa = pa - pa.mean()
sp = np.abs(np.fft.rfft(pa))
rep['sun_streaks'] = {'fft_top': [(int(k), round(float(sp[k]), 1)) for k in (np.argsort(-sp[1:400])[:8] + 1)],
                      'local_maxima_per_turn': int((np.diff(np.sign(np.diff(pa))) < 0).sum())}

# ---- subtitle bar (dark frame 9) ----
img = load(9); g = G(img)
sub = g[930:1040, 700:1300]
rep['subtitle_rows'] = [(int(y + 930), round(float(sub[y].mean()), 1), round(float(sub[y].min()), 1), round(float(sub[y].max()), 1)) for y in range(0, 110, 10)]
bar = (sub > 14) & (sub < 60)
rows = np.nonzero(bar.sum(axis=1) > 100)[0]
cols = np.nonzero(bar.sum(axis=0) > 20)[0]
rep['subtitle_bar'] = {'y0': int(rows.min() + 930) if len(rows) else None, 'y1': int(rows.max() + 930) if len(rows) else None,
                       'x0': int(cols.min() + 700) if len(cols) else None, 'x1': int(cols.max() + 700) if len(cols) else None,
                       'bar_hex': '#%02X%02X%02X' % tuple(int(v) for v in np.median(img[930:1040, 700:1300][bar], axis=0)) if bar.any() else None}

# ---- chapter number / timecode / label box metrics (dark frame 9) ----
def bbox(mask, x0, y0):
    ys, xs = np.nonzero(mask)
    if not len(xs): return None
    return {'x0': int(xs.min() + x0), 'x1': int(xs.max() + x0), 'y0': int(ys.min() + y0), 'y1': int(ys.max() + y0), 'w': int(xs.max() - xs.min()), 'h': int(ys.max() - ys.min())}
reg = g[50:150, 60:200]
rep['chapter_num_01'] = bbox(reg > 60, 60, 50)
reg = g[50:95, 1700:1880]
rep['timecode'] = bbox(reg > 120, 1700, 50)
reg = g[50:95, 1670:1715]
rep['timecode_square'] = bbox((img[50:95, 1670:1715, 2] > 150) & (img[50:95, 1670:1715, 0] < 120), 1670, 50)
reg = g[235:365, 285:500]
rep['label_box_earth'] = bbox(reg > 60, 285, 235)
reg = g[440:480, 395:525]
rep['gravity_pill'] = bbox((img[440:480, 395:525, 2] > 150) & (img[440:480, 395:525, 0] < 120), 395, 440)
rep['gravity_pill_hex'] = '#%02X%02X%02X' % tuple(int(v) for v in np.median(img[452:468, 410:520].reshape(-1, 3), axis=0))
rep['bg_hex_dark'] = '#%02X%02X%02X' % tuple(int(v) for v in np.median(img[880:1000, 1400:1800].reshape(-1, 3), axis=0))
img2 = load(26)
rep['bg_hex_light'] = '#%02X%02X%02X' % tuple(int(v) for v in np.median(img2[850:950, 1300:1700].reshape(-1, 3), axis=0))
print(json.dumps(rep, ensure_ascii=False, indent=1))
# 输出写在脚本旁边（不写回项目里的 构成拆解\ 目录）
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'measure_report3.json')
json.dump(rep, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)