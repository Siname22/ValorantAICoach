import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import {
  installLocalOnlyGuard,
  jsonRoute,
  makeSyntheticJwt,
  seedSyntheticSession,
  SYNTHETIC_PLAYER,
  SYNTHETIC_USER,
} from './t07-fixtures';

test.describe('T06 — Seguridad de sesión, borrado de cuenta y accesibilidad', () => {
  test('flujo completo de cancelación y borrado irreversible en /cuenta limpia sesión y redirige', async ({
    page,
  }) => {
    const externalRequests: string[] = [];
    let accountDeleted = false;
    let deleteCalls = 0;

    await seedSyntheticSession(page, { expOffsetSeconds: 3600, withActivePlayer: true });
    await installLocalOnlyGuard(page, externalRequests);

    await page.route('**/v1/**', async (route) => {
      const req = route.request();
      const url = new URL(req.url());
      const method = req.method();

      if (url.pathname === '/v1/auth/me' && method === 'GET') {
        if (accountDeleted) {
          return jsonRoute(route, 401, { detail: 'User not found' });
        }
        return jsonRoute(route, 200, SYNTHETIC_USER);
      }
      if (url.pathname === '/v1/auth/me/accounts' && method === 'GET') {
        return jsonRoute(route, 200, []);
      }
      if (url.pathname === '/v1/auth/me' && method === 'DELETE') {
        deleteCalls += 1;
        accountDeleted = true;
        return jsonRoute(route, 200, { status: 'deleted' });
      }
      return jsonRoute(route, 404, { detail: 'Not found' });
    });

    await page.goto('/cuenta');
    await expect(page.getByText(SYNTHETIC_USER.email)).toBeVisible();

    // 1. Abrir y cancelar borrado (no dispara DELETE /v1/auth/me)
    await page.getByTestId('delete-account-open-btn').click();
    const confirmPanel = page.getByTestId('delete-account-confirm-panel');
    await expect(confirmPanel).toBeVisible();
    await expect(confirmPanel).toContainText('irreversible');
    await expect(page.getByTestId('delete-account-confirm-btn')).toBeDisabled();

    // Auditoría WCAG 2.2 AA con el panel de borrado visible
    const axeResults = await new AxeBuilder({ page })
      .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'])
      .analyze();
    expect(axeResults.violations).toEqual([]);

    await page.getByTestId('delete-account-cancel-btn').click();
    await expect(confirmPanel).toBeHidden();
    expect(deleteCalls).toBe(0);

    // 2. Confirmar borrado irreversible -> DELETE /v1/auth/me -> limpia estado y vuelve a auth
    await page.getByTestId('delete-account-open-btn').click();
    await page.locator('#confirm-account-delete').check();
    await expect(page.getByTestId('delete-account-confirm-btn')).toBeEnabled();
    await page.getByTestId('delete-account-confirm-btn').click();

    await expect.poll(() => deleteCalls).toBe(1);
    await expect(page.locator('#tab-login')).toBeVisible();
    await expect(page.locator('.success-msg')).toContainText('eliminada correctamente');

    const storedToken = await page.evaluate(() => sessionStorage.getItem('val_coach_auth_token'));
    const storedPlayer = await page.evaluate(() => sessionStorage.getItem('val_coach_active_player'));
    expect(storedToken).toBeNull();
    expect(storedPlayer).toBeNull();

    // 3. Ruta protegida bloqueada tras borrado (navegación SPA sin re-disparar addInitScript)
    await page.locator('a[href="/informes"]').click();
    await expect(page).toHaveURL(/\/cuenta\?returnUrl=%2Finformes/);
    expect(externalRequests).toEqual([]);
  });

  test('cambiar de Usuario A a Usuario B limpia datos personales previos de sesión', async ({
    page,
  }) => {
    const externalRequests: string[] = [];
    const tokenA = makeSyntheticJwt(Math.floor(Date.now() / 1000) + 3600);
    const bPayload = Buffer.from(
      JSON.stringify({ sub: 'user-b-synthetic', is_admin: false, exp: Math.floor(Date.now() / 1000) + 3600 }),
      'utf-8'
    )
      .toString('base64')
      .replace(/=/g, '')
      .replace(/\+/g, '-')
      .replace(/\//g, '_');
    const tokenB = `header.${bPayload}.sig-b`;

    await installLocalOnlyGuard(page, externalRequests);
    await page.route('**/v1/**', async (route) => {
      const req = route.request();
      const url = new URL(req.url());
      const method = req.method();
      const auth = req.headers()['authorization'] ?? '';

      if (url.pathname === '/v1/auth/login' && method === 'POST') {
        const body = req.postDataJSON() as { email: string };
        return jsonRoute(route, 200, {
          access_token: body.email.includes('usera') ? tokenA : tokenB,
          token_type: 'bearer',
        });
      }
      if (url.pathname === '/v1/auth/me' && method === 'GET') {
        return jsonRoute(route, 200, {
          id: auth.includes(tokenA) ? 'user-t07-synthetic' : 'user-b-synthetic',
          email: auth.includes(tokenA) ? 'usera@example.test' : 'userb@example.test',
          is_active: true,
          is_admin: false,
          riot_id: null,
        });
      }
      if (url.pathname === '/v1/auth/me/accounts' && method === 'GET') {
        return jsonRoute(route, 200, []);
      }
      return jsonRoute(route, 404, { detail: 'Not found' });
    });

    // Login Usuario A y simular selección previa en sessionStorage
    await page.goto('/cuenta');
    await page.locator('#auth-email').fill('usera@example.test');
    await page.locator('#auth-password').fill('SyntheticPass123!');
    await page.locator('button.submit-btn').click();
    await expect(page.getByText('usera@example.test')).toBeVisible();

    await page.evaluate(
      (player) => sessionStorage.setItem('val_coach_active_player', JSON.stringify(player)),
      SYNTHETIC_PLAYER
    );

    // Cerrar sesión limpia token y jugador activo
    await page.getByRole('button', { name: 'Cerrar sesión' }).click();
    const afterLogoutPlayer = await page.evaluate(() => sessionStorage.getItem('val_coach_active_player'));
    expect(afterLogoutPlayer).toBeNull();

    // Login Usuario B no hereda datos de A
    await page.locator('#auth-email').fill('userb@example.test');
    await page.locator('#auth-password').fill('SyntheticPass123!');
    await page.locator('button.submit-btn').click();
    await expect(page.getByText('userb@example.test')).toBeVisible();
    await expect(page.getByText('usera@example.test')).toBeHidden();
    expect(externalRequests).toEqual([]);
  });
});
