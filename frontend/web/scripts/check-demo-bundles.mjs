/** Reject cross-build leakage. Run from frontend/web after both production builds. */
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';

function readSite(name) {
  const root = join('dist', name, 'browser');
  const files = readdirSync(root, { recursive: true });
  const doc = readFileSync(join(root, 'index.html'), 'utf8');
  const chunks = files.filter((f) => f.endsWith('.js'));
  assert.ok(chunks.length > 0, 'No JavaScript bundles');
  const text = files.filter((f) => /\.(?:html|css|js|json|svg)$/i.test(f))
    .map((file) => readFileSync(join(root, file), 'utf8')).join('\n');
  return { files, doc, text };
}

const product = readSite('valorant-ai-coach-web');
const demo = readSite('siname-demo-02');
for (const token of ['DemoAgent', 'DemoRookie', 'synthetic-report-a-v2', 'synthetic-match-01', 'app-demo-root']) {
  assert.ok(demo.text.includes(token), 'Missing demo marker: ' + token);
  assert.ok(!product.text.includes(token), 'Demo marker in product: ' + token);
}
for (const token of ['DEMO_MODE', 'SyntheticDemoApiService', 'DEMO-02', 'demoBlockAllHttpInterceptor']) {
  assert.ok(!product.text.includes(token), 'Demo code in product: ' + token);
}
for (const token of [
  'val_coach_auth_token', 'val_coach_active_player', '/auth/login', '/auth/register',
  '/auth/me', '/v1/', '/coach/chat', 'api.henrikdev.xyz', 'api.riotgames.com',
  'generativelanguage.googleapis.com', 'X-API-Key', 'Mixwell#', 'TenZ#',
]) {
  assert.ok(!demo.text.includes(token), 'Live application marker in demo: ' + token);
}
assert.ok(!demo.files.some((f) => /(?:^|[\\/])(?:riot\.txt|\.env(?:\..*)?|.*\.map)$/i.test(f)));
assert.ok(!/<script\b(?![^>]*\bsrc=)|\sonload\s*=|data-beasties-media/i.test(demo.doc));
console.log('PASS: independent bundles, synthetic fixtures in demo only, no live client markers, no inline scripts or verification token.');
