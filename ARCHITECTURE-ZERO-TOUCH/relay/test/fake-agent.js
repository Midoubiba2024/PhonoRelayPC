'use strict';

/**
 * Faux appareil, pour essayer le relais et le client sans téléphone.
 * Reproduit le protocole de l'agent : ping, info, cap, video.start/stop.
 *
 *   node test/fake-agent.js [--id dev1] [--url wss://localhost:8443] [--pki ./pki]
 */

const fs = require('fs');
const path = require('path');
const WebSocket = require('ws');

const arg = (n, d) => {
  const i = process.argv.indexOf(`--${n}`);
  return i > 0 && process.argv[i + 1] ? process.argv[i + 1] : d;
};

const id = arg('id', 'dev1');
const url = arg('url', 'wss://localhost:8443').replace(/\/$/, '');
const pki = path.resolve(arg('pki', path.join(__dirname, '..', 'pki')));
const dir = path.join(pki, `agent_${id}`);

const ws = new WebSocket(`${url}/agent`, {
  ca: fs.readFileSync(path.join(pki, 'ca.pem')),
  cert: fs.readFileSync(path.join(dir, 'cert.pem')),
  key: fs.readFileSync(path.join(dir, 'key.pem')),
  servername: 'localhost',
});

let video = null;

ws.on('open', () => console.log(`faux appareil ${id} en ligne`));

ws.on('message', (data, isBinary) => {
  if (isBinary) return;
  const m = JSON.parse(String(data));
  if (!m.cmd) return; // session.start / session.end : signaux du relais
  switch (m.cmd) {
    case 'ping':
      return ws.send(JSON.stringify({ id: m.id, t: 'res', ok: true, pong: true }));
    case 'info':
      return ws.send(JSON.stringify({ id: m.id, t: 'res', ok: true, data: { model: 'faux', sdk: 35 } }));
    case 'cap':
      return ws.send(JSON.stringify({ id: m.id, t: 'res', ok: true, data: Buffer.alloc(400, 7).toString('base64') }));
    case 'video.start':
      ws.send(JSON.stringify({ id: m.id, t: 'res', ok: true, data: { w: 720, h: 1280 } }));
      clearInterval(video);
      video = setInterval(() => {
        ws.send(JSON.stringify({ t: 'video.meta', key: false }));
        ws.send(Buffer.alloc(1024, 1), { binary: true });
      }, 100);
      return;
    case 'video.stop':
      clearInterval(video);
      video = null;
      return ws.send(JSON.stringify({ id: m.id, t: 'res', ok: true }));
    default:
      return ws.send(JSON.stringify({ id: m.id, t: 'res', ok: false, e: 'inconnu' }));
  }
});

ws.on('close', () => { clearInterval(video); process.exit(0); });
