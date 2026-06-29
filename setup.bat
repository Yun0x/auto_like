@echo off
setlocal
cd /d "%~dp0"

echo [1/4] Preparing virtual environment...
if not exist ".venv\Scripts\activate.bat" (
    call :CREATE_VENV
    if errorlevel 1 (
        echo Failed to create .venv. Please install Python 3.9+ and make sure py or python is in PATH.
        pause
        exit /b 1
    )
)

if not exist ".venv\Scripts\activate.bat" (
    echo Failed to find .venv\Scripts\activate.bat.
    pause
    exit /b 1
)

echo [2/4] Activating virtual environment...
call ".venv\Scripts\activate.bat"
if errorlevel 1 (
    echo Failed to activate virtual environment.
    pause
    exit /b 1
)

echo [3/4] Upgrading pip...
python -m pip install --upgrade pip
if errorlevel 1 (
    echo Failed to upgrade pip.
    pause
    exit /b 1
)

echo [4/4] Installing dependencies...
pip install -r requirements.txt
if errorlevel 1 (
    echo Failed to install dependencies. Please check network and Python environment.
    pause
    exit /b 1
)

echo.
echo Setup complete.
echo Run: run.bat
echo Enter venv: enter_venv.bat
echo Capture templates: capture_templates.bat
pause
exit /b 0

:CREATE_VENV
where py >nul 2>nul
if not errorlevel 1 (
    py -3 -m venv .venv
    if not errorlevel 1 exit /b 0
    echo py -3 failed, trying python -m venv ...
)
python -m venv .venv
exit /b %errorlevel%
