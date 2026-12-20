@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -m fear_greed_agent.main %*
) else (
    python -m fear_greed_agent.main %*
)
exit /b %ERRORLEVEL%
