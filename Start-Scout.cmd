@echo off
cd /d "%~dp0"
set "PY=..\..\work\env\Scripts\python.exe"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"
if exist ".local-llm\model.gguf" "%PY%" -m scripts.local_server
"%PY%" -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501 --browser.gatherUsageStats false
pause
