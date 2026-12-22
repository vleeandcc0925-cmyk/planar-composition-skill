"""视频预检。用 ffprobe 取显示时间戳，用 FFmpeg 灰度帧差列出值得回看的位置。
只写数值与文件名，不保存图像。帧差峰不是切点，不能据此认定剪辑或音乐重音。
"""
import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np


def inspect(path):
    with path.open('rb') as f:
        sha = hashlib.file_digest(f, 'sha256').hexdigest()
    probe = subprocess.run([
        'ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
        'stream=width,height,avg_frame_rate,duration,nb_frames:frame=best_effort_timestamp_time',
        '-of', 'json', str(path.resolve())], capture_output=True, check=True)
    info = json.loads(probe.stdout)
    if not info.get('streams'):
        raise ValueError(f'{path.name} 没有视频流')
    stream = info['streams'][0]
    pts = [f.get('best_effort_timestamp_time') for f in info.get('frames', [])]
    n = 0
    prev = None
    peaks = []
    switches = []
    issues = []
    # 固定缩略图仅用于帧间差，不能在此分辨率量原图几何或强调色。
    cmd = ['ffmpeg', '-v', 'error', '-i', str(path.resolve()), '-map', '0:v:0',
           '-vf', 'scale=160:90:flags=area,format=gray', '-fps_mode', 'passthrough',
           '-f', 'rawvideo', '-']
    with tempfile.TemporaryFile() as err, subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=err) as p:
        while buf := p.stdout.read(160 * 90):
            if len(buf) != 160 * 90:
                issues.append('incomplete_frame')
                break
            frame = np.frombuffer(buf, np.uint8).astype(np.int16)
            if prev is not None:
                peaks.append((n, float(np.abs(frame - prev).mean())))
                if (prev.mean() < 128) != (frame.mean() < 128):
                    switches.append(n)
            prev = frame
            n += 1
        p.stdout.close()
        if p.wait() or err.tell() or probe.stderr:
            issues.append('decoder_diagnostic')
    if not n:
        raise ValueError(f'{path.name} 无可解帧')
    if len(pts) != n or None in pts:
        issues.append('unverified_pts')
    if 'nb_frames' in stream and int(stream['nb_frames']) != n:
        issues.append('frame_count_mismatch')

    def timestamp(idx):
        return None if 'unverified_pts' in issues else float(pts[idx])

    selected = {}
    for idx, delta in sorted(peaks, key=lambda item: -item[1]):
        if delta > 0 and all(abs(i - idx) > 3 for i in selected):
            selected[idx] = round(delta, 3)
        if len(selected) >= 10:
            break
    return dict(file=path.name, sha256=sha, stream=stream, decoded=n, issues=issues,
                first_pts=timestamp(0), last_frame=n - 1, last_pts=timestamp(n - 1),
                gray128_crossings=switches,
                review_frame_pts_mad=[[i, timestamp(i), selected[i]] for i in sorted(selected)])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('video', nargs='+', type=Path)
    parser.add_argument('-o', '--output', type=Path, help='只新建文件，默认打印到终端')
    args = parser.parse_args()
    try:
        results = [inspect(p) for p in args.video]
        data = json.dumps(results, ensure_ascii=False, indent=2) + '\n'
        if args.output:
            with args.output.open('x', encoding='utf8') as f:
                f.write(data)
        else:
            print(data, end='')
    except (OSError, ValueError, subprocess.CalledProcessError) as e:
        parser.error(str(e))
    if any(item['issues'] for item in results):
        print('有解码或时间戳异常，请查看 issues 并限定证据范围。', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
