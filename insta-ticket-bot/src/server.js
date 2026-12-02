import http from 'node:http';
import crypto from 'node:crypto';
import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { loadConfig, missingRequired } from './config.js';
import { openStore } from './store.js';
import { createInstagramClient } from './instagram.js';
import { createBot } from './bot.js';

const PUBLIC_DIR = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'public');
const MAX_BODY = 1024 * 1024;

function safeEqual(a, b) {
  const ab = Buffer.from(a);
  const bb = Buffer.from(b);
  return ab.length === bb.length && crypto.timingSafeEqual(ab, bb);
}

export function verifySignature(rawBody, header, appSecret) {
  if (!header || !header.startsWith('sha256=')) return false;
  const expected = 'sha256=' + crypto.createHmac('sha256', appSecret).update(rawBody).digest('hex');
  return safeEqual(header, expected);
}

function readBody(req) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    let size = 0;
    req.on('data', (c) => {
      size += c.length;
      if (size > MAX_BODY) {
        reject(new Error('Body too large'));
        req.destroy();
      } else chunks.push(c);
    });
    req.on('end', () => resolve(Buffer.concat(chunks)));
    req.on('error', reject);
  });
}

function send(res, status, body, headers = {}) {
  const isString = typeof body === 'string' || Buffer.isBuffer(body);
  res.writeHead(status, {
    'Content-Type': isString ? 'text/plain; charset=utf-8' : 'application/json',
    ...headers,
  });
  res.end(isString ? body : JSON.stringify(body));
}

function isAdmin(req, password) {
  const [scheme, encoded] = (req.headers.authorization || '').split(' ');
  if (scheme !== 'Basic' || !encoded) return false;
  const [user, ...rest] = Buffer.from(encoded, 'base64').toString().split(':');
  return user === 'admin' && safeEqual(rest.join(':'), password);
}

const csvCell = (v) => {
  let s = v == null ? '' : String(v);
  if (/^[=+\-@]/.test(s)) s = `'${s}`; // stop spreadsheet formula injection
  return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
};

export function createApp({ config, bot, store, log = console }) {
  return async function handler(req, res) {
    const url = new URL(req.url, 'http://localhost');
    try {
      // --- Meta webhook verification (one-time handshake when you save the webhook URL) ---
      if (req.method === 'GET' && url.pathname === '/webhook') {
        const ok =
          url.searchParams.get('hub.mode') === 'subscribe' &&
          safeEqual(url.searchParams.get('hub.verify_token') || '', config.verifyToken);
        return ok ? send(res, 200, url.searchParams.get('hub.challenge') || '') : send(res, 403, 'Forbidden');
      }

      // --- Webhook events (comments + messages) ---
      if (req.method === 'POST' && url.pathname === '/webhook') {
        const raw = await readBody(req);
        if (!verifySignature(raw, req.headers['x-hub-signature-256'], config.appSecret)) {
          log.warn('[server] rejected webhook with bad signature');
          return send(res, 401, 'Bad signature');
        }
        let body;
        try {
          body = JSON.parse(raw.toString('utf8'));
        } catch {
          return send(res, 400, 'Bad JSON');
        }
        send(res, 200, 'EVENT_RECEIVED'); // answer Meta fast, then do the work
        const results = await bot.handleWebhook(body);
        if (results.some((r) => !r.startsWith('ignored'))) log.info('[server] webhook:', results.join(', '));
        return;
      }

      if (url.pathname === '/health') return send(res, 200, { ok: true });

      // --- Admin dashboard ---
      if (url.pathname === '/' || url.pathname.startsWith('/admin')) {
        if (!isAdmin(req, config.adminPassword)) {
          return send(res, 401, 'Login required', { 'WWW-Authenticate': 'Basic realm="Ticket admin"' });
        }
        if (url.pathname === '/admin/api/participants') {
          return send(res, 200, {
            keyword: config.keyword,
            participants: store.listParticipants().reverse(),
          });
        }
        if (url.pathname === '/admin/participants.csv') {
          const cols = ['ticketId', 'username', 'name', 'igsid', 'mediaId', 'commentId', 'createdAt'];
          const rows = store.listParticipants().map((p) => cols.map((c) => csvCell(p[c])).join(','));
          return send(res, 200, [cols.join(','), ...rows].join('\n'), {
            'Content-Type': 'text/csv; charset=utf-8',
            'Content-Disposition': 'attachment; filename="participants.csv"',
          });
        }
        if (url.pathname === '/' || url.pathname === '/admin' || url.pathname === '/admin/') {
          const html = await fs.readFile(path.join(PUBLIC_DIR, 'admin.html'));
          return send(res, 200, html, { 'Content-Type': 'text/html; charset=utf-8' });
        }
      }

      send(res, 404, 'Not found');
    } catch (err) {
      log.error('[server] error:', err);
      if (!res.headersSent) send(res, 500, 'Server error');
    }
  };
}

async function main() {
  const config = loadConfig();
  const missing = missingRequired(config);
  if (missing.length) {
    console.error(`Missing required settings: ${missing.join(', ')}. Copy .env.example to .env and fill them in.`);
    process.exit(1);
  }
  const store = await openStore(config.dataFile);
  const ig = createInstagramClient({
    accessToken: config.accessToken,
    igUserId: config.igUserId,
    apiVersion: config.apiVersion,
  });
  const bot = createBot({ ig, store, config });
  http.createServer(createApp({ config, bot, store })).listen(config.port, () => {
    console.log(`Ticket bot listening on :${config.port}`);
    console.log(`  Webhook URL: https://<your-domain>/webhook`);
    console.log(`  Dashboard:   https://<your-domain>/admin  (user: admin)`);
  });
}

if (import.meta.url === pathToFileURL(process.argv[1] || '').href) main();
