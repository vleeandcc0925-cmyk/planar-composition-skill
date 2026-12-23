"""v1.0 • 2026-12-23 | Check declared cues, sampled screen motion and optional CFR deliverables.
Run from 代码库: python scripts/cue_audit.py examples/studies/cues.json
No transcription, rendering or changes to the supplied files. Only media checks need FFmpeg.
"""
import argparse
import json
import math
from fractions import Fraction
from pathlib import Path
import subprocess
import sys


def require(test, message):
    if not test:
        raise ValueError(message)


def frame(value):
    require(type(value) is int and value >= 0, f"需要非负整数帧号，收到 {value!r}")
    return value


def timing(doc):
    require(isinstance(doc, dict), "时间线须为 JSON 对象")
    fps = Fraction(str(doc["fps"]))
    require(fps > 0, "fps 必须为正数")
    total = frame(doc["frames"])
    require(total > 0, "空时间线")
    origin = frame(doc.get("origin", 0))
    out = {"fps": str(fps), "origin": origin, "frames": total, "events": [], "tracks": {}}
    ids = set()
    for item in doc.get("events", []):
        require(isinstance(item, dict), "事件须为 JSON 对象")
        key = item["id"]
        require(isinstance(key, str) and key.strip() and key not in ids, "重复词要按场次拆分 id")
        ids.add(key)
        visible = [frame(item[k]) for k in ("first", "read", "exit")]
        require(origin <= visible[0] <= visible[1] < visible[2] <= origin + total, f"{key} 可见区间越界或倒序")
        delta = int(item.get("shift", 0))
        require(type(item.get("shift", 0)) is int, f"{key} shift 须为整数")
        new = [f + delta for f in visible]
        require(origin <= new[0] and new[2] <= origin + total, f"{key} 平移后超出片段")
        ref = item.get("align", "first")
        require(ref in ("first", "read"), f"{key} align 应为 first 或 read")
        onset = Fraction(str(item["voice_s"])) * fps
        require(origin <= onset < origin + total, f"{key} 音节超出片段，检查时间原点")
        out["events"].append({"id": key, "first_read_exit": new,
          "local_first": new[0]-origin, "duration": new[2]-new[0], "aligned_to": ref,
          "offset_frames": round(float(new[int(ref == "read")]-onset), 3)})
    marks = {m["id"]: m["first_read_exit"] for m in out["events"]}
    for a, b in doc.get("separate", []):
        require(marks[a][2] <= marks[b][0], f"指定不可重叠的 {a} 和 {b} 平移后冲突")
    tracks = doc.get("tracks", {})
    targets = doc.get("targets", {})
    require(isinstance(tracks, dict) and isinstance(targets, dict), "tracks 和 targets 应为对象")
    require(targets.keys() <= tracks.keys(), "归位点缺少同名轨迹")
    for key, rows in tracks.items():
        # Rows are [absolute frame, screen x, screen y, continuous segment].
        diffs = []
        prev = None
        for f, x, y, seg in rows:
            require(origin <= frame(f) < origin+total and math.isfinite(x) and math.isfinite(y), f"{key} 采样越界")
            if prev:
                require(f > prev[0], f"{key} 帧号应严格递增")
                if prev[3] == seg and f == prev[0]+1:
                    diffs.append(math.hypot(x-prev[1], y-prev[2]))
            prev = (f, x, y, seg)
        require(diffs, f"{key} 没有连续采样")
        out["tracks"][key] = {"pairs": len(diffs), "skipped": len(rows)-1-len(diffs),
            "mean_px_per_frame": round(sum(diffs)/len(diffs), 3),
            "p90_nearest_rank": round(sorted(diffs)[math.ceil(.9*len(diffs))-1], 3),
            "max_px_per_frame": round(max(diffs), 3)}
        stats = out["tracks"][key]
        stats["sample_window"] = [rows[0][0], rows[-1][0]]
        if key in targets:
            end_frame, tx, ty = targets[key]
            require(frame(end_frame) == rows[-1][0], f"{key} 归位点和末次采样须在同一帧")
            require(math.isfinite(tx) and math.isfinite(ty), f"{key} 归位点坐标无效")
            stats["last_gap_px"] = round(math.hypot(tx-rows[-1][1], ty-rows[-1][2]), 3)
    return out, fps


def packets(path, kind):
    cmd = ["ffprobe", "-v", "error", "-select_streams", kind+":0", "-show_entries",
           "stream=time_base,width,height,codec_name:packet=pts,duration,data_hash", "-show_data_hash",
           "sha256", "-of", "json", str(path.resolve())]
    data = json.loads(subprocess.check_output(cmd))
    require(data.get("streams") and data.get("packets"), f"{path} 缺少 {kind} 流")
    stream = data["streams"][0]
    scale = Fraction(stream["time_base"])
    return sorted((int(p["pts"])*scale, int(p["duration"])*scale, p["data_hash"])
                  for p in data["packets"]), stream


def verify(args, report, rate):
    rows, stream = packets(args.movie, "v")
    count = report["frames"]
    require(len(rows) == count, f"视频包数 {len(rows)}，预期 {count}，核对预览与母版")
    require(all(abs(t-i/rate) < Fraction(1,2)/rate and d > 0 for i,(t,d,_) in enumerate(rows)),
            "时间戳偏移超过半帧或时长无效")
    unit = Fraction(stream["time_base"])
    require(all(abs(t-i/rate) <= unit and abs(d-1/rate) <= unit for i,(t,d,_) in enumerate(rows)),
            "时间戳或包长偏离目标 CFR 超过一个时基刻度")
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-xerror", "-i", str(args.movie.resolve()),
                    "-map","0:v:0", "-map","0:a:0?", "-f", "null", "-"], check=True)
    report["video"] = {"packets": count, "decoded": True, "width":stream["width"], "height":stream["height"]}
    if args.audio:
        require(packets(args.audio,"a")[0] == packets(args.movie,"a")[0], "音轨包时间或内容有差异，不能声明原轨直拷")
        report["audio_packet_match"] = True
    if args.base:
        lo, hi = args.span
        require(0 <= lo < hi <= count, "替换范围无效")
        other, spec = packets(args.base, "v")
        require(len(other) == count and all(stream[k]==spec[k] for k in ("codec_name","width","height")), "基准视频规格不匹配")
        require(rows[:lo] == other[:lo] and rows[hi:] == other[hi:], "替换区间外的视频包有变化")
        report["outside_packet_match"] = count-(hi-lo)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("timeline", type=Path)
    for key in ("movie", "base", "audio"):
        ap.add_argument("--"+key, type=Path)
    ap.add_argument("--span", nargs=2, type=int, metavar=("FIRST", "END"))
    a = ap.parse_args()
    try:
        require(bool(a.base)==bool(a.span), "--base 和 --span 须一起提供")
        require(a.movie or not (a.base or a.audio), "比较需要 --movie")
        report, rate = timing(json.loads(a.timeline.read_text(encoding="utf-8-sig")))
        if a.movie:
            verify(a, report, rate)
        print(json.dumps(report, ensure_ascii=False, indent=2))
    except (OSError, KeyError, IndexError, TypeError, ValueError, OverflowError, ZeroDivisionError, subprocess.CalledProcessError) as err:
        print(f"核查未通过 · {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
