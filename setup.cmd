@echo off
REM One-time setup for StandardsMap (Windows). Double-click it, or run it from
REM a Command Prompt in this folder.
REM
REM This script only finds uv and hands over to app\setup_cli.py -- the same code
REM ./setup runs on macOS, so the two can't drift apart.
REM
REM Safety: this never downloads-and-executes an installer for you. Anything that
REM needs installing is printed as an exact command for you to run yourself.
REM
REM Note for editors: goto labels, not parenthesised if-blocks. cmd.exe parses a
REM whole block at once, and a stray quote or bracket inside one breaks silently.
setlocal
cd /d "%~dp0"

where uv >nul 2>&1
if errorlevel 1 goto no_uv

echo.
echo Installing Python dependencies...
uv sync --quiet
if errorlevel 1 goto sync_failed

uv run python -m app.setup_cli %*
echo.
pause
exit /b 0

:no_uv
echo.
echo uv is not installed. It manages Python for this app.
echo.
echo Install it by running this, then run setup.cmd again:
echo.
echo     winget install --id=astral-sh.uv -e
echo.
echo If winget isn't available, other ways to install uv are listed at
echo https://docs.astral.sh/uv/getting-started/installation/
echo.
pause
exit /b 1

:sync_failed
echo.
echo Installing dependencies failed. The messages above say why.
echo.
pause
exit /b 1
