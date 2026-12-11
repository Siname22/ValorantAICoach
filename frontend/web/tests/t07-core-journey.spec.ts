import * as fs from 'node:fs';
import * as path from 'node:path';
import { expect, test } from '@playwright/test';
import {
  buildSyntheticReport,
  installLocalOnlyGuard,
  jsonRoute,
  makeSyntheticJwt,
  seedSyntheticSession,
  SYNTHETIC_MATCHES,
  SYNTHETIC_PLAYER,
  SYNTHETIC_PROGRESSION,
  SYNTHETIC_REPORT_ID,
  SYNTHETIC_USER,
} from './t07-fixtures';

async function maybeSaveScreenshot(page: import('@playwright/test').Page, name: string, projectName: string): Promise<void> {
  const dir = process.env['T07_SCREENSHOT_DIR'];
  if (!dir) return;
  fs.mkdirSync(dir, { recursive: true });
  const slug = projectName.toLowerCase().replace(/[^a-z0-9]+/g, '-');
  await page.screenshot({ path: path.join(dir, `${slug}-${name}.png`), fullPage: true });
}

test.describe('T07 — Recorrido principal controlado, errores 429/503 y expiración de sesión', () => {
  test('registro, inicio de sesión, vínculo, historial, informe, reapertura, progresión y desvinculación', async ({
    page,
  }, testInfo) => {
    const externalRequests: string[] = [];
    const token = makeSyntheticJwt(Math.floor(Date.now() / 1000) + 3600);
    let registered = false;
    let linkedAccounts: Array<{
      id: string;
      user_id: string;
      game_name: string;
      tag_line: string;
      region: string;
      is_primary: boolean;
    }> = [];
    let generatedReports: ReturnType<typeof buildSyntheticReport>[] = [];
    let readBackCount = 0;

    await installLocalOnlyGuard(page, externalRequests);
    await page.route('**/v1/**', async (route) => {
      const req = route.request();
      const url = new URL(req.url());
      const method = req.method();
      const pathname = url.pathname;

      if (pathname === '/v1/auth/register' && method === 'POST') {
        registered = true;
        return jsonRoute(route, 201, { ...SYNTHETIC_USER, riot_id: null });
      }
      if (pathname === '/v1/auth/login' && method === 'POST') {
        return jsonRoute(route, 200, { access_token: token, token_type: 'bearer' });
      }
      if (pathname === '/v1/auth/me' && method === 'GET') {
        return jsonRoute(route, 200, {
          ...SYNTHETIC_USER,
          riot_id: linkedAccounts.length ? `${linkedAccounts[0].game_name}#${linkedAccounts[0].tag_line}` : null,
        });
      }
      if (pathname === '/v1/auth/me/accounts' && method === 'GET') {
        return jsonRoute(route, 200, linkedAccounts);
      }
      if (pathname === '/v1/auth/me/accounts' && method === 'POST') {
        const body = req.postDataJSON() as { game_name: string; tag_line: string; is_primary?: boolean };
        const account = {
          id: 'link-t07-1',
          user_id: SYNTHETIC_USER.id,
          game_name: body.game_name,
          tag_line: body.tag_line,
          region: 'eu',
          is_primary: Boolean(body.is_primary),
        };
        linkedAccounts = [account];
        return jsonRoute(route, 201, account);
      }
      if (pathname === '/v1/auth/me/accounts/link-t07-1' && method === 'DELETE') {
        linkedAccounts = [];
        return jsonRoute(route, 200, { success: true });
      }
      if (pathname === '/v1/players/SyntheticAce/T07' && method === 'GET') {
        return jsonRoute(route, 200, {
          puuid: 'puuid-t07-synthetic',
          game_name: SYNTHETIC_PLAYER.gameName,
          tag_line: SYNTHETIC_PLAYER.tagLine,
          region: 'eu',
          account_level: 142,
          source: 'riot',
          rank_name: 'Ascendant 1',
          rank_tier: 'Ascendant 1',
        });
      }
      if (pathname === '/v1/players/SyntheticAce/T07/matches' && method === 'GET') {
        return jsonRoute(route, 200, { matches: SYNTHETIC_MATCHES, count: SYNTHETIC_MATCHES.length });
      }
      if (pathname === '/v1/players/SyntheticAce/T07/reports' && method === 'GET') {
        return jsonRoute(route, 200, { reports: generatedReports, count: generatedReports.length });
      }
      if (pathname === '/v1/players/SyntheticAce/T07/reports' && method === 'POST') {
        const rep = buildSyntheticReport(SYNTHETIC_REPORT_ID);
        generatedReports = [rep];
        return jsonRoute(route, 200, rep);
      }
      if (pathname === `/v1/players/SyntheticAce/T07/reports/${SYNTHETIC_REPORT_ID}` && method === 'GET') {
        readBackCount += 1;
        return jsonRoute(route, 200, buildSyntheticReport(SYNTHETIC_REPORT_ID));
      }
      if (pathname === '/v1/players/SyntheticAce/T07/progression' && method === 'GET') {
        return jsonRoute(route, 200, SYNTHETIC_PROGRESSION);
      }

      return jsonRoute(route, 404, { detail: `Unmocked synthetic endpoint: ${method} ${pathname}` });
    });

    // 1. Registro e inicio de sesión en /cuenta
    await page.goto('/cuenta');
    await page.locator('#tab-register').click();
    await page.locator('#auth-email').fill(SYNTHETIC_USER.email);
    await page.locator('#auth-password').fill('SyntheticPass123!');
    await page.locator('button.submit-btn').click();
    await expect.poll(() => registered).toBe(true);
    await expect(page.locator('#tab-login')).toHaveAttribute('aria-selected', 'true');

    await page.locator('button.submit-btn').click();
    await expect(page.getByText(SYNTHETIC_USER.email)).toBeVisible();

    // 2. Vinculación de perfil sintético
    await page.locator('#link-game-name').fill(SYNTHETIC_PLAYER.gameName);
    await page.locator('#link-tag-line').fill(SYNTHETIC_PLAYER.tagLine);
    await page.getByRole('button', { name: 'Vincular Riot ID' }).click();
    await expect(page.locator('.accounts-list')).toContainText('SyntheticAce#T07');
    await maybeSaveScreenshot(page, '01-cuenta-vinculada', testInfo.project.name);

    // 3. Resumen y selección de perfil sintético
    await page.locator('a[href="/resumen"]').click();
    await page.locator('#riot-id-search').fill('SyntheticAce#T07');
    await page.locator('#region-select').selectOption('eu');
    await page.getByRole('button', { name: /ANALIZAR/i }).click();
    await expect(page.getByRole('button', { name: /Sincronizar/i })).toBeVisible();
    await expect(page.locator('tbody tr')).toHaveCount(3);
    await expect(page.locator('tbody')).toContainText('Sova');
    const summaryOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth <= document.documentElement.clientWidth
    );
    expect(summaryOverflow).toBe(true);
    await maybeSaveScreenshot(page, '02-resumen', testInfo.project.name);

    // 4. Historial de partidas (incluyendo scroll accesible por teclado en móvil)
    await page.locator('a[href="/partidas"]').click();
    await expect(page.locator('[data-testid="active-player"]')).toContainText('SyntheticAce#T07');
    await expect(page.locator('tbody tr')).toHaveCount(3);
    await expect(page.locator('main h1')).toBeFocused();
    const viewport = page.viewportSize();
    if (viewport && viewport.width <= 600) {
      const region = page.getByRole('region', { name: /Historial de partidas recientes/ });
      await expect(region).toHaveAttribute('tabindex', '0');
      await page.locator('#filter-result').focus();
      await page.keyboard.press('Tab');
      await expect(region).toBeFocused();
      const scrollBefore = await region.evaluate((el) => el.scrollLeft);
      await page.keyboard.press('ArrowRight');
      await expect.poll(() => region.evaluate((el) => el.scrollLeft)).toBeGreaterThan(scrollBefore);
    }
    await maybeSaveScreenshot(page, '03-partidas', testInfo.project.name);

    // 5. Generación de informe, evidencias, progresión y reapertura tras recarga
    await page.locator('a[href="/informes"]').click();
    await expect(page.locator('[data-testid="empty-history"]')).toBeVisible();
    await page.getByRole('button', { name: /Generar Nuevo Informe/ }).click();

    await expect(page.locator('[data-testid="report-detail"]')).toContainText('43 bajas / 48 muertes');
    await expect(page.locator('[data-testid="report-detail"]')).toContainText('t07-match-1');
    await expect(page.getByText('Progresión Táctica Histórica')).toBeVisible();
    await expect(page.locator('.reports-list li.report-item')).toHaveCount(1);
    await maybeSaveScreenshot(page, '04-informe-y-progresion', testInfo.project.name);

    // Reapertura explícita desde el historial y tras recargar la página
    await page.getByRole('button', { name: 'Abrir informe' }).click();
    const readsBeforeReload = readBackCount;
    await page.reload();
    await expect(page.locator('[data-testid="report-detail"]')).toContainText('43 bajas / 48 muertes');
    expect(readBackCount).toBeGreaterThan(readsBeforeReload);

    // 6. Desvinculación (nota: la interfaz de borrado de cuenta DELETE /auth/me aún no existe en AccountComponent)
    await page.locator('a[href="/cuenta"]').click();
    await page.getByRole('button', { name: 'Desvincular SyntheticAce#T07' }).click();
    await expect(page.locator('.no-accounts')).toBeVisible();
    expect(externalRequests).toEqual([]);
  });

  test('muestra estados claros ante HTTP 429 y 503 simulados sin inventar datos', async ({ page }) => {
    const externalRequests: string[] = [];
    await seedSyntheticSession(page, { withActivePlayer: true });
    await installLocalOnlyGuard(page, externalRequests);

    let mode: '429' | '503' = '429';
    await page.route('**/v1/**', async (route) => {
      const url = new URL(route.request().url());
      const method = route.request().method();
      if (url.pathname === '/v1/players/SyntheticAce/T07/matches' && method === 'GET') {
        return jsonRoute(route, mode === '429' ? 429 : 503, {
          detail: mode === '429' ? 'Rate limit exceeded' : 'Provider unavailable',
        });
      }
      if (url.pathname === '/v1/players/SyntheticAce/T07/reports' && method === 'GET') {
        if (mode === '503') {
          return jsonRoute(route, 503, { detail: 'Report service unavailable' });
        }
        return jsonRoute(route, 200, { reports: [], count: 0 });
      }
      if (url.pathname === '/v1/players/SyntheticAce/T07/reports' && method === 'POST') {
        return jsonRoute(route, 429, { detail: 'Límite de solicitudes alcanzado (429).' });
      }
      if (url.pathname === '/v1/players/SyntheticAce/T07/progression' && method === 'GET') {
        return jsonRoute(route, 503, { detail: 'Unavailable' });
      }
      return jsonRoute(route, 404, { detail: 'Not found' });
    });

    await page.goto('/partidas');
    await expect(page.locator('[data-testid="load-error"]')).toContainText('429');
    await expect(page.locator('tbody tr')).toHaveCount(0);

    await page.locator('a[href="/informes"]').click();
    await page.getByRole('button', { name: /Generar Nuevo Informe/ }).click();
    await expect(page.locator('.status-msg')).toContainText('429');

    mode = '503';
    await page.locator('a[href="/partidas"]').click();
    await expect(page.locator('[data-testid="load-error"]')).toContainText('503');
    await expect(page.locator('tbody tr')).toHaveCount(0);

    await page.locator('a[href="/informes"]').click();
    await expect(page.locator('[data-testid="history-error"]')).toContainText('503');
    expect(externalRequests).toEqual([]);
  });

  test('redirige a /cuenta cuando la sesión expira (HTTP 401 y JWT caducado)', async ({ page }) => {
    const externalRequests: string[] = [];
    await seedSyntheticSession(page, { expOffsetSeconds: 3600, withActivePlayer: true });
    await installLocalOnlyGuard(page, externalRequests);

    await page.route('**/v1/**', async (route) => {
      return jsonRoute(route, 401, { detail: 'Token expired' });
    });

    await page.goto('/informes');
    await expect(page).toHaveURL(/\/cuenta\?returnUrl=%2Finformes/);
    const tokenAfter401 = await page.evaluate(() => sessionStorage.getItem('val_coach_auth_token'));
    expect(tokenAfter401).toBeNull();

    // JWT ya caducado bloqueado en authGuard antes de entrar a /informes
    await page.evaluate(
      (expiredJwt) => sessionStorage.setItem('val_coach_auth_token', expiredJwt),
      makeSyntheticJwt(Math.floor(Date.now() / 1000) - 120)
    );
    await page.goto('/informes');
    await expect(page).toHaveURL(/\/cuenta\?returnUrl=%2Finformes/);
    expect(externalRequests).toEqual([]);
  });
});
