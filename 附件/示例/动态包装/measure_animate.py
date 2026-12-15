# -*- coding: utf-8 -*-
"""量 animate.py 那条链路出的短片：帧数、时长、档内是不是真的不插值。

跑法：python measure_animate.py（先跑过 animate.py 出 示例45）
输出：本目录 _测量_animate链路.json

版本：v1.0（2026-12-14）
变更记录：
  v1.0  2026-12-14  首版。ffprobe 读流参数；再逐帧解成 PNG 比相邻帧差，
                    看「档内 0 差异、档间才变」这条在代码库这条链路上成不成立。
"""
import json
import os
import shutil
import subprocess
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.abspath(os.path.join(HERE, "..", "输出"))
MOV = os.path.join(OUT, "示例45_动态包装_animate链路_2.4秒.mp4")
R = {}


def ffmpeg_exe():
    cand = [os.environ.get("PC_FFMPEG", ""),
            r"C:\Users\<你的用户名>\AppData\Local\Microsoft\WinGet\Packages\<厂商包名>\ffmpeg-8.1.2-full_build\bin\ffmpeg.exe",
            shutil.which("ffmpeg") or ""]
    for c in cand:
        if c and os.path.isfile(c):
            return c
    raise SystemExit("找不到 ffmpeg")


ff = ffmpeg_exe()
fp = os.path.join(os.path.dirname(ff), "ffprobe.exe")
o = subprocess.run([fp, "-v", "error", "-select_streams", "v:0", "-show_entries",
                    "stream=codec_name,pix_fmt,width,height,nb_frames,r_frame_rate,duration",
                    "-of", "default=nw=1", MOV], capture_output=True, text=True).stdout
R["流"] = dict(kv.split("=", 1) for kv in o.strip().splitlines() if "=" in kv)

tmp = os.path.join(OUT, "_解帧_animate")
os.makedirs(tmp, exist_ok=True)
subprocess.run([ff, "-y", "-v", "error", "-i", MOV, os.path.join(tmp, "f_%03d.png")], check=True)
files = sorted(os.listdir(tmp))
frames = [np.asarray(Image.open(os.path.join(tmp, f)).convert("RGB")).astype(np.int16)
          for f in files]
diffs = [round(float(np.abs(frames[i] - frames[i + 1]).mean()), 3) for i in range(len(frames) - 1)]
R["帧数"] = len(frames)
R["相邻帧平均差"] = diffs
R["有变化的帧"] = [i for i, d in enumerate(diffs) if d > 0.01]
R["变化时刻秒"] = [round((i + 1) / 10.0, 1) for i, d in enumerate(diffs) if d > 0.01]
R["档内是否完全不插值"] = all(d < 1e-6 for i, d in enumerate(diffs)
                        if i not in R["有变化的帧"] and (i % 1 == 0) and d < 0.01)

with open(os.path.join(HERE, "_测量_animate链路.json"), "w", encoding="utf-8") as f:
    json.dump(R, f, ensure_ascii=False, indent=2)
print(json.dumps(R, ensure_ascii=False, indent=2))
