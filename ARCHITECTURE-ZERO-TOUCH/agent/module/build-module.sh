#!/usr/bin/env bash
# Fabrique le zip Magisk à flasher. À lancer après un build Gradle réussi.
set -euo pipefail
cd "$(dirname "$0")"

APK="../app/build/outputs/apk/debug/app-debug.apk"
[ -f "$APK" ] || { echo "APK introuvable : lance d'abord ./gradlew assembleDebug"; exit 1; }

cp "$APK" system/priv-app/RemoteAgent/RemoteAgent.apk
rm -f ../remote_agent.zip

FILES="module.prop customize.sh service.sh system/etc/permissions/privapp-permissions-com.exemple.agent.xml system/priv-app/RemoteAgent/RemoteAgent.apk"

if command -v zip >/dev/null; then
  # shellcheck disable=SC2086
  zip -qr ../remote_agent.zip $FILES
else
  python - "$FILES" <<'PY'
import sys, zipfile
files = sys.argv[1].split()
with zipfile.ZipFile('../remote_agent.zip', 'w', zipfile.ZIP_DEFLATED) as z:
    for f in files:
        z.write(f, f)
PY
fi

echo "module prêt : ../remote_agent.zip"
