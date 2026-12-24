'use strict';

/**
 * Client de ligne de commande.
 *
 * Usage :
 *   node cli/cli.js --device dev1 [--video sortie.h264] [--url wss://hote:8443]
 *                   [--pki ./pki] [--cn client:laptop] [--token secret] [--name laptop]
 *
 * Les commandes se tapent sur l'entrée standard, une par ligne :
 *   ping
 *   tap 540 1200
 *   cap                    -> écrit une capture dans un fichier
 *   lock off [code] | lock on | lock status
 *   video screen 720 30
 *   video stop
 *
 * Seule l'identité portée par le certificat peut s'attacher : l'ACL du relais
 * décide des appareils visibles.
 */

const fs = require('fs');
const path = require('path');
const readline = require('readline');
const WebSocket = require('ws');

const args = process.argv.slice(2);
const opt = (name, def = null) => {
  const i = args.indexOf(`--${name}`);
  return i >= 0 && args[i + 1] ? args[i + 1] : def;
};

const device = opt('device');
if (!device) {
  console.error('--device est obligatoire');
  process.exit(2);
}

const url = opt('url', 'wss://localhost:8443').replace(/\/$/, '');
const pki = path.resolve(opt('pki', path.join(__dirname, '..', 'pki')));
const cn = opt('cn', 'client:laptop');
const videoFile = opt('video');
const token = opt('token');
const name = opt('name', cn.split(':').pop());

const read = (f) => fs.readFileSync(path.join(pki, cn.replace(':', '_'), f));

// mode jeton : pas de certificat client, l'identité passe en paramètres
const endpoint = token
  ? `${url}/client?t=${encodeURIComponent(token)}&role=client&name=${encodeURIComponent(name)}`
  : `${url}/client`;

const opts = {
  ca: fs.readFileSync(path.join(pki, 'ca.pem')),
  servername: opt('servername', 'localhost'),
};
if (!token) {
  opts.cert = read('cert.pem');
  opts.key = read('key.pem');
}

const ws = new WebSocket(endpoint, opts);

let pendingCap = null;
let videoStream = null;

const queue = [];

function send(payload) {
  const framed = JSON.stringify({ id: Math.random().toString(36).slice(2, 8), ...payload });
  if (ws.readyState === WebSocket.OPEN) ws.send(framed);
  else queue.push(framed);
}

ws.on('open', () => {
  console.log(`connecté au relais, appairage sur ${device}`);
  ws.send(JSON.stringify({ cmd: 'attach', device }));
  queue.splice(0).forEach((m) => ws.send(m));
});

ws.on('message', (data, isBinary) => {
  if (isBinary) {
    if (videoStream) videoStream.write(data);
    console.log(`[vidéo] ${data.length} octets`);
    return;
  }
  const msg = JSON.parse(String(data));
  switch (msg.t) {
    case 'session':
      console.log(`[session ${msg.id}] ouverte, expire dans ${Math.round(msg.ttl / 1000)} s`);
      return;
    case 'offline':
      console.error(`[hors ligne] ${msg.device}`);
      return;
    case 'error':
      console.error(`[erreur] ${msg.e}`);
      return;
    case 'session.end':
      console.log(`[session close] ${msg.reason}`);
      // laisse arriver les réponses en vol avant de sortir
      setTimeout(() => process.exit(0), 800);
    case 'video.meta':
      if (msg.key) console.log('[vidéo] image clé');
      return;
    case 'res': {
      if (msg.data && typeof msg.data === 'string' && msg.data.length > 256 && pendingCap) {
        fs.writeFileSync(pendingCap, Buffer.from(msg.data, 'base64'));
        console.log(`[capture] ${pendingCap}`);
        pendingCap = null;
        return;
      }
      console.log(JSON.stringify(msg));
      return;
    }
    default:
      console.log(JSON.stringify(msg));
  }
});

ws.on('close', () => process.exit(0));
ws.on('error', (e) => {
  console.error('erreur:', e.message);
  process.exit(1);
});

const rl = readline.createInterface({ input: process.stdin });

rl.on('line', (line) => {
  const [cmd, ...rest] = line.trim().split(/\s+/).filter(Boolean);
  if (!cmd) return;

  switch (cmd) {
    case 'quit':
      return send({ cmd: 'detach' });
    case 'tap':
      return send({ cmd: 'tap', a: { x: +rest[0], y: +rest[1] } });
    case 'swipe':
      return send({ cmd: 'swipe', a: { x1: +rest[0], y1: +rest[1], x2: +rest[2], y2: +rest[3], ms: +(rest[4] || 250) } });
    case 'text':
      return send({ cmd: 'text', a: { s: rest.join(' ') } });
    case 'key':
      return send({ cmd: 'key', a: { code: +rest[0] } });
    case 'shell':
      return send({ cmd: 'shell', a: { cmd: rest.join(' ') } });
    case 'cap': {
      pendingCap = path.join(process.cwd(), `capture-${Date.now()}.png`);
      return send({ cmd: 'cap' });
    }
    case 'lock':
      if (rest[0] === 'off') return send({ cmd: 'lock.off', a: { old: rest[1] || '' } });
      if (rest[0] === 'on') return send({ cmd: 'lock.on' });
      return send({ cmd: 'lock.status' });
    case 'video':
      if (rest[0] === 'stop') {
        videoStream?.end();
        videoStream = null;
        return send({ cmd: 'video.stop' });
      }
      if (videoFile) videoStream = fs.createWriteStream(videoFile);
      return send({ cmd: 'video.start', a: { source: rest[0] || 'screen', max: +(rest[1] || 720), fps: +(rest[2] || 30) } });
    default:
      return send({ cmd });
  }
});
