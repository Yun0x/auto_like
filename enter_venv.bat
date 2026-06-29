@echo off
cd /d "%~dp0"

if not exist ".venv\Scripts\activate.bat" (
    echo Virtual environment not found. Please run setup.bat first.
    pause
    exit /b 1
)

call ".venv\Scripts\activate.bat"
echo Virtual environment activated.
echo Current directory: %cd%

if not "%~1"=="" (
    %*
    exit /b %errorlevel%
)

cmd /k
