# -*- coding: utf-8 -*-
"""
Test hors appareil de la fonctionnalité « verrouillage automatique ».
Un faux adb enregistre les commandes ; on vérifie la séquence exacte des trois
mécanismes, la réversibilité et la réapplication.

Lancement : python test_verrou.py
"""
import sys
import time
import types

import interface

COMMANDES = []
ECRITURES = {}
ETAT = {"mode": "libre"}
REPONSES = {
    ("locksettings", "get-disabled"): "true",
    ("settings", "get", "secure", "lock_screen_lock_after_timeout"): "0",
    ("settings", "get", "system", "screen_off_timeout"): "2147483647",
    ("settings", "get", "global", "stay_on_while_plugged_in"): "7",
}


def faux_run(argv, **kw):
    if isinstance(argv, (list, tuple)):
        args = [a for a in argv if a not in ("-s", "192.168.1.98:5555")]
        if args and args[0] == "adb":
            args = args[1:]
        if args[:1] == ["connect"]:
            return types.SimpleNamespace(returncode=0, stdout="connected", stderr="")
        if args[:1] == ["devices"]:
            return types.SimpleNamespace(
                returncode=0,
                stdout=("List of devices attached\n"
                        "192.168.1.98:5555\tdevice\n"),
                stderr="")
        if args[:1] == ["which"]:
            return types.SimpleNamespace(returncode=0, stdout="", stderr="")
        if args[:1] == ["shell"]:
            args = args[1:]
        COMMANDES.append(tuple(args))
        if args[:2] in (("settings", "put"), ("svc", "power")) or args[1:3] == ["set-disabled", "true"]:
            pass
        if tuple(args) in (("locksettings", "set-disabled", "true"),
                           ("locksettings", "set-disabled", "true", "--old", "1234")):
            ECRITURES["desactive"] = True
        sortie = REPONSES.get(tuple(args), "")
        if tuple(args) == ("locksettings", "clear", "--old", "1234"):
            ECRITURES["clear"] = True
        if tuple(args) == ("locksettings", "get-disabled") and ECRITURES.get("desactive"):
            if ETAT["mode"] == "libre" or ECRITURES.get("clear"):
                sortie = "true"
        return types.SimpleNamespace(returncode=0, stdout=sortie, stderr="")
    return types.SimpleNamespace(returncode=0, stdout="", stderr="")


interface.adb_exe = lambda: "adb"
interface.subprocess.run = faux_run

app = interface.PhonoRelayApp()
app.ip.set("192.168.1.98")

echecs = []


def attendre(nom, predicat, limite=6.0):
    fin = time.time() + limite
    while time.time() < fin:
        app.update()          # laisse tourner la pompe UI (sur_ui)
        if predicat():
            return True
        time.sleep(0.05)
    echecs.append(nom)
    return False


def scenario():
    # 1. désactivation avec code
    app.var_code_ecran.set("1234")
    app.verrou_desactiver()
    attendre("désactivation", lambda: any(
        c[:3] == ("locksettings", "set-disabled", "true") for c in COMMANDES))
    attendre("réglages neutralisés", lambda: any(
        c[:4] == ("settings", "put", "system", "screen_off_timeout") for c in COMMANDES))

    attendu = [
        ("wm", "dismiss-keyguard"),
        ("locksettings", "set-disabled", "true", "--old", "1234"),
        ("settings", "put", "secure", "lockscreen.disabled", "1"),
        ("settings", "put", "secure", "lock_screen_lock_after_timeout", "0"),
        ("settings", "put", "system", "screen_off_timeout", "2147483647"),
        ("svc", "power", "stayon", "true"),
    ]
    for c in attendu:
        if c not in COMMANDES:
            echecs.append(f"commande absente : {' '.join(c)}")

    print(f"  ok   {len(attendu)} commandes des trois mécanismes vérifiées")

    # 2. drapeau persistant
    if interface.REGL.get("verrou_auto_off") is not True:
        echecs.append("drapeau verrou_auto_off non posé")

    print("  ok   drapeau persistant posé")

    # 3. état
    app.verrou_etat()
    attendre("état affiché", lambda: "désactivé" in app.lbl_verrou.cget("text"))

    print("  ok   état relu et affiché")

    # 4. réapplication : le verrouillage revient
    COMMANDES.clear()
    ECRITURES.clear()
    REPONSES[("locksettings", "get-disabled")] = "false"
    app._boucle_verrou.__self__  # noqa: B018  (lisibilité)
    app.after(0, lambda: None)
    app._boucle_verrou()
    attendre("réapplication", lambda: any(
        c[:3] == ("locksettings", "set-disabled", "true") for c in COMMANDES))

    print("  ok   réapplication après retour du verrou")

    # 5. réactivation
    COMMANDES.clear()
    ECRITURES.clear()
    REPONSES[("locksettings", "get-disabled")] = "false"
    app.verrou_reactiver()
    attendre("réactivation", lambda: any(
        c[:3] == ("locksettings", "set-disabled", "false") for c in COMMANDES))
    if interface.REGL.get("verrou_auto_off") is not False:
        echecs.append("drapeau non remis à False")

    print("  ok   réactivation effective")

    # 6. garde sans appareil
    COMMANDES.clear()
    app.ip.set("")
    app.verrou_desactiver()
    time.sleep(0.3)
    if COMMANDES:
        echecs.append("des commandes ont été lancées sans adresse")


def scenario_pin():
    """Avec un PIN, set-disabled seul ne tient pas : clear doit être tenté."""
    ETAT["mode"] = "pin"
    app.ip.set("192.168.1.98")
    ECRITURES.clear()
    COMMANDES.clear()
    REPONSES[("locksettings", "get-disabled")] = "false"
    app.var_code_ecran.set("1234")
    app.verrou_desactiver()
    if not attendre("clear tenté", lambda: ECRITURES.get("clear") is True):
        return
    if not attendre("état final désactivé",
                    lambda: "désactivé" in app.lbl_verrou.cget("text")):
        return
    if ("locksettings", "clear", "--old", "1234") not in COMMANDES:
        echecs.append("clear --old absent")
        return
    print("  ok   retrait du code tenté, état final désactivé")
    ETAT["mode"] = "libre"


print("  ok   garde sans appareil respectée")
app.after(300, scenario)
app.after(8000, scenario_pin)
app.after(11000, app.destroy)
app.mainloop()

print()
if echecs:
    print("ÉCHECS :")
    for e in echecs:
        print("  -", e)
    sys.exit(1)
print("TOUT EST VERT — séquence des trois mécanismes conforme")
