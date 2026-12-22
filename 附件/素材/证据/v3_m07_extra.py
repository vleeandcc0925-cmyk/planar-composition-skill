# -*- coding: utf-8 -*-
# 脚本 v3_m07_extra.py —— ① 极小字像素量 ② 读帧指定点睛色的甲R 面积 ③ 切点过渡宽度
# 口径：强调色面积用甲R（tol = dist_rgb(强调色, 底色) * 0.35），480 宽，与口径补全脚本一致；
#       强调色色值由读帧给采样点、脚本取 15x15 邻域众数（自定）；底色取 v3_m03 的 bg。
import json, os, sys, subprocess
sys.dont_write_bytecode = True
import numpy as np
from PIL import Image

FRAMES = r"frames_1fps_v3"
OUT    = r"."
K = 0.35

def rgb2hex(c):
    return "#%02X%02X%02X" % tuple(int(max(0, min(255, round(v)))) for v in c)

def load480(path):
    im = Image.open(path).convert("RGB")
    W, H = im.size
    sw = min(W, 480); sh = max(1, int(sw * H / W))
    return np.asarray(im.resize((sw, sh))).astype(np.float64)

m03 = {r["frame"]: r for r in json.load(open(os.path.join(OUT, "v3_m03_color_density.json"), encoding="utf-8"))["rows"]}

# ---------- ① 极小字：005 里的小 "my"，取近白像素 ----------
a5 = np.asarray(Image.open(os.path.join(FRAMES, "005.jpg")).convert("RGB"), dtype=np.float64)
sub = a5[225:300, 330:430]
mask = sub.min(axis=2) > 200
ys, xs = np.nonzero(mask)
tiny = None
if len(ys) > 0:
    tiny = {"frame": "005.jpg", "rule": "近白像素（min(RGB)>200）在 x330-430,y225-300 内的外接框（自定）",
            "pixels": int(mask.sum()),
            "bbox_in_frame": [int(330 + xs.min()), int(225 + ys.min()), int(330 + xs.max()), int(225 + ys.max())],
            "h_px_1728": int(ys.max() - ys.min() + 1),
            "w_px_1728": int(xs.max() - xs.min() + 1),
            "h_px_480w": round(float(ys.max() - ys.min() + 1) * 480.0 / 1728.0, 2)}

# ---------- ② 读帧指定点睛色 ----------
SAMPLES = [
    ("004.jpg", "苹果红", 1200, 620),
    ("005.jpg", "米色竖排字", 1560, 400),
    ("009.jpg", "紫卡片底", 700, 400),
    ("002.jpg", "大字 I got", 1150, 450),
]
acc_rows = []
for fn, name, x, y in SAMPLES:
    full = np.asarray(Image.open(os.path.join(FRAMES, fn)).convert("RGB"), dtype=np.float64)
    patch = full[y - 7:y + 8, x - 7:x + 8].reshape(-1, 3)
    q = (patch // 8).astype(np.int32)
    key = q[:, 0] * 32 * 32 + q[:, 1] * 32 + q[:, 2]
    u, inv, cnt = np.unique(key, return_inverse=True, return_counts=True)
    acc = patch[inv == int(np.argmax(cnt))].mean(0)
    bh = m03[fn]["bg_hex"].lstrip("#")
    bg = np.array([int(bh[i:i + 2], 16) for i in (0, 2, 4)], dtype=np.float64)
    dist = float(np.sqrt(((acc - bg) ** 2).sum()))
    tol = dist * K
    sm = load480(os.path.join(FRAMES, fn)).reshape(-1, 3)
    d = np.sqrt(((sm - acc) ** 2).sum(1))
    acc_rows.append({"frame": fn, "name": name, "sample_xy_1728": [x, y],
                     "accent_hex": rgb2hex(acc), "bg_hex": m03[fn]["bg_hex"],
                     "dist_rgb": round(dist, 2), "tol_rel_k035": round(tol, 2),
                     "area_pct_relRGB_k035_480w": round(float((d < tol).mean() * 100), 3),
                     "area_pct_absRGB_tol60_480w": round(float((d < 60).mean() * 100), 3)})

# ---------- ③ 切点过渡宽度 ----------
FFMPEG = r"ffmpeg"
VIDEO  = r"13442240306497374.mp4"
SW, SH = 480, 300
p = subprocess.run([FFMPEG, "-v", "error", "-i", VIDEO, "-vf", "scale=%d:%d:flags=area" % (SW, SH),
                    "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
arr = np.frombuffer(p.stdout, dtype=np.uint8)
n = arr.size // (SW * SH * 3)
fr = arr[: n * SW * SH * 3].reshape(n, SH, SW, 3).astype(np.float32)
diff = np.abs(fr[1:] - fr[:-1]).reshape(n - 1, -1).mean(axis=1)
sc = json.load(open(os.path.join(OUT, "v3_m02_scenes.json"), encoding="utf-8"))
tr = []
for b in sc["boundary_frames"]:
    lo, hi = max(0, b - 12), min(len(diff), b + 12)
    seg = diff[lo:hi]
    pk = float(seg.max())
    width = int((seg >= 0.6 * pk).sum())
    tr.append({"boundary_frame": int(b), "t_sec": round(b / 30.0, 3),
               "peak_diff": round(pk, 1), "frames_ge_60pct_peak": width,
               "width_sec": round(width / 30.0, 3),
               "shape": "单帧尖峰" if width <= 2 else "多帧斜坡"})

out = {"tiny_text": tiny, "accent_by_readframe": acc_rows, "transition_width": tr,
       "note": "过渡宽度 = 边界前后各 12 帧内，相邻帧差 >= 峰值 60% 的帧数（自定）"}
json.dump(out, open(os.path.join(OUT, "v3_m07_extra.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print("tiny:", tiny)
for r in acc_rows:
    print(r)
for r in tr:
    print(r)
