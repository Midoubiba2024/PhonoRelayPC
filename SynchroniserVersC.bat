@echo off
setlocal
title PhonoRelay - Synchronisateur C: vers E: (ancien nom conserve)
rem ============================================================================
rem  SYNCHRONISATION DU MIROIR (base = C:, miroir = E:)
rem  Ancien nom conserve : le sens a ete inverse le 21/12/2026.
rem  Base de travail (verite) : C:\Users\Dell\Workspace\test\OutilTelephone
rem  Miroir de secours         : E:\DEV\OutilTelephone
rem  Robocopy /MIR copie les nouveautes et RETIRE les fichiers disparus
rem  (miroir fidele). Le drapeau /XD evite les caches inutiles.
rem ============================================================================

set SRC=C:\Users\Dell\Workspace\test\OutilTelephone
set DST=E:\DEV\OutilTelephone
set LOG=%SRC%\historique_sync.log

echo ============================================================================
echo   SYNCHRONISATION PHONORELAY  (%date% %time%)
echo   De   : %SRC%
echo   Vers : %DST%   (l'original est remplace a l'identique)
echo ============================================================================

if not exist "%SRC%\PhonoRelayPC.exe" (
    echo [X] Source introuvable ou incomplete : %SRC%
    pause
    exit /b 1
)

rem --- sauvegarde de l'exe courant avant remplacement (ceinture + bretelles) ---
if exist "%DST%\PhonoRelayPC.exe" (
    if not exist "%DST%\_precedent" mkdir "%DST%\_precedent"
    copy /y "%DST%\PhonoRelayPC.exe" "%DST%\_precedent\PhonoRelayPC.exe" >nul
)

robocopy "%SRC%" "%DST%" /MIR /R:2 /W:3 /XD __pycache__ _precedent /XF *.log /NFL /NDL /NJH /NP >> "%LOG%"

if %ERRORLEVEL% GEQ 8 (
    echo [X] Erreur de copie ^(code %ERRORLEVEL%^) - details dans %LOG%
) else (
    echo [OK] Miroir effectue : %DST% est identique a %SRC%
    echo [OK] L'ancien exe a ete conserve dans %DST%\_precedent\
    echo %date% %time% : synchronisation OK >> "%LOG%"
)
pause
