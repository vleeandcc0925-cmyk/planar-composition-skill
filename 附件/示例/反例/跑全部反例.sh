#!/usr/bin/env bash
# 与 跑全部反例.bat 等价的 macOS / Linux 版（bash／zsh 通用）。
# 用法：bash 跑全部反例.sh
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
# 渲染代码在包内：PC_SCRIPTS 默认指向 ../../技术/代码库/scripts
if [ -z "$PC_SCRIPTS" ]; then PC_SCRIPTS="../../技术/代码库/scripts"; fi
cd "$(dirname "$0")" || exit 1
if [ ! -d "$PC_SCRIPTS" ]; then
  echo "找不到渲染代码：$PC_SCRIPTS"
  echo "包内代码库应在 ../../技术/代码库/scripts。请把 PC_SCRIPTS 改成本机上的位置。"
  exit 1
fi

echo "解释器：$PY"
echo "渲染代码：$PC_SCRIPTS"
echo
"$PY" "拼帧.py"
echo
echo "完成：39 张反例已在 $(pwd)"
