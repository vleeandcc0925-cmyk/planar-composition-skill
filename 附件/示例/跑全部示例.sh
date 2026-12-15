#!/usr/bin/env bash
# 与 跑全部示例.bat 等价的 macOS / Linux 版（bash／zsh 通用）。
# 用法：bash 跑全部示例.sh
# 机器依赖两处：Python 与 Chrome。都可以用环境变量指：export PC_PYTHON=... / export PC_CHROME=...
# 解释器优先级：环境变量 PC_PYTHON > PATH 里的 python3 > PATH 里的 python
if [ -z "$PC_PYTHON" ]; then
  if command -v python3 >/dev/null 2>&1; then PC_PYTHON="$(command -v python3)"
  elif command -v python >/dev/null 2>&1; then PC_PYTHON="$(command -v python)"
  else
    echo "找不到 python。请先装 Python 3，或 export PC_PYTHON=你的 python 完整路径。"
    exit 1
  fi
fi
PY="$PC_PYTHON"
# Chrome：环境变量 PC_CHROME > 常见安装位置
if [ -z "$PC_CHROME" ]; then
  for c in "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
           "/usr/bin/google-chrome" "/usr/bin/google-chrome-stable" \
           "/usr/bin/chromium" "/usr/bin/chromium-browser" "/snap/bin/chromium"; do
    if [ -x "$c" ]; then PC_CHROME="$c"; break; fi
  done
fi
if [ -z "$PC_CHROME" ]; then
  echo "找不到 Chrome。请 export PC_CHROME=你的 chrome 可执行文件完整路径。"
  exit 1
fi
CHROME="$PC_CHROME"
# 渲染代码在包内：PC_SCRIPTS 默认指向 ../技术/代码库/scripts
if [ -z "$PC_SCRIPTS" ]; then PC_SCRIPTS="../技术/代码库/scripts"; fi
PC="$PC_SCRIPTS"
cd "$(dirname "$0")" || exit 1
if [ ! -d "$PC" ]; then
  echo "找不到渲染代码：$PC"
  echo "包内代码库应在 ../技术/代码库/scripts。请把 PC_SCRIPTS 改成本机上的位置。"
  exit 1
fi

"$PY" "$PC/compose.py" "配方1_海报_1920x1080.json" "输出/示例1_海报_1920x1080.png" --report
"$PY" "$PC/compose.py" "配方2_短片_1280x720.json" "输出/示例2_短片_t010.png" --t 0.10
"$PY" "$PC/compose.py" "配方2_短片_1280x720.json" "输出/示例2_短片_t019.png" --t 0.19
"$PY" "$PC/compose.py" "配方2_短片_1280x720.json" "输出/示例2_短片_t030.png" --t 0.30
"$PY" "$PC/animate.py" "配方2_短片_1280x720.json" "输出/示例2_短片_3秒.mp4"
"$PY" "$PC/compose.py" "配方4_同配方竖版_1080x1920.json" "输出/示例3_同配方竖版_1080x1920.png" --report
"$PY" "$PC/compose.py" "配方5_同配方方版_1440x1440.json" "输出/示例3_同配方方版_1440x1440.png" --report
"$PY" "$PC/compose.py" "配方3_图文卡_1440x1440.json" "输出/示例5_图文卡_1440x1440.png" --report

# 网页与 SVG 两张靠无头 Chrome 截屏。新版 Chrome 已移除 --headless=old，若报错请改成 --headless=new。
TMP="${TMPDIR:-/tmp}/pc_chrome"
"$CHROME" --headless=old --disable-gpu --no-first-run --user-data-dir="$TMP" --window-size=1440,900 --screenshot="输出/示例4_网页首屏_1440x900.png" "file://$PWD/网页首屏_1440x900.html"
"$CHROME" --headless=old --disable-gpu --no-first-run --user-data-dir="$TMP" --window-size=1440,900 --screenshot="输出/示例6_矢量骨架_1440x900.png" "file://$PWD/矢量_骨架_栅格化.html"

echo "全部示例已重跑，结果在 输出/"
