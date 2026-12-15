import os, json
import numpy as np
from PIL import Image

# 换机器要改这里：抽帧目录（视频按 1 fps 抽出的帧，文件名形如 001.jpg）
# 也可以不改编代码，先设环境变量 PC_FRAMES=你的抽帧目录，再跑本脚本。
# 本机原来的值是 <素材根>\构成拆解\frames_1fps，照抄回去即可
ROOT = os.environ.get('PC_FRAMES', r'<改成你的抽帧目录，例如 D:\你的项目根\构成拆解\frames_1fps>')
def load(n):
    return np.asarray(Image.open(os.path.join(ROOT, '%03d.jpg' % n)).convert('RGB')).astype(np.float32)
def gray(img):
    return img.mean(axis=2)

def hp(p, w=21):
    k = np.ones(w) / w
    return p - np.convolve(np.pad(p, w // 2, mode='edge'), k, mode='valid')

def pitch(profile, label):
    h = hp(profile)
    h = h - h.mean()
    ac = np.correlate(h, h, mode='full')[len(h) - 1:]
    ac = ac / (ac[0] + 1e-9)
    lags = np.arange(len(ac))
    cand = [(int(l), round(float(ac[l]), 3)) for l in range(8, 200) if ac[l] > 0.15 and ac[l] >= ac[l - 1] and ac[l] >= ac[l + 1]]
    cand.sort(key=lambda t: -t[1])
    return {'label': label, 'top_lags': cand[:5], 'line_amp_gray': round(float(np.percentile(h, 99) - np.percentile(h, 1)), 2)}

rep = {}
for n, tag in [(9, 'dark'), (26, 'light'), (87, 'dark_end'), (83, 'light_ch05')]:
    g = gray(load(n))
    rep['grid_' + tag] = {'x': pitch(g.mean(axis=0), 'columns'), 'y': pitch(g.mean(axis=1), 'rows')}

def box_argmax(mask, size):
    m = mask.astype(np.float32)
    c = np.cumsum(np.cumsum(np.pad(m, ((size, 0), (size, 0))), axis=0), axis=1)
    s = c[size:, size:] - c[:-size, size:] - c[size:, :-size] + c[:-size, :-size]
    iy, ix = np.unravel_index(np.argmax(s), s.shape)
    return ix + size / 2.0, iy + size / 2.0, float(s.max())

# globe on dark frame 9
img = load(9); r, g, b = img[..., 0], img[..., 1], img[..., 2]
blue = (b > 140) & (b > r + 60) & (b > g + 30)
cx, cy, _ = box_argmax(blue, 220)
ys, xs = np.nonzero(blue)
rr = np.sqrt((xs - cx) ** 2 + (ys - cy) ** 2)
sel = rr < 400
rep['globe'] = {'center': [round(cx, 1), round(cy, 1)],
                'radius_p95': round(float(np.percentile(rr[sel], 95)), 1),
                'radius_p99': round(float(np.percentile(rr[sel], 99)), 1),
                'blue_median_hex': '#%02X%02X%02X' % tuple(int(v) for v in np.median(img[blue][rr < 300], axis=0)),
                'blue_p90_hex': '#%02X%02X%02X' % tuple(int(v) for v in np.percentile(img[blue][rr < 300], 90, axis=0))}
# halftone pitch inside globe: local patch FFT with fine resolution
cxi, cyi = int(cx), int(cy)
patch = gray(img)[cyi - 100: cyi + 100, cxi - 100: cxi + 100]
patch = patch - patch.mean()
F = np.abs(np.fft.rfft2(patch * np.outer(np.hanning(200), np.hanning(200))))
fy = np.fft.fftfreq(200)[:, None]; fx = np.fft.rfftfreq(200)[None, :]
rad = np.sqrt(fx ** 2 + fy ** 2)
sel2 = (rad > 0.03) & (rad < 0.4)
idx = np.argsort(-(F * sel2).ravel())[:6]
rep['globe_halftone'] = []
for i in idx:
    iy, ix = np.unravel_index(i, F.shape)
    rep['globe_halftone'].append({'period_px': round(1.0 / float(rad[iy, ix]), 2), 'fx': round(float(fx[0, ix]), 4), 'fy': round(float(fy[iy, 0]), 4), 'mag': round(float(F[iy, ix]), 1)})

# sun on light frame 26
img = load(26); g26 = gray(img)
dark = g26 < 60
cx, cy, _ = box_argmax(dark, 200)
ys, xs = np.nonzero(dark)
rr = np.sqrt((xs - cx) ** 2 + (ys - cy) ** 2)
rep['sun'] = {'center': [round(cx, 1), round(cy, 1)], 'dark_radius_p90': round(float(np.percentile(rr[rr < 400], 90)), 1)}
R = float(np.percentile(rr[rr < 400], 90))
# radial brightness profile (blue channel) around sun centre
yy, xx = np.mgrid[0:1080, 0:1920]
rad2 = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
ang = np.arctan2(yy - cy, xx - cx)
prof = []
for r0 in range(0, 700, 50):
    m = (rad2 >= r0) & (rad2 < r0 + 50)
    prof.append((r0, round(float(img[..., 2][m].mean()), 1), round(float(g26[m].mean()), 1)))
rep['sun_radial_profile'] = {'legend': 'r0, mean_blue, mean_gray', 'rows': prof}
# streak count: angular profile of blue in ring
ring = (rad2 > R * 1.2) & (rad2 < R * 1.8)
hist, _ = np.histogram(ang[ring], bins=1440, range=(-np.pi, np.pi), weights=img[..., 2][ring])
cnt, _ = np.histogram(ang[ring], bins=1440, range=(-np.pi, np.pi))
prof_a = hist / np.maximum(cnt, 1)
pa = prof_a - prof_a.mean()
sp = np.abs(np.fft.rfft(pa))
top = np.argsort(-sp[1:200])[:8] + 1
rep['sun_streak_harmonics'] = [(int(k), round(float(sp[k]), 2)) for k in top]
rep['sun_streak_peaks_per_turn'] = int((np.diff(np.sign(np.diff(pa))) < 0).sum())

# hairline thickness + dash pattern on the long horizontal axis (dark frame 9)
img = load(9); g9 = gray(img)
col = g9[440:620, 1500]
bright = np.nonzero(col > col.min() + 12)[0]
rep['axis_hairline'] = {'column_x': 1500, 'bright_rows': [int(v + 440) for v in bright[:20]], 'thickness_px': int(len(bright))}
row = g9[int(440 + np.median(bright)) if len(bright) else 528, 1100:1900]
on = row > row.min() + 12
runs = []; s = None
for i, v in enumerate(on):
    if v and s is None: s = i
    if not v and s is not None: runs.append((i - s, s + 1100)); s = None
rep['axis_dash_runs'] = {'row_y': int(440 + np.median(bright)) if len(bright) else 528, 'first_runs_len_and_x': runs[:12]}

# subtitle bar (dark frame 9)
band = g9[900:1050, 400:1520]
m = (band > 20) & (band < 90)
rows = np.nonzero(m.sum(axis=1) > 150)[0]
cols = np.nonzero(m.sum(axis=0) > 15)[0]
rep['subtitle_bar'] = {'rows_found': int(len(rows)), 'y0': int(rows.min() + 900) if len(rows) else None, 'y1': int(rows.max() + 900) if len(rows) else None,
                      'x0': int(cols.min() + 400) if len(cols) else None, 'x1': int(cols.max() + 400) if len(cols) else None,
                      'bar_gray_median': round(float(np.median(band[m])), 1) if m.any() else None}

# title glyph metrics (dark frame 5, title band only)
img = load(5); g5 = gray(img)
reg = g5[300:480, 90:800] > 200
ys, xs = np.nonzero(reg)
rep['title'] = {'x0': int(xs.min() + 90), 'x1': int(xs.max() + 90), 'y0': int(ys.min() + 300), 'y1': int(ys.max() + 300),
                'height_px': int(ys.max() - ys.min()), 'width_px': int(xs.max() - xs.min())}
cs = reg.sum(axis=0); runs = []; s = None
for i, v in enumerate(cs):
    if v > 0 and s is None: s = i
    if v == 0 and s is not None: runs.append([s + 90, i + 90]); s = None
rep['title']['char_runs'] = runs
# small english line under title
reg2 = g5[455:500, 90:800] > 90
ys2, xs2 = np.nonzero(reg2)
if len(xs2):
    rep['title']['subline'] = {'x0': int(xs2.min() + 90), 'x1': int(xs2.max() + 90), 'y0': int(ys2.min() + 455), 'y1': int(ys2.max() + 455), 'height_px': int(ys2.max() - ys2.min())}

# red alert banner colour (frame 47) and panel colour (frame 58)
img = load(47)
reg = img[120:170, 800:1120]
red = (reg[..., 0] > 180) & (reg[..., 1] < 90)
rep['red_alert'] = {'share_in_region': round(float(red.mean()), 3), 'median_hex': '#%02X%02X%02X' % tuple(int(v) for v in np.median(reg[red], axis=0)) if red.any() else None}
img = load(58); g58 = gray(img)
dm = g58 < 70
ys, xs = np.nonzero(dm[100:700, 700:1900])
rep['dark_panel_on_light'] = {'x0': int(xs.min() + 700), 'x1': int(xs.max() + 700), 'y0': int(ys.min() + 100), 'y1': int(ys.max() + 100),
                              'panel_hex': '#%02X%02X%02X' % tuple(int(v) for v in np.median(img[100:700, 700:1900][dm[100:700, 700:1900]], axis=0))}

print(json.dumps(rep, ensure_ascii=False, indent=1))
# 输出写在脚本旁边（不写回项目里的 构成拆解\ 目录）
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'measure_report2.json')
json.dump(rep, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)