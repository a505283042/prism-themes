@echo off
cd /d "%~dp0"
py -3.13 -c "import PIL, numpy, tkinter" >nul 2>&1
if errorlevel 1 (
    echo Run: py -3.13 -m pip install Pillow numpy
    pause
    exit /b 1
)
py -3.13 animation_gui.py
if errorlevel 1 pause
