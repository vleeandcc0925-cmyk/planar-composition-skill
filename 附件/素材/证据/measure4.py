import os, json
import numpy as np
from PIL import Image
# 换机器要改这里：抽帧目录（视频按 1 fps 抽出的帧，文件名形如 001.jpg）
# 也可以不改编代码，先设环境变量 PC_FRAMES=你的抽帧目录，再跑本脚本。
# 本机原来的值是 <素材根>\构成拆解\frames_1fps，照抄回去即可
ROOT = os.environ.get('PC_FRAMES', r'<改成你的抽帧目录，例如 D:\你的项目根\构成拆解\frames_1fps>')
def load(n):
    return np.asarray(Image.open(os.path.join(ROOT, '%03d.jpg' % n)).convert('RGB')).astype(np.float32)
def G(i): return i.mean(axis=2)
rep = {}
img = load(9); g = G(img)

# subtitle bar: scan row inside bar but left of text
row = g[965, 780:1200]
rep['sub_row965'] = [round(float(v), 1) for v in row[::20]]
col = g[930:1040, 835]
rep['sub_col835'] = [(int(y + 930), round(float(col[y]), 1)) for y in range(0, 110, 5)]
bar = g[950:1030, 800:1200]
m = bar > 14
rows = np.nonzero(m.sum(axis=1) > 150)[0]; cols = np.nonzero(m.sum(axis=0) > 30)[0]
rep['subtitle_bar'] = {'y0': int(rows.min() + 950) if len(rows) else None, 'y1': int(rows.max() + 950) if len(rows) else None,
                       'x0': int(cols.min() + 800) if len(cols) else None, 'x1': int(cols.max() + 800) if len(cols) else None,
                       'h': int(rows.max() - rows.min()) if len(rows) else None, 'w': int(cols.max() - cols.min()) if len(cols) else None,
                       'hex': '#%02X%02X%02X' % tuple(int(v) for v in np.median(img[950:1030, 800:1200][m], axis=0)) if m.any() else None}

# axis hairline thickness at x=300 and x=1400
for x in (300, 1400):
    c = g[490:550, x]
    base = np.median(c)
    br = np.nonzero(c > base + 10)[0]
    rep['axis_x%d' % x] = {'base': round(float(base), 1), 'bright_rows': [int(v + 490) for v in br], 'thickness': int(len(br))}
# readout text height on the axis
reg = g[500:535, 60:210] > 80
ys, xs = np.nonzero(reg)
rep['axis_readout'] = {'x0': int(xs.min() + 60), 'x1': int(xs.max() + 60), 'y0': int(ys.min() + 500), 'y1': int(ys.max() + 500), 'h': int(ys.max() - ys.min())}

# progress bar segments under chapter subtitle
reg = g[135:150, 200:370]
m = reg > 40
cols = m.sum(axis=0) > 0
runs = []; s = None
for i, v in enumerate(cols):
    if v and s is None: s = i
    if not v and s is not None: runs.append([int(s + 200), int(i + 200)]); s = None
if s is not None: runs.append([int(s + 200), int(len(cols) + 200)])
rep['progress_segments'] = runs
seg = img[135:150, 200:370]
bl = (seg[..., 2] > 150) & (seg[..., 0] < 120)
rep['progress_active'] = {'x0': int(np.nonzero(bl.any(axis=0))[0].min() + 200) if bl.any() else None, 'x1': int(np.nonzero(bl.any(axis=0))[0].max() + 200) if bl.any() else None}

# corner bracket size (top-left)
reg = g[20:70, 20:80] > 60
ys, xs = np.nonzero(reg)
rep['corner_bracket'] = {'x0': int(xs.min() + 20), 'x1': int(xs.max() + 20), 'y0': int(ys.min() + 20), 'y1': int(ys.max() + 20)} if len(xs) else None

# tick ring around globe: angular peaks in ring r 195-235
cx, cy = 747.0, 513.5
yy, xx = np.mgrid[0:1080, 0:1920]
rad = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2); ang = np.arctan2(yy - cy, xx - cx)
for r0, r1 in ((195, 215), (215, 235), (235, 255)):
    ring = (rad >= r0) & (rad < r1)
    hist, _ = np.histogram(ang[ring], bins=2880, range=(-np.pi, np.pi), weights=(g[ring] > 60).astype(float))
    cnt, _ = np.histogram(ang[ring], bins=2880, range=(-np.pi, np.pi))
    pa = hist / np.maximum(cnt, 1)
    rep['tick_ring_%d_%d' % (r0, r1)] = {'share_bright': round(float(pa.mean()), 3), 'peaks': int((np.diff(np.sign(np.diff(pa - pa.mean()))) < 0).sum())}

# light frame: outer frame border inset + sun tick ring
img2 = load(26); g2 = G(img2)
row = g2[540, 0:60]
rep['light_frame_left_col'] = [(int(x), round(float(row[x]), 1)) for x in range(0, 60, 4)]
col = g2[0:60, 960]
rep['light_frame_top_row'] = [(int(y), round(float(col[y]), 1)) for y in range(0, 60, 4)]
print(json.dumps(rep, ensure_ascii=False, indent=1))