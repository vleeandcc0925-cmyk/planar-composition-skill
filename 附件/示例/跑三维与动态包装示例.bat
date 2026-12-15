@echo off
chcp 65001 >nul
rem 一条命令重跑「三维（B6）」与「动态包装（B8）」两页的小样（2026-12-14）
rem 版本：v1.1    变更记录：v1.0 2026-12-14 首版，覆盖三维页 5 张（示例19–23）、动态包装页 5 张 + 2 条片（示例24–28、示例45）、24 帧透明序列，以及 3 份测量 json；v1.1 2026-12-15 只改默认代码库路径与提示（代码库已并入包内 ..\技术\代码库\scripts），命令与输出路径未动
rem
rem 步骤对照两页正文：
rem   第 1–2 步 = 三维（B6）。第 1 步出 5 张图并写 _测量_三维.json；
rem                第 2 步量 Blender 那 3 张（示例42–44）——那 3 张 bat 渲不了，
rem                要按 形式/形式-三维.md 第 4 节的步骤先在 Blender 里跑；没渲就跳过。
rem   第 3–5 步 = 动态包装（B8）。第 3 步出 24 帧透明序列 + 示例24–28 并写 配方12；
rem                第 4 步用代码库 animate.py 出 示例45；第 5 步量 示例45。
rem
rem ==== 机器依赖，换机器只改下面两行的占位符（与 跑全部示例.bat 同一套写法）====
rem PY：Python 解释器完整路径（本机原来是 C:\Users\<你的用户名>\AppData\Local\Programs\Python\Python313\python.exe）
rem 也可以不改编，先在命令行 set PC_PYTHON=...，本文件会优先用环境变量
if not defined PC_PYTHON set "PC_PYTHON=<改成你的 python.exe 完整路径>"
set "PY=%PC_PYTHON%"
rem 渲染代码在包内：PC 默认指向 ..\技术\代码库\scripts（2026-12-15 起；原目录 平面构成设计\scripts 保留未动）
if not defined PC_SCRIPTS set "PC_SCRIPTS=..\技术\代码库\scripts"
set "PC=%PC_SCRIPTS%"
rem ffmpeg：两支脚本会先看 PC_FFMPEG。不设也行，脚本会自己找（本机 winget 那条路径写在脚本里）；
rem 都找不到时会提示「设 PC_FFMPEG 指向 ffmpeg.exe」。注意别指到没有扩展名的 shim。
rem 例：set PC_FFMPEG=C:\...\ffmpeg-8.1.2-full_build\bin\ffmpeg.exe
cd /d "%~dp0"

if /i "%PY%"=="<改成你的 python.exe 完整路径>" (
  echo 还没改路径：把本文件的 PC_PYTHON 改成本机 python.exe 完整路径，或先 set PC_PYTHON=... 再双击本文件。
  pause
  exit /b 1
)
if not exist "%PC%\animate.py" (
  echo 找不到渲染代码：%PC%
  echo 包内代码库应在 ..\技术\代码库\scripts。请把 PC_SCRIPTS 改成本机上的位置，或先 set PC_SCRIPTS=... 再双击本文件。
  pause
  exit /b 1
)

echo [1/5] 三维 位图 Python 宿主：渲 5 张（示例19-23）并写 _测量_三维.json
"%PY%" "三维\build_3d.py"
echo [2/5] 三维 Blender 那 3 张的量（要先在 Blender 里渲出 示例42-44）
if exist "输出\示例42_三维_Blender_体块_1920x1080.png" (
  if exist "输出\示例43_三维_Blender_去光去材质_1920x1080.png" (
    if exist "输出\示例44_三维_Blender_镜头横移_1920x1080.png" (
      "%PY%" "三维\measure_blender.py"
    ) else (
      echo 跳过：缺 输出\示例44_三维_Blender_镜头横移_1920x1080.png
    )
  ) else (
    echo 跳过：缺 输出\示例43_三维_Blender_去光去材质_1920x1080.png
  )
) else (
  echo 跳过：缺 输出\示例42_三维_Blender_体块_1920x1080.png
  echo Blender 那 3 张要按 形式\形式-三维.md 第 4 节的步骤在 Blender 里跑，bat 跑不了。
)
echo [3/5] 动态包装：出 24 帧透明序列 + 示例24-28，并写 配方12
"%PY%" "动态包装\build_motion.py"
echo [4/5] 动态包装：用代码库 animate.py 出 示例45
"%PY%" "%PC%\animate.py" "配方12_动态包装_1920x1080.json" "输出\示例45_动态包装_animate链路_2.4秒.mp4" --report
echo [5/5] 动态包装：量 示例45（帧数、时长、档内是否插值）
"%PY%" "动态包装\measure_animate.py"

echo.
echo 全部跑完：图与片在 输出\，透明序列在 输出\动态包装_帧\；读数在这 4 份 json：三维\_测量_三维.json、三维\_测量_Blender.json、动态包装\_测量_动态包装.json、动态包装\_测量_animate链路.json
pause
