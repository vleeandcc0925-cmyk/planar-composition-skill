@echo off
chcp 65001 >nul
rem 一条命令重跑 附件\示例\反例 里的 39 张反例（2026-12-14）
rem ==== 机器依赖两处，换机器只改下面两行（或先 set 环境变量）====
if not defined PC_PYTHON if exist "C:\Users\<你的用户名>\AppData\Local\Programs\Python\Python313\python.exe" set "PC_PYTHON=C:\Users\<你的用户名>\AppData\Local\Programs\Python\Python313\python.exe"
if not defined PC_PYTHON for /f "delims=" %%i in ('where python 2^>nul') do if not defined PC_PYTHON set "PC_PYTHON=%%i"
rem 渲染代码在包内：PC_SCRIPTS 默认指向 ..\..\技术\代码库\scripts
if not defined PC_SCRIPTS set "PC_SCRIPTS=..\..\技术\代码库\scripts"
cd /d "%~dp0"

if not defined PC_PYTHON (
  echo 找不到 python。请先 set PC_PYTHON=你的 python.exe 完整路径，再双击本文件。
  pause
  exit /b 1
)
if not exist "%PC_SCRIPTS%" (
  echo 找不到渲染代码：%PC_SCRIPTS%
  echo 包内代码库应在 ..\..\技术\代码库\scripts。请把 PC_SCRIPTS 改成本机上的位置，或先 set PC_SCRIPTS=... 再双击本文件。
  pause
  exit /b 1
)

set PY=%PC_PYTHON%
echo 解释器：%PY%
echo 渲染代码：%PC_SCRIPTS%
echo.
"%PY%" "拼帧.py"
echo.
echo 完成：39 张反例已在 %~dp0
pause
