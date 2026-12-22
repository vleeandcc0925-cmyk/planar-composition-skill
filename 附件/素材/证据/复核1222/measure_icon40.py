"""第 40 条，核对两帧同一枚红心。python measure_icon40.py SOURCE.mp4 > icon40.json
需 FFmpeg、NumPy。零基解码帧，原分辨率，ROI 和坐标由读帧指定，仅适用该片。
"""
import hashlib
import json
import subprocess
import sys
from pathlib import Path
import numpy as np

# ROI（右下不含）、过上方两瓣的水平线 y、过中间凹口和心尖的竖线 x、红心/左侧底色取样中心
SAMPLES = {
    405: ((365, 210, 669, 500), 240, 515, (512, 320), (335, 274)),
    408: ((270, 25, 655, 410), 66, 461, (460, 177), (256, 161)),
}

def red_components(rgb):
    r, g, b = rgb.astype(int).transpose(2, 0, 1)
    mask = (r > 110) & (r - g > 80) & (r - b > 80) & (g < 60) & (b < 80)
    pts = set(zip(*np.where(mask)))
    areas = []
    while pts:
        stack = [pts.pop()]
        area = 0
        while stack:
            y, x = stack.pop()
            area += 1
            for p in ((y, x-1), (y, x+1), (y-1, x), (y+1, x)):
                if p in pts:
                    pts.remove(p)
                    stack.append(p)
        if area >= 100:  # 排除压缩散点，自定，限本样本
            areas.append(area)
    return sorted(areas, reverse=True)

def spacing(band):
    # 7 线多数投票，两段黑边中心的轴向距离。读帧计格，横跨 3 格，纵跨 7 格。
    hits = np.flatnonzero(band.sum(0) >= 4)
    runs = [r for r in np.split(hits, np.flatnonzero(np.diff(hits) > 1)+1) if len(r) > 5]
    if len(runs) != 2:
        raise ValueError("Unexpected outline. Check input and decoder.")
    return float(runs[1].mean() - runs[0].mean())

def measure(img, roi, row, col, fg, bg):
    x, y, x1, y1 = roi
    rgb = img[y:y1, x:x1]
    areas = red_components(rgb)
    # 排除投影和编码噪声，以至少 6 个黑像素的行列极值计外框。
    black = rgb.max(axis=2) <= 20
    xx = np.flatnonzero(black.sum(0) >= 6) + x
    yy = np.flatnonzero(black.sum(1) >= 6) + y
    dx = spacing(black[row-y-3:row-y+4])
    dy = spacing(black.T[col-x-3:col-x+4])
    def sample(u, v):
        return np.median(img[v-8:v+8, u-8:u+8], axis=(0, 1))
    red, field = sample(*fg), sample(*bg)
    return dict(roi_xyxy_exclusive=roi, red_components=len(areas), red_areas_px=areas,
                bbox_xywh=list(map(int, [xx[0], yy[0], np.ptp(xx)+1, np.ptp(yy)+1])),
                sample_xy=[fg, bg], median_rgb=[red.tolist(), field.tolist()],
                rgb_distance=round(float(np.linalg.norm(red-field)), 2),
                scan_yx=[row, col], spans_xy_px=[dx, dy], cells_xy=[3, 7],
                projected_pitch_xy_px=[round(dx/3, 2), round(dy/7, 2)])

if __name__ == "__main__":
    path = Path(sys.argv[1]).resolve()
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    if sha != "4365a6aac7f7b4e3228af5a8269dbf6b1083cfffaa27d9543d24a99c6e255dec":
        raise ValueError("仅适用 13442240306497374.mp4 原件，其他版本需重定采样窗。")
    vf = "select=" + "+".join(f"eq(n\\,{n})" for n in SAMPLES)
    data = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:v:0",
                                    "-vf", vf, "-fps_mode", "passthrough", "-pix_fmt", "rgb24",
                                    "-f", "rawvideo", "-"])
    frames = np.frombuffer(data, np.uint8).reshape(len(SAMPLES), 1080, 1728, 3)
    result = {n: measure(img, *SAMPLES[n]) for n, img in zip(SAMPLES, frames)}
    print(json.dumps(dict(source_sha256=sha,
                          fps=30, frame_origin=0, frames=result), indent=2))
