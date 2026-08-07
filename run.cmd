@echo off
REM Start StandardsMap and open it in your browser (Windows). Double-click it, or
REM run it from a Command Prompt in this folder.
REM
REM Leave this window open while you use the app; press Ctrl-C to stop.
REM The server loop, the browser launch and the restart-after-update all live in
REM app\launcher.py, shared with macOS.
setlocal
cd /d "%~dp0"

where uv >nul 2>&1
if errorlevel 1 goto no_uv

uv run python -m app.launcher %*
if errorlevel 1 goto crashed
exit /b 0

:no_uv
echo.
echo uv is not installed, so StandardsMap can't start.
echo Run setup.cmd first -- it will tell you what to install.
echo.
pause
exit /b 1

:crashed
echo.
echo StandardsMap stopped unexpectedly. The messages above say why.
echo.
echo If it says the address is already in use, StandardsMap is probably already
echo running -- look for it at http://localhost:8000 before starting another.
echo.
pause
exit /b 1
