import { createRequire } from 'node:module';
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
const require = createRequire(process.env.T08_PLAYWRIGHT_PACKAGE || path.resolve('frontend/web/package.json'));
const { chromium, expect } = require('@playwright/test');
const dir = process.env.T08_EVIDENCE_DIR;
assert(dir, 'Set a new evidence directory');
fs.mkdirSync(dir, {recursive:true});
const results = [];
const passed = (step, detail={}) => {results.push({step, ...detail}); fs.writeFileSync(path.join(dir,'journey.json'), JSON.stringify(results,null,2)); console.log(step);};
function dc(...args) {
  const r = spawnSync('docker',['compose','-f','docker-compose.t08.yml',...args],{encoding:'utf8'});
  assert.equal(r.status,0,r.stderr); return r.stdout.trim();
}
const base = 'http://127.0.0.1:18088';
const browser = await chromium.launch({channel:'chrome',headless:true});
const external = [];
const contexts=[];
async function newPage() {
  const c=await browser.newContext(); contexts.push(c);
  await c.route('**/*',route=> {const u=new URL(route.request().url()); if(u.hostname==='127.0.0.1') return route.continue(); external.push(u.origin); return route.abort();});
  return c.newPage();
}
async function register(page,email) {
  await page.goto(base+'/cuenta');
  await page.locator('#tab-register').click();
  await page.locator('#auth-email').fill(email);
  await page.locator('#auth-password').fill('SyntheticPass123!');
  const reg=page.waitForResponse(r=>r.url().endsWith('/auth/register') && r.request().method()==='POST');
  await page.locator('button.submit-btn').click(); assert.equal((await reg).status(),201);
  await expect(page.locator('#tab-login')).toHaveAttribute('aria-selected','true');
  await page.locator('button.submit-btn').click();
  await expect(page.getByText(email)).toBeVisible();
}
async function link(page,name) {
  await page.goto(base+'/cuenta');
  await page.locator('#link-game-name').fill(name); await page.locator('#link-tag-line').fill('T08');
  await page.getByRole('button',{name:'Vincular Riot ID'}).click();
  await expect(page.locator('.accounts-list')).toContainText(name+'#T08');
}
async function select(page,name,good=true) {
  await page.goto(base+'/resumen');
  await page.locator('#riot-id-search').fill(name+'#T08');
  await page.locator('#region-select').selectOption('eu');
  await page.getByRole('button',{name:/ANALIZAR/i}).click();
  if(good) await expect(page.getByRole('button',{name:/Sincronizar/i})).toBeVisible();
}
async function token(page) {return page.evaluate(()=>sessionStorage.getItem('val_coach_auth_token'));}
async function api(page,url,method='GET',data) {
  return page.request.fetch(base+'/v1'+url,{method,headers:{Authorization:'Bearer '+await token(page)},data});
}
const a=await newPage(), b=await newPage();
await expect.poll(async()=>{try{return (await a.request.get(base+'/v1/health/live')).status();}catch{return 0;}},{timeout:45000}).toBe(200);
try {
  for(const [page,name,email] of [[a,'Alpha','t08-a@example.test'],[b,'Bravo','t08-b@example.test']]) {
    await register(page,email); passed(name+' register/login');
    await link(page,name); passed(name+' linked');
    await select(page,name); await expect(page.locator('tbody tr')).toHaveCount(3);
    await page.locator('a[href="/partidas"]').click(); await expect(page.locator('tbody tr')).toHaveCount(3); passed(name+' region/matches');
    await page.locator('a[href="/informes"]').click();
    await expect(page.getByTestId('empty-history')).toBeVisible();
    const generated=page.waitForResponse(r=>r.url().includes('/reports') && r.request().method()==='POST');
    await page.getByRole('button',{name:/Generar Nuevo Informe/}).click();
    const response=await generated; assert.equal(response.status(),200); const report=await response.json();
    assert.equal(report.payload.schema_version,2); assert.equal(report.payload.sample_matches,3);
    assert.equal(report.payload.grounded_priorities.length,1);
    assert.ok(report.payload.grounded_priorities[0].exercise);
    await expect(page.getByTestId('report-detail')).toContainText(report.payload.grounded_priorities[0].exercise);
    fs.writeFileSync(path.join(dir,name+'-report.json'),JSON.stringify(report,null,2));
    await expect(page.getByTestId('report-detail')).toContainText('43 bajas / 48 muertes');
    await expect(page.getByTestId('report-detail')).toContainText('t08-'+name+'-0');
    await page.screenshot({path:path.join(dir,name+'-report.png'),fullPage:true});
    await page.getByRole('button',{name:'Abrir informe'}).click(); await page.reload();
    await expect(page.getByTestId('report-detail')).toContainText('43 bajas / 48 muertes');
    passed(name+' report v2/evidence/exercise/reopen',{id:report.report_id || report.id});
  }
  const ra=JSON.parse(fs.readFileSync(path.join(dir,'Alpha-report.json')));
  const rb=JSON.parse(fs.readFileSync(path.join(dir,'Bravo-report.json')));
  const idA=ra.report_id || ra.id, idB=rb.report_id || rb.id;
  assert.equal((await api(b,`/players/Alpha/T08/reports/${idA}?region=eu`)).status(),404);
  assert.equal((await api(a,`/players/Bravo/T08/reports/${idB}?region=eu`)).status(),404);
  passed('two-user report isolation');
  dc('restart','backend');
  await expect.poll(async()=>{try{return (await a.request.get(base+'/v1/health/live')).status();}catch{return 0;}},{timeout:30000}).toBe(200);
  await a.reload(); await expect(a.getByTestId('report-detail')).toContainText('43 bajas / 48 muertes');
  assert.deepEqual(await (await api(a,`/players/Alpha/T08/reports/${idA}?region=eu`)).json(),ra);
  passed('backend restart and identical report recovery');
  // Maintenance boundary: browser is idle, no external traffic or migration job.
  // Stop all application writers before backup and record metadata from the restore.
  dc('stop','-t','30','backend');
  dc('exec','-T','postgres','pg_dump','-U','t08','-d','t08_local','-Fc','-f','/tmp/t08.dump');
  dc('exec','-T','postgres','createdb','-U','t08','t08_restore');
  dc('exec','-T','postgres','pg_restore','-U','t08','-d','t08_restore','--exit-on-error','--single-transaction','/tmp/t08.dump');
  function sql(db,q) {return dc('exec','-T','postgres','psql','-XAt','-v','ON_ERROR_STOP=1','-U','t08','-d',db,'-c',q);}
  const backupRevision=sql('t08_restore','SELECT version_num FROM alembic_version ORDER BY version_num');
  assert.equal(backupRevision,sql('t08_local','SELECT version_num FROM alembic_version ORDER BY version_num'));
  fs.writeFileSync(path.join(dir,'backup-alembic.txt'),backupRevision+'\n');
  const tables=sql('t08_local',"SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename").split('\n');
  const comparison=[];
  for(const t of tables) {
    assert.match(t,/^[a-z0-9_]+$/);
    const q=`SELECT count(*), md5(COALESCE(string_agg(row_to_json(t)::text, '|' ORDER BY row_to_json(t)::text),'')) FROM ${t} t`;
    const before=sql('t08_local',q),after=sql('t08_restore',q); assert.equal(before,after); comparison.push({table:t,before,after});
  }
  fs.writeFileSync(path.join(dir,'restore-tables.json'),JSON.stringify(comparison,null,2));
  dc('start','backend');
  await expect.poll(async()=>{try{return (await a.request.get(base+'/v1/health/live')).status();}catch{return 0;}},{timeout:30000}).toBe(200);
  dc('run','-d','--no-deps','--name','vac-t08-restore-check','-e','DATABASE_URL=postgresql+psycopg://t08:synthetic-local-only@postgres:5432/t08_restore','backend');
  async function restored(page, url) {
    const output=dc('exec','-T','-e','T08_CHECK_URL=http://vac-t08-restore-check:8000'+url,'-e','T08_CHECK_TOKEN='+await token(page),'backend','uv','run','--no-sync','python','/t08/check_restored.py');
    return JSON.parse(output);
  }
  await expect.poll(async()=>{try{return (await restored(a,'/health/live')).status;}catch{return 0;}},{timeout:30000}).toBe(200);
  for(const [page,name,id,original] of [[a,'Alpha',idA,ra],[b,'Bravo',idB,rb]]) {
    const r=await restored(page,`/players/${name}/T08/reports/${id}?region=eu`);
    assert.equal(r.status,200); assert.deepEqual(r.body,original);
  }
  const cross=await restored(b,`/players/Alpha/T08/reports/${idA}?region=eu`);
  assert.equal(cross.status,404);
  passed('backup/restore all tables, identical API reports and owners',{tables:comparison.length});
  await link(a,'Empty'); await select(a,'Empty');
  await a.locator('a[href="/informes"]').click();
  const emptyResponse=a.waitForResponse(r=>r.url().includes('/reports')&&r.request().method()==='POST');
  await a.getByRole('button',{name:/Generar Nuevo Informe/}).click();
  const empty=await (await emptyResponse).json(); assert.equal(empty.payload.sample_matches,0); assert.equal(empty.payload.grounded_priorities.length,0);
  await a.screenshot({path:path.join(dir,'empty.png'),fullPage:true}); passed('no data abstention');
  for(const [name,status] of [['Quota',429],['Offline',503]]) {
    await link(a,name); await select(a,name,false);
    await a.locator('a[href="/partidas"]').click();
    await expect(a.getByTestId('load-error')).toContainText(String(status));
    assert.equal((await api(a,`/players/${name}/T08/matches?region=eu`)).status(),status);
    await a.screenshot({path:path.join(dir,name+'.png'),fullPage:true}); passed('controlled HTTP '+status);
  }
  // Valid signature with expired exp, produced by the real signing implementation.
  const expired=dc('exec','-T','backend','uv','run','--no-sync','python','-c',"from backend.app.core.security import create_access_token; from datetime import timedelta; print(create_access_token({'sub':'expired-synthetic'}, timedelta(seconds=-60)))");
  assert.equal((await a.request.get(base+'/v1/auth/me',{headers:{Authorization:'Bearer '+expired}})).status(),401);
  await a.evaluate(t=>sessionStorage.setItem('val_coach_auth_token',t),expired);
  await a.goto(base+'/informes'); await expect(a).toHaveURL(/\/cuenta/); passed('expired signed session rejected by API and Angular');
  await a.locator('#auth-email').fill('t08-a@example.test'); await a.locator('#auth-password').fill('SyntheticPass123!'); await a.locator('button.submit-btn').click();
  await expect.poll(()=>token(a)).toBeTruthy();
  await a.goto(base+'/cuenta');
  await expect(a.getByText('t08-a@example.test')).toBeVisible();
  await a.getByRole('button',{name:'Desvincular Alpha#T08',exact:true}).click();
  await expect(a.getByRole('button',{name:'Desvincular Alpha#T08',exact:true})).toHaveCount(0);
  assert.equal((await api(a,'/players/Alpha/T08/matches?region=eu')).status(),404); passed('unlink blocks new acquisition');
  const old=await token(a);
  await a.getByTestId('delete-account-open-btn').click(); await a.locator('#confirm-account-delete').check(); await a.getByTestId('delete-account-confirm-btn').click();
  await expect(a.locator('.success-msg')).toContainText('eliminada correctamente');
  assert.equal((await a.request.get(base+'/v1/auth/me',{headers:{Authorization:'Bearer '+old}})).status(),401);
  assert.deepEqual(await (await api(b,`/players/Bravo/T08/reports/${idB}?region=eu`)).json(),rb);
  passed('delete A invalidates JWT and preserves B');
  assert.deepEqual(external,[]); passed('PASS',{externalBrowserRequests:0,auth:'real JWT/Argon2/PostgreSQL',apiMocks:0});
} catch(e) {passed('FAIL',{error:String(e)}); await a.screenshot({path:path.join(dir,'failure.png'),fullPage:true}).catch(()=>{}); throw e;}
finally {await browser.close();}
