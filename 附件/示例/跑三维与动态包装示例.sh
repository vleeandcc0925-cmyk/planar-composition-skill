#!/usr/bin/env bash
# 与 跑三维与动态包装示例.bat 等价的 macOS / Linux 版（bash／zsh 通用）。
# 用法：bash 跑三维与动态包装示例.sh
# 步骤对照两页正文：第 1–2 步 = 三维（B6）；第 3–5 步 = 动态包装（B8）。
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
if [ -z "$PC_SCRIPTS" ]; then PC_SCRIPTS="../技术/代码库/scripts"; fi
PC="$PC_SCRIPTS"
# ffmpeg：两支脚本按 PC_FFMPEG > 常见安装位置 > PATH 的顺序找，不设也行。
cd "$(dirname "$0")" || exit 1
if [ ! -f "$PC/animate.py" ]; then
  echo "找不到渲染代码：$PC"
  echo "包内代码库应在 ../技术/代码库/scripts。请把 PC_SCRIPTS 改成本机上的位置。"
  exit 1
fi

echo "[1/5] 三维 位图 Python 宿主：渲 5 张（示例19-23）并写 _测量_三维.json"
"$PY" "三维/build_3d.py"
echo "[2/5] 三维 Blender 那 3 张的量（要先在 Blender 里渲出 示例42-44）"
if [ -f "输出/示例42_三维_Blender_体块_1920x1080.png" ] && [ -f "输出/示例43_三维_Blender_去光去材质_1920x1080.png" ] && [ -f "输出/示例44_三维_Blender_镜头横移_1920x1080.png" ]; then
  "$PY" "三维/measure_blender.py"
else
  echo "跳过：缺 输出/示例42-44；Blender 那 3 张要按 形式/形式-三维.md 第 4 节的步骤在 Blender 里跑，本脚本跑不了。"
fi
echo "[3/5] 动态包装：出 24 帧透明序列 + 示例24-28，并写 配方12"
"$PY" "动态包装/build_motion.py"
echo "[4/5] 动态包装：用代码库 animate.py 出 示例45"
"$PY" "$PC/animate.py" "配方12_动态包装_1920x1080.json" "输出/示例45_动态包装_animate链路_2.4秒.mp4" --report
echo "[5/5] 动态包装：量 示例45（帧数、时长、档内是否插值）"
"$PY" "动态包装/measure_animate.py"

echo
echo "全部跑完：图与片在 输出/，透明序列在 输出/动态包装_帧/；读数在这 4 份 json："
echo "  三维/_测量_三维.json、三维/_测量_Blender.json、动态包装/_测量_动态包装.json、动态包装/_测量_animate链路.json"
