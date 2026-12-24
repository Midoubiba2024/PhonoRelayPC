# -*- coding: utf-8 -*-
"""SYSTEME DE VERIFICATION AUTOMATIQUE DE VERSION (v4.0 checks)
Apres CHAQUE compilation/mise-a-jour :
  1. check_versions.py  -> source vs exe vs C: vs PaquetPortable
  2. integre a l'app : la FENETRE affiche sa version issue de l'execompile
     (impossible desormais d'etre desynchrone)
  3. CLI: python verifier.py [version_attendue]"""

import os
import re
import subprocess
import sys
import time

BASE = os.path.dirname(os.path.abspath(__file__))
INTERF = os.path.join(BASE, "interface.py")
if os.path.abspath(BASE).upper().startswith("C:"):
    _MIROIR = ("miroir E:", "E:/DEV/OutilTelephone/PhonoRelayPC.exe")
else:
    _MIROIR = ("miroir C:", "C:/Users/Dell/Workspace/test/OutilTelephone/PhonoRelayPC.exe")
CIBLES = [
    ("base (ce dossier)", os.path.join(BASE, "PhonoRelayPC.exe")),
    ("PaquetPortable", os.path.join(BASE, "PaquetPortable", "PhonoRelayPC.exe")),
    _MIROIR,
]


def version_source():
    try:
        with open(INTERF, encoding="utf-8") as f:
            return re.search(r'VERSION_APP\s*=\s*"([^"]+)"', f.read()).group(1)
    except Exception as e:
        return f"?? ({e})"


def titre_exe(chemin, attente=7):
    """Lance l'exe, lit son vrai titre (version effective), le referme."""
    ps = f"""
Start-Process '{chemin}' | Out-Null
Start-Sleep {attente}
$p = Get-Process PhonoRelayPC | Where-Object {{ $_.MainWindowHandle -ne 0 }} | Select-Object -First 1
if ($p) {{ $p.MainWindowTitle; Get-Process PhonoRelayPC | Stop-Process -Force }}
else {{ 'FENETRE ABSENTE'; Get-Process PhonoRelayPC | Stop-Process -Force -EA SilentlyContinue }}
"""
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                       capture_output=True, timeout=attente + 40,
                       creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        sortie = r.stdout.decode("utf-8", "ignore")
    except AttributeError:
        sortie = ""
    return sortie.strip()


def empreinte(chemin):
    try:
        import hashlib
        h = hashlib.md5()
        with open(chemin, "rb") as f:
            for bloc in iter(lambda: f.read(1 << 20), b""):
                h.update(bloc)
        return h.hexdigest()[:10]
    except OSError:
        return "absent"


def verifer_complet(version_attendue=None):
    vs = version_source()
    attendue = version_attendue or vs
    print("=" * 68)
    print(f"  VERIFICATION AUTOMATIQUE DE VERSION — {time.strftime('%d/%m/%Y %H:%M')}")
    print("=" * 68)
    print(f"  Source interface.py     : v{vs}")
    if version_attendue and version_attendue != vs:
        print(f"  !! ATTENDUE (argument)  : v{version_attendue} -> MISMATCH source")
    print()
    resultats = []
    for nom, chemin in CIBLES:
        empreinte_c = empreinte(chemin)
        titre = titre_exe(chemin)
        m = re.search(r"v([\d.]+)", titre)
        version_exe = m.group(1) if m else "??"
        ok_version = version_exe == attendue
        # coherence des empreintes entre dests
        resultats.append((nom, version_exe, ok_version, empreinte_c))
        symbole = "OK " if ok_version else "ECHEC"
        print(f"  [{symbole}] {nom:16s} exe v{version_exe:8s} "
              f"{'(attendu v%s)' % attendue if not ok_version else '':18s} "
              f"md5:{empreinte_c} titre:'{titre[:44]}'")
    empreintes = {r[3] for r in resultats if r[3] != "absent"}
    coherent = len(empreintes) == 1
    print()
    print(f"  Empreintes identiques entre destinations : "
          f"{'OUI' if coherent else 'NON -> resynchroniser (SynchroniserVersE.bat)'}")
    globalement = all(r[2] for r in resultats) and coherent
    print("  VERDICT GLOBAL :", "✅ TOUT EST ALIGNE" if globalement
          else "❌ DESYNCHRONISATION DETECTEE")
    print("=" * 68)
    return globalement


def patch_source_si_besoin(attendue):
    """Corrige VERSION_APP dans la source = attendue (autoritaire)."""
    with open(INTERF, encoding="utf-8") as f:
        s = f.read()
    s2 = re.sub(r'(VERSION_APP\s*=\s*")[^"]+(")', rf"\g<1>{attendue}\g<2>", s)
    if s2 != s:
        with open(INTERF, "w", encoding="utf-8") as f:
            f.write(s2)
        print(f"  [auto-fix] source retaguee -> v{attendue}")


if __name__ == "__main__":
    att = sys.argv[1] if len(sys.argv) > 1 else None
    if att and "--fix" in sys.argv:
        patch_source_si_besoin(att)
    ok = verifer_complet(att)
    sys.exit(0 if ok else 1)
