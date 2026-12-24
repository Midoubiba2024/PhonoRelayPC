# Agent d'accès distant — Android

Agent qui répond à l'architecture « zero-touch » : service discret, transport
sortant mTLS, capture d'écran sans dialogue de consentement quand l'appops est
posé, injection d'entrées, caméra, et ré-armement au démarrage par module Magisk.

Compagnon de `provision.sh` (dossier parent) et du document d'architecture.

---

## 1. Ce que fait l'agent

- Connexion **sortante** WSS avec authentification mutuelle vers ton relais.
- Commandes de contrôle : ping, info, shell root, tap, swipe, texte, touches,
  réveil, veille, verrouillage, capture PNG, flux vidéo H.264 écran ou caméra.
- Service de premier plan type `dataSync`, canal de notification muet, verrou
  partiel anti-Doze, relance au boot par `module/service.sh`.
- Installé en `/system/priv-app` : `INJECT_EVENTS`, `WRITE_SECURE_SETTINGS`,
  `READ_LOGS` et `DUMP` sont accordées par l'allowlist, sans dialogue.

## 2. Compiler

```bash
export ANDROID_HOME=/chemin/vers/Android/Sdk   # plateforme 35, build-tools récents
export JAVA_HOME=/chemin/vers/jdk-17-ou-21
./gradlew assembleDebug                        # ou : gradle assembleDebug
```

Sans wrapper installé, un Gradle 8.9 avec JDK 17/21 convient (AGP 8.6.1).

## 3. Empaqueter le module

```bash
cd module && ./build-module.sh     # produit ../remote_agent.zip
```

Le zip contient l'APK, l'allowlist de permissions privilégiées et le script de
démarrage. À flasher depuis Magisk, puis **redémarrer** : les permissions
privilégiées ne s'appliquent qu'après redémarrage, et l'APK doit être
(re)installé depuis `/system/priv-app`.

## 4. Configurer

1. `adb push agent.conf.example /data/adb/remote_agent/agent.conf` puis adapter
   l'URL `wss://…` du relais.
2. Déposer dans `/data/data/com.exemple.agent/files/tls/` :
   - `client.p12` — certificat client, keystore PKCS12, mot de passe `changeit`
   - `ca.pem` — autorité ayant signé le serveur et les clients
3. Accorder la capture sans dialogue (déjà faite par `provision.sh`) :
   `appops set com.exemple.agent PROJECT_MEDIA allow`
4. Démarrer une fois à la main : `am start-foreground-service -n
   com.exemple.agent/.AgentService -a com.exemple.agent.START`

## 5. Protocole

Texte JSON pour les commandes, binaire brut pour la vidéo.

Requête : `{"id":"<uuid>","cmd":"tap","a":{…}}`
Réponse : `{"id":"<uuid>","t":"res","ok":true,…}` ou `{"ok":false,"e":"motif"}`

| Commande | Paramètres | Effet |
|---|---|---|
| `ping` | — | vivacité |
| `info` | — | modèle, SDK, état, batterie |
| `shell` | `cmd` | exécution root, sortie tronquée à 64 kio |
| `tap` / `swipe` | `x,y` / `x1,y1,x2,y2,ms` | injection de toucher |
| `text` / `key` | `s` / `code` | texte, `keyevent` |
| `wake` `sleep` `lock` | — | état de l'appareil |
| `lock.off` | `old` (code actuel) | neutralise le verrouillage automatique |
| `lock.on` | — | rétablit le verrouillage |
| `lock.status` | — | état du verrouillage et des délais |
| `cap` | — | PNG en base64 |
| `video.start` | `source`(`screen`\|`camera`), `max`, `fps`, `bitrate` | ouvre un flux |
| `video.stop`, `keyframe` | — | ferme, force une image clé |

Trames vidéo : `{"t":"video.meta","key":<bool>}` puis un **message binaire** avec
l'unité H.264. Le client réassemble et décode ; `key=true` marque le début.

## 5 bis. Verrouillage automatique

`lock.off` combine trois mécanismes : `setKeyguardDisabled` si l'agent est Device
Owner, `locksettings set-disabled true` sinon, et la neutralisation des délais
(`lock_screen_lock_after_timeout` à 0, `screen_off_timeout` au maximum,
`svc power stayon true`). L'agent réapplique au démarrage et toutes les 5 minutes
si le verrouillage revient.

Un redémarrage est nécessaire pour que l'écran de verrouillage disparaisse : il
n'est relu qu'à sa recréation. Sans code d'écran, les clés ADB redeviennent
lisibles avant tout déverrouillage — le blocage FBE décrit au point 6 disparaît.

En secours, sans agent : `../nolock.sh` fait la même chose par ADB.

## 6. Limites connues

- Sans `appops PROJECT_MEDIA allow`, la capture demande un consentement : le
  service répond `no_consent` et l'activité `MainActivity` permet de le donner.
- Avant le premier déverrouillage (FBE), rien ne tourne encore : le service
  démarre après l'ouverture de session.
- Le root est requis pour `input` et `screencap` ; sans lui, l'agent se connecte
  mais les commandes d'entrée et de capture échouent.
- Android 15 interdit de démarrer un service `camera`/`mediaProjection` depuis
  `BOOT_COMPLETED` : le module démarre en `dataSync`, les types sont ajoutés
  ensuite à la demande.
- `RECORD_AUDIO` est déclarée mais l'agent ne transporte pas encore d'audio :
  l'ajout se fait au niveau du client (scrcpy le gère déjà).

## 7. Arborescence

```
agent/
├─ app/src/main/java/com/exemple/agent/
│  ├─ AgentService.kt     service, répartiteur de commandes
│  ├─ NetClient.kt        WSS mTLS, back-off, battement
│  ├─ ScreenCapture.kt    projection, trois étages de consentement
│  ├─ CameraCapture.kt    caméra Camera2 sur surface d'encodeur
│  ├─ Encoder.kt          H.264, repérage des images clés
│  ├─ Shell.kt            root, injection, états
│  ├─ BootReceiver.kt     boot + relance différée
│  ├─ AdminReceiver.kt    appui Device Owner
│  └─ MainActivity.kt     écran d'appoint, consentement unique
└─ module/                empaquetage Magisk (priv-app + allowlist + surpervision)
```
