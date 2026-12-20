@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set "PY=.venv\Scripts\python.exe"
if exist "%PY%" goto launch
set "PY=..\HomeTwin_MCP_20261209\.venv\Scripts\python.exe"
if exist "%PY%" goto launch
set "PY=.venv\Scripts\python.exe"
py -3.12 --version >nul 2>&1
if errorlevel 1 goto offline
echo 本地 MCP 模式首次启动需要安装 Python 依赖。
choice /C YN /M "是否在本目录创建独立环境并安装依赖"
if errorlevel 2 goto offline
py -3.12 -m venv .venv
if errorlevel 1 goto offline
:launch
"%PY%" -c "import numpy, PIL, mcp.server, uvicorn, starlette, httpx2; from mcp.server import MCPServer" >nul 2>&1
if not errorlevel 1 goto serve
"%PY%" -m pip install -r requirements.txt
if errorlevel 1 goto offline
:serve
echo HomeTwin V3.2 本地 MCP 模式  http://127.0.0.1:8785/
echo 演示期间请保持此窗口打开。按 Ctrl+C 可结束服务。
"%PY%" -B -c "import threading,webbrowser,runpy;threading.Timer(3,webbrowser.open,args=('http://127.0.0.1:8785/',)).start();runpy.run_path('app.py',run_name='__main__')"
pause
exit /b
:offline
echo 本地 MCP 模式需要 Python 3.12 和项目依赖。请检查 Python 环境。
pause
