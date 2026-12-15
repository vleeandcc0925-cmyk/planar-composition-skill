@echo off
chcp 65001 >nul
rem 一条命令重跑附件\示例 里的全部示例（2026-12-14）
rem ==== 机器依赖两处，换机器只改下面两行的占位符 ====
rem PY：Python 解释器完整路径（本机原来是 C:\Users\<你的用户名>\AppData\Local\Programs\Python\Python313\python.exe）
rem CHROME：Chrome 可执行文件完整路径（本机原来是 C:\Program Files\Google\Chrome\Application\chrome.exe）
rem 也可以不改编，先在命令行 set PC_PYTHON=... 与 set PC_CHROME=...，本文件会优先用这两个环境变量
if not defined PC_PYTHON set "PC_PYTHON=<改成你的 python.exe 完整路径>"
if not defined PC_CHROME set "PC_CHROME=<改成你的 chrome.exe 完整路径>"
set "PY=%PC_PYTHON%"
set "CHROME=%PC_CHROME%"
rem 渲染代码在包内：PC 默认指向 ..\技术\代码库\scripts（2026-12-15 起；原目录 平面构成设计\scripts 保留未动）
rem 2026-12-15 之前默认用相对路径 ..\..\..\平面构成设计\scripts（从 附件\示例 往上三级到项目根）
if not defined PC_SCRIPTS set "PC_SCRIPTS=..\技术\代码库\scripts"
set "PC=%PC_SCRIPTS%"
cd /d "%~dp0"

if /i "%PY%"=="<改成你的 python.exe 完整路径>" (
  echo 还没改路径：把本文件的 PC_PYTHON 改成本机 python.exe 完整路径，或先 set PC_PYTHON=... 再双击本文件。
  pause
  exit /b 1
)
if /i "%CHROME%"=="<改成你的 chrome.exe 完整路径>" (
  echo 还没改路径：把本文件的 PC_CHROME 改成本机 chrome.exe 完整路径，或先 set PC_CHROME=... 再双击本文件。
  pause
  exit /b 1
)
if not exist "%PC%" (
  echo 找不到渲染代码：%PC%
  echo 包内代码库应在 ..\技术\代码库\scripts。请把 PC_SCRIPTS 改成本机上的位置，或先 set PC_SCRIPTS=... 再双击本文件。
  pause
  exit /b 1
)

"%PY%" "%PC%\compose.py" "配方1_海报_1920x1080.json" "输出\示例1_海报_1920x1080.png" --report
"%PY%" "%PC%\compose.py" "配方2_短片_1280x720.json" "输出\示例2_短片_t010.png" --t 0.10
"%PY%" "%PC%\compose.py" "配方2_短片_1280x720.json" "输出\示例2_短片_t019.png" --t 0.19
"%PY%" "%PC%\compose.py" "配方2_短片_1280x720.json" "输出\示例2_短片_t030.png" --t 0.30
"%PY%" "%PC%\animate.py" "配方2_短片_1280x720.json" "输出\示例2_短片_3秒.mp4"
"%PY%" "%PC%\compose.py" "配方4_同配方竖版_1080x1920.json" "输出\示例3_同配方竖版_1080x1920.png" --report
"%PY%" "%PC%\compose.py" "配方5_同配方方版_1440x1440.json" "输出\示例3_同配方方版_1440x1440.png" --report
"%PY%" "%PC%\compose.py" "配方3_图文卡_1440x1440.json" "输出\示例5_图文卡_1440x1440.png" --report

"%CHROME%" --headless=old --disable-gpu --no-first-run --user-data-dir="%TEMP%\pc_chrome" --window-size=1440,900 --screenshot="输出\示例4_网页首屏_1440x900.png" "file:///%CD%\网页首屏_1440x900.html"
"%CHROME%" --headless=old --disable-gpu --no-first-run --user-data-dir="%TEMP%\pc_chrome" --window-size=1440,900 --screenshot="输出\示例6_矢量骨架_1440x900.png" "file:///%CD%\矢量_骨架_栅格化.html"

echo 全部示例已重跑，结果在 输出\
pause
