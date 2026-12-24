# -*- coding: utf-8 -*-
"""
Outil Telephone <-> PC
Acces a distance legitime a VOTRE telephone : camera, micro, son, ecran.
Prerequis unique : le debogage USB active sur le telephone (voir LISEZMOI.txt).
"""

import os
import re
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
SCRCPY_DIR = None
for d in sorted(os.listdir(BASE)):
    if d.startswith("scrcpy-win") and os.path.isdir(os.path.join(BASE, d)):
        SCRCPY_DIR = os.path.join(BASE, d)
if SCRCPY_DIR is None:
    print("Dossier scrcpy introuvable.")
    sys.exit(1)

ADB = os.path.join(SCRCPY_DIR, "adb.exe")
SCRCPY = os.path.join(SCRCPY_DIR, "scrcpy.exe")


def adb(*args, capture=True):
    return subprocess.run([ADB, *args], cwd=SCRCPY_DIR,
                          stdout=subprocess.PIPE if capture else None,
                          stderr=subprocess.STDOUT if capture else None,
                          text=True, encoding="utf-8", errors="replace",
                          creationflags=subprocess.CREATE_NO_WINDOW if capture else 0)


def scrcpy_async(extra_args):
    cmd = [SCRCPY, *extra_args]
    subprocess.Popen(cmd, cwd=SCRCPY_DIR)
    print("\n>>> Fenetre lancee. Fermez-la quand vous voulez.")


def waiter():
    input("\n[Appuyez sur Entree pour revenir au menu]")


def connected_devices():
    r = adb("devices")
    devs = []
    for line in (r.stdout or "").splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 2 and parts[1] == "device":
            devs.append(parts[0])
    return devs


def require_device():
    devs = connected_devices()
    if not devs:
        # tentative de connexion WiFi automatique sur dernier adresse connue
        last = load_last_ip()
        if last:
            print(f"Aucun appareil USB. Tentative WiFi vers {last}...")
            adb("connect", f"{last}:5555")
            devs = connected_devices()
    if not devs:
        print("\n[X] Aucun telephone detecte.")
        print("    - Branchez-le en USB ou passez par le menu 'Connexion WiFi'.")
        print("    - Verifiez que 'Debogage USB' est active et validez la popup sur le tel.")
        return None
    print(f"[OK] Telephone connecte : {devs[0]}")
    return devs[0]


LAST_IP_FILE = os.path.join(BASE, "derniere_ip_wifi.txt")
LAST_REMOTE_FILE = os.path.join(BASE, "derniere_ip_distante.txt")
LAST_REMOTE = [None]


def load_last_ip():
    try:
        with open(LAST_IP_FILE) as f:
            return f.read().strip()
    except OSError:
        return None


def load_last_remote():
    try:
        with open(LAST_REMOTE_FILE) as f:
            LAST_REMOTE[0] = f.read().strip()
            return LAST_REMOTE[0]
    except OSError:
        return None


def save_last_ip(ip):
    with open(LAST_IP_FILE, "w") as f:
        f.write(ip)


def action_ecran_son(dev):
    """Tout l'ecran + le son du telephone sur le PC."""
    scrcpy_async(["--serial", dev, "--audio-output-buffer=50"])
    waiter()


def action_camera_micro(dev, facing="back"):
    """Camera du telephone + micro, affiches sur le PC."""
    args = ["--serial", dev,
            "--video-source=camera",
            f"--camera-facing={facing}",
            "--audio-source=mic",           # capter le MICRO du telephone
            "--stay-awake"]                 # evite que l'ecran s'eteigne pendant l'usage
    scrcpy_async(args)
    waiter()


def action_ecran_invisible(dev):
    """Son + micro du telephone SANS afficher l'image sur le telephone."""
    scrcpy_async(["--serial", dev, "--no-video", "--audio-source=mic"])
    waiter()


def action_tailscale(dev=None):
    """Connexion a distance PAR INTERNET via le VPN Tailscale."""
    phones = []
    try:
        r = subprocess.run(["tailscale", "status"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace",
                           creationflags=subprocess.CREATE_NO_WINDOW)
        for line in (r.stdout or "").splitlines():
            parts = line.split()
            if len(parts) >= 4 and "android" in line.lower():
                phones.append((parts[0], parts[1]))
    except FileNotFoundError:
        print("[X] Tailscale n'est pas installe sur le PC."); waiter(); return
    print("\n--- Appareils Android vus par Tailscale ---")
    for i, (ip, nom) in enumerate(phones, 1):
        print(f"  {i}. {nom}  ({ip})")
    cible = None
    if phones:
        c = input("Numero de l'appareil (Entree = 1) : ").strip()
        if c.isdigit() and 1 <= int(c) <= len(phones):
            cible = phones[int(c) - 1][0]
    if not cible:
        saisie = input("Ou IP Tailscale du telephone (100.x.x.x, vide pour annuler) : ").strip()
        if saisie:
            cible = saisie
    if not cible:
        waiter(); return
    target = cible if ":" in cible else f"{cible}:5555"
    print(f"Connexion a {target} via Internet...")
    adb("connect", target)
    ok = any(d.startswith(cible) for d in connected_devices())
    if ok:
        print(f"\n[OK] Telephone accessible PARTOUT via Internet ({target}).")
        LAST_REMOTE[0] = cible
        with open(LAST_REMOTE_FILE, "w") as f:
            f.write(cible)
        print("     Vous pouvez maintenant utiliser les options 1 a 4.")
    else:
        print("\n[X] Echec. Verifications :")
        print("    1. L'application Tailscale est-elle installee SUR LE TELEPHONE")
        print("       et connectee au MEME compte que le PC ?")
        print("    2. Est-elle ACTIVEE sur le telephone (bouton ON dans l'app) ?")
        print("    3. L'ecoute ADB (port 5555) a ete activee : branchez une fois le tel")
        print("       en USB, choisissez l'option 5, puis reessayez ici.")
        print("       (Apres un redemarrage du telephone, refaire une fois l'option 5.)")
    waiter()


def action_ecran_noir(dev):
    """L'ecran du telephone reste NOIR/sombre mais tout reste accessible."""
    scrcpy_async(["--serial", dev, "--turn-screen-off"])
    waiter()


def get_phone_ip():
    r = adb("shell", "ip", "-f", "inet", "addr", "show", "wlan0")
    m = re.search(r"inet (\d+\.\d+\.\d+\.\d+)", r.stdout or "")
    return m.group(1) if m else None


def action_connecter_wifi(dev=None):
    if dev:
        ip = get_phone_ip()
        if not ip:
            print("[X] Impossible de trouver l'adresse IP du telephone (WiFi desactive ?)")
            waiter(); return
        print(f"Passage en mode reseau pour l'IP {ip}...")
        adb("tcpip", "5555")
        import time; time.sleep(1.5)
        target = f"{ip}:5555"
        adb("connect", target)
    else:
        last = load_last_ip() or ""
        saisie = input(f"Adresse IP du telephone [{last}] : ").strip() or last
        if not saisie:
            print("[X] Aucune IP."); waiter(); return
        target = saisie if ":" in saisie else f"{saisie}:5555"
        adb("connect", target)
    dev = target.split(":")[0]
    save_last_ip(dev)
    r = connected_devices()
    if any(d.startswith(dev) for d in r):
        print(f"\n[OK] Telephone joignable en WiFi ({target}).")
        print("     Vous pouvez maintenant DEBRANCHER le cable USB.")
        print("     Attention : la premiere fois, laissez l'USB brancher quelques secondes")
        print("     pour lancer le serveur, puis branchez le cable seulement si ca coupe.")
    else:
        print("[X] Echec de la connexion WiFi.")
    waiter()


def action_etat():
    devs = connected_devices()
    print("\n--- Etat ---")
    print(f"Appareils connectés : {devs if devs else 'aucun'}")
    last = load_last_ip()
    if last:
        r = adb("connect", f"{last}:5555")
        print(f"Derniere IP WiFi : {last} -> {(r.stdout or '').strip()}")
    waiter()


MENU = """
============================================================
   OUTIL TELEPHONE  ->  PC   (camera / son / ecran)
============================================================
 --- Sur le meme WiFi ---
 1. Ecran + son du telephone          (miroir complet)
 2. CAMERA en direct sur le PC        (avec le MICRO)
 3. Camera AVANT (selfie) + micro
 4. Son + micro SEUL                  (sans image)
 5. Passer le telephone en mode reseau (USB requis, une fois)
 --- Via l'appli PhonoRelay sur le telephone ---
 9. Appli PhonoRelay : camera/micro en direct (auto-detection)
 --- Partout, a distance par Internet ---
 7. Connexion DISTANTE (Tailscale, marche hors de chez vous)
 8. Reconnexion rapide a distance (dernier telephone)
 -----------------------------------------------------------
 6. Etat des connexions
 0. Quitter
------------------------------------------------------------
Astuce : cliquez sur la croix de la fenetre scrcpy pour fermer.
"""


ACTIONS = {
    "1": action_ecran_son,
    "2": lambda dev: action_camera_micro(dev, "back"),
    "3": lambda dev: action_camera_micro(dev, "front"),
    "4": action_ecran_invisible,
}


# ---------- Section PhonoRelay (appli sur le telephone) ----------
FFPLAY_CANDIDATS = [
    os.path.join(BASE, "..", "..", "ffmpeg", "bin", "ffplay.exe"),
    "C:/Users/Dell/tools/ffmpeg/bin/ffplay.exe",
    os.path.join(BASE, "ffmpeg", "bin", "ffplay.exe"),
]


def ffplay_exe():
    for c in FFPLAY_CANDIDATS:
        if os.path.isfile(c):
            return os.path.abspath(c)
    r = subprocess.run(["where", "ffplay"], capture_output=True, text=True,
                       creationflags=subprocess.CREATE_NO_WINDOW)
    out = (r.stdout or "").strip().splitlines()
    return out[0] if out else None


RELAY_MEMO = os.path.join(BASE, "derniere_relay.txt")


def decouvrir_relay(attente=6.0):
    """Ecoute les annonces UDP de l'appli PhonoRelay sur le reseau."""
    import socket, json
    trouve = {}
    print(f"Detection des telephones PhonoRelay ({attente:.0f}s)...")
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("", 47474))
        s.settimeout(1.0)
        import time
        t0 = time.time()
        while time.time() - t0 < attente:
            try:
                data, addr = s.recvfrom(4096)
                o = json.loads(data.decode("utf-8", "ignore"))
                if o.get("app") == "phonerelay":
                    ip_o, tok_o = o.get("ip", addr[0]), o.get("token", "")
                    if ip_o not in trouve:
                        print(f"  [+] Telephone : {ip_o} port {o.get('port')}")
                    trouve[ip_o] = tok_o
            except socket.timeout:
                pass
        s.close()
    except OSError as e:
        print(f"  (ecoute impossible : {e})")
    return trouve


def charger_relay_memo():
    try:
        ip, tok = open(RELAY_MEMO).read().strip().split("|")
        return ip, tok
    except OSError:
        return None, ""


def tester_relay(ip, port, tok, essais=3):
    """Verifie que l'appli repond AVANT d'ouvrir une fenetre de lecture.
    Distingue : serveur eteint / jeton refuse / reseau bloque."""
    import urllib.request, urllib.error, socket, time
    dernier = ""
    for i in range(essais):
        # 1. le port TCP est-il OUVERT ?
        try:
            soc = socket.create_connection((ip, port), timeout=4)
            soc.close()
        except ConnectionRefusedError:
            dernier = ("CONNEXION REFUSEE : le serveur de l'app ne tourne pas.\n"
                       "    -> Ouvrez PhonoRelay sur le telephone et appuyez ACTIVER.")
        except socket.timeout:
            dernier = ("AUCUNE REPONSE (delai depasse) : le telephone a coupe le reseau\n"
                       "    (ecran veille ? Doze ?) ou le WiFi isole les appareils.")
        except OSError as e:
            dernier = f"Reseau injoignable : {e}"
        else:
            # 2. le serveur HTTP repond-il correctement ?
            try:
                r = urllib.request.urlopen(f"http://{ip}:{port}/info?t={tok}", timeout=6)
                return True, r.read().decode("utf-8", "ignore")
            except urllib.error.HTTPError as e:
                if e.code == 403:
                    dernier = ("JETON REFUSE (403) : le jeton utilise ne correspond pas\n"
                               "    a celui affiche sur l'ecran de l'app PhonoRelay.")
                else:
                    dernier = f"Erreur HTTP {e.code}"
            except Exception as e:
                dernier = (f"Le port est ouvert mais le serveur a mal repondu ({e.__class__.__name__}).\n"
                           "    -> Reinstallez la derniere version de l'APK.")
        if i < essais - 1:
            print(f"  (tentative {i+1}/{essais} echouee, nouvelle essai...)")
            time.sleep(2)
    return False, dernier


def lancer_ffplay(fp, args, nom_log):
    """Ouvre ffplay en gardant une trace d'erreur consultable."""
    log = open(os.path.join(BASE, nom_log), "w", encoding="utf-8")
    p = subprocess.Popen([fp, *args], stdout=log, stderr=subprocess.STDOUT)
    return p, log


def verifier_fenetres(procs):
    """Apres 3 s, indique celles qui tournent encore et pourquoi pas les autres."""
    import time
    time.sleep(3)
    ok = True
    for p, log, titre in procs:
        rc = p.poll()
        if rc is None:
            print(f"  [OK] {titre} en cours.")
        else:
            ok = False
            print(f"  [X] {titre} s'est fermee (code {rc}).")
            try:
                lignes = open(log.name, encoding="utf-8", errors="replace").read().strip().splitlines()
                for l in lignes[-5:]:
                    if l.strip(): print("      " + l)
            except OSError:
                pass
    return ok


def action_relay():
    """Lit directement la camera/micro servis par l'appli PhonoRelay."""
    fp = ffplay_exe()
    if not fp:
        print("[X] ffplay (ffmpeg) introuvable pour lire les flux.")
        waiter(); return
    trouves = decouvrir_relay()
    if trouves:
        ips = list(trouves.items())
        if len(ips) == 1:
            ip, tok = ips[0]
        else:
            for i, (ip, _) in enumerate(ips, 1):
                print(f"  {i}. {ip}")
            c = input("Telephone ? (Entree = 1) ").strip()
            ip, tok = ips[int(c) - 1] if c.isdigit() and 1 <= int(c) <= len(ips) else ips[0]
    else:
        print("Aucun telephone detecte sur le reseau (app desactivee ? autre WiFi ?).")
        mip, mtok = charger_relay_memo()
        saisie = input(f"Adresse du telephone [{mip or 'ip:port'}] : ").strip() or (mip or "")
        if not saisie:
            waiter(); return
        ip = saisie.split(":")[0]
        tok = input("Jeton secret (affiche sur l'ecran de l'app) : ").strip() or mtok

    # --- test de connexion AVANT d'ouvrir quoi que ce soit ---
    print(f"\nTest de connexion a {ip}:8888 ...")
    ok, detail = tester_relay(ip, 8888, tok)
    if not ok:
        print(f"[X] {detail}")
        print("    Verifiez : 1) l'app PhonoRelay est ACTIVEE sur le telephone ;")
        print("              2) PC et telephone sur le meme reseau ;")
        print("              3) le jeton saisi (il figure sur l'ecran de l'app).")
        waiter(); return
    print(f"[OK] Telephone joignable : {detail}")
    with open(RELAY_MEMO, "w") as f:
        f.write(f"{ip}|{tok}")

    print("\nQue veut-on voir ? 1=video  2=micro  3=LES DEUX")
    c = input("Choix (Entree = 3) : ").strip() or "3"
    base = f"http://{ip}:8888"
    qs = f"?t={tok}"
    print("\nOuverture des fenetres de lecture (croix ou q pour fermer)...")
    procs = []
    if c in ("1", "3"):
        p, log = lancer_ffplay(fp, [
            "-loglevel", "warning",
            "-f", "mpjpeg",              # flux multipart JPEG servi par l'app
            "-x", "800",
            "-window_title", f"PhonoRelay video {ip}",
            f"{base}/video{qs}"], "log_video.txt")
        procs.append((p, log, "VIDEO"))
    if c in ("2", "3"):
        p, log = lancer_ffplay(fp, [
            "-loglevel", "warning",
            "-f", "s16le", "-ar", "44100", "-ch_layout", "mono",  # PCM 44.1 kHz mono
            "-nodisp",
            "-window_title", f"PhonoRelay micro {ip}",
            f"{base}/audio{qs}"], "log_audio.txt")
        procs.append((p, log, "MICRO"))
    verifier_fenetres(procs)
    print("\nLes fenetres ouvertes continuent de tourner en fond.")
    waiter()


def main():
    while True:
        os.system("")  # active ANSI sous Windows
        print(MENU)
        choix = input("Votre choix : ").strip()
        if choix == "0":
            break
        elif choix == "5":
            usb_devs = connected_devices()
            action_connecter_wifi(dev=usb_devs[0] if usb_devs else None)
        elif choix == "7":
            action_tailscale()
        elif choix == "9":
            action_relay()
        elif choix == "8":
            last = LAST_REMOTE[0] or load_last_remote()
            if not last:
                print("Aucune connexion distante memorisee : faites d'abord l'option 7.")
                waiter()
            else:
                print(f"Reconnexion a {last}:5555 ...")
                adb("connect", f"{last}:5555")
                if any(d.startswith(last) for d in connected_devices()):
                    print("[OK] Connecte a distance.")
                else:
                    print("[X] Telephone injoignable (Tailscale eteint sur le tel ? Redemarre l'option 5 ?)")
                    waiter()
        elif choix == "6":
            action_etat()
        elif choix in ACTIONS:
            dev = require_device()
            if dev:
                ACTIONS[choix](dev)
        else:
            print("Choix invalide.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
