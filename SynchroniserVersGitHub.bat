@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

REM ============================================================
REM  SynchroniserVersGitHub.bat - version durcie (24/12/2026)
REM  - rejoue un commit local reste en attente apres un echec ;
REM  - detecte une rebase en cours, une branche inattendue ;
REM  - sort les fichiers d'etat et Collecte du suivi Git ;
REM  - pause en double-clic, aucune avec l'argument nopause.
REM  NB : aucune parenthese dans les echo des blocs if (...)
REM ============================================================

set "BRANCH=main"

git rev-parse --is-inside-work-tree >nul 2>&1
if errorlevel 1 (
    echo [ERREUR] Ce dossier n'est pas un depot Git.
    goto :fin
)

for /f %%i in ('git rev-parse --abbrev-ref HEAD') do set "COURANTE=%%i"
if /i not "!COURANTE!"=="%BRANCH%" (
    echo [ERREUR] Branche courante : !COURANTE! - attendu : %BRANCH%.
    goto :fin
)

if exist ".git\rebase-merge" (
    echo [ERREUR] Rebase en cours - conflit non resolu.
    echo          Resoudre, puis : git rebase --continue
    goto :fin
)
if exist ".git\rebase-apply" (
    echo [ERREUR] Rebase en cours - conflit non resolu.
    echo          Resoudre, puis : git rebase --continue
    goto :fin
)

REM --- 1. Indexer, puis sortir les fichiers d'etat du suivi ---
git add -A
for %%f in (attente_usb.txt automatismes.json autopair_etat.json dernier_fcm_token.txt derniere_relay.txt etat_canaux.json maj_auto.txt pairages_wifi.json parefeu_ok.flag reglages.json version_pc.txt erreur_pc.txt log_cam_gui.txt log_mic_gui.txt fcm_key.json) do git rm --cached --ignore-unmatch --quiet "%%f" >nul 2>&1
git rm -r --cached --ignore-unmatch --quiet "Collecte" >nul 2>&1

REM --- 2. Commiter s'il y a du changement ---
git diff --cached --quiet
if errorlevel 1 (
    for /f "delims=" %%i in ('powershell -NoProfile -Command "Get-Date -Format 'yyyy-MM-dd HH:mm'"') do set "HORO=%%i"
    git commit -m "MAJ auto !HORO!" >nul
    if errorlevel 1 (
        echo [ERREUR] Le commit a echoue.
        goto :fin
    )
    echo Commit cree.
)

REM --- 3. Recuperer l'etat du distant ---
git fetch origin %BRANCH%
if errorlevel 1 (
    echo [ERREUR] Impossible de joindre origin : reseau ou jeton.
    goto :fin
)

REM --- 4. Compter les commits locaux non pousses ---
set "AVANCE=0"
git rev-parse --verify --quiet origin/%BRANCH% >nul
if errorlevel 1 (
    set "AVANCE=1"
) else (
    for /f %%i in ('git rev-list --count origin/%BRANCH%..HEAD 2^>nul') do set "AVANCE=%%i"
)
if "!AVANCE!"=="0" (
    echo Rien de nouveau a envoyer.
    goto :fin
)

REM --- 5. Rebaser sur le distant, puis pousser ---
git pull --rebase --autostash origin %BRANCH%
if errorlevel 1 (
    echo [ERREUR] Conflit pendant le pull --rebase.
    echo          Le commit local est conserve : resoudre, puis git rebase --continue, puis relancer ce script.
    goto :fin
)

git push origin %BRANCH%
if errorlevel 1 (
    echo [ERREUR] Echec du push : verifier le jeton ou les droits.
    echo          Le commit local est conserve : relancer ce script apres correction.
    goto :fin
)

echo Push termine : !AVANCE! commit(s) envoye(s) sur %BRANCH%.

:fin
endlocal
if /i not "%~1"=="nopause" pause