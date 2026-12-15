#!/usr/bin/env bash
# 与 运行示例.bat 等价的 macOS / Linux 版（bash／zsh 通用）。
# 用法：bash 运行示例.sh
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
S="$(cd "$(dirname "$0")" && pwd)"
echo "解释器：$PY"
echo
echo "1/3 自检"
"$PY" "$S/scripts/selftest.py"
echo
echo "2/3 出两张静帧（带 --report 6 项）"
"$PY" "$S/scripts/compose.py" "$S/examples/01_树与圆.json" "$S/out/01_树与圆.png" --report
"$PY" "$S/scripts/compose.py" "$S/examples/02_镜像徽章.json" "$S/out/02_镜像徽章.png" --report
echo
echo "3/3 出视频（约 6 分钟，请耐心等；出片前先打印 6 项报告）"
# 出片需要 ffmpeg：脚本按 PC_FFMPEG > 常见安装位置 > PATH 的顺序找；找不到会报中文提示。
"$PY" "$S/scripts/animate.py" "$S/examples/03_蓝点拱门.json" "$S/out/03_蓝点拱门.mp4" --report
echo
echo "完成，文件在 $S/out"
