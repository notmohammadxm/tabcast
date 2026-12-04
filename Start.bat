@echo off
setlocal
cd /d "%~dp0server"
where py >nul 2>nul
if not errorlevel 1 goto use_py
where python >nul 2>nul
if not errorlevel 1 goto use_python
echo [TabCast] Python 3.10+ was not found. Install Python and enable Add Python to PATH.
pause
exit /b 1

:use_py
py -3 bootstrap.py
set "EXIT_CODE=%ERRORLEVEL%"
if not "%EXIT_CODE%"=="0" pause
exit /b %EXIT_CODE%

:use_python
python bootstrap.py
set "EXIT_CODE=%ERRORLEVEL%"
if not "%EXIT_CODE%"=="0" pause
exit /b %EXIT_CODE%
