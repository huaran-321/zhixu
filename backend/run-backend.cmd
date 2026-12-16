@echo off
rem ZhiXu backend dev console: live logs + auto reload on code changes.
chcp 65001 >nul
title ZhiXu Backend - http://127.0.0.1:8000
cd /d "%~dp0"
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
".venv\Scripts\python.exe" -m uvicorn app.main:app --reload --port 8000
echo.
echo Backend stopped. Press any key to close.
pause >nul
