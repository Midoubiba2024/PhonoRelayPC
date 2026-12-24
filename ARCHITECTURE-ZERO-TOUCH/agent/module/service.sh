#!/system/bin/sh
# Relance l'agent au démarrage et surveille le port ADB.
until [ "$(getprop sys.boot_completed)" = "1" ]; do sleep 2; done
sleep 25
[ -f /data/adb/remote_agent/agent.conf ] && \
  cp /data/adb/remote_agent/agent.conf /data/data/com.exemple.agent/files/agent.conf && \
  chown "$(stat -c %u /data/data/com.exemple.agent)" /data/data/com.exemple.agent/files/agent.conf 2>/dev/null
# verrouillage automatique neutralisé, si demandé une fois
if [ -f /data/adb/remote_agent/nolock ]; then
  locksettings set-disabled true >/dev/null 2>&1
  settings put secure lockscreen.disabled 1 >/dev/null 2>&1
  settings put secure lock_screen_lock_after_timeout 0 >/dev/null 2>&1
  settings put system screen_off_timeout 2147483647 >/dev/null 2>&1
  svc power stayon true >/dev/null 2>&1
fi
while true; do
  if ! pidof com.exemple.agent >/dev/null 2>&1; then
    am start-foreground-service -n com.exemple.agent/.AgentService -a com.exemple.agent.START >/dev/null 2>&1
  fi
  if [ "$(getprop init.svc.adbd)" != "running" ]; then setprop ctl.start adbd; fi
  echo remote > /sys/power/wake_lock 2>/dev/null
  sleep 60
done
