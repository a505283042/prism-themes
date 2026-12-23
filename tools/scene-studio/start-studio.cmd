@echo off
cd /d "%~dp0"
py -3.13 -c "import PIL, numpy, tkinter" >nul 2>&1
if errorlevel 1 (
    echo Python 3.13 with Pillow, numpy and Tkinter is required.
    echo Run: py -3.13 -m pip install Pillow numpy
    pause
    exit /b 1
)
py -3.13 studio.py
if errorlevel 1 pause
