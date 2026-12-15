import os, subprocess, json
import numpy as np
# 换机器要改这两处：ffmpeg 可执行文件、要统计的原片
# 也可以不改编代码，先设环境变量 PC_FFMPEG 与 PC_SRC_VIDEO，再跑本脚本。
# 本机原来的值：ffmpeg 在 winget 的 <厂商包名>\ffmpeg-8.1.2-full_build\bin\ 下；原片是「视频 1.mp4」
FF = os.environ.get('PC_FFMPEG', r'<改成你的 ffmpeg.exe 完整路径>')
SRC = os.environ.get('PC_SRC_VIDEO', r'<改成你的原片完整路径>')
W, H = 320, 180
p = subprocess.Popen([FF, '-v', 'error', '-i', SRC, '-vf', 'scale=%d:%d' % (W, H), '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE)
raw = p.stdout.read(); p.wait()
n = len(raw) // (W * H * 3)
fr = np.frombuffer(raw, dtype=np.uint8)[: n * W * H * 3].reshape(n, H, W, 3).astype(np.int16)
fps = 30.0
def region_changes(x0, y0, x1, y1, thr, label):
    reg = fr[:, y0:y1, x0:x1]
    d = np.abs(reg[1:] - reg[:-1]).mean(axis=(1, 2, 3))
    out = []
    for i, v in enumerate(d):
        if v > thr:
            out.append((round((i + 1) / fps, 2), round(float(v), 1)))
    return {label: out}
res = {}
res.update(region_changes(8, 8, 70, 28, 4.0, 'chapter_header_region'))
res.update(region_changes(100, 152, 220, 170, 4.0, 'subtitle_region'))
res.update(region_changes(275, 8, 315, 16, 3.0, 'timecode_region'))
# header content signature every 0.5s: mean of bright pixels in header
sig = []
for s in range(0, 88):
    f = fr[min(n - 1, int(s * fps + 15))]
    reg = f[8:28, 8:70].mean(axis=2)
    sig.append((s, round(float((reg > 80).mean()), 3)))
res['header_bright_share_per_sec'] = sig
print(json.dumps(res, ensure_ascii=False))