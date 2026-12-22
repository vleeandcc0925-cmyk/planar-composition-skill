# -*- coding: utf-8 -*-
"""2026-12-20 统一补强：核对四支新视频的 1 fps 抽帧时间戳（本轮新增脚本；未改任何既有脚本）。

背景：包外 03_原始拆解与复盘\四支新视频_2026-12-20\证据\frames_1fps_v1..v4 是 2026-12-20
用 ffmpeg "-vf fps=1" 抽的。四份拆解里 v2 报「比标称晚 11 帧」、v4 报「整体偏移 +12 帧＝+0.48 秒」，
v1／v3 的时间戳当时没核。本脚本把四支一起量一遍，给出每张 jpg 对应的原片帧号与时间，
并报前三候选（静止段里最像帧可能不唯一）。

量法（照实写）：
  1 原片解码：ffmpeg rawvideo 管道，缩到 240 宽（scale=240:-2，flags=area），灰度。
  2 抽帧 jpg：PIL 打开后同样缩到 240 宽，灰度。
  3 匹配：逐张在原片全部可解帧里找平均绝对差最小的那一帧，同时报前三候选。
  4 偏移：抽帧标称时间（文件名序号-1 秒）与实测时间的差，同时报帧数差。
  5 残缺片：v1 原片是截断件，只解出 83 帧；脚本照实报「可解帧数」，不补推测。
只读原片与包外 jpg；不写任何画面文件；输出只有 JSON。
"""
import sys, os, json, subprocess
sys.dont_write_bytecode = True

import numpy as np
from PIL import Image

FFMPEG = r"ffmpeg"
FFPROBE = r"ffprobe"
OUT_DIR = os.path.dirname(os.path.abspath(__file__))
FRAMES_ROOT = r"."

VIDEOS = [
    ("v1", 30.0, r"13442240059996129.mp4"),
    ("v2", 24.0, r"13442240269518547.mp4"),
    ("v3", 30.0, r"13442240306497374.mp4"),
    ("v4", 25.0, r"13442239960614053.mp4"),
]

SW = 240


def probe(path):
    r = subprocess.run([FFPROBE, "-v", "error", "-select_streams", "v:0",
                        "-show_entries", "stream=width,height", "-of", "json", path],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    s = json.loads(r.stdout)["streams"][0]
    return int(s["width"]), int(s["height"])


def decode_gray(path, w, h):
    sw = SW
    sh = int(round(SW * h / w))
    sh -= sh % 2
    cmd = [FFMPEG, "-v", "error", "-i", path, "-vf", "scale=%d:%d:flags=area" % (sw, sh),
           "-f", "rawvideo", "-pix_fmt", "gray", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    n = sw * sh
    out = []
    while True:
        buf = p.stdout.read(n)
        if len(buf) < n:
            break
        out.append(np.frombuffer(buf, np.uint8).astype(np.float32))
    p.stdout.close()
    p.wait()
    return np.stack(out), (sw, sh)


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    report = {"脚本": "verify_v20261220_frame_times.py", "量法": {
        "原片": "ffmpeg rawvideo 管道，scale=240:-2 area，灰度",
        "抽帧": "PIL 缩到 240 宽，灰度",
        "匹配": "全部可解帧里取平均绝对差最小的一帧；另报前三候选",
        "偏移": "实测时间 - 标称时间（标称＝文件名序号-1 秒）",
    }, "videos": []}
    for tag, fps, path in VIDEOS:
        w, h = probe(path)
        frames, (sw, sh) = decode_gray(path, w, h)
        fdir = os.path.join(FRAMES_ROOT, "frames_1fps_" + tag)
        names = sorted(os.listdir(fdir)) if os.path.isdir(fdir) else []
        rows = []
        for i, nm in enumerate(names):
            im = Image.open(os.path.join(fdir, nm)).convert("L").resize((sw, sh), Image.BOX)
            g = np.asarray(im, np.float32).ravel()
            d = np.abs(frames - g[None, :]).mean(axis=1)
            k = int(np.argmin(d))
            top3 = np.argsort(d)[:3]
            cand = []
            for j in top3:
                cand.append({"帧号": int(j), "秒": round(j / fps, 4), "差": round(float(d[j]), 3)})
            nominal = float(i)
            actual = k / fps
            rows.append({"file": nm, "标称秒": nominal, "最像帧号": k,
                         "实测秒": round(actual, 4), "偏移秒": round(actual - nominal, 4),
                         "偏移帧": k - int(round(nominal * fps)),
                         "与最像帧的差": round(float(d[k]), 3),
                         "前三候选": cand})
        rec = {"tag": tag, "fps": fps, "原片尺寸": [w, h], "可解帧数": int(frames.shape[0]),
               "抽帧目录": fdir, "抽帧张数": len(names), "rows": rows}
        if rows:
            offs = [r["偏移帧"] for r in rows]
            rec["偏移帧_中位"] = float(np.median(offs))
            rec["偏移帧_最小"] = int(min(offs))
            rec["偏移帧_最大"] = int(max(offs))
            rec["偏移秒_中位"] = round(float(np.median([r["偏移秒"] for r in rows])), 4)
        report["videos"].append(rec)
        print(tag, "frames", frames.shape[0], "jpgs", len(names), "offset_median", rec.get("偏移帧_中位"))
    with open(os.path.join(OUT_DIR, "verify_v20261220_frame_times.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    print("report written")


if __name__ == "__main__":
    main()
