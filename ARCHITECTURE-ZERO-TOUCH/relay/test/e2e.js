'use strict';

/**
 * Test de bout en bout du relais, sans téléphone.
 *
 * Un faux agent et un faux client parlent au vrai serveur, en mTLS, avec la PKI
 * de test. On vérifie : appairage refusé hors ACL, appairage accepté, aller-retour
 * d'une commande, acheminement d'une trame binaire, puis fermeture propre.
 */

const { spawn, spawnSync } = require('child_process');
const fs = require('fs');
const path = require('path');
const WebSocket = require('ws');

const ROOT = path.join(__dirname, '..');
const PKI = path.join(ROOT, 'pki');
const ACL = path.join(ROOT, 'acl.test.json');
const AUDIT = path.join(ROOT, 'audit.test.log');
const PORT = 18443;

let failures = 0;
const ok = (label) => console.log('  ok  ', label);
const ko = (label, detail) => {
  failures++;
  console.error('  KO  ', label, detail ? `— ${detail}` : '');
};

function wsFor(role, cn, port = PORT) {
  const dir = path.join(PKI, cn.replace(':', '_'));
  return new WebSocket(`wss://localhost:${port}/${role}`, {
    ca: fs.readFileSync(path.join(PKI, 'ca.pem')),
    cert: fs.readFileSync(path.join(dir, 'cert.pem')),
    key: fs.readFileSync(path.join(dir, 'key.pem')),
    servername: 'localhost',
    rejectUnauthorized: true,
  });
}

const wait = (ms) => new Promise((r) => setTimeout(r, ms));

async function startServer(port, extraEnv) {
  const proc = spawn(process.execPath, [path.join(ROOT, 'src', 'server.js')], {
    env: { ...process.env, PORT: String(port), ACL_FILE: ACL, AUDIT_FILE: AUDIT, TLS_DIR: PKI, ...extraEnv },
    stdio: ['ignore', 'pipe', 'pipe'],
  });
  proc.stderr.on('data', (d) => process.stderr.write(`[serveur] ${d}`));
  for (let i = 0; i < 60; i++) {
    const alive = await new Promise((resolve) => {
      const req = require('https').get(
        {
          host: 'localhost', port, path: '/healthz',
          ca: fs.readFileSync(path.join(PKI, 'ca.pem')),
          cert: fs.readFileSync(path.join(PKI, 'agent_dev1', 'cert.pem')),
          key: fs.readFileSync(path.join(PKI, 'agent_dev1', 'key.pem')),
          servername: 'localhost',
        },
        (res) => { res.resume(); resolve(res.statusCode === 200); }
      );
      req.on('error', () => resolve(false));
    });
    if (alive) return proc;
    await wait(150);
  }
  throw new Error('serveur non disponible');
}

function once(ws, predicate, timeoutMs = 4000) {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error('délai dépassé')), timeoutMs);
    const handler = (data, isBinary) => {
      const payload = isBinary ? data : String(data);
      if (!predicate(payload)) return;
      clearTimeout(timer);
      ws.off('message', handler);
      resolve(payload);
    };
    ws.on('message', handler);
  });
}

async function main() {
  // PKI et ACL de test
  const gen = spawnSync('bash', [path.join(ROOT, 'gen-pki.sh')], { stdio: 'ignore' });
  if (gen.status !== 0) throw new Error('génération de la PKI échouée');

  fs.writeFileSync(ACL, JSON.stringify({ 'client:laptop': ['dev1'] }));
  fs.rmSync(AUDIT, { force: true });
  fs.mkdirSync(path.join(PKI, 'bad'), { recursive: true });
  fs.copyFileSync(path.join(PKI, 'client_laptop', 'cert.pem'), path.join(PKI, 'bad', 'cert.pem'));
  fs.copyFileSync(path.join(PKI, 'client_laptop', 'key.pem'), path.join(PKI, 'bad', 'key.pem'));

  const server = await startServer(PORT, {});

  try {
    // 1. appairage vers un appareil absent
    const client = wsFor('client', 'client:laptop');
    await new Promise((r) => client.on('open', r));
    ok('client authentifié');

    client.send(JSON.stringify({ cmd: 'attach', device: 'dev1' }));
    const offline = JSON.parse(await once(client, (m) => m.includes('offline'), 4000));
    offline.t === 'offline' ? ok('appareil absent signalé hors ligne') : ko('offline attendu', offline.t);

    // 2. agent en ligne
    const agent = wsFor('agent', 'agent:dev1');
    await new Promise((r) => agent.on('open', r));
    ok('agent authentifié');

    // l'agent répond pong à tout ping reçu
    agent.on('message', (data, isBinary) => {
      if (isBinary) return;
      const m = JSON.parse(String(data));
      if (m.cmd === 'ping') agent.send(JSON.stringify({ id: m.id, t: 'res', ok: true, pong: true }));
    });

    // 3. appairage autorisé
    client.send(JSON.stringify({ cmd: 'attach', device: 'dev1' }));
    const session = JSON.parse(await once(client, (m) => m.includes('"session"'), 4000));
    session.t === 'session' && session.device === 'dev1'
      ? ok('session ouverte avec jeton et TTL')
      : ko('session attendue', session.t);
    session.ttl > 0 ? ok('TTL présent') : ko('TTL absent');

    // 4. aller-retour d'une commande
    client.send(JSON.stringify({ id: 'x1', cmd: 'ping', a: {} }));
    const reply = JSON.parse(await once(client, (m) => m.includes('"x1"'), 4000));
    reply.ok && reply.pong ? ok('commande acheminée et réponse rendue') : ko('réponse incorrecte', JSON.stringify(reply));

    // 5. trame binaire descendante puis montante
    const bin = Buffer.from([0, 1, 2, 3, 250]);
    const gotDown = once(agent, () => true, 4000).catch(() => null);
    client.send(bin, { binary: true });
    const down = await gotDown;
    down && Buffer.compare(Buffer.from(down), bin) === 0 ? ok('trame binaire descendante intacte') : ko('trame descendante altérée');

    const upWait = once(client, () => true, 4000).catch(() => null);
    agent.send(bin, { binary: true });
    const up = await upWait;
    up && Buffer.compare(Buffer.from(up), bin) === 0 ? ok('trame binaire montante intacte') : ko('trame montante altérée');

    // 6. liste filtrée par ACL
    client.send(JSON.stringify({ cmd: 'list' }));
    const devices = JSON.parse(await once(client, (m) => m.includes('devices'), 4000));
    devices.devices.includes('dev1') ? ok('inventaire conforme à l ACL') : ko('inventaire vide');

    // 7. journal d'audit écrit
    await wait(300);
    const audit = fs.readFileSync(AUDIT, 'utf8');
    audit.includes('session.start') && audit.includes('agent.online')
      ? ok('audit alimenté')
      : ko('audit incomplet');

    // 8. coupure de l'appareil : les sessions tombent
    const ended = once(client, (m) => m.includes('session.end'), 4000);
    agent.close();
    const end = JSON.parse(await ended);
    end.reason ? ok(`session close à la déconnexion (${end.reason})`) : ko('fin de session attendue');

    // 9. ACL : appareil non listé pour ce client
    client.send(JSON.stringify({ cmd: 'attach', device: 'dev2' }));
    const acl = JSON.parse(await once(client, (m) => m.includes('"acl"'), 4000));
    acl.e === 'acl' ? ok('appairage refusé hors ACL') : ko('refus ACL attendu', acl.e);

    // 10. sans certificat : poignée de main refusée
    const anonymous = new WebSocket(`wss://localhost:${PORT}/client`, {
      ca: fs.readFileSync(path.join(PKI, 'ca.pem')), servername: 'localhost',
    });
    const rejected = await new Promise((resolve) => {
      anonymous.on('open', () => resolve(false));
      anonymous.on('error', () => resolve(true));
    });
    rejected ? ok('connexion sans certificat rejetée') : ko('anon accepté');

    client.close();

    // 11. quota et expiration, sur une seconde instance
    const strict = await startServer(PORT + 1, { MAX_SESSIONS: '1', SESSION_TTL_MS: '1200' });
    const a2 = wsFor('agent', 'agent:dev1', PORT + 1);
    await new Promise((r) => a2.on('open', r));
    await wait(200);
    const c1 = new WebSocket(`wss://localhost:${PORT + 1}/client`, {
      ca: fs.readFileSync(path.join(PKI, 'ca.pem')),
      cert: fs.readFileSync(path.join(PKI, 'client_laptop', 'cert.pem')),
      key: fs.readFileSync(path.join(PKI, 'client_laptop', 'key.pem')),
      servername: 'localhost',
    });
    await new Promise((r) => c1.on('open', r));
    c1.send(JSON.stringify({ cmd: 'attach', device: 'dev1' }));
    await once(c1, (m) => m.includes('"session"'), 4000);

    const c2 = new WebSocket(`wss://localhost:${PORT + 1}/client`, {
      ca: fs.readFileSync(path.join(PKI, 'ca.pem')),
      cert: fs.readFileSync(path.join(PKI, 'client_laptop', 'cert.pem')),
      key: fs.readFileSync(path.join(PKI, 'client_laptop', 'key.pem')),
      servername: 'localhost',
    });
    await new Promise((r) => c2.on('open', r));
    c2.send(JSON.stringify({ cmd: 'attach', device: 'dev1' }));
    const quota = JSON.parse(await once(c2, (m) => m.includes('trop_de_sessions'), 4000));
    quota.e === 'trop_de_sessions' ? ok('quota de sessions appliqué') : ko('quota attendu', quota.e);

    const expired = JSON.parse(await once(c1, (m) => m.includes('session.end'), 5000));
    expired.reason === 'expiration' ? ok('session expirée par TTL') : ko('expiration attendue', expired.reason);

    c1.close(); c2.close(); a2.close(); strict.kill();
  } catch (e) {
    ko('exception', e.message);
  } finally {
    server.kill();
  }

  console.log(failures === 0 ? '\nTOUT EST VERT' : `\n${failures} échec(s)`);
  process.exit(failures === 0 ? 0 : 1);
}

main();
