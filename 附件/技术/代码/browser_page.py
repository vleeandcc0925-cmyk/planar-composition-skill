# -*- coding: utf-8 -*-
"""显示列表 -> 一张自包含的 HTML（Canvas 2D 实时画）。

为什么把显示列表内嵌进 HTML：file:// 直接打开时，fetch() 读同目录的 .json 会被
浏览器当跨域挡掉（CORS），要么起一个本地服务器，要么把数据内联。这里选了内联——
拿到包的人双击就能看，不需要装任何东西、也不需要开端口。
**本版没有做「页面运行时去 fetch 外部配方」**：那要先 python -m http.server 起个端口，
再把页面改成读 URL 参数。没做这一条，见技术-浏览器.md 第 4 节「做不到」。

画布尺寸 = 配方画幅，CSS 不做缩放；截图时窗口开成同尺寸就是 1:1。
?hud=1 在左上角叠一行小字（画幅／图元数／跳过数），截图默认不叠。

用法：
  python browser_page.py <配方.json> <输出.html> [--font-dir D] [--t 秒]
"""
import argparse
import json
import os
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import host_dl  # noqa: E402

TPL = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>%(title)s</title>
<style>
  html, body { margin: 0; padding: 0; background: %(bg)s; overflow: hidden; }
  canvas { display: block; }
  #hud { position: fixed; left: 8px; top: 8px; padding: 6px 10px; display: none;
         font: 12px/1.5 Consolas, "Courier New", monospace; color: #9A9A9A;
         background: rgba(0,0,0,.55); border: 1px solid #333; pointer-events: none; }
</style>
</head>
<body>
<canvas id="c" width="%(w)d" height="%(h)d"></canvas>
<div id="hud"></div>
<script>
// 显示列表：由 附件/技术/代码/browser_page.py 从配方翻译而来（与 SVG 那条路同一份几何）
const DL = %(dl)s;

function paint(ctx) {
  const [W, H] = DL.canvas;
  ctx.save();
  ctx.fillStyle = DL.bg;
  ctx.fillRect(0, 0, W, H);

  for (const it of DL.items) {
    ctx.save();
    ctx.globalAlpha = (it.alpha === undefined ? 1 : it.alpha);
    switch (it.t) {
      case 'line':
        ctx.strokeStyle = it.color; ctx.lineWidth = it.w; ctx.lineCap = 'butt';
        ctx.setLineDash(it.dash ? it.dash : []);
        ctx.beginPath(); ctx.moveTo(it.x0, it.y0); ctx.lineTo(it.x1, it.y1); ctx.stroke();
        break;
      case 'ring':
        ctx.strokeStyle = it.color; ctx.lineWidth = it.w;
        ctx.beginPath(); ctx.arc(it.cx, it.cy, it.r, 0, Math.PI * 2); ctx.stroke();
        break;
      case 'disc':
        ctx.fillStyle = it.color;
        ctx.beginPath(); ctx.arc(it.cx, it.cy, it.r, 0, Math.PI * 2); ctx.fill();
        break;
      case 'rect':
        if (it.color) { ctx.fillStyle = it.color; ctx.fillRect(it.x, it.y, it.w, it.h); }
        if (it.stroke_w) {
          ctx.strokeStyle = it.stroke_color; ctx.lineWidth = it.stroke_w;
          ctx.strokeRect(it.x, it.y, it.w, it.h);
        }
        break;
      case 'ellipse':
        if (it.color) { ctx.fillStyle = it.color; }
        if (it.stroke_w) { ctx.strokeStyle = it.stroke_color; ctx.lineWidth = it.stroke_w; }
        ctx.beginPath();
        ctx.ellipse(it.cx, it.cy, it.rx, it.ry, 0, 0, Math.PI * 2);
        if (it.color) ctx.fill();
        if (it.stroke_w) ctx.stroke();
        break;
      case 'path': {
        const p = new Path2D(it.d);
        if (it.color) { ctx.fillStyle = it.color; ctx.fill(p); }
        if (it.stroke_w) {
          ctx.strokeStyle = it.stroke_color; ctx.lineWidth = it.stroke_w;
          ctx.lineJoin = 'round'; ctx.stroke(p);
        }
        break;
      }
      case 'text':
        // 逐字摆位：位置由 Python 侧按位图版同一套算法算好，这里只负责画
        ctx.fillStyle = it.color;
        ctx.textBaseline = 'alphabetic';
        ctx.font = (it.italic ? 'italic ' : '') + it.weight + ' ' + it.size +
                   'px "' + it.family + '", "Microsoft YaHei", "PingFang SC", sans-serif';
        for (const ch of it.chars) ctx.fillText(ch.c, ch.x, it.baseline);
        break;
    }
    ctx.restore();
  }
  ctx.restore();
}

const canvas = document.getElementById('c');
const ctx = canvas.getContext('2d');
const t0 = performance.now();
paint(ctx);
const ms = performance.now() - t0;

if (location.search.indexOf('hud') >= 0) {
  const hud = document.getElementById('hud');
  hud.style.display = 'block';
  hud.textContent = DL.canvas[0] + '×' + DL.canvas[1] + '　图元 ' + DL.items.length +
    '　跳过 ' + DL.skipped.length + '　绘制 ' + ms.toFixed(1) + ' ms';
}
window.__hostDl = { meta: DL, paintMs: ms };
</script>
</body>
</html>
"""


def main():
    ap = argparse.ArgumentParser(description="配方 -> 一张自包含的 Canvas HTML")
    ap.add_argument("recipe")
    ap.add_argument("out")
    ap.add_argument("--font-dir", default=None)
    ap.add_argument("--t", type=float, default=None)
    a = ap.parse_args()

    with open(a.recipe, encoding="utf-8") as f:
        recipe = json.load(f)
    dl = host_dl.build(recipe, a.t, a.font_dir)
    W, H = dl["canvas"]
    html = TPL % {
        "title": (dl["source"] or os.path.basename(a.recipe)) + " · Canvas 宿主",
        "bg": dl["bg"], "w": W, "h": H,
        "dl": json.dumps(dl, ensure_ascii=False),
    }
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(html)
    print("已输出 %s  %dx%d  图元 %d  跳过 %d  字节 %d"
          % (a.out, W, H, len(dl["items"]), len(dl["skipped"]), len(html.encode("utf-8"))))


if __name__ == "__main__":
    main()
