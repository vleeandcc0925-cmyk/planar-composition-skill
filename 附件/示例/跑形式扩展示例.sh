#!/usr/bin/env bash
# 与 跑形式扩展示例.bat 等价的 macOS / Linux 版（bash／zsh 通用）。
# 用法：bash 跑形式扩展示例.sh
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
cd "$(dirname "$0")" || exit 1
if [ ! -f "$PC/compose.py" ]; then
  echo "找不到渲染代码：$PC"
  echo "包内代码库应在 ../技术/代码库/scripts。请把 PC_SCRIPTS 改成本机上的位置。"
  exit 1
fi

echo "[1/9] 数据可视化 1440x1440"
"$PY" "$PC/compose.py" "配方6_数据可视化_1440x1440.json" "输出/示例7_数据可视化_1440x1440.png" --report
echo "[2/9] 同配方换 16:9（反面对照）"
"$PY" "$PC/compose.py" "配方7_数据可视化_同配方169_1920x1080.json" "输出/示例8_数据可视化_同配方169_1920x1080.png" --report
echo "[3/9] 演示封面"
"$PY" "$PC/compose.py" "配方8_演示_封面_1920x1080.json" "输出/示例9_演示_封面_1920x1080.png" --report
echo "[4/9] 演示内容页"
"$PY" "$PC/compose.py" "配方9_演示_内容页_1920x1080.json" "输出/示例10_演示_内容页_1920x1080.png" --report
echo "[5/9] 演示结论页"
"$PY" "$PC/compose.py" "配方10_演示_结论页_1920x1080.json" "输出/示例11_演示_结论页_1920x1080.png" --report
echo "[6/9] 印刷 A5 300dpi（含 3mm 出血）"
"$PY" "$PC/compose.py" "配方11_印刷_A5_300dpi.json" "输出/示例12_印刷_A5_300dpi.png" --report
echo "[7/9] 品牌：比例令牌三件"
"$PY" "品牌/build_brand.py" "品牌/品牌令牌_v1_比例.json" "输出" --tag v1
echo "[8/9] 品牌：物理单位令牌三件"
"$PY" "品牌/build_brand.py" "品牌/品牌令牌_v2_物理单位.json" "输出" --tag v2
echo "[9/9] 测量（数据可视化／演示／印刷三组）"
"$PY" "_测量_形式扩展.py"

echo
echo "全部跑完：图在 输出/，读数在上面每一步的输出里，测量结果在 _测量_形式扩展.json"
