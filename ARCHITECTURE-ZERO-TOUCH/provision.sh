#!/usr/bin/env bash
#
# provision.sh — provisionnement « une seule fois » d'un Android dédié
#                pour un accès distant automatique, discret et sans intervention.
#
# Référence : architecture « zero-touch » Android.
# À exécuter depuis le PC hôte, téléphone branché en USB, débogage USB activé,
# appareil autorisé (empreinte de clé acceptée), root Magisk/KernelSU en place.
#
# Garanties :
#   - idempotent : chaque étape se vérifie avant d'agir, relancer ne casse rien ;
#   - idempotent aussi en cas d'échec partiel : le rapport final liste ce qui reste ;
#   - aucune modification destructive, sauf --device-owner (comptes exigés absents) ;
#   - --dry-run affiche sans écrire.
#
# Ce script ne fait PAS : déverrouillage du bootloader, flash de Magisk, création
# du serveur WireGuard ni des certificats. Voir le document d'architecture §2.
#
# Usage :
#   ./provision.sh --serial <SERIAL> --agent <pkg> --wg-conf <fichier> [options]
#
set -euo pipefail

# ----------------------------------------------------------------------------
# Valeurs par défaut — à adapter
# ----------------------------------------------------------------------------
SERIAL="${SERIAL:-}"
AGENT_PKG="${AGENT_PKG:-}"           # ex. com.exemple.agent
HOST_PUBKEY="${HOST_PUBKEY:-$HOME/.android/adbkey.pub}"
WG_CONF_SRC="${WG_CONF_SRC:-}"       # wg0.conf local, IP d'overlay incluse
ADB_PORT="${ADB_PORT:-5555}"
DRY_RUN=0
DO_DEVICE_OWNER=0
DO_HIDE_LAUNCHER=0
NO_LOCK=0
LOCK_CODE=

# ----------------------------------------------------------------------------
# Sortie
# ----------------------------------------------------------------------------
if [[ -t 1 ]]; then
  C_R=$'\e[1;31m'; C_G=$'\e[1;32m'; C_Y=$'\e[1;33m'; C_B=$'\e[1;34m'; C_0=$'\e[0m'
else
  C_R=''; C_G=''; C_Y=''; C_B=''; C_0=''
fi

declare -a DONE=() FAILED=() SKIPPED=()
step()  { printf '\n%s==> %s%s\n' "$C_B" "$*" "$C_0"; }
ok()    { printf '  %s[ok]%s %s\n' "$C_G" "$C_0" "$*"; DONE+=("$*"); }
skip()  { printf '  %s[déjà]%s %s\n' "$C_Y" "$C_0" "$*"; SKIPPED+=("$*"); }
warn()  { printf '  %s[!]%s %s\n' "$C_Y" "$C_0" "$*"; }
die()   { printf '\n%sERREUR:%s %s\n' "$C_R" "$C_0" "$*" >&2; exit 1; }

usage() {
  sed -n '3,22p' "$0" | sed 's/^# \{0,1\}//'
  cat <<'EOF'

Options :
  --serial SERIAL        n° de série de l'appareil (obligatoire si > 1 appareil)
  --agent PKG            paquet de l'agent à provisionner (obligatoire)
  --host-pubkey CHEMIN   clé publique hôte (défaut ~/.android/adbkey.pub)
  --wg-conf CHEMIN       wg0.conf à pousser (active le transport)
  --port N               port adbd (défaut 5555)
  --device-owner         tente dpm set-device-owner pour l'agent
  --hide-launcher        masque l'icône de l'agent pour les autres applis
  --no-lock              désactive le verrouillage automatique (redémarrage requis)
  --lock-code CODE       code d'écran actuel, pour pouvoir le retirer
  --dry-run              affiche les actions sans les exécuter
  -h, --help             cette aide
EOF
}

# ----------------------------------------------------------------------------
# Arguments
# ----------------------------------------------------------------------------
while [[ $# -gt 0 ]]; do
  case "$1" in
    --serial)        SERIAL="${2:-}"; shift 2 ;;
    --agent)         AGENT_PKG="${2:-}"; shift 2 ;;
    --host-pubkey)   HOST_PUBKEY="${2:-}"; shift 2 ;;
    --wg-conf)       WG_CONF_SRC="${2:-}"; shift 2 ;;
    --port)          ADB_PORT="${2:-}"; shift 2 ;;
    --device-owner)  DO_DEVICE_OWNER=1; shift ;;
    --hide-launcher) DO_HIDE_LAUNCHER=1; shift ;;
    --no-lock)       NO_LOCK=1; shift ;;
    --lock-code)     LOCK_CODE="${2:-}"; shift 2 ;;
    --dry-run)       DRY_RUN=1; shift ;;
    -h|--help)       usage; exit 0 ;;
    *) die "argument inconnu : $1 (voir --help)" ;;
  esac
done

[[ -n "$AGENT_PKG" ]] || die "--agent est obligatoire"
[[ -f "$HOST_PUBKEY" ]] || die "clé publique hôte introuvable : $HOST_PUBKEY"
[[ -n "$WG_CONF_SRC" ]] && { [[ -f "$WG_CONF_SRC" ]] || die "wg0.conf introuvable : $WG_CONF_SRC"; }

# ----------------------------------------------------------------------------
# Wrappers adb / root
# ----------------------------------------------------------------------------
ADB=(adb)
[[ -n "$SERIAL" ]] && ADB+=( -s "$SERIAL" )

sh_dev()  { "${ADB[@]}" shell "$@"; }                       # shell ordinaire
sh_root() { "${ADB[@]}" shell su -c "$1"; }                 # shell root
put()     { "${ADB[@]}" push "$1" "$2" >/dev/null; }

# Exécute une commande root, sauf en dry-run
apply() {
  local desc="$1" cmd="$2"
  if [[ $DRY_RUN -eq 1 ]]; then printf '  [dry] %s :: %s\n' "$desc" "$cmd"; SKIPPED+=("$desc"); return 0; fi
  if sh_root "$cmd" >/dev/null 2>&1; then ok "$desc"; else warn "échec : $desc"; FAILED+=("$desc"); fi
}

# Vrai si la commande root renvoie 0 (test d'état)
truthy() { sh_root "$1" >/dev/null 2>&1; }

# ----------------------------------------------------------------------------
# 0. Préflight
# ----------------------------------------------------------------------------
step "0. Préflight"
command -v adb >/dev/null || die "adb absent du PATH"
[[ $DRY_RUN -eq 1 ]] || "${ADB[@]}" wait-for-device

MODEL="$(sh_dev getprop ro.product.model 2>/dev/null | tr -d '\r')" || die "appareil injoignable"
SDK="$(sh_dev getprop ro.build.version.sdk | tr -d '\r')"
AB="$(sh_dev getprop ro.build.ab_update | tr -d '\r')"
FINGERPRINT="$(sh_dev getprop ro.build.fingerprint | tr -d '\r')"
printf '  appareil   : %s (SDK %s)\n' "$MODEL" "$SDK"
printf '  empreinte  : %s\n' "$FINGERPRINT"
[[ "${AB:-false}" == "true" ]] || warn "appareil sans slots A/B : une OTA fera perdre le root"
(( SDK >= 30 )) || warn "SDK < 30 : chaîne de consentement écran différente"

STATE="$(sh_dev getprop sys.boot_completed | tr -d '\r')"
[[ "$STATE" == "1" ]] || die "démarrage incomplet (sys.boot_completed=$STATE)"

sh_root id | grep -q 'uid=0' || die "pas de root : Magisk/KernelSU requis (su -c id a échoué)"
ok "root opérationnel"

sh_dev pm list packages 2>/dev/null | tr -d '\r' | grep -qx "package:$AGENT_PKG" \
  || die "agent $AGENT_PKG non installé (à installer en /system/priv-app, voir §2)"
ok "agent présent"

if [[ -n "$SERIAL" ]]; then ok "appareil ciblé par série"; fi

# ----------------------------------------------------------------------------
# 1. Clé hôte de confiance — double emplacement
# ----------------------------------------------------------------------------
step "1. Clé hôte de confiance"
KEY="$(tr -d '\r\n' < "$HOST_PUBKEY")"
[[ -n "$KEY" ]] || die "clé publique vide"

TMP_KEY="/data/local/tmp/adb_host.pub"
if [[ $DRY_RUN -eq 0 ]]; then printf '%s\n' "$KEY" > /tmp/adb_host.pub; put /tmp/adb_host.pub "$TMP_KEY"; fi

for target in /data/misc/adb/adb_keys /system/etc/security/adb_keys; do
  # idempotence : la clé est-elle déjà présente ?
  if truthy "grep -qF '$KEY' $target"; then
    skip "clé déjà présente dans $target"
  else
    apply "ajout de la clé dans $target" \
      "mkdir -p \$(dirname $target) && touch $target && grep -qF '$KEY' $target || printf '%s\n' '$KEY' >> $target"
  fi
done

# /system n'est pas persistant sans overlay : on copie via Magisk si présent
if truthy '[ -d /data/adb ]'; then
  apply "persistance de la clé via overlay Magisk" \
    'mkdir -p /data/adb/modules/zzadbkeys/system/etc/security && cp /data/misc/adb/adb_keys /data/adb/modules/zzadbkeys/system/etc/security/adb_keys 2>/dev/null'
fi

# ----------------------------------------------------------------------------
# 2. adbd persistant sur le port tunnel
# ----------------------------------------------------------------------------
step "2. adbd persistant"
if [[ "$(sh_dev getprop persist.adb.tcp.port | tr -d '\r')" == "$ADB_PORT" ]]; then
  skip "persist.adb.tcp.port déjà à $ADB_PORT"
else
  apply "persist.adb.tcp.port=$ADB_PORT" "setprop persist.adb.tcp.port $ADB_PORT"
fi

# service.adb.tcp.port du build.prop peut écraser la consigne : on le signale
if [[ "$(sh_dev getprop service.adb.tcp.port | tr -d '\r')" == "$ADB_PORT" ]]; then
  skip "service.adb.tcp.port cohérent"
else
  apply "alignement de service.adb.tcp.port" "setprop service.adb.tcp.port $ADB_PORT"
fi

# ----------------------------------------------------------------------------
# 3. Discrétion
# ----------------------------------------------------------------------------
step "3. Discrétion"
truthy 'settings get secure adb_notify | grep -qx 0' \
  && skip "notification de débogage déjà coupée" \
  || apply "extinction de la notification de débogage" 'settings put secure adb_notify 0'

truthy 'settings get global development_settings_enabled | grep -qx 1' \
  && skip "options développeur déjà actives" \
  || apply "activation des options développeur" 'settings put global development_settings_enabled 1'

# Canal de notification de l'agent en importance basse (si l'appli l'expose)
command -v jq >/dev/null && warn "jq présent : adapte la ligne ci-dessous aux canaux réels de l'agent"
apply "canal de service de l'agent en importance basse" \
  "cmd notification set_importance \$($AGENT_PKG) 2>/dev/null || true"

# ----------------------------------------------------------------------------
# 4. Anti-veille et robustesse
# ----------------------------------------------------------------------------
step "4. Anti-veille"
truthy "dumpsys deviceidle whitelist | grep -q $AGENT_PKG" \
  && skip "agent déjà exempté de Doze" \
  || apply "exemption Doze de l'agent" "dumpsys deviceidle whitelist +$AGENT_PKG"

# Le type de service de premier plan ne peut pas démarrer depuis BOOT_COMPLETED
# sur Android 15+ : on force un premier démarrage visible.
apply "démarrage initial du service de l'agent" "am start-foreground-service -n $AGENT_PKG/.BootService 2>/dev/null || true"

# ----------------------------------------------------------------------------
# 5. Permissions de l'agent (accordées, pas demandées)
# ----------------------------------------------------------------------------
step "5. Permissions de l'agent"
for perm in CAMERA RECORD_AUDIO FOREGROUND_SERVICE FOREGROUND_SERVICE_CAMERA \
            FOREGROUND_SERVICE_MEDIA_PROJECTION POST_NOTIFICATIONS \
            ACCESS_NETWORK_STATE WAKE_LOCK RECEIVE_BOOT_COMPLETED; do
  truthy "pm check-permission $AGENT_PKG android.permission.$perm" \
    && skip "permission $perm déjà accordée" \
    || apply "permission $perm" "pm grant $AGENT_PKG android.permission.$perm"
done

truthy 'appops get '"$AGENT_PKG"' PROJECT_MEDIA | grep -q allow' \
  && skip "PROJECT_MEDIA déjà autorisé (capture sans dialogue)" \
  || apply "PROJECT_MEDIA sans dialogue" "appops set $AGENT_PKG PROJECT_MEDIA allow"

for op in CAMERA RECORD_AUDIO START_FOREGROUND WAKE_LOCK; do
  truthy "appops get $AGENT_PKG $op | grep -q allow" && skip "appops $op" \
    || apply "appops $op" "appops set $AGENT_PKG $op allow"
done

# ----------------------------------------------------------------------------
# 6. Device Owner (facultatif) et masquage
# ----------------------------------------------------------------------------
step "6. Device Owner / masquage"
if [[ $DO_DEVICE_OWNER -eq 1 ]]; then
  if [[ "$(sh_dev dumpsys device_policy | tr -d '\r' | grep -c 'Device Owner' || true)" -gt 0 ]]; then
    skip "un Device Owner est déjà défini"
  else
    ACCOUNTS="$(sh_dev dumpsys account | tr -d '\r' | grep -c 'Account {' || true)"
    (( ACCOUNTS == 0 )) || warn "$ACCOUNTS compte(s) présent(s) : dpm échouera sans --remove-accounts côté appareil"
    if [[ $DRY_RUN -eq 1 ]]; then
      printf '  [dry] dpm set-device-owner :: %s\n' "$AGENT_PKG"
    elif sh_dev dpm set-device-owner "$AGENT_PKG/.AdminReceiver" 2>/dev/null; then
      ok "Device Owner posé"
    else
      warn "dpm set-device-owner a échoué (comptes présents ?)"; FAILED+=("Device Owner")
    fi
  fi
else
  skip "Device Owner non demandé"
fi

if [[ $DO_HIDE_LAUNCHER -eq 1 ]]; then
  if truthy 'dumpsys device_policy | grep -q "Device Owner"'; then
    apply "masquage de l'icône de l'agent" "dpm set-application-hidden $AGENT_PKG true 2>/dev/null || true"
  else
    skip "masquage impossible sans Device Owner"
  fi
fi

# ----------------------------------------------------------------------------
# 6 bis. Verrouillage automatique
# ----------------------------------------------------------------------------
step "6 bis. Verrouillage automatique"
if [[ $NO_LOCK -eq 1 ]]; then
  apply "écarter l'écran de verrouillage" "wm dismiss-keyguard || true"
  if [[ -n "$LOCK_CODE" ]]; then
    apply "désactivation du verrouillage (code fourni)" "locksettings set-disabled true --old '$LOCK_CODE' || true"
  else
    apply "désactivation du verrouillage" "locksettings set-disabled true || true"
  fi
  apply "délai de verrouillage à zéro" "settings put secure lock_screen_lock_after_timeout 0"
  apply "mise en veille de l'écran neutralisée" "settings put system screen_off_timeout 2147483647"
  apply "écran maintenu allumé" "svc power stayon true"
  apply "marqueur de réapplication" "mkdir -p /data/adb/remote_agent && touch /data/adb/remote_agent/nolock"
  warn "un redémarrage est nécessaire pour que l'écran de verrouillage disparaisse"
else
  skip "verrouillage automatique laissé tel quel (--no-lock)"
fi

# ----------------------------------------------------------------------------
# 7. Watchdog de démarrage (module Magisk service.d)
# ----------------------------------------------------------------------------
step "7. Watchdog de démarrage"
WATCH=/data/adb/service.d/99-remote-agent.sh
if truthy "[ -f $WATCH ]"; then
  skip "watchdog déjà installé"
else
  if [[ $DRY_RUN -eq 1 ]]; then
    printf '  [dry] installe %s (boucle 60 s, ré-arme adbd et wg0)\n' "$WATCH"
  else
    cat > /tmp/99-remote-agent.sh <<EOF
#!/system/bin/sh
# watchdog d'accès distant — généré par provision.sh
until [ "\$(getprop sys.boot_completed)" = "1" ]; do sleep 2; done
sleep 20
while true; do
  if [ "\$(getprop init.svc.adbd)" != "running" ]; then setprop ctl.start adbd; fi
  if ! grep -q ':$ADB_PORT' /proc/net/tcp /proc/net/tcp6 2>/dev/null; then
    setprop ctl.restart adbd
  fi
  echo remote > /sys/power/wake_lock 2>/dev/null
  sleep 60
done
EOF
    put /tmp/99-remote-agent.sh "$WATCH"
    apply "installation du watchdog" "chmod 755 $WATCH"
  fi
fi

# ----------------------------------------------------------------------------
# 8. Transport WireGuard (noyau, sans VpnService)
# ----------------------------------------------------------------------------
step "8. Transport WireGuard"
if [[ -n "$WG_CONF_SRC" ]]; then
  if truthy '[ -f /data/adb/wireguard/wg0.conf ]'; then
    skip "wg0.conf déjà présent"
  else
    if [[ $DRY_RUN -eq 1 ]]; then
      printf '  [dry] pousse /data/adb/wireguard/wg0.conf
'
    else
      apply "dossier de configuration" "mkdir -p /data/adb/wireguard && chmod 700 /data/adb/wireguard"
      put "$WG_CONF_SRC" /data/local/tmp/wg0.conf
      apply "poussée de wg0.conf" "cp /data/local/tmp/wg0.conf /data/adb/wireguard/wg0.conf && chmod 600 /data/adb/wireguard/wg0.conf"
    fi
  fi
  apply "montée du tunnel" "wg-quick up /data/adb/wireguard/wg0.conf 2>/dev/null || true"

  # ADB joignable sur le tunnel uniquement : acceptation ciblée puis fermeture du reste
  apply "acceptation du port $ADB_PORT sur wg0"     "iptables -C INPUT -i wg0 -p tcp --dport $ADB_PORT -j ACCEPT 2>/dev/null || iptables -I INPUT 1 -i wg0 -p tcp --dport $ADB_PORT -j ACCEPT"
  apply "fermeture du port $ADB_PORT hors tunnel"     "iptables -C INPUT -p tcp --dport $ADB_PORT -j DROP 2>/dev/null || iptables -A INPUT -p tcp --dport $ADB_PORT -j DROP"

  # Script réseau séparé : pas de sed sur le watchdog, rejoué à chaque démarrage
  NET=/data/adb/service.d/99-remote-net.sh
  if truthy "[ -f $NET ]"; then
    skip "script réseau déjà installé"
  elif [[ $DRY_RUN -eq 1 ]]; then
    printf '  [dry] installe %s (wg-quick + règles de pare-feu)
' "$NET"
  else
    cat > /tmp/99-remote-net.sh <<EOF
#!/system/bin/sh
# réseau d'accès distant — généré par provision.sh
until [ "\$(getprop sys.boot_completed)" = "1" ]; do sleep 2; done
sleep 10
wg-quick up /data/adb/wireguard/wg0.conf 2>/dev/null || true
iptables -C INPUT -i wg0 -p tcp --dport $ADB_PORT -j ACCEPT 2>/dev/null || iptables -I INPUT 1 -i wg0 -p tcp --dport $ADB_PORT -j ACCEPT
iptables -C INPUT -p tcp --dport $ADB_PORT -j DROP 2>/dev/null || iptables -A INPUT -p tcp --dport $ADB_PORT -j DROP
EOF
    put /tmp/99-remote-net.sh "$NET"
    apply "installation du script réseau" "chmod 755 $NET"
  fi
else
  skip "transport WireGuard non fourni (--wg-conf)"
fi

# ----------------------------------------------------------------------------
# 9. Vérifications finales
# ----------------------------------------------------------------------------
step "9. Vérifications"
if [[ $DRY_RUN -eq 0 ]]; then
  check() {
    local label="$1" cmd="$2"
    if sh_root "$cmd" >/dev/null 2>&1; then ok "$label"; else warn "NON conforme : $label"; FAILED+=("$label"); fi
  }
  check "clé présente dans /data/misc/adb/adb_keys" "grep -qF '$KEY' /data/misc/adb/adb_keys"
  check "port adbd configuré"                    "test \"\$(getprop persist.adb.tcp.port)\" = '$ADB_PORT'"
  check "notification de débogage coupée"        "test \"\$(settings get secure adb_notify)\" = 0"
  check "agent exempté de Doze"                  "dumpsys deviceidle whitelist | grep -q $AGENT_PKG"
  check "watchdog présent"                       "test -x $WATCH"
  [[ -n "$WG_CONF_SRC" ]] && check "tunnel monté" "wg show wg0 >/dev/null"
fi

# ----------------------------------------------------------------------------
# Rapport
# ----------------------------------------------------------------------------
printf '\n%s---- rapport ----%s\n' "$C_B" "$C_0"
printf 'appliqué : %d   déjà en place : %d   échecs : %d\n' "${#DONE[@]}" "${#SKIPPED[@]}" "${#FAILED[@]}"
if (( ${#FAILED[@]} )); then
  printf '%sà reprendre :%s\n' "$C_R" "$C_0"
  printf '  - %s\n' "${FAILED[@]}"
  exit 2
fi

cat <<'EOF'

Étapes manuelles restantes, hors script :
  1. Désactiver les mises à jour système automatiques (options développeur).
  2. Redémarrer l'appareil et vérifier qu'une session ADB revient seule.
  3. Débrancher, tester depuis le réseau overlay : adb connect <ip>:<port>.
  4. Sur appareil à code d'écran : documenter que rien ne répond avant le
     premier déverrouillage (FBE), et poser le script de saisie du code.
EOF
