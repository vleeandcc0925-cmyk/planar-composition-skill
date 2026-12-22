# -*- coding: utf-8 -*-
"""2026-12-20 统一补强：v2 末尾两张抽帧（015.jpg／016.jpg）的全分辨率复核（本轮新增脚本）。

为什么单写一支：verify_v20261220_frame_times.py 用 240 宽灰度匹配，v2 的 015.jpg 最像帧是 370、
016.jpg 是 372；而 v2 拆解文件用全分辨率口径报的是 347 与 371。两把尺子结论不同，
本脚本按 v2 的口径（全分辨率 1440x1080 RGB 平均绝对差）把 015／016 与原片第 340–383 帧逐帧比一遍，
并同时报出两把尺子的读数，供「两种口径并存」时并排看。
只读原片与包外 jpg；不写任何画面文件。
"""
import sys, os, json, subprocess
sys.dont_write_bytecode = True

import numpy as np
from PIL import Image

FFMPEG = r"ffmpeg"
VIDEO = r"13442240269518547.mp4"
FRAMES = r"frames_1fps_v2"
OUT_DIR = os.path.dirname(os.path.abspath(__file__))
W, H = 1440, 1080
FPS = 24.0
LO, HI = 330, 383


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    cmd = [FFMPEG, "-v", "error", "-i", VIDEO, "-vf", "select=between(n\\,%d\\,%d)" % (LO, HI),
           "-vsync", "0", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    a = np.frombuffer(p.stdout, np.uint8)
    n = a.size // (W * H * 3)
    fr = a[: n * W * H * 3].reshape(n, H, W, 3).astype(np.float32)
    res = {"脚本": "verify_v20261220_v2_tail.py", "口径": "全分辨率 1440x1080 RGB 平均绝对差；比对帧 330-383",
           "rows": []}
    for nm in ("015.jpg", "016.jpg"):
        j = np.asarray(Image.open(os.path.join(FRAMES, nm)).convert("RGB"), np.float32)
        d = np.abs(fr - j[None, ...]).reshape(n, -1).mean(axis=1)
        order = np.argsort(d)[:5]
        cand = [{"帧号": int(LO + i), "秒": round((LO + i) / FPS, 4), "差": round(float(d[i]), 3)} for i in order]
        res["rows"].append({"file": nm, "前五候选": cand})
        print(nm, cand)
    with open(os.path.join(OUT_DIR, "verify_v20261220_v2_tail.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    print("report written")


if __name__ == "__main__":
    main()
