# 实现层：位图 Python

本文件属于**实现层**，只讲这一套 Python 位图实现。换技术看 实现-换渲染器.md。

> **与规范库的分工（2026-12-14）**：规范库 `../../平面构成设计_skill/附件/技术/技术-位图Python.md`（v1.5）是**本页的迁入版**，带派生日志、「尺子＋容差＋480 宽」三件套与降级清单总口径；**本页是原始出处**。代码、配方、包内 OFL 字体（`../fonts/`）都在代码库这一侧，没有并进规范库。查手法去规范库，跑代码在这里。
> 变更记录：2026-12-14 新增本段。核对原文：本页原来没有「指向规范库」的句子，这次是补现状，不是改旧句。

## 环境

- Python 3.13，真实路径 C:\Users\<你的用户名>\AppData\Local\Programs\Python\Python313\python.exe，已装 PIL 12.2 和 numpy 2.4。
- ffmpeg，脚本自动查找，找不到会报中文提示；本机真实路径是 C:\Users\<你的用户名>\AppData\Local\Microsoft\WinGet\Packages\<厂商包名>\ffmpeg-8.1.2-full_build\bin\ffmpeg.exe。
- 不需要安装任何新东西。

## 命令

```
python scripts/compose.py <配方.json> <输出.png> [--t 秒] [--report]
python scripts/animate.py <配方.json> <输出.mp4>
python scripts/animate.py <配方.json> --preview 1.5,6,11
python scripts/selftest.py
```

--report 会打印强调色占画面的百分比，用来对自检清单。也可以直接双击 运行示例.bat。

## 算子速查

算子总数 **25**：骨架与几何 21 + 图像 1 + 补强 3（下面「纹理」3 种是图层字段，不计入算子数）。

### 骨架与几何（不需要素材）

| 算子 | 作用 | 关键参数 |
|---|---|---|
| rect | 矩形 | x, y, w, h, color |
| poly | 任意多边形 | points, color |
| circle | 圆（可径向渐变） | cx, cy, r, color 或 grad |
| ring | 描边圆环 | cx, cy, r, w, color |
| arch | 拱（圆只保留 base 以上） | cx, cy, r, base, color |
| ellipse | 椭圆 | cx, cy, rx, ry, outline |
| line | 直线（可虚线） | x0, y0, x1, y1, w, dash |
| line_group | 平行斜线组 | angle, x_top[], widths[] |
| axis | 垂直轴 | x, y0, y1, w, dash |
| frame | 线框 | x, y, w, h, stroke |
| grid | 网格 | x, y, cols, rows, cw, ch |
| radial | 放射线 | cx, cy, r0, r1, count, a0, a1 |
| node | 节点（圆点 / 方块 / 菱形 / 空心方块） | nodes[] |
| dot_chain | 点列（重复 + 渐变） | path 或 arc, count, size0, size1, t0, interval, shape |
| star4 | 四角星 | stars[] |
| bird | 飞鸟剪影 | birds[] |
| tree | 枯树剪影 | x, y, h, seed, depth, spread, w |
| blocks | 方块群 | region, count, seed, colors, align |
| smudge | 云雾噪声斑 | seed, scale, floor, gain, region, feather |
| text | 文字 | text, x, y, size, font, tracking |
| wedge | 光楔（斜向光） | dir, edge, soft, color |

### 图像（需要素材图）

| 算子 | 作用 | 关键参数 |
|---|---|---|
| image | 读图 → 抠图 → 渐变映射 → 描边 → 外发光 | src, box, cutout, level, stops, outline, glow |

### 补强算子（2026-12-14 新增，共 3 个）

| 算子 | 作用 | 关键参数 |
|---|---|---|
| roundrect | 圆角矩形（可只描边；四角可各给一个半径） | x, y, w, h, r, color, alpha, outline |
| clip | 任意形状裁切（分屏、菱形、字被切、照片入框） | shape 或 shapes, src, color, box, fit, pan, stops, feather, invert, alpha |
| glyph_fill | 字里塞图（字形当窗口，照片填在字里，字腔保持底色） | text, size, x, y, font, tracking, src, color, box, fit, pan, stops, alpha |

三个新算子的签名与坐标习惯和现有算子一样（位置用画宽/画高比例，尺寸用相对画高），同样支持图层级的 texture / mirror / reveal / drift / tween / blend。`clip` 的 `shape` 有七种写法：polygon / circle / ellipse / rect / roundrect / text / op（`op` 可借用任意现有算子的形状）。

出处：`算子补强_2026-12-14\01_三个新算子怎么用.md:10`（roundrect）、`:43`（clip）、`:60`（七种形状）、`:90`（glyph_fill）；「总数 25」是 `scripts\selftest.py` 的实跑结果（`算子补强_2026-12-14\02_验证记录.md` 第二节）。

### 纹理

| 纹理 | 作用 | 关键参数 |
|---|---|---|
| grain | 颗粒 | amount, scale |
| halftone | 半调网点 | cell, angle, amount, contrast |
| scanlines | 扫描线 | period, amount |

## 配方字段

```
{
  "canvas": {"w": 1280, "h": 720},
  "palette": {"bg": "#000000", "fg": "#FFFFFF", "accent": "#1A1AFF"},
  "timeline": {"fps": 24, "duration": 13.875, "fade_in": 2.5, "fade_out": 2.0},
  "still_t": 11.0,
  "layers": [ ... ],
  "global_grain": {"amount": 0.025, "seed": 4, "boil": 2}
}
```

图层字段：

| 字段 | 作用 |
|---|---|
| name | 图层名（唯一，缓存用） |
| op / params | 算子和参数 |
| blend | 混合模式：normal / multiply / screen / overlay / divide / color_burn / vivid_light / hard_mix / linear_burn / dissolve |
| opacity | 不透明度 |
| texture | 纹理：grain / halftone / scanlines |
| mirror | 左右镜像：{"center": 0.5} |
| t_in | 出现时刻（秒） |
| reveal | 显现方式：{"mode":"fade","dur":0.5} 或 {"mode":"wipe","from":"bottom","dur":1.5,"soft":0.08} |
| drift | 漂移：{"vx": -0.003}（画宽比例每秒） |
| tween | 参数随时间变化：[{"param":"edge","from":1.25,"to":0.95,"t0":2.5,"t1":11}] |

## 改哪几个数字最有效

1. 主圆的 cx / cy / r：决定视觉重心。
2. palette.accent：换强调色（骨架不动，只换颜色）。
3. dot_chain 的 count / size0 / size1：改变节奏。
4. tree 的 seed：换一棵树的形状。
5. timeline 的 duration / fade_in / fade_out：改变视频节奏。

## 性能

- 1280×720、21 个图层：约 1 秒一帧，333 帧用时 344 秒。
- 不随时间变化的图层只算一次（缓存），显现和漂移每帧再叠。
- 想更快：减少图层数、降低画布尺寸、缩短时长。

## 常见问题

- **抠图把整张图都抠出来了**：图片背景必须是浅色（阈值抠图保留暗部）。背景杂的图先手动去背，或改用 cutout: alpha（透明底 PNG）。
- **图片框以外也被涂上颜色**：已修，image 算子只认 box 以内的区域。
- **半调网点整片发黑**：半调只压暗有墨点的地方；想整体变暗就调 texture.amount。
- **找不到 ffmpeg**：把真实路径加进 scripts/animate.py 的 FFMPEG_CANDIDATES。

## 这一套没实现的

- 动态模糊、色相差。
- 仿金属（角度渐变 + 旋转模糊）。
- AI 生图底图（底图需要自己准备）。

## 变更记录

| 日期 | 改了什么 |
|---|---|
| 2026-12-14 | 文首新增「与规范库的分工」一段（规范库有迁入版、本页是原始出处、代码与字体在代码库这一侧）。**只改这一处**，算子表、配方字段、代码零改动 |
