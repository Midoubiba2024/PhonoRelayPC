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
const SZ = 21; // 10.5pt

// ---------- helpers ----------
const p = (text, opts = {}) =>
  new Paragraph({
    spacing: { after: opts.after ?? 120, before: opts.before ?? 0, line: 280 },
    alignment: opts.align,
    indent: opts.indent,
    children: [
      new TextRun({
        text,
        bold: opts.bold,
        italics: opts.italics,
        color: opts.color,
        size: opts.size ?? SZ,
        font: BODY,
      }),
    ],
  });

const rich = (runs, opts = {}) =>
  new Paragraph({
    spacing: { after: opts.after ?? 120, line: 280 },
    indent: opts.indent,
    children: runs.map(
      (r) =>
        new TextRun({
          text: r.text,
          bold: r.bold,
          italics: r.italics,
          color: r.color,
          size: r.size ?? SZ,
          font: BODY,
          style: r.style,
        })
    ),
  });

const bullet = (text, level = 0) =>
  new Paragraph({
    numbering: { reference: "puces", level },
    spacing: { after: 80, line: 270 },
    children: [new TextRun({ text, size: SZ, font: BODY })],
  });

const label = (text, color) =>
  new Paragraph({
    spacing: { before: 160, after: 60 },
    children: [new TextRun({ text, bold: true, size: SZ, color, font: BODY, allCaps: false })],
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

const cell = (children, { width, fill, bold } = {}) =>
  new TableCell({
    width: { size: width, type: WidthType.DXA },
    shading: fill ? { type: ShadingType.CLEAR, fill, color: "auto" } : undefined,
    margins: { top: 90, bottom: 90, left: 120, right: 120 },
    children: children.map((c) =>
      typeof c === "string"
        ? new Paragraph({
            spacing: { after: 0, line: 260 },
            children: [new TextRun({ text: c, size: 19, font: BODY, bold })],
          })
        : c
    ),
  });

const twoCol = (rows, widths = [2200, 6800]) =>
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

// ---------- document ----------
const children = [];

// Bandeau d'en-tête
children.push(
  new Paragraph({
    spacing: { after: 40 },
    children: [
      new TextRun({ text: "NOTE TECHNIQUE  ·  ACCÈS DISTANT MOBILE", bold: true, size: 16, color: GREY, font: BODY, characterSpacing: 40 }),
    ],
  }),
  new Paragraph({
    spacing: { after: 60 },
    border: { bottom: { style: BorderStyle.SINGLE, size: 12, color: ACCENT, space: 8 } },
    children: [
      new TextRun({
        text: "Connexion automatisée et discrète à un téléphone depuis une application PC maison",
        bold: true,
        size: 40,
        color: ACCENT,
        font: BODY,
      }),
    ],
  }),
  p("Comparatif des solutions de connexion, de leurs avantages et de leurs limites", {
    size: 22,
    color: GREY,
    after: 200,
  })
);

children.push(
  callout(
    "En bref",
    "Sept familles de solutions sont comparées. Aucune ne donne un « zéro toucher » absolu sur un téléphone non modifié : les trois verrous sont le consentement à la capture d'écran (dialogue obligatoire depuis Android 14), le port ADB 5555 qui ne réécoute plus après redémarrage, et la mise en veille Doze. La combinaison recommandée est VPN overlay (ou tunnel inverse) + ADB/scrcpy + réveil push, sur un téléphone pré-provisionné une seule fois.",
    ACCENT
  )
);

// 1
children.push(h1("1. Périmètre et définition de « sans intervention »"));
children.push(
  p(
    "L'objectif est une application PC maison qui se connecte seule à un téléphone, sans que personne ne manipule l'appareil, de façon aussi transparente que possible pour son porteur. Deux niveaux d'automatisation doivent être distingués, sous peine de promesses intenables :"
  )
);
children.push(
  twoCol(
    [
      new TableRow({
        tableHeader: true,
        children: [
          cell(["Niveau visé"], { width: 2200, fill: ACCENT, bold: true }),
          cell(["Ce que cela implique réellement"], { width: 6800, fill: ACCENT, bold: true }),
        ],
      }),
      new TableRow({
        children: [
          cell(["Provisionnement unique", "≈ 30 minutes, téléphone en main"], { width: 2200 }),
          cell(
            [
              "Débogage USB puis Wi-Fi, autorisation de la clé ADB, installation de l'application, VPN ou exemption batterie. C'est la pratique de tous les outils professionnels, et c'est réaliste.",
            ],
            { width: 6800 }
          ),
        ],
      }),
      new TableRow({
        children: [
          cell(["Zéro toucher à chaque connexion et à chaque redémarrage"], { width: 2200 }),
          cell(
            [
              "Atteignable pour l'essentiel du flux de travail, mais pas pour la capture d'écran (consentement MediaProjection) ni pour l'ADB après redémarrage sans root.",
            ],
            { width: 6800 }
          ),
        ],
      }),
    ],
    [2200, 6800]
  )
);
children.push(p("", { after: 100 }));
children.push(
  p(
    "Les méthodes ci-après sont donc évaluées sur trois critères constants : dialogue affiché sur le téléphone, survie au redémarrage, résistance à la mise en veille. Les aspects purement applicatifs (service, discrétion de l'interface) sont traités séparément au point 8, car ils sont indépendants du transport choisi."
  )
);

// 2
children.push(h1("2. ADB sur TCP/IP, avec scrcpy côté PC"));
children.push(p("Le contrôle total, et la seule méthode réellement muette.", { italics: true, color: GREY }));
children.push(label("Principe", ACCENT_LIGHT));
children.push(
  p(
    "L'application PC pilote le client adb vers le téléphone ; scrcpy expose l'écran, le clavier, la souris, la caméra et le micro. Aucune application graphique n'est nécessaire sur le téléphone."
  )
);
children.push(label("Avantages", GOOD));
children.push(bullet("Aucun dialogue sur le téléphone : les paquets viennent du shell, donc pas de popup, pas de notification, pas de consentement à valider."));
children.push(bullet("Accès très large : injection d'entrées, capture d'écran, caméra (option camera), micro (audio-source mic)."));
children.push(bullet("Latence minimale, trafic entièrement local, aucun serveur intermédiaire à administrer, composants libres."));
children.push(label("Inconvénients", WARN));
children.push(bullet("Nécessite le même réseau, ou une redirection de port gérée par ailleurs."));
children.push(bullet("Dépend d'une clé ADB déjà autorisée : sans root, la pré-installation de adb_keys impose un passage physique."));
children.push(bullet("La commande adb tcpip 5555 ne survit pas au redémarrage sans root, et le débogage Wi-Fi d'Android 11+ se coupe de lui-même et exige un code d'appairage."));
children.push(
  callout(
    "À savoir",
    "Avec un appareil rooté, on peut préinstaller adb_keys et relancer un service tcpip au démarrage : la méthode devient alors totalement automatique et silencieuse, y compris après reboot. C'est le seul chemin vers un vrai sans-intervention.",
    WARN
  )
);

// 3
children.push(h1("3. Tunnel inverse (SSH -R, frp, WebSocket persistant)"));
children.push(p("Traverse tout NAT sans ouvrir de port entrant.", { italics: true, color: GREY }));
children.push(label("Principe", ACCENT_LIGHT));
children.push(
  p(
    "Le téléphone ouvre une connexion sortante vers un serveur qui t'appartient ; l'application PC s'y greffe ensuite pour joindre l'appareil."
  )
);
children.push(label("Avantages", GOOD));
children.push(bullet("Aucun NAT à percer, aucun port entrant à exposer, fonctionne en 4G/5G comme derrière n'importe quel routeur."));
children.push(bullet("Tu conserves le contrôle et l'authentification de bout en bout ; empreinte réseau très faible en volume."));
children.push(bullet("Pattern éprouvé des architectures d'accès distant, et se combine directement avec la méthode ADB."));
children.push(label("Inconvénients", WARN));
children.push(bullet("Exige un serveur à toi (VPS) et sa bande passante, plus sa supervision."));
children.push(bullet("Latence de relais, et un tunnel -R gèle : keepalive et reconnexion automatique obligatoires."));
children.push(bullet("Tunnel persistant = consommation batterie et veto de l'OS : il faut un service en arrière-plan, donc le volet discrétion du point 8."));
children.push(
  callout(
    "Piège classique",
    "Exposer un port ADB sur Internet (frp, ngrok) sans protection revient à publier le contrôle total du téléphone. À filtrer, ou à n'exposer que derrière le tunnel.",
    WARN
  )
);

// 4
children.push(h1("4. VPN overlay : WireGuard ou Tailscale"));
children.push(p("La solution la plus propre pour de l'ADB distant.", { italics: true, color: GREY }));
children.push(label("Principe", ACCENT_LIGHT));
children.push(
  p(
    "Téléphone et PC rejoignent un réseau privé chiffré ; le trafic ADB, HTTP ou RTP passe ensuite par-dessus comme sur un réseau local."
  )
);
children.push(label("Avantages", GOOD));
children.push(bullet("Le plus simple à administrer et le plus robuste : chiffrement permanent, ADB inaccessible depuis Internet par construction."));
children.push(bullet("WireGuard est intégré au noyau : rapide, faible consommation, code réduit."));
children.push(bullet("Côté PC, l'application reste un simple client ; rien à réinventer."));
children.push(label("Inconvénients", WARN));
children.push(bullet("Sur téléphone non rooté, le VPN passe par VpnService : notification d'application et conflit avec un autre VPN (VPN d'entreprise, blocage de pub)."));
children.push(bullet("L'overlay ne règle ni le redémarrage ni le port 5555 : il faut ADB par-dessus, ou un root."));
children.push(bullet("Tailscale dépend de son serveur de coordination ; WireGuard pur exige le tien."));

// 5
children.push(h1("5. WebRTC (pair-à-pair, STUN/TURN)"));
children.push(p("La meilleure qualité vidéo, la plus grande complexité.", { italics: true, color: GREY }));
children.push(label("Principe", ACCENT_LIGHT));
children.push(
  p(
    "Signalisation par ton serveur, puis flux média et données en direct, chiffrés en DTLS-SRTP. ICE sélectionne le meilleur chemin disponible ; TURN relaie en dernier recours."
  )
);
children.push(label("Avantages", GOOD));
children.push(bullet("Conçu exactement pour ce cas : latence et débit adaptatifs, tampon de gigue, synchronisation audio/vidéo fournie par la bibliothèque."));
children.push(bullet("S'intègre aux interfaces modernes et aux navigateurs, ce qui facilite une UI de supervision."));
children.push(bullet("TURN sauve les réseaux récalcitrants où le pair-à-pair échoue."));
children.push(label("Inconvénients", WARN));
children.push(bullet("La plus lourde : SDP, ICE, hébergement TURN, et 30 à 100 ms de latence supplémentaire plus de la bande passante quand le direct échoue."));
children.push(bullet("Côté Android, la capture passe par MediaProjection : dialogue de consentement à chaque session depuis Android 14."));
children.push(bullet("Sur mobile, il faut une configuration ICE-lite côté serveur, sinon la chaîne d'outils devient conséquente."));

// 6
children.push(h1("6. MQTT ou WebSocket sécurisé comme plan de commande"));
children.push(p("Pour piloter, pas pour l'image.", { italics: true, color: GREY }));
children.push(label("Principe", ACCENT_LIGHT));
children.push(
  p(
    "Un canal sortant permanent publie des ordres (démarrer une session, pinger, remonter de la télémétrie). Le média circule séparément."
  )
);
children.push(label("Avantages", GOOD));
children.push(bullet("Toujours connecté, très léger, tolère les coupures, évolutif (un topic par appareil), ACL par client."));
children.push(bullet("Rend l'état des appareils observable, ce qui évite de relancer une session à l'aveugle."));
children.push(label("Inconvénients", WARN));
children.push(bullet("Commandes structurées : pas d'interaction temps réel, l'image et l'entrée doivent passer ailleurs."));
children.push(bullet("Exige un broker (Mosquitto, TURN) avec TLS et authentification, donc une infrastructure à maintenir."));

// 7
children.push(h1("7. Push FCM pour réveiller l'application"));
children.push(p("Le complément indispensable contre Doze.", { italics: true, color: GREY }));
children.push(label("Principe", ACCENT_LIGHT));
children.push(p("Le serveur envoie une notification push haute priorité ; le téléphone se connecte au canal de données."));
children.push(label("Avantages", GOOD));
children.push(bullet("Réveille l'appareil même en veille profonde, instantanément."));
children.push(bullet("Évite de maintenir une socket permanente, ce qui préserve la batterie."));
children.push(label("Inconvénients", WARN));
children.push(bullet("Dépendance à Google Play Services (Firebase) : absent sur les appareils dé-Googlisés."));
children.push(bullet("Charge utile limitée et disponibilité parfois irrégulière en économie d'énergie extrême."));
children.push(bullet("Équivalent iOS : APNs, avec des quotas et une fiabilité plus contraignants."));

// 8
children.push(h1("8. Volet discrétion et transparence"));
children.push(
  p(
    "Ce volet ne dépend pas du transport, mais conditionne la faisabilité de tout le reste sur Android moderne."
  )
);
children.push(bullet("Service de premier plan obligatoire depuis Android 8 pour tenir une connexion ; sur Android 14 et 15, le type doit être déclaré (camera, microphone, mediaProjection, dataSync) et ces types ne peuvent plus être démarrés depuis BOOT_COMPLETED : premier lancement manuel, ensuite seulement."));
children.push(bullet("Discrétion : notification du service placée sur un canal à importance basse, sans son, réduite au minimum ; pas d'icône de lanceur."));
children.push(bullet("Transparence : le statut Device Owner (DPM) autorise l'attribution automatique des permissions, le masquage d'application, le verrouillage des réglages et le partage d'écran sans boîte de dialogue via MediaProjectionConfig."));
children.push(bullet("Robustesse : exemption d'optimisation batterie et récepteur de démarrage, sans lesquels la connexion meurt après quelques heures."));

// 9
children.push(h1("9. Recommandation"));
children.push(p("Par ordre de priorité, la chaîne qui tient réellement :"));
children.push(
  new Paragraph({
    numbering: { reference: "etapes", level: 0 },
    spacing: { after: 80, line: 270 },
    children: [new TextRun({ text: "Provisionnement (une fois) : téléphone en main, débogage USB puis Wi-Fi, clé ADB autorisée, application installée, adb_keys préinstallée si root, dpm set-device-owner si l'appareil n'a pas de compte pour obtenir les autorisations silencieuses.", size: SZ, font: BODY })],
  })
);
children.push(
  new Paragraph({
    numbering: { reference: "etapes", level: 0 },
    spacing: { after: 80, line: 270 },
    children: [new TextRun({ text: "Transport : VPN overlay (point 4) en local comme à distance, tunnel inverse (point 3) en repli si le VPN est bloqué, puis ADB et scrcpy par-dessus — seul chemin qui n'affiche aucun dialogue.", size: SZ, font: BODY })],
  })
);
children.push(
  new Paragraph({
    numbering: { reference: "etapes", level: 0 },
    spacing: { after: 80, line: 270 },
    children: [new TextRun({ text: "Réveil : push FCM (point 7) dès que la connexion traîne ou que Doze s'en mêle.", size: SZ, font: BODY })],
  })
);
children.push(
  new Paragraph({
    numbering: { reference: "etapes", level: 0 },
    spacing: { after: 80, line: 270 },
    children: [new TextRun({ text: "Plan de commande : WebSocket persistant (point 6) pour l'état et les ordres, afin de ne jamais relancer une session à l'aveugle.", size: SZ, font: BODY })],
  })
);
children.push(
  new Paragraph({
    numbering: { reference: "etapes", level: 0 },
    spacing: { after: 160, line: 270 },
    children: [new TextRun({ text: "WebRTC (point 5) uniquement si tu veux de la vidéo fluide intégrée à ton interface ou un relais Internet sans VPN ; à réserver aux cas où scrcpy s'affiche mal.", size: SZ, font: BODY })],
  })
);
children.push(
  callout(
    "Limite structurelle",
    "Sur un appareil non modifié, restent hors d'atteinte : la capture d'écran totalement silencieuse, la ré-automatisation d'ADB après chaque redémarrage et le verrouillage des réglages système. C'est le prix du non-root.",
    WARN
  )
);

// 10
children.push(h1("10. Cas iOS"));
children.push(
  p(
    "Aucun équivalent d'ADB. Pour du vraiment sans intervention, il faut WebDriverAgent ou Appium, ou un appareil supervisé par MDM. À défaut, une application maison en WebRTC avec un appairage unique. Sur iOS, le consentement à l'enregistrement d'écran est de toute façon réaffiché à chaque session."
  )
);

// Sources
children.push(h1("Sources"));
const sources = [
  ["scrcpy, connexion sans fil et persistance de tcpip", "https://github.com/Genymobile/scrcpy/issues/2754 · https://github.com/Genymobile/scrcpy/issues/5640 · https://github.com/Genymobile/scrcpy/blob/v4.1/doc/connection.md"],
  ["Android 14, consentement MediaProjection et types de service", "https://developer.android.com/about/versions/14/behavior-changes-14 · https://developer.android.com/about/versions/14/changes/fgs-types-required"],
  ["Android 15, restrictions au démarrage des services de premier plan", "https://developer.android.com/about/versions/15/behavior-changes-15 · https://developer.android.com/about/versions/15/changes/foreground-service-types"],
  ["Device Owner, attribution automatique des permissions", "https://github.com/Yukeaaa/Andclaw/blob/main/ACTIONS.md"],
  ["Accès distant derrière NAT, modèle sortant et relais", "https://physicalfleet.io/blog/remote-access-to-robots-behind-nat-and-firewalls"],
  ["Signalisation ICE, STUN et coût du repli TURN", "https://macky.dev/blog/webrtc-vs-ssh-terminal · https://industrialmonitordirect.com/blogs/knowledgebase/securing-remote-mqtt-access-for-distributed-iot-sites"],
  ["MQTT comme plan de commande, pas comme plan média", "https://opsiocloud.com/knowledge-base/iot-remote-access-connectivity/"],
];
sources.forEach(([t, u]) => {
  children.push(
    rich(
      [
        { text: t + " — ", bold: true, size: 18 },
        { text: u, size: 18, color: GREY },
      ],
      { after: 70 }
    )
  );
});
children.push(
  p("Note préparée le 14 décembre 2026. Rédigée à partir de sources publiques, sans test sur appareil.", {
    size: 18,
    color: GREY,
    before: 160,
  })
);

// ---------- numbering ----------
const bulletConfig = (name, format, text) => ({
  reference: name,
  levels: [
    { level: 0, format, text, alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 420, hanging: 280 } } } },
    { level: 1, format, text, alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 840, hanging: 280 } } } },
  ],
});

const doc = new Document({
  creator: "exp-code",
  title: "Connexion automatisée et discrète à un téléphone depuis une application PC maison",
  description: "Comparatif des solutions de connexion distante mobile, avantages et limites",
  styles: {
    default: {
      document: { run: { font: BODY, size: SZ } },
      heading1: { run: { font: BODY, size: 30, bold: true, color: ACCENT } },
      heading2: { run: { font: BODY, size: 24, bold: true, color: ACCENT_LIGHT } },
    },
  },
  numbering: {
    config: [
      bulletConfig("puces", "bullet", "•"),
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
              children: [new TextRun({ text: "Accès distant mobile — note technique", size: 16, color: GREY, font: BODY })],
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
  fs.writeFileSync("Connexion-telephone-distant-rapport.docx", buf);
  console.log("written");
});
