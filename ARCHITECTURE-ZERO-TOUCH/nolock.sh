#!/usr/bin/env bash
#
# nolock.sh — désactive le verrouillage automatique d'un Android, depuis le PC.
#
# Idempotent et réversible. À lancer une fois par USB, puis à laisser en place :
# le module Magisk de l'agent réapplique au démarrage. Repli sans agent.
#
#   ./nolock.sh                 désactive (code demandé s'il y en a un)
#   ./nolock.sh --on            réactive
#   ./nolock.sh --status        état courant
#   ./nolock.sh --old 1234      fournit le code actuel sans invite
#
set -euo pipefail
ADB=(adb)
[[ -n "${SERIAL:-}" ]] && ADB+=(-s "$SERIAL")
r() { "${ADB[@]}" shell su -c "$1"; }

case "${1:-off}" in
  --status|status)
    printf 'verrouillage désactivé : %s\n' "$(r 'locksettings get-disabled' | tr -d '\r')"
    printf 'délai avant verrou     : %s\n' "$(r 'settings get secure lock_screen_lock_after_timeout' | tr -d '\r')"
    printf 'mise en veille écran   : %s\n' "$(r 'settings get system screen_off_timeout' | tr -d '\r')"
    exit 0 ;;
  --on|on)
    r 'locksettings set-disabled false'
    r 'settings put secure lockscreen.disabled 0'
    r 'settings put secure lock_screen_lock_after_timeout 5000'
    r 'settings put system screen_off_timeout 60000'
    r 'svc power stayon usb'
    echo "verrouillage réactivé"; exit 0 ;;
esac

OLD="${2:-}"
[[ "${1:-}" == "--old" ]] && OLD="${2:-}"

r id | grep -q uid=0 || { echo "root requis"; exit 1; }

# 1. écarter un écran de verrouillage déjà affiché
r 'wm dismiss-keyguard' || true

# 2. désactiver le verrouillage (retirer un code éventuel d'abord)
if [ -n "$OLD" ]; then
  r "locksettings set-disabled true --old '$OLD'" || true
else
  r 'locksettings set-disabled true' || true
fi

# 3. neutraliser les délais et la mise en veille
r 'settings put secure lockscreen.disabled 1'
r 'settings put secure lock_screen_lock_after_timeout 0'
r 'settings put system screen_off_timeout 2147483647'
r 'svc power stayon true'

# 4. mémoriser pour le module (réapplication au démarrage)
r 'mkdir -p /data/adb/remote_agent && touch /data/adb/remote_agent/nolock'

echo "verrouillage désactivé."
echo "Un redémarrage est nécessaire pour que l'écran de verrouillage disparaisse"
echo "vraiment : il n'est relu qu'à sa recréation. Sans code, ADB redevient aussi"
echo "joignable avant tout déverrouillage (plus de chiffrement par identifiant)."
