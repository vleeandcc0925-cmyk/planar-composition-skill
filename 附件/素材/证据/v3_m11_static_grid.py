# -*- coding: utf-8 -*-
# 脚本 v3_m11_static_grid.py —— 静止段（册 7 第 1.7 条门限）与 0.2 秒档位（册 7 第 1.2 条）核对
# 读 v3_m01_cuts.json 里的逐帧帧差（480x300 口径），不重新解码。
import json, os, sys
sys.dont_write_bytecode = True
import numpy as np

OUT = r"."
c = json.load(open(os.path.join(OUT, "v3_m01_cuts.json"), encoding="utf-8"))
d = np.array(c["per_frame_diff"], dtype=np.float64)

# 静止段：帧差 < 1.2 持续 >= 0.4 秒（12 帧）
low = d < 1.2
run = best = 0
best_end = -1
for i, v in enumerate(low):
    if v:
        run += 1
        if run > best:
            best, best_end = run, i
    else:
        run = 0

# 0.2 秒档位：6 处过渡（合并连报）到最近 0.2 秒整数倍的距离
sc = json.load(open(os.path.join(OUT, "v3_m02_scenes.json"), encoding="utf-8"))
b = sc["boundary_frames"]
merged = []
for x in b:
    if merged and x - merged[-1] <= 3:
        merged[-1] = x
    else:
        merged.append(x)
grid = []
for x in merged:
    t = x / 30.0
    g = round(t / 0.2) * 0.2
    grid.append({"boundary_frame": int(x), "t_sec": round(t, 3), "nearest_0.2s_grid": round(g, 3),
                 "delta_sec": round(t - g, 3)})

out = {"diff_min": round(float(d.min()), 2), "diff_median": round(float(np.median(d)), 2),
       "diff_max": round(float(d.max()), 2),
       "frames_below_1.2": int(low.sum()),
       "longest_run_below_1.2_frames": int(best),
       "longest_run_sec": round(best / 30.0, 3),
       "static_segment_exists": bool(best >= 12),
       "merged_transitions": merged, "grid_check": grid,
       "note": "静止门限 1.2 与 0.4 秒来自 语法-时间与节奏.md 第 1.7 条；0.2 秒档位来自第 1.2 条"}
json.dump(out, open(os.path.join(OUT, "v3_m11_static_grid.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print(json.dumps(out, ensure_ascii=False, indent=1))
