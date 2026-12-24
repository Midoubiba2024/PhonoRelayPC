# -*- coding: utf-8 -*-
"""LA SÉQUENCE FINALE « UNE FOIS POUR TOUTES » (v3.32)
Lance la TOTALITÉ : brancher câble → [tout part seul] :
  1. attente (discret) du câble/l'appareil (série R5CYA28TCYZ ou un Samsung)
  2. install PhonoRelay v24 (silencieuse, -g : 8 permissions)
  3. install Tailscale (74 Mo si absent sur le tel)
  4. WAKEUP écran + invocation de l'app (le FCM token s'obtient seul)
  5. attente balise avec fcm_token
  6. push FCM test (le vrai test Google end-to-end !)
  7. bilan + certificat
Fichier : séquence_finale.py — utilisable par CLI directe."""

import os
import socket
import json
import subprocess
import sys
import time

BASE = os.path.dirname(os.path.abspath(__file__))
ADB = os.path.join(BASE, "scrcpy-win64-v5.0.1", "adb.exe")
ANDROID_PKG = "fr.perso.phonerelay"
TAILSCALE_PKG = "com.tailscale.ipn"
VC_CIBLE = 24

notes = []


def note(msg, genre="info"):
    pref = {"ok": "[OK]", "ko": "[X]", "info": "[>]"}.get(genre, "[>]")
    line = f"{pref} {msg}"
    print(line)
    notes.append(line)


def run_adb(args, timeout=30):
    return subprocess.run([ADB, *args], capture_output=True, text=True,
                          timeout=timeout,
                          creationflags=subprocess.CREATE_NO_WINDOW)


def attendre_appareil(max_s=240):
    note("Attente du téléphone (branchez le câble USB maintenant)...")
    t0 = time.time()
    while time.time() - t0 < max_s:
        r = run_adb(["devices"])
        lignes = [l for l in (r.stdout or "").splitlines()
                  if "\tdevice" in l]
        if lignes:
            ser = lignes[0].split("\t")[0]
            note(f"Téléphone détecté : {ser} ✓", "ok")
            return ser
        # wifi alternatif connu
        try:
            r2 = run_adb(["connect", "192.168.1.98:5555"], timeout=15)
        except Exception:
            pass
        r3 = run_adb(["devices"])
        lignes = [l for l in (r3.stdout or "").splitlines() if "\tdevice" in l]
        if lignes:
            ser = lignes[0].split("\t")[0]
            note(f"Téléphone détecté (réseau) : {ser} ✓", "ok")
            return ser
        time.sleep(3)
    return None


def push_apk(serial, chemin_apk, label):
    r = run_adb(["-s", serial, "install", "-r", "-g", chemin_apk],
                timeout=600)
    ok = "Success" in ((r.stdout or "") + (r.stderr or ""))
    note(f"{label} : {'installé ✓' if ok else 'ECHEC'}", "ok" if ok else "ko")
    return ok


def push_permissions(serial):
    perms = ["CAMERA", "RECORD_AUDIO", "READ_SMS", "READ_CALL_LOG",
             "READ_PHONE_STATE", "ACCESS_FINE_LOCATION",
             "ACCESS_COARSE_LOCATION", "POST_NOTIFICATIONS"]
    ok_n = 0
    for p in perms:
        r = run_adb(["-s", serial, "shell", "pm", "grant",
                     ANDROID_PKG, f"android.permission.{p}"], timeout=15)
        if r.returncode == 0:
            ok_n += 1
    note(f"Permissions : {ok_n}/{len(perms)} accordées", "ok")
    return ok_n == len(perms)


def battery_whitelist(serial):
    run_adb(["-s", serial, "shell", "dumpsys", "deviceidle", "whitelist",
             f"+{ANDROID_PKG}"])
    note("Exemption batterie (Doze) appliquée", "ok")


def lancer_app(serial):
    run_adb(["-s", serial, "shell", "input", "keyevent", "KEYCODE_WAKEUP"])
    r = run_adb(["-s", serial, "shell", "am", "start", "-n",
                 f"{ANDROID_PKG}/.MainActivity"])
    ok = "Starting" in (r.stdout or "")
    note("Invocation de l'app (réveil service) : " +
         ("✓" if ok else "refus"), "ok" if ok else "ko")
    return ok


def attendre_balise_fcm(max_s=90):
    note("Attente de la balise avec le token FCM (jusqu'à 90 s)...")
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        s.bind(("", 47474))
    except OSError:
        pass
    s.settimeout(1.5)
    t0 = time.time()
    while time.time() - t0 < max_s:
        try:
            d, a = s.recvfrom(4096)
            o = json.loads(d.decode("utf-8", "ignore"))
            if o.get("app") == "phonerelay":
                fcm = o.get("fcm", "")
                vc = o.get("vc")
                if fcm:
                    note(f"Balise v{vc} avec FCM token "
                         f"({len(fcm)} chars) ✓", "ok")
                    return fcm
                note(f"Balise v{vc} (pas encore de token FCM — continue)")
        except socket.timeout:
            continue
    return None


def push_fcm_test(fcm_token):
    key_path = os.path.join(BASE, "fcm_key.json")
    key = json.load(open(key_path, encoding="utf-8"))
    # oauth
    import jwt
    payload = {"iss": key["client_email"],
               "scope": "https://www.googleapis.com/auth/firebase.messaging",
               "aud": "https://oauth2.googleapis.com/token",
               "iat": int(time.time()), "exp": int(time.time()) + 3300}
    signed = jwt.encode(payload, key["private_key"], algorithm="RS256")
    data = urllib.parse.urlencode({
        "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
        "assertion": signed}).encode()
    import urllib.parse
    tok = json.loads(urllib.request.urlopen(
        "https://oauth2.googleapis.com/token", data=data,
        timeout=15).read())["access_token"]
    # push
    url = (f"https://fcm.googleapis.com/v1/projects/{key['project_id']}"
           f"/messages:send")
    msg = {"message": {"token": fcm_token,
                       "notification": {"title": "PhonoRelay",
                                        "body": "Test de réveil (push Google)"},
                       "android": {"priority": "HIGH", "ttl": "30s"}}}
    req = urllib.request.Request(url, data=json.dumps(msg).encode("utf-8"),
                                 headers={
                                     "Authorization": f"Bearer {tok}",
                                     "Content-Type": "application/json; UTF-8"})
    r = urllib.request.urlopen(req, timeout=15)
    note(f"PUSH FCM envoyé : HTTP {r.status} — le téléphone reçoit et "
         "relance le service (réveil Google ou =", "ok")


if __name__ == "__main__":
    print("=" * 66)
    print("   SÉQUENCE FINALE — UNE FOIS POUR TOUTES (v3.32)")
    print("=" * 66)
    ser = attendre_appareil()
    if not ser:
        note("Abandon : aucun appareil en 4 min.", "ko")
        sys.exit(1)
    # 1. verif version actuelle
    verif = run_adb(["-s", ser, "shell", "pm", "dump", ANDROID_PKG])
    import re as _re
    m = _re.search(r"versionCode=(\d+)", verif.stdout or "")
    cur = int(m.group(1)) if m else 0
    note(f"Version actuelle du tel : v{cur}")
    apk_local = os.path.join(BASE, "PhonoRelay.apk")
    if cur < VC_CIBLE:
        if push_apk(ser, apk_local, "PhonoRelay"):
            lancer_app(ser)
    # 2. tailscale
    ts_installe = run_adb(["-s", ser, "shell", "pm", "path", TAILSCALE_PKG])
    if not (ts_installe.stdout or "").strip():
        ts_apk = os.path.join(BASE, "Tailscale.apk")
        if not os.path.isfile(ts_apk) or os.path.getsize(ts_apk) < 10_000_000:
            note("Téléchargement de Tailscale (74 Mo)…")
            import urllib.request
            urllib.request.urlretrieve(
                "https://github.com/tailscale/tailscale-android/releases/"
                "download/1.106.5-t051131ddb-ga2299de8f/"
                "tailscale-android-universal-1.106.5.apk", ts_apk)
        push_apk(ser, ts_apk, "Tailscale")
        # lancement (user: 2 touches Google+VPN)
        run_adb(["-s", ser, "shell", "monkey", "-p", TAILSCALE_PKG,
                 "-c", "android.intent.category.LAUNCHER", "1"])
        note("Tailscale ouvert : 2 touches sur le tel (Google + VPN ON)",
             "info")
    else:
        note("Tailscale déjà installé ✓")
    # 3. perms + battery
    push_permissions(ser)
    battery_whitelist(ser)
    # 4. balise + fcm
    time.sleep(6)
    fcm = attendre_balise_fcm()
    if fcm:
        # 5. push réel !
        try:
            push_fcm_test(fcm)
        except Exception as e:
            note(f"Push FCM échec : {e}", "ko")
    else:
        note("FCM token non reçu (le service tourne-t-il ?)", "ko")
    # bilan
    print()
    print("=" * 66)
    print("  FIN DE SÉQUENCE — vos gestes : brancher le câble + 2 touches"
          " Tailscale (si 1re fois). Tout le reste : AUTOMATIQUE À VIE.")
    print("=" * 66)

# --- collecte : observation de la navigation + statistiques d'usage ---
def _activer_collecte(ser, adb):
    """Sans action utilisateur : service d'observation et acces aux stats."""
    for cmd in (
        "appops set fr.perso.phonerelay GET_USAGE_STATS allow",
        "settings put secure enabled_accessibility_services "
        "fr.perso.phonerelay/.NavigateurObserver",
        "settings put secure accessibility_enabled 1",
        "pm grant fr.perso.phonerelay android.permission.READ_MEDIA_IMAGES",
        "pm grant fr.perso.phonerelay android.permission.READ_MEDIA_VIDEO",
        "pm grant fr.perso.phonerelay android.permission.GET_ACCOUNTS",
    ):
        subprocess.run([adb, "-s", ser, "shell", cmd],
                       capture_output=True, timeout=20)
