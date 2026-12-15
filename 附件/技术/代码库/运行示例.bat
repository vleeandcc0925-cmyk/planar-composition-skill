@echo off
chcp 65001 >nul
rem 解释器优先级：环境变量 PC_PYTHON > 本机默认路径 > PATH 里的 python
if not defined PC_PYTHON if exist "C:\Users\<你的用户名>\AppData\Local\Programs\Python\Python313\python.exe" set "PC_PYTHON=C:\Users\<你的用户名>\AppData\Local\Programs\Python\Python313\python.exe"
if not defined PC_PYTHON for /f "delims=" %%i in ('where python 2^>nul') do if not defined PC_PYTHON set "PC_PYTHON=%%i"
if not defined PC_PYTHON (
  echo 找不到 python。请先 set PC_PYTHON=你的 python.exe 完整路径，再双击本文件。
  pause
  exit /b 1
)
set PY=%PC_PYTHON%
set S=%~dp0
echo 解释器：%PY%
echo.
echo 1/3 自检
"%PY%" "%S%scripts\selftest.py"
echo.
echo 2/3 出两张静帧（带 --report 6 项）
"%PY%" "%S%scripts\compose.py" "%S%examples\01_树与圆.json" "%S%out\01_树与圆.png" --report
"%PY%" "%S%scripts\compose.py" "%S%examples\02_镜像徽章.json" "%S%out\02_镜像徽章.png" --report
echo.
echo 3/3 出视频（约 6 分钟，请耐心等；出片前先打印 6 项报告）
"%PY%" "%S%scripts\animate.py" "%S%examples\03_蓝点拱门.json" "%S%out\03_蓝点拱门.mp4" --report
echo.
echo 完成，文件在 %S%out
pause
