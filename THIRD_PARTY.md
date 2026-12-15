# 第三方组件与许可清单（THIRD_PARTY）

> 版本：v1.3（2026-12-15）　**v1.2 字体已随包分发：包内 `附件/技术/代码库/fonts/`（Noto Sans SC v2.004／Noto Serif SC v2.003 ＋ `OFL.txt` ＋ `README.txt`），原目录保留未动。** **数值、参数、判据、结论与证据等级一字未改；三处阈值的现行状态（2026-12-15 两轮分问判读之后）：强调色及格线、强调色上下限＝已得未判负范围与推荐单点、非合格区间，仅限深底＝03 蓝点拱门的蓝色圆点与浅底＝图文卡的红色图例色块这两种元素与构图；疏密阈值＝数字仍空，只补「规整度」判据，详见 `附件/素材/证据/分问标注结果_2026-12-15.md`（v1.1）。**　**第三方口径的归口页是同目录 `第三方来源与不随包清单.md`**（哪张画面进包、哪些不随包、四处口径怎么分工）。　**v1.3 按 2026-12-15 两轮分问判读把三处阈值状态句改成现行状态并指向 `附件/素材/证据/分问标注结果_2026-12-15.md`（v1.1）；未新增前置行。**
>
> **这份是入包版**（2026-12-14 核对后）。原件仍在 `许可包原件 THIRD_PARTY（不随包）`，**一字未改**。
> 逐条核对的证据（读了哪个文件、多少字节、原文关键句、接口地址）在 `阶段5·THIRD_PARTY 核对结果（不随包）`。
> 核对方法：本机只能连 `api.github.com`（`raw.githubusercontent.com`、`cdn.jsdelivr.net` 都连不上），所以出处给的是实际读到原文的接口地址。

本仓库自身：**MIT**（代码、文档、示例统一用 MIT，2026-12-14 你已决定）。版权署名 **levi**，全文见同目录 `LICENSE`。

许可标注三种：
- **已核实（原文）**：本次打开仓库里的许可文件，读到标题行与关键条款。
- **未核实**：读不到原文或仓库根本没有统一许可文件 —— **照实标着，没有改写成已核实**。
- **常见说法**：常识性说法但本次没有验证，仅供核对时参考。

---

## 一、运行时依赖（建议纳入）

| 组件 | 仓库 | 许可 | 核实状态 | 用途 |
|---|---|---|---|---|
| Pillow | [python-pillow/Pillow](https://github.com/python-pillow/Pillow) | **MIT-CMU**（HPND 变体，`LICENSE` 原文：Like PIL, Pillow is licensed under the open source MIT-CMU License） | 已核实（原文） | 现有实现已在用：读图、贴图、输出 |
| numpy | [numpy/numpy](https://github.com/numpy/numpy) | **BSD-3-Clause**（`LICENSE.txt`：Copyright (c) 2005-2026, NumPy Developers ＋ 三条条款） | 已核实（原文） | 现有实现已在用：像素运算、噪声 |
| ffmpeg | [FFmpeg/FFmpeg](https://github.com/FFmpeg/FFmpeg) | **LGPL-2.1-or-later**（核心）；可选部件 GPL-2.0-or-later（`LICENSE.md` 原文） | 已核实（原文） | 现有实现已在用：合成视频。**本仓库只调用本机已装的 ffmpeg 可执行文件，不打包、不改它本身** |
| scikit-image | [scikit-image/scikit-image](https://github.com/scikit-image/scikit-image) | **BSD-3-Clause**（`LICENSE.txt` 是逐文件清单式，Files: * 为 BSD-3-Clause；个别文件另有说明） | 已核实（原文） | 验收：SSIM、连通域、面积 |
| fonttools | [fonttools/fonttools](https://github.com/fonttools/fonttools) | **MIT**（`LICENSE` 标题行） | 已核实（原文） | 字形轮廓、子集化 |
| skia-python | [skia-python/skia-python](https://github.com/skia-python/skia-python) | **BSD-3-Clause**（`LICENSE`，含 Neither the name of 条款） | 已核实（原文） | 高质量 2D 渲染 |
| FastNoiseLite | [Auburn/FastNoiseLite](https://github.com/Auburn/FastNoiseLite) | **MIT**（`LICENSE`） | 已核实（原文） | 确定性噪声（颗粒/毛边/墨迹） |
| librosa | [librosa/librosa](https://github.com/librosa/librosa) | **ISC**（`LICENSE.md` 标题行） | 已核实（原文） | 起音与节拍 |
| opentype.js | [opentypejs/opentype.js](https://github.com/opentypejs/opentype.js) | **MIT**（`LICENSE`） | 已核实（原文） | 网页侧字形路径 |
| vtracer | [visioncortex/vtracer](https://github.com/visioncortex/vtracer) | **MIT**（`LICENSE`） | 已核实（原文） | 位图转矢量 |

> 结论：上表 10 项**全部只要保留版权与许可声明**，没有一项禁止再分发。计算类依赖可用、商用也可用；ffmpeg 的前提是「不打包、只调用本机可执行文件」，这一句不要删。

---

## 二、字体

| 字体 | 仓库 | 许可 | 核实状态 | 角色 |
|---|---|---|---|---|
| Noto Sans SC／Noto Serif SC（**已随包分发**） | [notofonts/noto-cjk](https://github.com/notofonts/noto-cjk) | **SIL OFL 1.1**（`Serif/LICENSE` 原文） | 已核实（原文） | 中文黑体／衬线；文件在包内 `附件/技术/代码库/fonts/`，许可全文 `OFL.txt` 与来源说明 `README.txt` 同目录 |
| 思源黑体 | [adobe-fonts/source-han-sans](https://github.com/adobe-fonts/source-han-sans) | **SIL OFL 1.1**（`LICENSE.txt` 原文，含保留字体名 **Source**） | 已核实（原文） | 中文黑体（标题/说明） |
| 霞鹜文楷 | [lxgw/LxgwWenKai](https://github.com/lxgw/LxgwWenKai) | **OFL-1.1**（`OFL.txt`，带保留字体名） | 已核实（原文） | 中文楷体（衬线/手写角色） |
| 齐伋体 | [LingDong-/qiji-font](https://github.com/LingDong-/qiji-font) | **OFL-1.1**（`LICENSE`，保留字体名 QIJI） | 已核实（原文） | 古籍风格 |
| Urbanist | [coreyhu/Urbanist](https://github.com/coreyhu/Urbanist) | **OFL-1.1**（`OFL.txt`） | 已核实（原文） | 现代主义拉丁无衬线 |

> **现在包里的字体情况（照实）**：中文三个角色（hei／song／yaohei）已指向**包内** `附件/技术/代码库/fonts/` 的 Noto Sans SC v2.004 与 Noto Serif SC v2.003（OFL 1.1），许可全文是同目录 `OFL.txt`。**2026-12-15 起字体随包分发**（原目录 `平面构成设计/fonts/` 保留未动，未改名、未改文件）。
> **拉丁角色仍调系统字体**（arial／times 等裸文件名），2026-12-14 已定**不换字体**：系统字体不随包分发，包内也没有它们的授权文件；换机器时拉丁字形可能变。
> **缺字体时怎么办**：按本包 `附件/技术/技术-位图Python.md` 第 10 节的**质感降级清单**处理——有 OFL 兜底就退回包内 `NotoSansSC-Regular.otf` 并把「兜底」写进报告，连兜底都没有才写「找不到 —— 这一层没画」，**不许静默跳过**。

---

## 三、被引用但不入包（参考来源）

| 来源 | 仓库 | 许可 | 核实状态 | 引用方式与义务 |
|---|---|---|---|---|
| 350 种排版图鉴 | [nevertoday/350-layout-compositions](https://github.com/nevertoday/350-layout-compositions) | **CC BY 4.0**（`README.md` 原文） | 已核实（原文） | 引用其分类法与条目时**必须署名**（作者＋仓库链接）并标改动；本仓库是 MIT 不改变这一点 |
| 赫蹏（中文排版规则） | [sivan/heti](https://github.com/sivan/heti) | **MIT**（`LICENSE`） | 已核实（原文） | 借鉴规则写进语言层；若直接使用其样式文件，按 MIT 保留声明 |
| Typst（排版真值） | [typst/typst](https://github.com/typst/typst) | **Apache-2.0**（`LICENSE`） | 已核实（原文） | 只读规则，不作为依赖；若引用其文件，保留 LICENSE／NOTICE 并标改动 |
| Agent Skills 规范 | [anthropics/skills](https://github.com/anthropics/skills) | **整仓无统一许可**：根目录只有 `THIRD_PARTY_NOTICES.md`，**没有 LICENSE**；README 原句 Many skills in this repo are open source (Apache 2.0)，即**逐个 skill 各自不同** | **未核实（整仓）——仍照实标着** | 只借鉴目录结构与写法；**不要拷贝未标许可的 skill**。卡在哪：要判整仓必须逐个 skill 打开，本轮没做；本包没有拷贝它的任何文件 |
| AGENTS.md 格式 | [agentsmd/agents.md](https://github.com/agentsmd/agents.md) | **MIT**（`LICENSE`） | 已核实（原文） | 借用格式写自己的 AGENTS.md |

---

## 四、明确不纳入（查过、但因许可或用途排除）

| 组件 | 排除理由 | 核实状态 |
|---|---|---|
| [patriciogonzalezvivo/lygia](https://github.com/patriciogonzalezvivo/lygia) | 许可原文：非商用免费，**商用只有 30 天试用** | 未复核（结论是排除，复核也改不了结论） |
| [remotion-dev/remotion](https://github.com/remotion-dev/remotion) | 自有许可：**达到一定规模的营利组织必须买 Company License**；可提及，不可当默认依赖 | 未复核（同上） |
| [Comfy-Org/ComfyUI](https://github.com/Comfy-Org/ComfyUI) | GPL-3.0 | 未复核（同上） |
| [aubio/aubio](https://github.com/aubio/aubio) | GPL-3.0 | 未复核（同上） |
| [CPJKU/madmom](https://github.com/CPJKU/madmom) | **混合许可**：代码 BSD-2-Clause，数据/模型 **CC BY-NC-SA 4.0（不可商用）** | 已核实（原文，`LICENSE`） |
| [skishore/makemeahanzi](https://github.com/skishore/makemeahanzi) | 混合许可（`COPYING` 原文）：dictionary.txt 走 LGPL，graphics.txt 走 Arphic Public License | 已核实（原文） |
| [chanind/hanzi-writer-data](https://github.com/chanind/hanzi-writer-data) | 根目录无 LICENSE，只有 `ARPHICPL.TXT`（Arphic Public License 全文）与 `APL`；上游是 makemeahanzi | 已核实（原文）—— 原件写的「许可未识别」本轮已查清 |

---

## 五、许可兼容性一句话

本仓库 MIT 与上表「运行时依赖」里的 MIT／BSD-3-Clause／ISC／Apache-2.0 全部兼容：分发时**保留各自的版权与许可声明**（本文件加各项目自带的 LICENSE 即可）。字体是 OFL 1.1，可随包分发，前提是**不改名（保留字体名）＋随附 OFL 全文**。
LGPL-2.1 的 ffmpeg 只当外部程序调用（不打包、不改）；GPL-3.0 的两项（ComfyUI、aubio）已排除。

---

## 六、这份入包版与原件差在哪（2026-12-14）

| 项 | 原件 | 入包版 |
|---|---|---|
| 核实状态 | 5 条「未核实」＋ 12 条「已查实（GitHub SPDX）」 | 27 条里 **22 条**打开原文核过，改成「已核实（原文）」并附出处；**排除项 4 条标「未复核」**；**anthropics/skills 整仓照实保留「未核实」** |
| hanzi-writer-data | 许可未识别（null） | 已查清为 **Arphic Public License**（根目录有 `ARPHICPL.TXT`） |
| madmom | 许可未识别（NOASSERTION），未核实 | 已查清为**混合**：代码 BSD-2-Clause／数据与模型 CC BY-NC-SA 4.0（不可商用） |
| 字体段 | 只给下载链接、不随包分发 | 补现状：中文 OFL 字体**随代码库**分发（`平面构成设计/fonts/`＋`OFL.txt`），拉丁角色仍系统字体（已定不换），并写明缺字体走降级清单 |
| 排除项 4 条 | — | 标「未复核」，理由写清（结论是排除，复核改不了结论） |

> 未做的事（照实）：逐条核对的原始证据留在 `阶段5·THIRD_PARTY 核对结果（不随包）`；本文件没有把任何「未核实」改写成「已核实」。

---

## 七、变更记录

| 版本 | 日期 | 改了什么 |
|---|---|---|
| v1.1 | 2026-12-14 | 打包前断链：4 处包外引用（原件位置、阶段 5 核对结果、字体目录 ×2）改成「名称（不随包）」的文字指名；补版本行；指向同目录新增的《第三方来源与不随包清单》。**许可结论与核实状态一字未动**，`anthropics/skills` 仍标「未核实」 |
| v1.0 | 2026-12-14 | 入包版首版（阶段 5）：27 条里 22 条按原文核实、4 条排除项未复核、1 条整仓未核实 |
| v1.2 | 2026-12-15 | 字体段按实况改：Noto Sans SC／Noto Serif SC 的文件现在在**包内** `附件/技术/代码库/fonts/`（许可全文 `OFL.txt` 与来源说明 `README.txt` 同目录），不再是「代码库（不随包）」；原目录 `平面构成设计/fonts/` 保留未动、未改名、未改文件。**许可结论与核实状态一字未动，`anthropics/skills` 仍标「未核实」** |
| v1.3 | 2026-12-15 | 三处阈值状态句按 2026-12-15 两轮分问判读写成现行状态：强调色及格线、强调色上下限＝已得未判负范围与推荐单点、**非合格区间**，仅限深底＝03 蓝点拱门的蓝色圆点与浅底＝图文卡的红色图例色块这两种元素与构图；疏密阈值＝**数字仍空**，只补「规整度」判据；指向 `附件/素材/证据/分问标注结果_2026-12-15.md`（v1.1）。**本页的数值、参数、判据、结论与证据等级一字未改；本页不填任何阈值数字；未新增前置行；代码库未改，未重跑基线** |
