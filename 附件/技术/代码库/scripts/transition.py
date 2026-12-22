# -*- coding: utf-8 -*-
"""转场出片：把「镜头 + 转场」写成一份转场配方，渲染成 MP4。

用法：
  python transition.py <转场配方.json> <输出.mp4>
  python transition.py <转场配方.json> --preview 0.5,0.8 [--out-dir 目录]
  python transition.py <转场配方.json> --check          # 只做开拍前检查，不出片

转场配方怎么写（示例见 附件/示例/宿主_转场_*.json）：
  canvas       画布 {"w":1920,"h":1080}
  timeline     {"fps":24,"duration":2.0}
  shots        镜头清单：每条 {"recipe": "镜头配方.json"}（路径相对本文件所在目录）
  transitions  转场清单：每条写
                 type   笔刷擦除 brush_wipe／白圆扩张 white_circle／黑圆吞没 black_circle／
                        斜边擦除 slant_wipe／大圆弧扩张 big_arc／条纹撕裂 stripe_tear
                 t0     转场开始的秒数
                 dur    转场时长（秒）
                 from   旧镜头是 shots 里的第几个（从 0 数）
                 to     新镜头是 shots 里的第几个
                 end    cover（默认）窗口结束时必须整幅是新画面；
                        cut  窗口结束时硬切到新画面；
                        hold 保持转场终态（原文里边界停住并继续抖动的那种）
                 params 该种转场的参数（按 1920×1080 参考画布的像素写，见 pc/transition.py）

只新增文件，不改 animate.py 与任何既有算子：镜头画面仍然由 animate.render_frame 出。
"""
import argparse
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np
from PIL import Image

from pc.layer import resolve_paths
from pc import transition as tr_mod
import animate


def load_shot(spec, base):
    path = spec["recipe"]
    if not os.path.isabs(path):
        path = os.path.normpath(os.path.join(base, path))
    with open(path, encoding="utf-8") as f:
        return resolve_paths(json.load(f), path)


def is_static(recipe):
    """镜头自己有没有随时间变的东西；没有的话同一镜头每帧都一样，只渲一次。"""
    tl = recipe.get("timeline", {})
    if tl.get("fade_in") or tl.get("fade_out") or recipe.get("global_grain"):
        return False
    for ly in recipe.get("layers", []):
        if "motion_group" in ly or ly.get("tween") or ly.get("reveal") or ly.get("drift") or ly.get("t_in"):
            return False
        if ly.get("op") == "dot_chain":
            return False
    return True


class Film(object):
    def __init__(self, path):
        with open(path, encoding="utf-8") as f:
            self.spec = json.load(f)
        base = os.path.dirname(os.path.abspath(path))
        self.shots = [load_shot(s, base) for s in self.spec.get("shots", [])]
        if not self.shots:
            raise SystemExit("转场配方里没有 shots。")
        self.W = int(self.spec["canvas"]["w"])
        self.H = int(self.spec["canvas"]["h"])
        tl = self.spec.get("timeline", {})
        self.fps = int(tl.get("fps", 24))
        self.dur = float(tl.get("duration", 3.0))
        self.trs = sorted(self.spec.get("transitions", []), key=lambda x: x["t0"])
        self.caches = [{} for _ in self.shots]          # 每个镜头一份缓存，避免同名图层串味
        self.still = {}
        self.shot_t0 = [0.0] * len(self.shots)
        for tr in self.trs:
            self.shot_t0[tr["to"]] = tr["t0"]          # 新镜头的时钟从转场开始那一刻起算
        for i, rec in enumerate(self.shots):
            cw, ch = rec["canvas"]["w"], rec["canvas"]["h"]
            if (cw, ch) != (self.W, self.H):
                raise SystemExit("镜头 %d 的画布 %dx%d 与转场配方的 %dx%d 不一致。"
                                 % (i, cw, ch, self.W, self.H))

    def shot_frame(self, i, t):
        rec = self.shots[i]
        if is_static(rec):
            if i not in self.still:
                self.still[i] = animate.render_frame(rec, 0.0, self.caches[i])
            return self.still[i]
        local = t - self.shot_t0[i]
        d = float(rec.get("timeline", {}).get("duration", 0.0))
        if d > 0:
            local = min(max(local, 0.0), max(d - 1.0 / self.fps, 0.0))
        return animate.render_frame(rec, local, self.caches[i])

    def frame(self, t):
        cur = 0
        active = None
        for tr in self.trs:
            if t < tr["t0"]:
                break
            if t < tr["t0"] + tr["dur"]:
                active = tr
            elif tr.get("end", "cover") == "hold":
                active = tr
            else:
                cur = tr["to"]
        if active is None:
            return self.shot_frame(cur, t)
        A = self.shot_frame(active["from"], t)
        B = self.shot_frame(active["to"], t)
        tt = t - active["t0"]
        u = min(max(tt / max(active["dur"], 1e-6), 0.0), 1.0)
        return tr_mod.apply(active["type"], A, B, u, active.get("params", {}), tt, active["dur"])

    def check(self):
        """开拍前检查：起点必须还是旧画面；cover 结尾必须整幅是新画面。"""
        ok = True
        for tr in self.trs:
            end = tr.get("end", "cover")
            A = self.shot_frame(tr["from"], tr["t0"])
            B = self.shot_frame(tr["to"], tr["t0"] + tr["dur"])
            f0 = tr_mod.apply(tr["type"], A, B, 0.0, tr.get("params", {}), 0.0, tr["dur"])
            f1 = tr_mod.apply(tr["type"], A, B, 1.0, tr.get("params", {}), tr["dur"], tr["dur"])
            start = float((f0 == A).all(axis=2).mean() * 100.0)
            cover = float((f1 == B).all(axis=2).mean() * 100.0)
            same1 = cover >= 100.0
            need1 = (end == "cover")
            good = (same1 or not need1)
            ok = ok and good
            print("转场 %s（%s，t0=%.3f 秒，时长 %.3f 秒，end=%s）：起点与旧画面一致 %.3f%%；"
                  "结尾与新画面一致 %.3f%%" % (tr.get("name", tr["type"]), tr["type"], tr["t0"], tr["dur"],
                                              end, start, cover))
            if start < 100.0:
                # 不阻断：册 9 第 32 条的起始读数（边界 x=1835）本身就在画面内，
                # 第 33 条的起始半径 120 就是太阳自己的半径——起点「已经切掉一点」是原文如此。
                print("  提示：起点时已有 %.3f%% 的像素不是旧画面（原文如此，不算错误）。" % (100.0 - start))
            if need1 and not same1:
                print("  ⛔ 结尾没有盖满全屏：end=cover 要求整幅都是新画面，"
                      "请改参数、换成 end=cut，或改成 end=hold 保持终态。")
        return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("recipe")
    ap.add_argument("out", nargs="?")
    ap.add_argument("--preview", default="")
    ap.add_argument("--out-dir", default=None)
    ap.add_argument("--check", action="store_true", help="只做开拍前检查，不出片")
    a = ap.parse_args()

    film = Film(a.recipe)
    if a.check:
        if not film.check():
            raise SystemExit("开拍前检查未通过。")
        print("开拍前检查通过。")
        return

    if a.preview:
        outdir = a.out_dir or os.path.join(os.path.dirname(os.path.abspath(a.recipe)), "out")
        os.makedirs(outdir, exist_ok=True)
        for ts in a.preview.split(","):
            t = float(ts)
            img = film.frame(t)
            p = os.path.join(outdir, "预览_%05.2fs.png" % t)
            Image.fromarray(img).save(p)
            print("已输出 %s" % p)
        return

    if not film.check():
        raise SystemExit("开拍前检查未通过，没有出片。")

    if not a.out:
        raise SystemExit("要渲染视频请给出输出文件名，例如：transition.py 配方.json 输出.mp4")
    ff = animate.find_ffmpeg()
    n = int(round(film.dur * film.fps))
    cmd = [ff, "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", "%dx%d" % (film.W, film.H), "-r", str(film.fps), "-i", "-",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", a.out]
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    t0 = time.time()
    for i in range(n):
        img = film.frame(i / float(film.fps))
        proc.stdin.write(img.tobytes())
        if i % 24 == 0:
            print("第 %d/%d 帧  已用 %.1f 秒" % (i, n, time.time() - t0), flush=True)
    proc.stdin.close()
    proc.wait()
    print("已输出 %s  共 %d 帧  用时 %.1f 秒" % (a.out, n, time.time() - t0))


if __name__ == "__main__":
    main()
