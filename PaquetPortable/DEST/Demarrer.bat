@echo off
setlocal enabledelayedexpansion
title PhonoRelay - Controle du telephone
cd /d "%~dp0"

rem ============================================================
rem  AUTO-MISE A JOUR PC : si une nouvelle version de l'exe a ete
rem  deposee (PhonoRelayPC_new.exe + version_pc_new.txt), on l'echange
rem  automatiquement ici, application fermee.
rem ============================================================
if exist "PhonoRelayPC_new.exe" (
    echo Nouvelle version PC detectee : remplacement automatique...
    if exist "PhonoRelayPC_old.exe" del /q "PhonoRelayPC_old.exe" 2>nul
    move /y "PhonoRelayPC.exe" "PhonoRelayPC_old.exe" >nul 2>&1
    move /y "PhonoRelayPC_new.exe" "PhonoRelayPC.exe" >nul 2>&1
    if exist "version_pc_new.txt" move /y "version_pc_new.txt" "version_pc.txt" >nul 2>&1
    echo Remplacement termine.
)

rem Enregistre la version qui tourne (utile au diagnostic)
if exist "PhonoRelayPC.exe" (
    powershell -NoProfile -Command "(Get-Item 'PhonoRelayPC.exe').LastWriteTime.ToString('yyyy-MM-dd HH:mm') > version_pc_running.txt" 2>nul
)

rem Priorite a la version exe autonome
if exist "PhonoRelayPC.exe" (
    start "" "PhonoRelayPC.exe"
    exit /b 0
)

rem Secours : interface python directe
setlocal
set PYEXE=
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set PYEXE=%LOCALAPPDATA%\Programs\Python\Python312\python.exe
if not defined PYEXE if exist "%LOCALAPPDATA%\Python\bin\python.exe" set PYEXE=%LOCALAPPDATA%\Python\bin\python.exe
if not defined PYEXE if exist "%LOCALAPPDATA%\Programs\Python\Python313\python.exe" set PYEXE=%LOCALAPPDATA%\Programs\Python\Python313\python.exe
if not defined PYEXE for /f "delims=" %%i in ('where python 2^>nul') do if not defined PYEXE set PYEXE=%%i
if not defined PYEXE (
    echo Python introuvable : installez-le depuis https://www.python.org/downloads/
    pause
    exit /b 1
)
"%PYEXE%" interface.py
