'use strict';

/**
 * Variante sans certificat client : authentification par jeton partagé.
 * Le serveur reste en TLS, la vérification du certificat serveur est conservée.
 */

const { spawn } = require('child_process');
const fs = require('fs');
const path = require('path');
const WebSocket = require('ws');

const ROOT = path.join(__dirname, '..');
const PKI = path.join(ROOT, 'pki');
const TOKEN = 'jeton-de-test';
const PORT = 18500;
let failures = 0;
const ok = (l) => console.log('  ok  ', l);
const ko = (l, d) => { failures++; console.error('  KO  ', l, d ? `— ${d}` : ''); };
const wait = (ms) => new Promise((r) => setTimeout(r, ms));

const once = (ws, pred, ms = 4000) => new Promise((res, rej) => {
  const t = setTimeout(() => rej(new Error('délai dépassé')), ms);
  const h = (d) => { if (!pred(String(d))) return; clearTimeout(t); ws.off('message', h); res(String(d)); };
  ws.on('message', h);
});

const ca = () => fs.readFileSync(path.join(PKI, 'ca.pem'));

async function main() {
  const srv = spawn(process.execPath, [path.join(ROOT, 'src', 'server.js')], {
    env: { ...process.env, PORT: String(PORT), AUTH: 'token', TOKEN,
      TLS_DIR: PKI, ACL_FILE: path.join(ROOT, 'acl.test.json'), AUDIT_FILE: path.join(ROOT, 'audit.test.log') },
    stdio: ['ignore', 'pipe', 'pipe'],
  });
  srv.stderr.on('data', (d) => process.stderr.write(`[serveur] ${d}`));
  await wait(1200);

  try {
    // 1. jeton faux : rejet
    const bad = new WebSocket(`wss://localhost:${PORT}/agent?t=faux&role=agent&id=dev1`, { ca: ca(), servername: 'localhost' });
    const refused = await new Promise((r) => { bad.on('open', () => r(false)); bad.on('error', () => r(true)); });
    refused ? ok('jeton invalide rejeté') : ko('jeton invalide accepté');

    // 2. agent avec jeton valide
    const agent = new WebSocket(`wss://localhost:${PORT}/agent?t=${TOKEN}&role=agent&id=dev1`, { ca: ca(), servername: 'localhost' });
    await new Promise((r) => agent.on('open', r));
    ok('agent accepté sans certificat');
    agent.on('message', (d) => {
      const m = JSON.parse(String(d));
      if (m.cmd === 'ping') agent.send(JSON.stringify({ id: m.id, t: 'res', ok: true, pong: true }));
    });

    // 3. client avec jeton valide, appairage et aller-retour
    const client = new WebSocket(`wss://localhost:${PORT}/client?t=${TOKEN}&role=client&name=laptop`, { ca: ca(), servername: 'localhost' });
    await new Promise((r) => client.on('open', r));
    await once(client, (m) => m.includes('hello'));
    client.send(JSON.stringify({ cmd: 'attach', device: 'dev1' }));
    const sess = JSON.parse(await once(client, (m) => m.includes('"session"')));
    sess.t === 'session' ? ok('session ouverte en mode jeton') : ko('session attendue', sess.t);

    client.send(JSON.stringify({ id: 'k1', cmd: 'ping', a: {} }));
    const rep = JSON.parse(await once(client, (m) => m.includes('"k1"')));
    rep.pong ? ok('commande acheminée') : ko('réponse incorrecte');

    client.close(); agent.close();
    await wait(200);
    const audit = fs.readFileSync(path.join(ROOT, 'audit.test.log'), 'utf8');
    audit.includes('agent.online') ? ok('audit alimenté') : ko('audit absent');
  } catch (e) {
    ko('exception', e.message);
  } finally {
    srv.kill();
  }

  console.log(failures === 0 ? '\nTOUT EST VERT' : `\n${failures} échec(s)`);
  process.exit(failures === 0 ? 0 : 1);
}

main();
