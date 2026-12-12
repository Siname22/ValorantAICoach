import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const distRoot = path.resolve(__dirname, '..', 'dist', 'siname-demo-02', 'browser');
const host = '127.0.0.1';
const port = Number(process.env['DEMO_PORT'] || 4205);

const MIME_TYPES = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.json': 'application/json; charset=utf-8',
  '.txt': 'text/plain; charset=utf-8',
  '.woff2': 'font/woff2',
  '.png': 'image/png',
};

if (!fs.existsSync(path.join(distRoot, 'index.html'))) {
  console.error(`Missing built demo at ${distRoot}. Run "npm run build:demo" first.`);
  process.exit(1);
}

const SECURITY_HEADERS = {
  'X-Frame-Options': 'DENY',
  'X-Content-Type-Options': 'nosniff',
  'Referrer-Policy': 'strict-origin-when-cross-origin',
  'Content-Security-Policy':
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self' data:; img-src 'self' data:; connect-src 'none'; frame-ancestors 'none'; base-uri 'self'; form-action 'none';",
};

const server = http.createServer((req, res) => {
  const urlPath = (req.url || '/').split('?')[0];

  // /riot.txt must NEVER fall back to index.html (SPA fallback forbidden).
  if (urlPath === '/riot.txt') {
    const riotPath = path.join(distRoot, 'riot.txt');
    if (fs.existsSync(riotPath) && fs.statSync(riotPath).isFile()) {
      res.writeHead(200, {
        'Content-Type': 'text/plain; charset=utf-8',
        'Cache-Control': 'no-store',
        ...SECURITY_HEADERS,
      });
      fs.createReadStream(riotPath).pipe(res);
    } else {
      res.writeHead(404, {
        'Content-Type': 'text/plain; charset=utf-8',
        'Cache-Control': 'no-store',
        ...SECURITY_HEADERS,
      });
      res.end('riot.txt not provisioned: awaiting official Riot Developer Portal verification token.\n');
    }
    return;
  }

  const normalized = path.normalize(urlPath).replace(/^(\.\.[/\\])+/, '');
  const candidate = path.join(distRoot, normalized === '/' ? 'index.html' : normalized);
  const safePath = candidate.startsWith(distRoot) ? candidate : path.join(distRoot, 'index.html');

  let fileToServe = safePath;
  if (!fs.existsSync(fileToServe) || fs.statSync(fileToServe).isDirectory()) {
    // Do not serve SPA fallback for missing asset extensions
    if (path.extname(urlPath)) {
      res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8', ...SECURITY_HEADERS });
      res.end('Not found\n');
      return;
    }
    fileToServe = path.join(distRoot, 'index.html');
  }

  const ext = path.extname(fileToServe).toLowerCase();
  res.writeHead(200, {
    'Content-Type': MIME_TYPES[ext] || 'application/octet-stream',
    ...SECURITY_HEADERS,
  });
  fs.createReadStream(fileToServe).pipe(res);
});

server.listen(port, host, () => {
  console.log(`SiNaMe DEMO-02 static server listening at http://${host}:${port}/`);
});
