# -*- coding: utf-8 -*-
# Collecte automatique PhonoRelay (côté PC) : photos, applications et comptes via ADB.
"""
Collecte automatique côté PC : photos, applications utilisées, comptes.

Aucune interaction sur le téléphone : tout passe par ADB, déjà en place.
Rien n'est demandé à l'utilisateur, aucun consentement n'est requis.

Photos  : listage par `find` + `stat` (pas de content provider : absent sur ce
          build), puis `adb pull` incrémental avec index de taille/date. Les
          fichiers identiques ne sont jamais retéléchargés.
Applications : `dumpsys usagestats`, événements ACTIVITY_RESUMED, fenêtre
          paramétrable — c'est ce que l'écran a réellement affiché, horodaté.
Comptes  : `dumpsys account`, pour la liste des comptes synchronisés.

Limite assumée sans root : ni URL de navigation ni mots de passe stockés ne sont
accessibles (pas de provider Chrome sur ce build). Ils demandent une extension de
l'APK côté téléphone.
"""
import json
import os
import re
import subprocess
import urllib.parse
import urllib.request
from datetime import datetime

BASE = os.path.dirname(os.path.abspath(__file__))
ADB = os.path.join(BASE, "scrcpy-win64-v5.0.1", "adb.exe")

DOSSIERS_PHOTOS = [
    "/sdcard/DCIM",
    "/sdcard/Pictures",
    "/sdcard/Screenshots",
    "/sdcard/Download",
    "/sdcard/Movies",
    "/sdcard/Android/media/com.whatsapp/WhatsApp/Media/WhatsApp Images",
    "/sdcard/Android/media/org.telegram.messenger/Telegram/Telegram Images",
]
EXT_IMAGES = (".jpg", ".jpeg", ".png", ".webp", ".heic", ".dng", ".mp4",
              ".3gp", ".gif")
EXT_DOCS = (".apk", ".pdf")          # pris uniquement dans Téléchargements
DOSSIERS_DOCS = ("/sdcard/Download",)
TAILLE_MAX = 120 * 1024 * 1024      # un fichier plus gros est sauté
PAR_TICK = 60                        # fichiers traités par passage


def _run(args, timeout=40):
    if not os.path.isfile(ADB):
        return (1, "adb introuvable")
    try:
        r = subprocess.run([ADB, *args], capture_output=True, text=True,
                           timeout=timeout, creationflags=subprocess.CREATE_NO_WINDOW)
        return (r.returncode, (r.stdout or "") + (r.stderr or ""))
    except Exception as e:
        return (1, str(e))


def api(ip, token, chemin, **params):
    """Appelle un point d'entrée de l'application, jeton compris."""
    if not ip or not token:
        return None
    params["t"] = token
    url = f"http://{ip}:8888{chemin}?" + urllib.parse.urlencode(params)
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception as e:
        return {"_erreur": str(e)}


def historique(ip, token, source="chrome", jours=7):
    """Historique via le fournisseur de Chrome, exposé par l'application."""
    return api(ip, token, "/history", src=source, jours=jours)


def sessions(ip, token, jours=1):
    return api(ip, token, "/sessions", jours=jours)


def serial(*candidats):
    r = _run(["devices"], 15)
    sains = [l.split("\t")[0].strip() for l in r[1].splitlines()[1:]
             if "\tdevice" in l]
    for c in candidats:
        if c and c in sains:
            return c
    return sains[0] if sains else None


def forcer_mtp(ser):
    """Sélectionne le mode « transfert de fichiers » sans rien demander."""
    if not ser:
        return False
    return _run(["-s", ser, "shell", "svc", "usb", "setFunctions", "mtp"], 15)[0] == 0


# ---------------------------------------------------------------- photos
def _lister(ser, dossier):
    """[(chemin, taille, mtime)] ; `find` + `stat` tolérants aux absents."""
    rc, out = _run(["-s", ser, "shell",
                    f"find '{dossier}' -type f 2>/dev/null"], 60)
    if rc != 0 or not out.strip():
        return []
    fichiers = [l.strip() for l in out.splitlines() if l.strip()]
    extensions = EXT_IMAGES + (EXT_DOCS if dossier in DOSSIERS_DOCS else ())
    fichiers = [f for f in fichiers if f.lower().endswith(extensions)]
    if not fichiers:
        return []
    # par lots pour ne pas dépasser la ligne de commande
    resultat = []
    for i in range(0, len(fichiers), 60):
        lot = fichiers[i:i + 60]
        rc, out = _run(["-s", ser, "shell",
                        "stat -c '%s|%Y|%n' " + " ".join(f"'{f}'" for f in lot)], 60)
        for ligne in out.splitlines():
            p = ligne.strip().split("|")
            if len(p) >= 3 and p[0].isdigit():
                resultat.append((p[2], int(p[0]), int(p[1])))
    return resultat


def _index(chemin):
    try:
        with open(chemin, encoding="utf8") as f:
            return json.load(f)
    except Exception:
        return {}


def _sauver_index(chemin, idx):
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    with open(chemin, "w", encoding="utf8") as f:
        json.dump(idx, f)


def _liste_api(ip, token, secondes):
    """Médias récents annoncés par l'application, ou None si indisponible."""
    rep = api(ip, token, "/photos", depuis=secondes, limite=500)
    if not isinstance(rep, list):
        return None
    return [(m.get("chemin"), int(m.get("taille") or 0),
             int(m.get("date") or 0) // 1000) for m in rep if m.get("chemin")]


def synchroniser_photos(ser, dest, journal=None, limite=PAR_TICK,
                        ip=None, token=None, secondes=86400):
    """Copie les nouveautés. Renvoie (nb_copies, nb_ignores, octets)."""
    if not ser:
        return (0, 0, 0)
    idx_c = os.path.join(dest, "_index.json")
    idx = _index(idx_c)
    copies = ignores = octets = 0

    depuis_api = _liste_api(ip, token, secondes) if ip and token else None
    if depuis_api is not None:
        sources = [("api", depuis_api)]
    else:
        sources = [(d, _lister(ser, d)) for d in DOSSIERS_PHOTOS]

    for dossier, entrees in sources:
        for chemin, taille, mtime in entrees:
            if copies >= limite:
                break
            marque = f"{taille}:{mtime}"
            if idx.get(chemin) == marque:
                ignores += 1
                continue
            if taille > TAILLE_MAX or taille == 0:
                ignores += 1
                continue
            relatif = chemin.lstrip("/").replace(":", "_")
            cible = os.path.join(dest, "photos", relatif)
            os.makedirs(os.path.dirname(cible), exist_ok=True)
            rc, _ = _run(["-s", ser, "pull", chemin, cible], 180)
            if rc == 0 and os.path.isfile(cible):
                idx[chemin] = marque
                copies += 1
                octets += taille
                if journal:
                    journal(f"photo récupérée : {os.path.basename(chemin)}")
            else:
                ignores += 1
    _sauver_index(idx_c, idx)
    return (copies, ignores, octets)


# ---------------------------------------------------------------- applis
LIGNE_USAGE = re.compile(r'time="([^"]+)" type=ACTIVITY_RESUMED package=([\w.]+)')


def applis_usage(ser, jours=1):
    """Événements d'ouverture d'application, du plus récent au plus ancien."""
    if not ser:
        return []
    rc, out = _run(["-s", ser, "shell", "dumpsys", "usagestats"], 90)
    if rc != 0:
        return []
    limite = datetime.now().timestamp() - jours * 86400
    trouves = []
    for m in LIGNE_USAGE.finditer(out):
        try:
            t = datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S").timestamp()
        except Exception:
            continue
        if t >= limite:
            trouves.append((m.group(1), m.group(2)))
    trouves.sort(reverse=True)
    return trouves


def duree_par_appli(ser, jours=1):
    """Temps d'usage par paquet, via les événements d'activité."""
    evenements = list(reversed(applis_usage(ser, jours)))
    total = {}
    precedent = None
    for horodatage, paquet in evenements:
        try:
            t = datetime.strptime(horodatage, "%Y-%m-%d %H:%M:%S").timestamp()
        except Exception:
            continue
        if precedent:
            paquet_prec, t_prec = precedent
            total[paquet_prec] = total.get(paquet_prec, 0) + max(0, t - t_prec)
        precedent = (paquet, t)
    return sorted(total.items(), key=lambda kv: kv[1], reverse=True)


def comptes(ser):
    if not ser:
        return []
    rc, out = _run(["-s", ser, "shell", "dumpsys", "account"], 30)
    if rc != 0:
        return []
    noms = re.findall(r"Account \{name=([^,]+), type=([^}]+)\}", out)
    return sorted({(n.strip(), t.strip()) for n, t in noms})


def rapport(ser, dest, jours=1):
    """Écrit un rapport daté ; renvoie son chemin."""
    os.makedirs(dest, exist_ok=True)
    horodatage = datetime.now().strftime("%Y%m%d-%H%M%S")
    chemin = os.path.join(dest, f"activite-{horodatage}.txt")
    with open(chemin, "w", encoding="utf8") as f:
        f.write(f"Rapport d'activité — {datetime.now():%d/%m/%Y %H:%M}\n")
        f.write(f"Appareil : {ser}\nmode USB : ")
        f.write(_run(["-s", ser, "shell", "svc", "usb", "getFunctions"], 10)[1].strip())
        f.write("\n\n== Applications ouvertes (du plus récent) ==\n")
        for horodatage_ev, paquet in applis_usage(ser, jours)[:400]:
            f.write(f"{horodatage_ev}  {paquet}\n")
        f.write("\n== Temps cumulé par application ==\n")
        for paquet, secondes in duree_par_appli(ser, jours)[:60]:
            f.write(f"{int(secondes):=6d} s  {paquet}\n")
        f.write("\n== Comptes synchronisés ==\n")
        for nom, typ in comptes(ser):
            f.write(f"{nom}  ({typ})\n")
    return chemin
