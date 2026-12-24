#!/system/bin/sh
# Installation du module : rien à décompresser de particulier, on ajuste les droits.
ui_print "- installation de l'agent en priv-app"
if [ ! -f "$MODPATH/system/priv-app/RemoteAgent/RemoteAgent.apk" ]; then
  abort "! APK absent du module : lance build-module.sh"
fi
set_perm_recursive "$MODPATH" 0 0 0755 0644
set_perm "$MODPATH/system/priv-app/RemoteAgent/RemoteAgent.apk" 0 0 0644
set_perm "$MODPATH/service.sh" 0 0 0755
ui_print "- redémarrage nécessaire pour activer les permissions privilégiées"
