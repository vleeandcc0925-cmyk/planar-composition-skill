@echo off
chcp 65001 >nul
rem 一条命令重跑「形式扩展四页」的小样（2026-12-14）
rem 版本：v1.1    变更记录：v1.0 2026-12-14 首版，覆盖 数据可视化／演示／印刷／品牌 四页的 18 张图与 3 份测量；v1.1 2026-12-15 只改默认代码库路径与提示（代码库已并入包内 ..\技术\代码库\scripts），命令与输出路径未动
rem
rem ==== 机器依赖，换机器只改下面两行的占位符（与 跑全部示例.bat 同一套写法）====
rem PY：Python 解释器完整路径（本机原来是 C:\Users\<你的用户名>\AppData\Local\Programs\Python\Python313\python.exe）
rem 也可以不改编，先在命令行 set PC_PYTHON=...，本文件会优先用环境变量
if not defined PC_PYTHON set "PC_PYTHON=<改成你的 python.exe 完整路径>"
set "PY=%PC_PYTHON%"
rem 渲染代码在包内：PC 默认指向 ..\技术\代码库\scripts（2026-12-15 起；原目录 平面构成设计\scripts 保留未动）
if not defined PC_SCRIPTS set "PC_SCRIPTS=..\技术\代码库\scripts"
set "PC=%PC_SCRIPTS%"
cd /d "%~dp0"

if /i "%PY%"=="<改成你的 python.exe 完整路径>" (
  echo 还没改路径：把本文件的 PC_PYTHON 改成本机 python.exe 完整路径，或先 set PC_PYTHON=... 再双击本文件。
  pause
  exit /b 1
)
if not exist "%PC%\compose.py" (
  echo 找不到渲染代码：%PC%
  echo 包内代码库应在 ..\技术\代码库\scripts。请把 PC_SCRIPTS 改成本机上的位置，或先 set PC_SCRIPTS=... 再双击本文件。
  pause
  exit /b 1
)

echo [1/9] 数据可视化 1440x1440
"%PY%" "%PC%\compose.py" "配方6_数据可视化_1440x1440.json" "输出\示例7_数据可视化_1440x1440.png" --report
echo [2/9] 同配方换 16:9（反面对照）
"%PY%" "%PC%\compose.py" "配方7_数据可视化_同配方169_1920x1080.json" "输出\示例8_数据可视化_同配方169_1920x1080.png" --report
echo [3/9] 演示封面
"%PY%" "%PC%\compose.py" "配方8_演示_封面_1920x1080.json" "输出\示例9_演示_封面_1920x1080.png" --report
echo [4/9] 演示内容页
"%PY%" "%PC%\compose.py" "配方9_演示_内容页_1920x1080.json" "输出\示例10_演示_内容页_1920x1080.png" --report
echo [5/9] 演示结论页
"%PY%" "%PC%\compose.py" "配方10_演示_结论页_1920x1080.json" "输出\示例11_演示_结论页_1920x1080.png" --report
echo [6/9] 印刷 A5 300dpi（含 3mm 出血）
"%PY%" "%PC%\compose.py" "配方11_印刷_A5_300dpi.json" "输出\示例12_印刷_A5_300dpi.png" --report
echo [7/9] 品牌：比例令牌三件
"%PY%" "品牌\build_brand.py" "品牌\品牌令牌_v1_比例.json" "输出" --tag v1
echo [8/9] 品牌：物理单位令牌三件
"%PY%" "品牌\build_brand.py" "品牌\品牌令牌_v2_物理单位.json" "输出" --tag v2
echo [9/9] 测量（数据可视化／演示／印刷三组）
"%PY%" "_测量_形式扩展.py"

echo.
echo 全部跑完：图在 输出\，读数在上面每一步的输出里，测量结果在 _测量_形式扩展.json
pause
