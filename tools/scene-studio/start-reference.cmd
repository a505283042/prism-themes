@echo off
cd /d "%~dp0"
py -3.13 reference.py
if errorlevel 1 pause
