@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
    py -3 "%~dp0upload_to_github.py" %*
) else (
    python "%~dp0upload_to_github.py" %*
)
endlocal
