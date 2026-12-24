@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

git add -A

git diff --cached --quiet
if not errorlevel 1 (
    echo Rien de nouveau a envoyer.
    goto :fin
)

for /f %%i in ('powershell -NoProfile -Command "Get-Date -Format 'yyyy-MM-dd HH:mm'"') do set HORO=%%i

git commit -m "MAJ auto !HORO!"
if errorlevel 1 goto :fin

git pull --rebase --autostash origin main
if errorlevel 1 (
    echo Erreur au pull --rebase : conflit a resoudre a la main.
    goto :fin
)

git push origin main
if errorlevel 1 (
    echo Echec du push : verifier le jeton.
    goto :fin
)
echo Push termine.

:fin
endlocal
pause