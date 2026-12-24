const {
  Document, Packer, Paragraph, TextRun, HeadingLevel, AlignmentType, Table, TableRow,
  TableCell, WidthType, ShadingType, BorderStyle, Footer, Header, PageNumber, PageOrientation
} = require("docx");
const fs = require("fs");

const ACCENT = "0F3D5C";
const ACCENT_LIGHT = "1F5F8B";
const WARN = "8A4B00";
const GOOD = "1B6B3A";
const GREY = "5A6672";
const RULE = "C6D2DC";

const BODY = "Calibri";
const MONO = "Consolas";
const SZ = 21;

const p = (text, opts = {}) =>
  new Paragraph({
    spacing: { after: opts.after ?? 120, before: opts.before ?? 0, line: 280 },
    alignment: opts.align,
    indent: opts.indent,
    children: [
      new TextRun({
        text, bold: opts.bold, italics: opts.italics, color: opts.color,
        size: opts.size ?? SZ, font: opts.mono ? MONO : BODY,
      }),
    ],
  });

const rich = (runs, opts = {}) =>
  new Paragraph({
    spacing: { after: opts.after ?? 120, line: 280 },
    children: runs.map((r) =>
      new TextRun({
        text: r.text, bold: r.bold, italics: r.italics, color: r.color,
        size: r.size ?? SZ, font: r.mono ? MONO : BODY,
      })
    ),
  });

const bullet = (text) =>
  new Paragraph({
    numbering: { reference: "puces", level: 0 },
    spacing: { after: 80, line: 270 },
    children: [new TextRun({ text, size: SZ, font: BODY })],
  });

const numbered = (text, ref = "etapes") =>
  new Paragraph({
    numbering: { reference: ref, level: 0 },
    spacing: { after: 80, line: 270 },
    children: [new TextRun({ text, size: SZ, font: BODY })],
  });

const label = (text, color) =>
  new Paragraph({
    keepNext: true,
    spacing: { before: 160, after: 60 },
    children: [new TextRun({ text, bold: true, size: SZ, color, font: BODY })],
  });

const h1 = (text) =>
  new Paragraph({
    heading: HeadingLevel.HEADING_1,
    keepNext: true,
    spacing: { before: 340, after: 140 },
    border: { bottom: { style: BorderStyle.SINGLE, size: 8, color: RULE, space: 6 } },
    children: [new TextRun({ text, bold: true, size: 30, color: ACCENT, font: BODY })],
  });

const h2 = (text) =>
  new Paragraph({
    heading: HeadingLevel.HEADING_2,
    keepNext: true,
    spacing: { before: 260, after: 90 },
    children: [new TextRun({ text, bold: true, size: 24, color: ACCENT_LIGHT, font: BODY })],
  });

const cell = (items, { width, fill, bold } = {}) =>
  new TableCell({
    width: { size: width, type: WidthType.DXA },
    shading: fill ? { type: ShadingType.CLEAR, fill, color: "auto" } : undefined,
    margins: { top: 90, bottom: 90, left: 120, right: 120 },
    children: items.map((c) =>
      typeof c === "string"
        ? new Paragraph({
            spacing: { after: 0, line: 260 },
            children: [new TextRun({ text: c, size: 19, font: BODY, bold })],
          })
        : c
    ),
  });

const grid = (rows, widths, header) =>
  new Table({
    columnWidths: widths,
    width: { size: widths[0] + widths[1], type: WidthType.DXA },
    borders: {
      top: { style: BorderStyle.SINGLE, size: 4, color: RULE },
      bottom: { style: BorderStyle.SINGLE, size: 4, color: RULE },
      left: { style: BorderStyle.SINGLE, size: 4, color: RULE },
      right: { style: BorderStyle.SINGLE, size: 4, color: RULE },
      insideHorizontal: { style: BorderStyle.SINGLE, size: 4, color: RULE },
      insideVertical: { style: BorderStyle.SINGLE, size: 4, color: RULE },
    },
    rows,
  });

const callout = (title, text, color) =>
  new Table({
    columnWidths: [9000],
    width: { size: 9000, type: WidthType.DXA },
    borders: {
      top: { style: BorderStyle.NONE, size: 0, color: "FFFFFF" },
      bottom: { style: BorderStyle.NONE, size: 0, color: "FFFFFF" },
      right: { style: BorderStyle.NONE, size: 0, color: "FFFFFF" },
      insideHorizontal: { style: BorderStyle.NONE, size: 0, color: "FFFFFF" },
      insideVertical: { style: BorderStyle.NONE, size: 0, color: "FFFFFF" },
      left: { style: BorderStyle.SINGLE, size: 18, color },
    },
    rows: [
      new TableRow({
        cantSplit: true,
        children: [
          new TableCell({
            width: { size: 9000, type: WidthType.DXA },
            shading: { type: ShadingType.CLEAR, fill: "F1F5F8", color: "auto" },
            margins: { top: 120, bottom: 120, left: 200, right: 160 },
            children: [
              new Paragraph({
                spacing: { after: 60 },
                children: [new TextRun({ text: title, bold: true, size: 19, color, font: BODY })],
              }),
              new Paragraph({
                spacing: { after: 0, line: 260 },
                children: [new TextRun({ text, size: 19, font: BODY })],
              }),
            ],
          }),
        ],
      }),
    ],
  });

const code = (lines) => {
  const pad = (t) => (t === "" ? " " : t);
  return new Table({
    columnWidths: [9000],
    width: { size: 9000, type: WidthType.DXA },
    borders: {
      top: { style: BorderStyle.SINGLE, size: 4, color: RULE },
      bottom: { style: BorderStyle.SINGLE, size: 4, color: RULE },
      left: { style: BorderStyle.SINGLE, size: 4, color: RULE },
      right: { style: BorderStyle.SINGLE, size: 4, color: RULE },
      insideHorizontal: { style: BorderStyle.NONE, size: 0, color: "FFFFFF" },
      insideVertical: { style: BorderStyle.NONE, size: 0, color: "FFFFFF" },
    },
    rows: [
      new TableRow({
        cantSplit: true,
        children: [
          new TableCell({
            width: { size: 9000, type: WidthType.DXA },
            shading: { type: ShadingType.CLEAR, fill: "F6F8FA", color: "auto" },
            margins: { top: 120, bottom: 120, left: 160, right: 160 },
            children: lines.map(
              (l) =>
                new Paragraph({
                  spacing: { after: 0, line: 240 },
                  children: [new TextRun({ text: pad(l), size: 16, font: MONO, color: "24303A" })],
                })
            ),
          }),
        ],
      }),
    ],
  });
};

// ------------------------------------------------------------------ contenu
const children = [];

children.push(
  new Paragraph({
    spacing: { after: 40 },
    children: [
      new TextRun({
        text: "ARCHITECTURE DE RÉFÉRENCE  ·  ACCÈS MOBILE ZERO-TOUCH",
        bold: true, size: 16, color: GREY, font: BODY, characterSpacing: 40,
      }),
    ],
  }),
  new Paragraph({
    spacing: { after: 60 },
    border: { bottom: { style: BorderStyle.SINGLE, size: 12, color: ACCENT, space: 8 } },
    children: [
      new TextRun({
        text: "Connexion automatisée, discrète et sans intervention à un Android dédié",
        bold: true, size: 40, color: ACCENT, font: BODY,
      }),
    ],
  }),
  p("Conception, provisionnement unique, runbook et script d'installation", {
    size: 22, color: GREY, after: 200,
  })
);

children.push(
  callout(
    "En une phrase",
    "Trois chemins indépendants et redondants — agent privilégié, ADB via scrcpy, réveil push — posés sur un transport sortant WireGuard sans VpnService, provisionnés une seule fois par USB. Rien d'incontournable ne dépend d'une action humaine après le provisionnement.",
    ACCENT
  )
);

// 0
children.push(h1("0. Décisions structurantes"));
children.push(
  p(
    "La solidité du montage tient à quatre choix. Si un seul est mal pris, l'ensemble ne tient pas, quel que soit le soin apporté au reste."
  )
);
children.push(
  grid(
    [
      new TableRow({
        tableHeader: true,
        children: [
          cell(["Décision"], { width: 2100, fill: ACCENT, bold: true }),
          cell(["Choix retenu"], { width: 3700, fill: ACCENT, bold: true }),
          cell(["Justification"], { width: 3200, fill: ACCENT, bold: true }),
        ],
      }),
      new TableRow({
        children: [
          cell(["Matériel"], { width: 2100 }),
          cell(["Pixel ou équivalent AOSP, slots A/B, bootloader déverrouillable, version épinglée"], { width: 3700 }),
          cell(["Root stable, OTA survivable, aucun tueur d'applis constructeur"], { width: 3200 }),
        ],
      }),
      new TableRow({
        children: [
          cell(["Root"], { width: 2100 }),
          cell(["Magisk ou KernelSU, application Magisk masquée, paquet renommé"], { width: 3700 }),
          cell(["Seul chemin vers un accès sans aucune toucher après redémarrage"], { width: 3200 }),
        ],
      }),
      new TableRow({
        children: [
          cell(["Contrôle de l'écran"], { width: 2100 }),
          cell(["Serveur scrcpy en UID 2000 via app_process, jamais MediaProjection"], { width: 3700 }),
          cell(["Exécution avec les privilèges shell : aucun dialogue de consentement"], { width: 3200 }),
        ],
      }),
      new TableRow({
        children: [
          cell(["Chemin réseau"], { width: 2100 }),
          cell(["Sortant uniquement : WireGuard noyau, repli 443/TLS"], { width: 3700 }),
          cell(["Traverse CGNAT et 4G, aucun port entrant, aucune icône VPN"], { width: 3200 }),
        ],
      }),
    ],
    [2100, 3700, 3200]
  )
);
children.push(p("", { after: 120 }));
children.push(
  callout(
    "Matériel à éviter",
    "MIUI et HyperOS : l'interrupteur « Débogage USB (paramètres de sécurité) » est indispensable, sans lui l'UID 2000 n'a pas INJECT_EVENTS et tous les taps sont jetés silencieusement, sans erreur. Éviter également Oppo et OnePlus récents, et tout appareil à slot unique : une OTA y fait perdre le root.",
    WARN
  )
);

// 1
children.push(h1("1. Vue d'ensemble"));
children.push(
  code([
    "  PC (client maison)                            VPS (ton domaine)",
    "  |-- session scrcpy -- WireGuard ---------+   |-- broker WSS mTLS + FCM",
    "  +-- console ADB --- (repli 443) ---------+-->+ ACL appareil, jetons 15 min",
    "                                           |   +-- journal d'audit + alertes",
    "                                  +--------+--------+",
    "                                  |    TELEPHONE    |",
    "                                  |   wg0 (noyau)   |",
    "                                  |  agent systeme  |",
    "                                  | adbd : wg0 seul |",
    "                                  | watchdog Magisk |",
    "                                  +-----------------+",
  ])
);
children.push(p("", { after: 100 }));
children.push(
  p(
    "Les trois chemins sont indépendants : l'agent natif porte le courant, ADB et scrcpy la maintenance et le secours, le push FCM le réveil. Aucun ne dépend d'un autre pour exister, ce qui évite le point de défaillance unique."
  )
);

// 2
children.push(h1("2. Couche 1 — Provisionnement (USB, une fois, appareil dédié)"));
children.push(numbered("Déverrouillage du bootloader — efface les données, à faire avant tout le reste."));
children.push(numbered("Flash d'un boot patché Magisk, application Magisk masquée et paquet renommé."));
children.push(numbered("Agent installé en /system/priv-app via module Magisk : il survit aux mises à jour et n'est pas désinstallable par l'utilisateur. Permissions accordées d'office."));
children.push(numbered("dpm set-device-owner sur appareil sans compte, pour les autorisations silencieuses et le masquage."));
children.push(numbered("settings put secure adb_notify 0 : plus aucune notification de débogage."));
children.push(numbered("Clé publique de l'hôte de confiance en double emplacement : /data/misc/adb/adb_keys et /system/etc/security/adb_keys."));
children.push(numbered("setprop persist.adb.tcp.port 5555, en vérifiant qu'aucun service.adb.tcp.port du build.prop ne l'écrase."));
children.push(numbered("Anti-veille : dumpsys deviceidle whitelist, wakelock partiel, service de premier plan type dataSync et camera."));
children.push(numbered("Verrouillage : écran sans code sur appareil dédié, ou code plus saisie scriptée du code (voir §6)."));
children.push(
  callout(
    "Pourquoi deux emplacements de clé",
    "Certains firmwares réécrivent /data/misc/adb/adb_keys depuis /system/etc/security/adb_keys au démarrage : une clé posée seulement dans le premier disparaît au reboot. Le second est en outre lisible pendant le Direct Boot, ce qui sert de filet quand le stockage chiffré n'est pas encore monté.",
    ACCENT
  )
);

// 3
children.push(h1("3. Couche 2 — Persistance au démarrage"));
children.push(
  p(
    "Le script va dans /data/adb/service.d/, en mode late_start non bloquant ; post-fs-data est bloquant et plafonné à 35 secondes, donc réservé au strict nécessaire."
  )
);
children.push(
  p(
    "Séquence : attente de sys.boot_completed, réactivation de adb_enabled, démarrage de adbd s'il ne tourne pas, vérification que le port écoute réellement, puis boucle de surveillance à 60 secondes qui ré-arme. Le même étage monte WireGuard et pose les règles de pare-feu."
  )
);
children.push(
  p(
    "Deux implémentations servent de référence de terrain : wanyoou/adbenable et xiangshuhub/adbfix, cette dernière séparant explicitement le démarrage unique du chien de garde périodique."
  )
);

// 4
children.push(h1("4. Couche 3 — Transport"));
children.push(bullet("WireGuard noyau monté par wg-quick depuis le root : aucun VpnService, donc pas d'icône de clé, pas de notification, rien d'inspectable par une application tierce."));
children.push(bullet("PersistentKeepalive à 25 secondes plus un wakelock ; sans VpnService, la mise en veille de l'écran peut endormir le réveil radio, à traiter explicitement."));
children.push(bullet("Repli automatique si le handshake échoue pendant 5 minutes : tunnel inverse sur 443/TLS, qui ressemble à du HTTPS ordinaire derrière n'importe quel pare-feu."));
children.push(bullet("ADB n'écoute que sur l'interface tunnel, jamais sur Internet."));
children.push(bullet("Côté serveur : mTLS, un certificat par appareil, jetons de session de 15 minutes, ACL par appareil, journal d'audit horodaté."));

// 5
children.push(h1("5. Couche 4 — Média et entrée"));
children.push(bullet("scrcpy côté PC : encodage matériel H.264 ou AV1, 30 images par seconde, mode sans fenêtre quand seule l'entrée compte."));
children.push(bullet("Caméra via --camera, micro via --audio-source=mic, selon le besoin réel."));
children.push(bullet("Option navigateur : passerelle WebRTC de type WHIP sur le VPS, seulement si une interface web est nécessaire."));
children.push(bullet("Chemin sans ADB : l'agent privilégié capture lui-même (SurfaceControl en UID 2000, ou MediaProjection sans dialogue grâce à appops PROJECT_MEDIA allow sur AOSP récent) et injecte les entrées par le binaire input en root."));

// 6
children.push(h1("6. Ce que « une fois pour toutes » ne couvre pas"));
children.push(
  grid(
    [
      new TableRow({
        tableHeader: true,
        children: [
          cell(["Cas"], { width: 2600, fill: ACCENT, bold: true }),
          cell(["Réalité"], { width: 3400, fill: ACCENT, bold: true }),
          cell(["Parade"], { width: 3000, fill: ACCENT, bold: true }),
        ],
      }),
      new TableRow({
        children: [
          cell(["Redémarrage avec code d'écran"], { width: 2600 }),
          cell(["Les clés ADB sont en stockage chiffré par identifiant (FBE) : aucune session avant le premier déverrouillage"], { width: 3400 }),
          cell(["Appareil dédié sans code, recommandé ; sinon saisie scriptée du code dès l'ouverture de session"], { width: 3000 }),
        ],
      }),
      new TableRow({
        children: [
          cell(["Mise à jour système (OTA)"], { width: 2600 }),
          cell(["Perte du root si l'appareil redémarre avant le patch du slot inactif"], { width: 3400 }),
          cell(["Désactiver les mises à jour automatiques, n'accepter l'OTA que sur slot inactif puis « Installer vers le slot inactif »"], { width: 3000 }),
        ],
      }),
      new TableRow({
        children: [
          cell(["Réinitialisation d'usine"], { width: 2600 }),
          cell(["Tout est perdu : clés, root, agent"], { width: 3400 }),
          cell(["provision.sh idempotent et versionné, rejouable en une passe"], { width: 3000 }),
        ],
      }),
      new TableRow({
        children: [
          cell(["Batterie vide, stockage plein"], { width: 2600 }),
          cell(["Écran noir, adbd mort, plus de session"], { width: 3400 }),
          cell(["Charge permanente, sonde de charge, alerte sous 500 Mo libres"], { width: 3000 }),
        ],
      }),
      new TableRow({
        children: [
          cell(["MIUI et HyperOS"], { width: 2600 }),
          cell(["Taps silencieusement ignorés, aucune erreur remontée"], { width: 3400 }),
          cell(["Interrupteur de sécurité activé et redémarrage effectué, vérifié au provisionnement"], { width: 3000 }),
        ],
      }),
    ],
    [2600, 3400, 3000]
  )
);

// 7
children.push(h1("7. Supervision et sécurité"));
children.push(bullet("Cœur de supervision sur le VPS : battement de 30 secondes, alerte si l'appareil disparaît plus de 10 minutes, reconnexion à back-off exponentiel, relance automatique du miroir."));
children.push(bullet("Discrétion côté téléphone : pas d'icône de lanceur, application masquée, canal de notification en importance basse sans son, notification de débogage coupée."));
children.push(bullet("Hygiène : clé hôte de 4096 bits en coffre, rotation du certificat appareil, ro.debuggable contrôlé, application Magisk masquée vis-à-vis des applications bancaires."));

// 8
children.push(h1("8. Coût et charge"));
children.push(
  p(
    "Un VPS à 5 € par mois suffit : il ne porte que la signalisation et le relais, sans transcodage tant que scrcpy passe en direct. FCM est gratuit. Bande passante : environ 1 à 3 Go par heure en miroir actif, négligeable en veille."
  )
);

// 9
children.push(h1("9. Runbook d'incident"));
children.push(
  grid(
    [
      new TableRow({
        tableHeader: true,
        children: [
          cell(["Symptôme"], { width: 2800, fill: ACCENT, bold: true }),
          cell(["Diagnostic"], { width: 3000, fill: ACCENT, bold: true }),
          cell(["Action"], { width: 3200, fill: ACCENT, bold: true }),
        ],
      }),
      new TableRow({
        children: [
          cell(["Appareil hors ligne"], { width: 2800 }),
          cell(["Éteint, batterie vide, ou tué par le constructeur"], { width: 3000 }),
          cell(["Prise connectée, sonde de charge ; si le heartbeat manque alors que la charge est bonne, vérifier le wakelock et relancer l'agent par FCM"], { width: 3200 }),
        ],
      }),
      new TableRow({
        children: [
          cell(["Port ADB fermé"], { width: 2800 }),
          cell(["Redémarrage, ou propriété écrasée"], { width: 3000 }),
          cell(["Vérifier init.svc.adbd et persist.adb.tcp.port, réarmer par le watchdog, contrôler build.prop si récidive"], { width: 3200 }),
        ],
      }),
      new TableRow({
        children: [
          cell(["ADB répond mais refuse l'authentification"], { width: 2800 }),
          cell(["Clé manquante ou effacée par un firmware"], { width: 3200, fill: undefined }),
          cell(["Réinjecter la clé, vérifier la présence dans les deux emplacements"], { width: 3200 }),
        ],
      }),
      new TableRow({
        children: [
          cell(["Root perdu après OTA"], { width: 2800 }),
          cell(["Slot actif remplacé sans patch"], { width: 3000 }),
          cell(["Repasser par le provisionnement ; root et clés à reposer, l'agent survit s'il était en priv-app"], { width: 3200 }),
        ],
      }),
      new TableRow({
        children: [
          cell(["Miroir noir alors que la session tient"], { width: 2800 }),
          cell(["Capture refusée ou encodeur saturé"], { width: 3000 }),
          cell(["Tester screencap en root, baisser la résolution et le débit, vérifier que scrcpy tourne bien en UID 2000"], { width: 3200 }),
        ],
      }),
    ],
    [2800, 3100, 3100]
  )
);

// 10
children.push(h1("10. Annexe — provision.sh"));
children.push(
  p(
    "Le script livré avec ce document automatise les étapes 2 à 4 de la couche 1, ainsi que la clé, la discrétion et le pare-feu. Il est idempotent : chaque étape se vérifie avant d'agir, et un rapport final liste ce qui reste à reprendre. Un mode --dry-run affiche les actions sans écrire."
  )
);
children.push(label("Prérequis", WARN));
children.push(bullet("Appareil branché en USB, débogage USB activé, empreinte de clé acceptée, root opérationnel."));
children.push(bullet("Agent déjà installé en /system/priv-app ; le script vérifie sa présence et refuse de continuer sinon."));
children.push(bullet("Clé publique hôte disponible, fichier wg0.conf pour le transport."));
children.push(label("Utilisation", ACCENT_LIGHT));
children.push(
  code([
    "./provision.sh --dry-run --agent com.exemple.agent",
    "./provision.sh --serial 1A2B3C --agent com.exemple.agent \\",
    "               --wg-conf ./wg0.conf --device-owner --hide-launcher",
  ])
);
children.push(label("Ce que le script ne fait pas", WARN));
children.push(bullet("Déverrouillage du bootloader, flash de Magisk, création du serveur WireGuard et des certificats."));
children.push(bullet("Désactivation des mises à jour automatiques, qui reste manuelle et figure dans le rappel final."));

// 11
children.push(h1("11. Annexe — l'agent"));
children.push(
  p(
    "Le projet agent accompagne ce document, dans le dossier agent/. Il implémente le chemin de secours de bout en bout et sert aussi de banc d'essai pour le chemin nominal."
  )
);
children.push(label("Ce que fait l'agent", ACCENT_LIGHT));
children.push(bullet("Connexion sortante WSS avec authentification mutuelle vers ton relais, back-off exponentiel avec gigue."));
children.push(bullet("Répartition de commandes : ping, info, shell root, tap, swipe, texte, touches, réveil, veille, verrouillage, capture PNG, flux H.264 écran ou caméra."));
children.push(bullet("Service de premier plan en dataSync, canal de notification muet, verrou partiel, relance au démarrage par module Magisk."));
children.push(bullet("Installation en priv-app : INJECT_EVENTS, WRITE_SECURE_SETTINGS, READ_LOGS et DUMP accordées par allowlist, sans dialogue."));
children.push(label("Construction", ACCENT_LIGHT));
children.push(
  code([
    "export ANDROID_HOME=/chemin/Android/Sdk ; export JAVA_HOME=/chemin/jdk-21",
    "./gradlew assembleDebug          # APK de mise au point",
    "cd module && ./build-module.sh    # zip Magisk (priv-app + allowlist)",
  ])
);
children.push(label("Protocole", ACCENT_LIGHT));
children.push(
  p(
    "Texte JSON pour les commandes, binaire brut pour la vidéo. Requête : id, cmd, arguments. Réponse : même id, ok, données ou motif d'échec. Les trames vidéo sont précédées d'un message méta portant le drapeau d'image clé."
  )
);
children.push(label("Limites assumées", WARN));
children.push(bullet("Sans appops PROJECT_MEDIA, la capture réclame un consentement : l'agent répond no_consent et l'activité d'appoint permet de le donner une fois."));
children.push(bullet("Avant le premier déverrouillage (FBE), le service n'existe pas encore."));
children.push(bullet("Le root est requis pour input et screencap ; sans lui l'agent se connecte mais les entrées et la capture échouent."));
children.push(bullet("L'audio n'est pas encore transporté par l'agent : scrcpy s'en charge côté client."));

// 12
children.push(h1("12. Annexe — le relais"));
children.push(
  p(
    "Le relais vit dans relay/. Il implémente le tiers de confiance décrit au point 4 : l'appareil n'ouvre aucun port, l'opérateur ne joint que ce qu'un certificat et une ACL l'autorisent, et le relais ne décode aucune commande."
  )
);
children.push(label("Propriétés de sécurité", GOOD));
children.push(bullet("Authentification mutuelle TLS : deux chemins, /agent pour l'appareil, /client pour l'opérateur, rôle déduit du CN du certificat."));
children.push(bullet("ACL par identité d'opérateur ; sans entrée, rien n'est visible."));
children.push(bullet("Session à durée de vie courte, plafond de sessions par appareil, révocation par retrait d'ACL ou de certificat."));
children.push(bullet("Journal d'audit JSONL de chaque connexion, appairage, refus et expiration."));
children.push(label("Exploitation", ACCENT_LIGHT));
children.push(bullet("Unité systemd durcie fournie (relay/deploy/relay.service) et sonde /healthz."));
children.push(bullet("Reconnexion d'un appareil : l'ancienne connexion est remplacée et ses sessions fermées."));
children.push(label("Vérification", ACCENT_LIGHT));
children.push(
  p(
    "relay/test/e2e.js exécute treize contrôles sans téléphone : appairage hors ACL refusé, connexion sans certificat rejetée, session ouverte puis expirée, aller-retour de commande et de trame binaire, quota appliqué, audit alimenté, sessions fermées à la déconnexion de l'appareil. Tous les contrôles passent."
  )
);
children.push(label("Deux modes d'authentification", ACCENT_LIGHT));
children.push(
  p(
    "Le mode certificat (défaut) convient à plusieurs appareils et plusieurs opérateurs : révocation fine, identité portée par le CN. Le mode jeton, activé par AUTH=token, remplace les certificats clients par un secret partagé passé en paramètre d'URL ; le TLS et la vérification du certificat serveur restent en place. Il simplifie la mise en route au prix d'une révocation globale et d'une identité en clair dans l'URL."
  )
);
children.push(label("Limites assumées", WARN));
children.push(bullet("Aucun état persistant : après redémarrage du relais, les opérateurs se réattachent."));
children.push(bullet("Le relais ne se substitue pas au transport WireGuard : il le complète pour les réseaux qui bloquent l'UDP."));
children.push(bullet("Pas de révocation CRL automatisée : en production, la PKI se gère à la main et les certificats se renouvellent."));

// 13
children.push(h1("13. Annexe — verrouillage automatique neutralisé"));
children.push(
  p(
    "Un appareil dédié n'a pas à se reverrouiller : c'est même ce qui rend l'accès automatique tenable. Trois mécanismes se cumulent, du plus durable au plus immédiat."
  )
);
children.push(bullet("Device Owner : setKeyguardDisabled(true), qui persiste et écarte l'écran déjà affiché depuis l'API 28 — sans effet si un code est défini."));
children.push(bullet("Sans Device Owner : locksettings set-disabled true, après retrait du code le cas échéant."));
children.push(bullet("Réglages : délai de verrouillage à zéro, mise en veille de l'écran neutralisée, écran maintenu allumé."));
children.push(
  callout(
    "Le redémarrage est obligatoire",
    "L'écran de verrouillage ne relit son état qu'à sa recréation : la commande seule ne change rien avant un redémarrage ou une relance de SystemUI. À intégrer au provisionnement, pas à découvrir après coup.",
    WARN
  )
);
children.push(
  p(
    "Bénéfice secondaire décisif : sans code, le stockage est déchiffré par la clé par défaut au démarrage, donc les clés ADB sont lisibles avant tout déverrouillage. Le blocage FBE du point 6 disparaît. Contrepartie : l'appareil est utilisable par quiconque le prend en main."
  )
);
children.push(
  p(
    "Mise en œuvre : option --no-lock de provision.sh, commande lock.off de l'agent, réapplication au démarrage et toutes les cinq minutes, et script nolock.sh en secours par ADB."
  )
);

// Sources
children.push(h1("Sources"));
const sources = [
  ["Persistance d'adbd au démarrage", "https://stackoverflow.com/questions/12251101/how-to-enable-adbd-to-listen-to-a-port-at-boot-time-in-android"],
  ["Module ADBEnable (clés, ctl.start adbd)", "https://github.com/wanyoou/adbenable"],
  ["Watchdog adbfix (boucle et ré-armement)", "https://github.com/xiangshuhub/adbfix"],
  ["Étapes de script au démarrage, Magisk", "https://github.com/topjohnwu/Magisk/blob/master/docs/guides.md"],
  ["scrcpy exécuté en UID shell, sans MediaProjection", "https://github.com/Genymobile/scrcpy/blob/master/doc/develop.md"],
  ["Chiffrement par fichiers, stockage CE et Direct Boot", "https://source.android.com/docs/security/features/encryption/file-based"],
  ["OTA et conservation du root", "https://topjohnwu.github.io/Magisk/ota.html"],
  ["MIUI, INJECT_EVENTS et débogage de sécurité", "https://adbkit.com/blog/xiaomi-usb-debugging-security-settings"],
  ["WireGuard noyau sans VpnService", "https://github.com/nikakvo/wg-shield-arm64"],
  ["Notification de débogage et propriété adb_notify", "https://ithub.global.ssl.fastly.net/darren-you/adb_notify"],
  ["appops PROJECT_MEDIA pour la capture sans dialogue", "https://github.com/DIYgod/pinky/blob/main/docs/notes/standalone-phone.md"],
];
sources.forEach(([t, u]) => {
  children.push(
    rich([
      { text: t + " — ", bold: true, size: 18 },
      { text: u, size: 18, color: GREY },
    ], { after: 70 })
  );
});
children.push(
  p(
    "Note de conception du 14 décembre 2026. Aucun test sur appareil physique : les commandes sont conformes aux sources citées, à valider sur le modèle retenu avant industrialisation.",
    { size: 18, color: GREY, before: 160 }
  )
);

// ------------------------------------------------------------------ document
const bulletCfg = (name, format, text) => ({
  reference: name,
  levels: [
    { level: 0, format, text, alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 420, hanging: 280 } } } },
  ],
});

const doc = new Document({
  creator: "exp-code",
  title: "Architecture de connexion Android zero-touch",
  description: "Conception d'un accès distant automatique, discret et sans intervention",
  styles: {
    default: {
      document: { run: { font: BODY, size: SZ } },
      heading1: { run: { font: BODY, size: 30, bold: true, color: ACCENT } },
      heading2: { run: { font: BODY, size: 24, bold: true, color: ACCENT_LIGHT } },
    },
  },
  numbering: {
    config: [
      bulletCfg("puces", "bullet", "\u2022"),
      { reference: "etapes", levels: [{ level: 0, format: "decimal", text: "%1.", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 460, hanging: 320 } } } }] },
    ],
  },
  sections: [
    {
      properties: {
        page: {
          size: { width: 11906, height: 16838, orientation: PageOrientation.PORTRAIT },
          margin: { top: 1200, right: 1440, bottom: 1200, left: 1440 },
        },
      },
      headers: {
        default: new Header({
          children: [
            new Paragraph({
              alignment: AlignmentType.RIGHT,
              border: { bottom: { style: BorderStyle.SINGLE, size: 4, color: RULE, space: 4 } },
              children: [new TextRun({ text: "Architecture de référence — accès mobile zero-touch", size: 16, color: GREY, font: BODY })],
            }),
          ],
        }),
      },
      footers: {
        default: new Footer({
          children: [
            new Paragraph({
              alignment: AlignmentType.CENTER,
              children: [
                new TextRun({ text: "Page ", size: 16, color: GREY, font: BODY }),
                new TextRun({ children: [PageNumber.CURRENT], size: 16, color: GREY, font: BODY }),
                new TextRun({ text: " / ", size: 16, color: GREY, font: BODY }),
                new TextRun({ children: [PageNumber.TOTAL_PAGES], size: 16, color: GREY, font: BODY }),
              ],
            }),
          ],
        }),
      },
      children,
    },
  ],
});

Packer.toBuffer(doc).then((buf) => {
  fs.writeFileSync("Architecture-android-acces-automatique.docx", buf);
  console.log("written");
});
