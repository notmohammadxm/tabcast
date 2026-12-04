@echo off
setlocal
cd /d "%~dp0server"

set "PYTHON_EXE="
set "PYTHON_ARGS="
where py >nul 2>nul
if not errorlevel 1 (
  py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>nul
  if not errorlevel 1 (
    set "PYTHON_EXE=py"
    set "PYTHON_ARGS=-3"
  )
)

if not defined PYTHON_EXE (
  where python >nul 2>nul
  if not errorlevel 1 (
    python -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>nul
    if not errorlevel 1 set "PYTHON_EXE=python"
  )
)

if not defined PYTHON_EXE (
  echo [TabCast] Python 3.10+ was not found. Trying to install Python 3.12 for this Windows user...
  where winget >nul 2>nul
  if errorlevel 1 (
    echo [TabCast] winget is unavailable. Install Python 3.12 from https://www.python.org/downloads/windows/ and run Start.bat again.
    pause
    exit /b 1
  )
  winget install --id Python.Python.3.12 --exact --scope user --silent --accept-package-agreements --accept-source-agreements
  if errorlevel 1 (
    echo [TabCast] Automatic Python installation failed. Install Python 3.10+ and retry.
    pause
    exit /b 1
  )
  if exist "%LocalAppData%\Programs\Python\Python312\python.exe" set "PYTHON_EXE=%LocalAppData%\Programs\Python\Python312\python.exe"
  if not defined PYTHON_EXE (
    where py >nul 2>nul
    if not errorlevel 1 (
      set "PYTHON_EXE=py"
      set "PYTHON_ARGS=-3"
    )
  )
  if not defined PYTHON_EXE (
    echo [TabCast] Python was installed. Close this window and run Start.bat again so Windows can refresh PATH.
    pause
    exit /b 1
  )
)

call "%PYTHON_EXE%" %PYTHON_ARGS% bootstrap.py %*
set "EXIT_CODE=%ERRORLEVEL%"
if not "%EXIT_CODE%"=="0" pause
exit /b %EXIT_CODE%
