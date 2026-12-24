'use strict';

/**
 * Relais d'accès distant.
 *
 * Deux rôles, deux chemins, une authentification mutuelle par certificat :
 *   /agent/<id>   l'appareil se déclare ; il n'expose aucun port
 *   /client       l'opérateur s'attache à un appareil
 *
 * Le relais ne décode pas les commandes : il aiguille les trames et applique
 * l'ACL, les jetons de session à durée de vie, le quota de sessions et l'audit.
 * Il ne contient donc aucune logique métier, ce qui limite la surface d'attaque.
 */

const crypto = require('crypto');
const fs = require('fs');
const https = require('https');
const path = require('path');
const { WebSocketServer, WebSocket } = require('ws');

const CONF = {
  // mtls : certificat client obligatoire (défaut)
  // token : simple jeton partagé, pour un usage à un seul opérateur
  auth: process.env.AUTH || 'mtls',
  token: process.env.TOKEN || '',
  port: Number(process.env.PORT || 8443),
  tlsDir: process.env.TLS_DIR || path.join(__dirname, '..', 'pki'),
  aclFile: process.env.ACL_FILE || path.join(__dirname, '..', 'acl.json'),
  auditFile: process.env.AUDIT_FILE || path.join(__dirname, '..', 'audit.log'),
  sessionTtlMs: Number(process.env.SESSION_TTL_MS || 15 * 60 * 1000),
  maxSessionsPerDevice: Number(process.env.MAX_SESSIONS || 2),
  heartbeatMs: Number(process.env.HEARTBEAT_MS || 25_000),
};

function log(...args) {
  console.log(new Date().toISOString(), ...args);
}

function audit(event, data) {
  const line = JSON.stringify({ ts: new Date().toISOString(), event, ...data });
  fs.appendFile(CONF.auditFile, line + '\n', () => {});
}

function sameToken(given) {
  const a = Buffer.from(given || '');
  const b = Buffer.from(CONF.token);
  return a.length === b.length && crypto.timingSafeEqual(a, b);
}

function fatal(msg) {
  console.error('fatal:', msg);
  process.exit(1);
}

// --- ACL : { "client:<nom>": ["<idAppareil>"|"*"] } -------------------------
let acl = {};
try {
  acl = JSON.parse(fs.readFileSync(CONF.aclFile, 'utf8'));
} catch {
  log('ACL absente ou illisible, tout est refusé');
}

function allowed(clientName, deviceId) {
  const rules = acl[`client:${clientName}`];
  if (!rules) return false;
  return rules.includes('*') || rules.includes(deviceId);
}

// --- PKI --------------------------------------------------------------------
function readTls() {
  const need = ['ca.pem', 'server.pem', 'server.key'];
  for (const f of need) {
    if (!fs.existsSync(path.join(CONF.tlsDir, f))) fatal(`certificat manquant : ${f}`);
  }
  return {
    ca: fs.readFileSync(path.join(CONF.tlsDir, 'ca.pem')),
    cert: fs.readFileSync(path.join(CONF.tlsDir, 'server.pem')),
    key: fs.readFileSync(path.join(CONF.tlsDir, 'server.key')),
  };
}

/** CN du certificat client : « agent:<id> » ou « client:<nom> ». */
function certIdentity(socket) {
  const cert = socket.getPeerCertificate?.();
  if (!cert || !cert.subject) return null;
  const cn = cert.subject.CN || '';
  const [role, ...rest] = cn.split(':');
  const name = rest.join(':');
  if (!name || (role !== 'agent' && role !== 'client')) return null;
  return { role, name };
}

// --- état -------------------------------------------------------------------
const agents = new Map(); // deviceId -> socket
const sessions = new Map(); // sessionId -> { deviceId, client, timer, bytes }
let sessionSeq = 0;

const wss = new WebSocketServer({ noServer: true });

function send(ws, obj) {
  if (ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(obj));
}

function closeSessionsOf(deviceId, reason) {
  for (const [id, s] of sessions) {
    if (s.deviceId !== deviceId) continue;
    send(s.client, { t: 'session.end', id, reason });
    clearTimeout(s.timer);
    sessions.delete(id);
    audit('session.end', { id, device: deviceId, reason });
  }
}

function sessionCount(deviceId) {
  let n = 0;
  for (const s of sessions.values()) if (s.deviceId === deviceId) n++;
  return n;
}

function heartbeat(ws) {
  ws.isAlive = true;
  ws.on('pong', () => { ws.isAlive = true; });
}

const sweeper = setInterval(() => {
  for (const ws of wss.clients) {
    if (ws.isAlive === false) { ws.terminate(); continue; }
    ws.isAlive = false;
    ws.ping();
  }
}, CONF.heartbeatMs);

wss.on('close', () => clearInterval(sweeper));

// --- connexions -------------------------------------------------------------
wss.on('connection', (ws, req, ident) => {
  heartbeat(ws);

  if (ident.role === 'agent') {
    const id = ident.name;
    const previous = agents.get(id);
    if (previous && previous !== ws) {
      send(previous, { t: 'replaced' });
      previous.close(4001, 'remplacé');
      closeSessionsOf(id, 'appareil reconnecté');
    }
    agents.set(id, ws);
    send(ws, { t: 'hello', role: 'agent', id });
    audit('agent.online', { device: id, ip: req.socket.remoteAddress });
    log('agent en ligne', id);

    ws.on('message', (data, isBinary) => {
      // trame montante : vers le client de la session correspondante
      for (const s of sessions.values()) {
        if (s.deviceId === id) {
          s.bytes += data.length;
          if (s.client.readyState === WebSocket.OPEN) s.client.send(data, { binary: isBinary });
        }
      }
    });

    ws.on('close', () => {
      agents.delete(id);
      closeSessionsOf(id, 'appareil hors ligne');
      audit('agent.offline', { device: id });
      log('agent hors ligne', id);
    });

    return;
  }

  // client
  const clientName = ident.name;
  send(ws, { t: 'hello', role: 'client' });

  ws.on('message', (raw, isBinary) => {
    if (process.env.DEBUG_FRAMES) log('client frame', isBinary ? 'bin' : String(raw).slice(0, 80));
    if (isBinary) {
      // trame descendante binaire : vers l'appareil de sa session
      for (const s of sessions.values()) {
        if (s.client === ws && agents.has(s.deviceId)) {
          agents.get(s.deviceId).send(raw, { binary: true });
        }
      }
      return;
    }

    let msg;
    try { msg = JSON.parse(raw.toString()); } catch { return send(ws, { t: 'error', e: 'json' }); }

    switch (msg.cmd) {
      case 'attach': {
        const deviceId = String(msg.device || '');
        if (!allowed(clientName, deviceId)) {
          audit('attach.refus', { client: clientName, device: deviceId });
          return send(ws, { t: 'error', e: 'acl', device: deviceId });
        }
        const agent = agents.get(deviceId);
        if (!agent || agent.readyState !== WebSocket.OPEN) {
          return send(ws, { t: 'offline', device: deviceId });
        }
        if (sessionCount(deviceId) >= CONF.maxSessionsPerDevice) {
          return send(ws, { t: 'error', e: 'trop_de_sessions', device: deviceId });
        }
        const id = `s${++sessionSeq}`;
        const timer = setTimeout(() => {
          const s = sessions.get(id);
          if (!s) return;
          sessions.delete(id);
          send(ws, { t: 'session.end', id, reason: 'expiration' });
          audit('session.expire', { id, device: deviceId });
        }, CONF.sessionTtlMs);

        sessions.set(id, { deviceId, client: ws, timer, bytes: 0 });
        send(ws, { t: 'session', id, device: deviceId, ttl: CONF.sessionTtlMs });
        send(agent, { t: 'session.start', id, client: clientName });
        audit('session.start', { id, device: deviceId, client: clientName });
        return;
      }
      case 'detach': {
        for (const [id, s] of sessions) {
          if (s.client !== ws) continue;
          // session marquée close mais conservée le temps que les réponses en vol
          // arrivent : sinon un script qui enchaîne les commandes perd la dernière.
          clearTimeout(s.timer);
          s.closing = true;
          send(ws, { t: 'session.end', id, reason: 'détaché' });
          audit('session.end', { id, device: s.deviceId, reason: 'client' });
          setTimeout(() => sessions.delete(id), 600);
        }
        return;
      }
      case 'list': {
        // inventaire filtré par l'ACL du client
        const visible = [...agents.keys()].filter((d) => allowed(clientName, d));
        return send(ws, { t: 'devices', devices: visible });
      }
      case 'to-device': {
        // message de contrôle adressé directement à l'appareil, sans session
        if (allowed(clientName, msg.device) && agents.has(msg.device)) {
          agents.get(msg.device).send(JSON.stringify(msg.payload || {}));
        }
        return;
      }
      default: {
        // trame de commande : aiguillée vers l'appareil de la session du client
        let forwarded = 0;
        for (const s of sessions.values()) {
          if (s.client !== ws) continue;
          const agent = agents.get(s.deviceId);
          if (agent && agent.readyState === WebSocket.OPEN) {
            agent.send(raw.toString());
            forwarded++;
          }
        }
        if (forwarded === 0) send(ws, { t: 'error', e: 'aucune_session' });
        return;
      }
    }
  });

  ws.on('close', () => {
    for (const [id, s] of sessions) {
      if (s.client !== ws) continue;
      clearTimeout(s.timer);
      sessions.delete(id);
      audit('session.end', { id, device: s.deviceId, reason: 'client parti' });
    }
  });
});

// --- serveur TLS ------------------------------------------------------------
const tls = readTls();
const server = https.createServer({
  ...tls,
  requestCert: true,
  // en mode jeton, un client sans certificat doit pouvoir terminer la poignée
  rejectUnauthorized: CONF.auth === 'mtls',
  minVersion: 'TLSv1.2',
});

server.on('request', (req, res) => {
  if (req.url === '/healthz') {
    res.writeHead(200, { 'content-type': 'application/json' });
    return res.end(JSON.stringify({ ok: true, agents: agents.size, sessions: sessions.size }));
  }
  res.writeHead(404).end();
});

server.on('upgrade', (req, socket, head) => {
  const url = new URL(req.url, 'https://relais');
  let ident = certIdentity(req.socket);

  if (!ident) {
    if (CONF.auth !== 'token') {
      socket.write('HTTP/1.1 401 Certificat requis\r\n\r\n');
      return socket.destroy();
    }
    if (!sameToken(url.searchParams.get('t'))) {
      socket.write('HTTP/1.1 401 Jeton invalide\r\n\r\n');
      return socket.destroy();
    }
    const role = url.searchParams.get('role');
    const name = role === 'agent' ? url.searchParams.get('id') : url.searchParams.get('name');
    if (!role || !name || (role !== 'agent' && role !== 'client')) {
      socket.write('HTTP/1.1 400 Identité incomplète\r\n\r\n');
      return socket.destroy();
    }
    ident = { role, name };
  }
  if (ident.role === 'agent' && url.pathname !== '/agent') {
    socket.write('HTTP/1.1 403 Mauvais chemin pour un agent\r\n\r\n');
    return socket.destroy();
  }
  if (ident.role === 'client' && url.pathname !== '/client') {
    socket.write('HTTP/1.1 403 Mauvais chemin pour un client\r\n\r\n');
    return socket.destroy();
  }
  wss.handleUpgrade(req, socket, head, (ws) => wss.emit('connection', ws, req, ident));
});

if (CONF.auth === 'token' && !CONF.token) fatal('AUTH=token sans TOKEN');

server.listen(CONF.port, () => {
  log(`relais à l'écoute sur ${CONF.port} (authentification : ${CONF.auth})`);
  audit('relay.start', { port: CONF.port });
});

for (const sig of ['SIGINT', 'SIGTERM']) {
  process.on(sig, () => {
    log('arrêt demandé');
    for (const s of sessions.values()) send(s.client, { t: 'session.end', reason: 'relais arrêté' });
    wss.close();
    server.close(() => process.exit(0));
    setTimeout(() => process.exit(0), 2_000).unref();
  });
}
