@echo off
title Desinstalleur PhonoRelay
set DEST=%LOCALAPPDATA%\PhonoRelay
taskkill /f /im PhonoRelayPC.exe >nul 2>&1
timeout /t 1 /n >nul
rd /s /q "%DEST%" 2>nul
del "%USERPROFILE%\Desktop\PhonoRelay.lnk" 2>nul
rd /s /q "%APPDATA%\Microsoft\Windows\Start Menu\Programs\PhonoRelay" 2>nul
netsh advfirewall firewall delete rule name="PhonoRelay" >nul 2>&1
netsh advfirewall firewall delete rule name="PhonoRelayUDP" >nul 2>&1
echo PhonoRelay desinstalle proprement (fichiers, raccourcis, pare-feu).
echo Note : les photos et fichiers Envois_iPhone de %DEST% ont ete supprimes.
pause
