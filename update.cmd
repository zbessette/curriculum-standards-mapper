@echo off
REM Update StandardsMap from a Command Prompt (Windows). The same thing is in the
REM app under Settings -> Software updates; this is here for when it won't start.
setlocal
cd /d "%~dp0"

where uv >nul 2>&1
if errorlevel 1 goto no_uv

uv run python -m app.update_cli %*
echo.
pause
exit /b 0

:no_uv
echo.
echo uv is not installed. Run setup.cmd first.
echo.
pause
exit /b 1
