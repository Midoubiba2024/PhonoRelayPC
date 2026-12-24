# Relais d'accès distant

Serveur WSS à authentification mutuelle. L'appareil se connecte en sortant, aucun
port n'est ouvert chez lui ; l'opérateur s'attache ensuite à un appareil autorisé.

Le relais **ne décode pas** les commandes : il aiguille, applique l'ACL, délivre
des sessions à durée de vie courte, plafonne les sessions et journalise.

## Démarrage

```bash
npm install
./gen-pki.sh pki                  # PKI de test : CA, serveur, un agent, un client
cp acl.example.json acl.json      # puis adapter les appareils autorisés
sudo PORT=8443 npm start
```

En production, la PKI se crée à la main et les certificats par appareil sont
révoqués un à un ; `gen-pki.sh` sert aux essais.

## Deux modes d'authentification

| Mode | Mise en place | Pour qui |
|---|---|---|
| `AUTH=mtls` (défaut) | un certificat par appareil et par opérateur | plusieurs appareils, plusieurs opérateurs, révocation fine |
| `AUTH=token` | un jeton partagé, passé en paramètre d'URL | un opérateur, un ou deux appareils, mise en route rapide |

En mode jeton, le TLS reste actif et le certificat **serveur** reste vérifié : on
ne perd que le chiffrement… non, on ne perd que l'authentification par certificat.
L'identité passe alors en clair dans l'URL (`role`, `id` ou `name`) et le jeton
doit être long et secret. Le mode jeton ne sait pas révoquer un seul appareil :
on change le jeton, tout le monde se réauthentifie.

```bash
AUTH=token TOKEN="$(openssl rand -hex 24)" npm start
```

## Configuration (variables d'environnement)

| Variable | Défaut | Rôle |
|---|---|---|
| `AUTH` | `mtls` | `mtls` ou `token` |
| `TOKEN` | — | jeton partagé, obligatoire si `AUTH=token` |
| `PORT` | 8443 | port d'écoute |
| `TLS_DIR` | `./pki` | `ca.pem`, `server.pem`, `server.key` |
| `ACL_FILE` | `./acl.json` | appareils autorisés par identité |
| `SESSION_TTL_MS` | 900000 | durée de vie d'une session |
| `MAX_SESSIONS` | 2 | sessions simultanées par appareil |
| `AUDIT_FILE` | `./audit.log` | journal JSONL |
| `HEARTBEAT_MS` | 25000 | période du ping de vivacité |

## ACL

```json
{ "client:laptop": ["dev1"], "client:atelier": ["*"] }
```

Une identité sans entrée ne voit rien. `*` autorise tous les appareils.

## Protocole

- `/agent` : l'appareil, identité `agent:<id>`.
- `/client` : l'opérateur, identité `client:<nom>`.
- Contrôle opérateur : `attach`, `detach`, `list`, `to-device`.
- Toute autre trame de commande est transmise telle quelle à l'appareil de la
  session ; les trames binaires suivent le même chemin.
- Signaux du relais : `hello`, `session`, `session.end`, `offline`, `error`,
  `devices`, `replaced`.

## Essai complet, sans téléphone

```bash
npm test                                   # 15 vérifications mTLS, PKI temporaire
node test/e2e-token.js                     # 5 vérifications en mode jeton
node test/fake-agent.js --id dev1 --url wss://localhost:8443 &
node cli/cli.js --device dev1 --url wss://localhost:8443
```

Le client lit ses commandes sur l'entrée standard (`ping`, `tap 540 1200`,
`cap`, `video screen 720 30`, `quit`).

## Déploiement

`deploy/relay.service` (systemd, durci) et `deploy/nginx.conf` (variante derrière
un frontal TLS, à adapter pour que le relais écoute en clair sur la boucle locale).

## Exploitation

- `GET /healthz` : nombre d'appareils et de sessions.
- Révoquer un appareil : `openssl ca -revoke pki/agent_x/cert.pem` puis
  rechargement ; en test, supprimer l'entrée d'ACL suffit à couper l'accès.
- Un appareil qui se reconnecte remplace l'ancienne connexion et ferme ses
  sessions (`replaced`).
