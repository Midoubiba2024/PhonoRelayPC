#!/usr/bin/env bash
#
# deploy.sh — met l'agent sur un téléphone branché, en vue d'un essai réel.
#
# Deux modes :
#   ./deploy.sh            installation simple (APK normal), pour un premier essai
#   ./deploy.sh --mod      installation en /system/priv-app par module Magisk
#                          (permissions privilégiées, nécessite un redémarrage)
#
# Prérequis : appareil autorisé en USB, débogage activé, root pour le mode --mod
# et pour les commandes d'entrée. Un relais joignable et sa PKI sont nécessaires.
#
set -euo pipefail

PKG=com.exemple.agent
APK=app/build/outputs/apk/debug/app-debug.apk
MODZIP=remote_agent.zip
RELAY="${RELAY:-wss://relais.exemple.tld/agent}"
PKI="${PKI:-../relay/pki}"
SERIAL="${SERIAL:-}"
MODE=simple
[[ "${1:-}" == "--mod" ]] && MODE=mod

ADB=(adb)
[[ -n "$SERIAL" ]] && ADB+=(-s "$SERIAL")

sh_dev() { "${ADB[@]}" shell "$@"; }
root()   { "${ADB[@]}" shell su -c "$1"; }
say()    { printf '\n== %s\n' "$*"; }
die()    { printf 'ERREUR : %s\n' "$*" >&2; exit 1; }

say "contrôles"
"${ADB[@]}" wait-for-device
[[ "$(sh_dev getprop sys.boot_completed | tr -d '\r')" == "1" ]] || die "appareil non démarré"
MODEL="$(sh_dev getprop ro.product.model | tr -d '\r')"
say "appareil : $MODEL"
[[ -f "$APK" ]] || die "APK absent, lance d'abord ./gradlew assembleDebug"
[[ -f "$PKI/agent_dev1/client.p12" ]] || die "PKI absente, lance relay/gen-pki.sh"

if [[ $MODE == mod ]]; then
  say "mode module (priv-app)"
  root "id" | grep -q uid=0 || die "root requis en mode --mod"
  [[ -f "$MODZIP" ]] || die "module absent : lance agent/module/build-module.sh"
  "${ADB[@]}" push "$MODZIP" /data/local/tmp/remote_agent.zip >/dev/null
  root "magisk --install-module /data/local/tmp/remote_agent.zip" || die "installation du module refusée"
  say "redémarrage nécessaire pour activer les permissions privilégiées"
  echo "puis : ./deploy.sh --mod apprès-redemarrage pour la configuration"
else
  say "installation de l'APK"
  "${ADB[@]}" install -r -g "$APK" >/dev/null || die "installation refusée (INSTALL_FAILED_USER_RESTRICTED sur MIUI ?)"
fi

say "configuration"
TMP=/data/local/tmp/agent_pack
root "mkdir -p $TMP"
printf 'url=%s\n' "$RELAY" > /tmp/agent.conf
"${ADB[@]}" push /tmp/agent.conf "$TMP/agent.conf" >/dev/null
"${ADB[@]}" push "$PKI/agent_dev1/client.p12" "$TMP/client.p12" >/dev/null
"${ADB[@]}" push "$PKI/ca.pem" "$TMP/ca.pem" >/dev/null

root "mkdir -p /data/data/$PKG/files/tls && \
      cp $TMP/agent.conf /data/data/$PKG/files/agent.conf && \
      cp $TMP/client.p12 /data/data/$PKG/files/tls/client.p12 && \
      cp $TMP/ca.pem /data/data/$PKG/files/tls/ca.pem && \
      chown -R \$(stat -c %u /data/data/$PKG):\$(stat -c %g /data/data/$PKG) /data/data/$PKG/files && \
      chmod 600 /data/data/$PKG/files/tls/*"
ok_conf=1

say "permissions et silence"
root "appops set $PKG PROJECT_MEDIA allow" || echo "  (appops PROJECT_MEDIA refusé : consentement manuel nécessaire)"
root "dumpsys deviceidle whitelist +$PKG" || true
root "settings put secure adb_notify 0" || true
for p in CAMERA RECORD_AUDIO POST_NOTIFICATIONS; do
  root "pm grant $PKG android.permission.$p" || true
done

say "démarrage"
root "am start-foreground-service -n $PKG/.AgentService -a $PKG.START" || die "démarrage refusé"
sleep 3
"${ADB[@]}" logcat -d -s agent:* | tail -25

cat <<EOF

Terminé. Vérifie côté relais : l'appareil doit apparaître en ligne.
En cas de silence, regarde : adb logcat -s agent AndroidRuntime
Consentement de capture s'il n'est pas silencieux : ouvrir l'application une fois.
EOF
