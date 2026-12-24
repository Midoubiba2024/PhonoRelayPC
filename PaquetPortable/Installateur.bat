@echo off
setlocal enabledelayedexpansion
title PhonoRelay - Installateur universel
echo.
echo  ==========================================================
echo    PHONORELAY - INSTALLATEUR UNIVERSEL
echo    Portable : aucune trace dans le registre, sans admin,
echo    marche sur n'importe quel reseau (WiFi local).
echo  ==========================================================
echo.

set DEST=%LOCALAPPDATA%\PhonoRelay

echo Installation dans : %DEST%
echo.

rem ---- copie des fichiers ----
if not exist "%DEST%" mkdir "%DEST%"
copy /y "%~dp0PhonoRelayPC.exe"        "%DEST\"  >nul
copy /y "%~dp0PhonoRelay.apk"          "%DEST\"  >nul
copy /y "%~dp0Demarrer.bat"            "%DEST\"  >nul 2>&1
copy /y "%~dp0LISEZMOI.txt"            "%DEST\"  >nul 2>&1
copy /y "%~dp0GUIDE_IPHONE.txt"        "%DEST\"  >nul 2>&1
if exist "%~dp0icone_phonerelay.ico" copy /y "%~dp0icone_phonerelay.ico" "%DEST\" >nul

rem ---- moteur scrcpy (adb + scrcpy, ecran HD) ----
if exist "%~dp0scrcpy-win64-v5.0.1" (
    echo Copie du moteur d'ecran HD ^(scrcpy, ~40 Mo^)...
    robocopy "%~dp0scrcpy-win64-v5.0.1" "%DEST\scrcpy-win64-v5.0.1" /E /NFL /NDL /NJH /NJS >nul
)

rem ---- raccourcis (Bureau + Menu Demarrer) ----
echo Creation des raccourcis...
powershell -NoProfile -Command ^
  "$ws = New-Object -ComObject WScript.Shell;" ^
  "$lnk = $ws.CreateShortcut([Environment]::GetFolderPath('Desktop') + '\PhonoRelay.lnk');" ^
  "$lnk.TargetPath = '%DEST%\Demarrer.bat'; $lnk.IconLocation = '%DEST%\icone_phonerelay.ico'; $lnk.WorkingDirectory='%DEST%'; $lnk.Save();" ^
  "$dm = [Environment]::GetFolderPath('StartMenu') + '\Programs\PhonoRelay';" ^
  "New-Item -ItemType Directory -Force -Path $dm | Out-Null;" ^
  "$l2 = $ws.CreateShortcut($dm + '\PhonoRelay.lnk');" ^
  "$l2.TargetPath = '%DEST%\Demarrer.bat'; $l2.IconLocation='%DEST%\icone_phonerelay.ico'; $l2.Save()"

rem ---- pare-feu : autorise la decouverte et les flux (facultatif) ----
echo Ouverture du pare-feu pour le reseau local...
netsh advfirewall firewall delete rule name="PhonoRelay" >nul 2>&1
netsh advfirewall firewall add rule name="PhonoRelay" dir=in action=allow protocol=TCP localport=8888,8889 profile=any >nul 2>&1
netsh advfirewall firewall add rule name="PhonoRelayUDP" dir=in action=allow protocol=UDP localport=47474 profile=any >nul 2>&1
if %ERRORLEVEL% NEQ 0 echo   (droits admin insuffisants : lancez une fois en droits-admin pour ouvrir le pare-feu)

echo.
echo  ==========================================================
echo    INSTALLATION TERMINEE
echo    - Raccourci "PhonoRelay" sur le Bureau
echo    - Pour desinstaller : Desinstalleur.bat dans %DEST%
echo  ==========================================================
echo.
pause
