# 平面构成设计 · planar-composition

**v0.33 · 2026-12-22**　从一帧画面、一个构图问题或一份需求出发，查 12 册规范、41 条手法与反例，用 Python 配方渲染海报和动态图形。先看[四片拆解与迁移](附件/形式/四片拆解与迁移.md)，或直接运行[第 8 节的练习](#8-用四份配方试做)。

1. 查编号、参数、反例和证据等级，打开[手法总索引](语言层/手法总索引.md)。
2. 做海报、动态包装或网页，查[形式总表](附件/形式/形式-总表.md)和[技术地图](附件/选型-技术地图.md)。
3. 需要把参考接进规范库时，按[入库规则](新增参考的拆解与对接流程规则.md)处理。

**本文件是给人和给 agent 的「怎么装、怎么跑、怎么验收」**；查内容的入口是 `SKILL.md` 与 `语言层/手法总索引.md`，本文件不重复它们的目录。

**先看图**——包里没有一张第三方画面，下面每一张都是 `附件/技术/代码库/scripts/` 里的渲染器按配方画出来的，配方只有几何算子、文字与代码生成的纹理：

| 正例 | 正例 |
|---|---|
| ![示例 1 · 海报](附件/示例/输出/示例1_海报_1920x1080.png) | ![示例 5 · 图文卡](附件/示例/输出/示例5_图文卡_1440x1440.png) |
| **示例 1 · 海报**（1920×1080）：深底、巨字压在骨架圆上、蓝色是唯一强调色 | **示例 5 · 图文卡**（1440×1440）：浅底、图例色块是唯一强调色 |

| 正例 | 反例 |
|---|---|
| ![示例 9 · 演示封面](附件/示例/输出/示例9_演示_封面_1920x1080.png) | ![反例 38 · 字里塞图](附件/示例/反例/反例38_字里塞图.png) |
| **示例 9 · 演示封面**（1920×1080）：左字右圆的双圆骨架 | **反例 38 · 字里塞图**（960×540）：故意做错的一张——字里只有一层蓝加颗粒、没有图，那是「文字加纹理」不是塞图。**41 张**反例见 `附件/示例/反例/清单.md` |

---

## 1 怎么装

**本包不需要安装**，它是一堆 Markdown ＋ 一个 Python 代码库，拷到哪都能用。

### 1.1 当成 skill 装给 agent 用

将含 `SKILL.md` 的仓库根目录完整放入 agent 的 skills 目录，文件夹建议命名为 `planar-composition`。新开会话，使用 `$planar-composition` 或描述中文设计任务。v0.33 将原中文调用名换为兼容校验器的英文标识，中文标题和检索词保留。已有显式调用请相应更新。

**MiniMax Code**：数据根目录默认是 `~/.minimax`（[官方 CLI 配置文档](https://agent.minimaxi.com/docs/cli/configuration.md) 写明，可用环境变量 `MINIMAX_DATA_DIR` 改），skills 放在它下面的 `skills/`：

| 系统 | 放哪 |
|---|---|
| Windows | `C:\Users\<你的用户名>\.minimax\skills\planar-composition\` |
| macOS / Linux | `~/.minimax/skills/planar-composition/` |

> `~/.minimax` 这个数据根目录是官方文档写明的；`skills` 这个子目录名是按本机 Windows 的实际布局确认的。**不同版本可能不同，以你所装版本的官方文档为准。**

**其他 agent**：各家 skills 目录的位置和名字不一样，做法相同——把整个文件夹放进它文档指定的 skills 目录。**本仓库没有在其他 agent 上实测过**，具体路径请查你所用的那个 agent 的官方文档，不要照抄上表。

### 1.2 依赖

详细许可见 `THIRD_PARTY.md`。

| 依赖 | 版本 | 许可 | 用途 | 要不要自己装 |
|---|---|---|---|---|
| Python | 3.13（本轮实测用 3.13.14） | PSF | 跑代码库 | **要** |
| Pillow | 随 Python 环境 | MIT-CMU | 位图渲染 | **要**（`pip install pillow`） |
| numpy | 随 Python 环境 | BSD-3-Clause | 数值计算 | **要**（`pip install numpy`） |
| ffmpeg | 任意较新的版本（**未随包**） | LGPL-2.1-or-later | 出片编码 | **要**，自己装一份。脚本按「环境变量 `PC_FFMPEG` → 常见安装位置 → `PATH`」的顺序找（Windows／macOS／Linux 通用）；**只调用你本机已装的那份，不打包**，这是 LGPL 合规的前提 |
| Chrome 或 Chromium | 任意较新的版本（**未随包**） | 各自许可 | 只在跑浏览器宿主的两张示例（示例 4／6）时用 | 跑那两张才要；可用环境变量 `PC_CHROME` 指路径 |
| 字体 | Noto Sans SC v2.004／Noto Serif SC v2.003 | SIL OFL 1.1 | 中文黑体／宋体两个角色 | **不用**，已随包在 `附件/技术/代码库/fonts/` |

### 1.3 没装的

scikit-image（只列了许可、未接入）、fonttools（只在做字形轮廓级处理时才需要）、Remotion（未安装未跑；**公司用户需自查许可**）。其余被排除的第三方见 `THIRD_PARTY.md` 第四节。

---

## 2 怎么跑

下面每条命令都给两套：**Windows 用 PowerShell，macOS／Linux 用 bash 或 zsh**。两边跑的是同一批脚本，只是解释器名字不同（Windows 上是 `python`，macOS／Linux 上通常是 `python3`）。

### 2.1 自检（13 组断言）

在 `附件/技术/代码库/` 目录下：

```powershell
python scripts/selftest.py
```

```bash
python3 scripts/selftest.py
```

**跑出什么算过**：打印一行「自检通过：混合模式、坐标换算、缓动、主圆面积 21.9%、点列、tween、显现、26 个算子、相对容差 k=0.35@480 宽、换画幅守卫、通道错位/纸底」，退出码 0。

### 2.2 出一张静帧

```powershell
python scripts/compose.py examples/01_树与圆.json out/01.png --report
```

```bash
python3 scripts/compose.py examples/01_树与圆.json out/01.png --report
```

`--report` 会在出图前先打印 6 项自检读数（强调色面积、对称度、颜色数、密度梯度、文字层级、质感降级清单）。

### 2.3 出一条短片

```powershell
python scripts/animate.py examples/03_蓝点拱门.json out.mp4
python scripts/animate.py examples/03_蓝点拱门.json --preview 0,6,11 --out-dir out/   # 只渲染几帧预览
```

```bash
python3 scripts/animate.py examples/03_蓝点拱门.json out.mp4
python3 scripts/animate.py examples/03_蓝点拱门.json --preview 0,6,11 --out-dir out/   # 只渲染几帧预览
```

出片需要 ffmpeg（见 1.2）。

### 2.4 4 个最小脚本（证明同一套语言在别的宿主也能落地）

在 `附件/技术/代码/` 下：`host_dl.py`／`svg_export.py`／`browser_page.py`／`motion_min.py`——覆盖 12 个几何与文字算子，照片类算子跳过并记账。它们**不是主线**，主线是 `附件/技术/代码库/`。

### 2.5 随包的一键脚本（`.bat` 与等价的 `.sh`）

| Windows（双击） | macOS / Linux（`bash 脚本名`） | 干什么 |
|---|---|---|
| `附件/技术/代码库/运行示例.bat` | `附件/技术/代码库/运行示例.sh` | 自检 ＋ 两张静帧 ＋ 一条短片 |
| `附件/示例/跑全部示例.bat` | `附件/示例/跑全部示例.sh` | 重跑示例目录里的全部示例（含两张靠无头 Chrome 截屏的） |
| `附件/示例/跑形式扩展示例.bat` | `附件/示例/跑形式扩展示例.sh` | 形式扩展那一批 |
| `附件/示例/跑三维与动态包装示例.bat` | `附件/示例/跑三维与动态包装示例.sh` | 三维与动态包装 |
| `附件/示例/反例/跑全部反例.bat` | `附件/示例/反例/跑全部反例.sh` | **41 张**反例 |

`.sh` 里 Python 与 Chrome 的查找顺序：**环境变量 `PC_PYTHON`／`PC_CHROME` → 常见安装位置 → `PATH`**。找不到会报中文提示并退出，不会静默出错的图。**这 5 个 `.sh` 是按 `.bat` 逐行等价改写的，没有在 macOS／Linux 上跑过**（见第 4 节）。

---

## 3 怎么验收

### 3.1 回归基线（5 张静帧逐字节比对）

基线快照、哈希表与核对脚本**已随包**在 `附件/素材/证据/基线快照/`。

**Windows（PowerShell）**

```powershell
# 1) 在 附件/技术/代码库/ 下重渲 5 张到包外临时目录
python scripts/compose.py examples/01_树与圆.json <临时目录>/01_树与圆.png
python scripts/compose.py examples/02_镜像徽章.json <临时目录>/02_镜像徽章.png
python scripts/animate.py examples/03_蓝点拱门.json --preview 0,6,11 --out-dir <临时目录>
# 2) 把预览改名成基线哈希表里的名字
#    预览_00.00s.png → 03_蓝点拱门_t00.png
#    预览_06.00s.png → 03_蓝点拱门_t06.png
#    预览_11.00s.png → 03_蓝点拱门_t11.png
# 3) 比对
python ../../素材/证据/基线快照/verify_baseline.py <临时目录>
```

**macOS / Linux（bash / zsh）**

```bash
# 1) 在 附件/技术/代码库/ 下重渲 5 张到包外临时目录
python3 scripts/compose.py examples/01_树与圆.json <临时目录>/01_树与圆.png
python3 scripts/compose.py examples/02_镜像徽章.json <临时目录>/02_镜像徽章.png
python3 scripts/animate.py examples/03_蓝点拱门.json --preview 0,6,11 --out-dir <临时目录>
# 2) 把预览改名成基线哈希表里的名字（同上）
# 3) 比对
python3 ../../素材/证据/基线快照/verify_baseline.py <临时目录>
```

**跑出什么算过**：打印「结果：5/5 一致」且退出码 0。

> **这条比对是逐字节的，换机器／换系统后不保证还是 5/5。** 本机（Windows）实测 5/5 一致；在 macOS／Linux 上预期对不上，原因见第 4 节第 2 条。

### 3.2 验收清单在哪

- **脚本能自动查的 10 条**、**只能靠人看的 18 条**、**现在还空着查不了的 15 条**：见 `语言层/验收-自检与识别度.md`。
- **三个通用性测试**（T1 技术无关性／T2 形式无关性／T3 新输入可处理）：见同册第 8 节附录。**本轮没有跑，状态仍写「未跑」。**
- **本库目前给不出「合不合格」的最终判定**：强调色及格线与上下限只有「未判负范围与推荐单点」（**不是合格区间、不是及格线**，且仅限深底蓝色圆点与浅底红色图例色块这两种元素与这两张构图）；疏密阈值数字仍空。详见 `语言层/验收-自检与识别度.md` 与 `语言层/语法-色彩与明暗.md` 第 6 节③。

---

## 4 已知限制（照实写，没解决的）

**最要紧的一条：本项目只在 Windows 上跑过。** 下面关于 macOS／Linux 的判断全部来自**读代码**（逐个脚本看它怎么找 Python、ffmpeg、Chrome、字体），**没有在 macOS 或 Linux 机器上实际运行过**——所以「能跑」是推断，不是实测。

| # | 限制 | 会怎样 | 现在怎么办 |
|---|---|---|---|
| 1 | **macOS／Linux 未实测** | 可能有没预料到的问题 | 装完先跑 2.1 的自检（13 组断言）；跑不过就是真有问题 |
| 2 | 拉丁字体角色（`arial`／`arial-bold`／`times-italic` 等）按 **Windows 的文件名**找系统字体（`arial.ttf`／`arialbd.ttf`／`timesi.ttf`） | macOS／Linux 的系统字体目录里通常没有这些文件名，会退到包内 OFL 兜底字体并报「包内兜底」——**能跑，但字形与 Windows 不同**。基线里的示例 02、03 正好用了这三个角色，所以 **3.1 的逐字节比对在 macOS／Linux 上预期对不上**；示例 01 没有文字，不受字体影响 | 要与 Windows 一致：把对应字体文件放进系统字体目录，或用环境变量直接指路径（`PC_FONT_ARIAL`、`PC_FONT_ARIAL_BOLD`、`PC_FONT_TIMES_ITALIC`），或把配方里的字体角色改成包内自带的 Noto 字体 |
| 3 | `.bat` 在 macOS／Linux 上完全不能执行 | 5 个一键脚本的 Windows 版用不了 | 已随包补了 5 个等价的 `.sh`（见 2.5）；**它们同样没有在 macOS／Linux 上跑过** |
| 4 | `跑全部示例.sh` 用 `--headless=old` | 新版 Chrome 已移除这个参数，可能报错 | 报错就把脚本里两处 `--headless=old` 改成 `--headless=new`（`.bat` 同样） |
| 5 | Blender 的 3 张（示例 42–44） | 任何脚本都跑不出来 | 要先在 Blender 里渲，再把结果放回 `附件/示例/输出/` |
| 6 | ffmpeg 不随包 | 没装 ffmpeg 就出不了片 | 见 1.2；只出静帧不需要它 |

其余「没做到／没跑」的事（三个通用性测试未跑、给不出「合不合格」的最终判定、疏密阈值数字仍空）见 3.2。

---

## 5 目录速查

```
SKILL.md                     入口：先读语言层 → 再选形式 → 最后选技术（三步路由）
README.md                    本文件：怎么装、怎么跑、怎么验收
AGENTS.md                    给编码 agent 的说明
LICENSE                      MIT
THIRD_PARTY.md               依赖与字体的名称／地址／许可／用途
第三方来源与不随包清单.md      哪些底稿不随包、怎么指名引用
新增参考的拆解与对接流程规则.md  新素材怎么拆、怎么接进现有册子（九件事）
语言层/                      12 册 ＋ 手法总索引.md（唯一入口页）
附件/形式/                   九种形式各一页，只写差异
附件/技术/                   位图 Python／SVG／浏览器／动效视频四页 ＋ 代码库/ ＋ 代码/
附件/素材/                   图索引 ＋ 证据（测量脚本与读数、基线快照）
附件/示例/                   12 份示例配方 ＋ **41 张**反例图 ＋ 说明
附件/选型-技术地图.md         按需求选技术的对照表
待归位/                      底稿副本与历史稿，**只作留档，不是现行口径**
```

---

## 6 许可与署名

- 本包代码与文档：**MIT**（见 `LICENSE`）。
- 依赖与字体：逐项见 `THIRD_PARTY.md`；字体是 SIL OFL 1.1，已随包分发。
- **包里没有第三方画面**：所有示例图与反例图都是本项目用代码渲染的，配方全是几何与文字。
- 参考来源（350 种排版图鉴 CC BY 4.0、heti、Typost 等）只借鉴规则、未拷贝文件，引用义务见 `THIRD_PARTY.md` 第三节。

---

## 7 变更记录

| 日期 | 改了什么 |
|---|---|
| 2026-12-15 | 新建：怎么装、怎么跑、怎么验收、目录速查、许可与署名 |
| 2026-12-15 | 补四样：① 开头放 4 张包内代码渲染的示例图（3 正例 ＋ 1 反例）；② 新增 1.1「当成 skill 装给 agent 用」；③ 第 2、3 节命令改成 PowerShell 与 bash／zsh 两套，并新增 2.5 列出 `.bat` 与等价 `.sh`；④ 新增第 4 节「已知限制」，写明 macOS／Linux 未实测与拉丁字体降级会让基线比对对不上。依赖表里 ffmpeg 一行改成不指向任何一台机器。**「怎么验收」与「本库给不出合不合格的最终判定」等原有照实内容一字未删** |

| 2026-12-20 | 四支新视频统一补强轮的同步：① 第 3 节「只能靠人看的 17 条」改成 **18 条**（册 10 第 9 节附录早已加了一条，README 这句滞后）；② 手法条数 39 → **41**（第 40／41 号见 `语言层/手法-目录.md` 文末第 14 节与 `语言层/手法总索引.md` 第 7 节续表）、反例 39 → **41 张**（第 40／41 号各一张，2026-12-20 渲染）。**其余各节一字未改；没有新增任何阈值数字；未动代码** |
| 2026-12-22 | v0.33 接入四片测量、四份原创配方、圆角与父子运动。自检、5 项专项测试、5/5 基线通过。 |

## 8 用四份配方试做

| [01 切面](附件/技术/代码库/examples/studies/01-facets.json) | [02 气流](附件/技术/代码库/examples/studies/02-panel.json) |
|---|---|
| ![切面](附件/技术/代码库/examples/studies/01-facets.png) | ![气流](附件/技术/代码库/examples/studies/02-panel.png) |
| [03 信号](附件/技术/代码库/examples/studies/03-signal.json) | [04 共轨](附件/技术/代码库/examples/studies/04-orbit.json) |
| ![信号](附件/技术/代码库/examples/studies/03-signal.png) | ![共轨](附件/技术/代码库/examples/studies/04-orbit.png) |

在 `附件/技术/代码库/` 运行以下命令。视频输出为 960×540、24 fps、4 秒无声循环。将输出路径换成自己的文件名。

```bash
python scripts/compose.py examples/studies/02-panel.json ../../../../panel.png --report
python scripts/animate.py examples/studies/04-orbit.json ../../../../orbit.mp4
python scripts/test_motion.py
```

可试着说“把信号这张改成竖版音乐节海报，标题别被像素图标遮住，交付配方和 PNG”。要分析自己的视频，在仓库根运行 `python 附件/素材/证据/复核1222/review_clip.py "参考.mp4"`。需 Python 3.11+、NumPy、PATH 上的 ffprobe 和 ffmpeg。若解码异常，预检仍会列出可读帧号和最后时间，退出码为 1。其余两份定点脚本只适用对应原件。

[完整四片对照](附件/形式/四片拆解与迁移.md)含读帧范围、测量限制和迁移方法。[旧版入口及变更记录](附件/素材/入口沿革_v0.32.md)供追溯。
