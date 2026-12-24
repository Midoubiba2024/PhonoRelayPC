@echo off
title Outil Telephone -> PC (console)
cd /d "%~dp0"
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" ("%LOCALAPPDATA%\Programs\Python\Python312\python.exe" menu.py & pause & exit /b)
py menu.py
pause
