import { expect, test } from '@playwright/test';
import {
  installLocalOnlyGuard,
  jsonRoute,
  seedSyntheticSession,
  SYNTHETIC_PROGRESSION,
} from './t07-fixtures';

test('Language switches without submitting or losing form data, tabs use arrow keys', async ({
  page,
}) => {
  const external: string[] = [];
  await installLocalOnlyGuard(page, external);
  await page.route('**/v1/**', (r) => r.abort());
  await page.goto('/cuenta');
  await page.locator('#tab-login').focus();
  await page.keyboard.press('ArrowRight');
  await expect(page.locator('#tab-register')).toBeFocused();
  await expect(page.locator('#auth-password')).toHaveAttribute('autocomplete', 'new-password');
  await page.locator('#auth-email').fill('reader@example.test');
  await page.locator('[data-lang="en"]').click();
  await expect(page.locator('html')).toHaveAttribute('lang', 'en');
  await expect(page.locator('#auth-email')).toHaveValue('reader@example.test');
  await expect(page.locator('main h1')).toHaveText('Account');
  await expect(page.locator('#password-policy')).toContainText('128');
  await page.context().setOffline(true);
  await expect(page.getByText('Offline.', { exact: false })).toBeVisible();
  await page.context().setOffline(false);
  await expect(page.getByText('Offline.', { exact: false })).toHaveCount(0);
  await page.reload();
  await expect(page.locator('main h1')).toHaveText('Account');
  await expect(page).toHaveTitle('Account · SiNaMe AI Coach');
  await page.locator('nav a[href="/resumen"]').click();
  await expect(page.locator('main h1')).toBeFocused();
  await page.locator('#tab-econ-trend').focus();
  await page.keyboard.press('End');
  await expect(page.locator('#tab-econ-rounds')).toHaveAttribute('aria-selected', 'true');
  await page.locator('[data-lang="es"]').click();
  await expect(page.locator('html')).toHaveAttribute('lang', 'es');
  expect(external).toEqual([]);
});

test('Incomplete progression stays unranked in both languages', async ({ page }) => {
  const external: string[] = [];
  await installLocalOnlyGuard(page, external);
  await seedSyntheticSession(page, { withActivePlayer: true });
  await page.route('**/v1/**', (r) =>
    jsonRoute(
      r,
      200,
      r.request().url().includes('progression') ? SYNTHETIC_PROGRESSION : { reports: [], count: 0 }
    )
  );
  await page.goto('/informes');
  await expect(page.locator('.nt-metrics')).toContainText('Sin comparación suficiente');
  await expect(page.locator('.nt-trend')).toHaveCount(0);
  await page.locator('[data-lang="en"]').click();
  await expect(page.locator('.nt-metrics')).toContainText('Not enough data');
  await expect(page.locator('.nt-trend')).toHaveCount(0);
  expect(external).toEqual([]);
});

test('Guests can inspect the static coaching example without requesting player data', async ({ page }) => {
  const external: string[] = [];
  const requests: string[] = [];
  await installLocalOnlyGuard(page, external);
  await page.route('**/v1/**', route => {
    requests.push(new URL(route.request().url()).pathname);
    return route.abort();
  });
  await page.goto('/resumen');
  const preview = page.locator('.nt-preview');
  await preview.locator('summary').focus();
  await page.keyboard.press('Enter');
  await expect(preview.locator('ol')).toContainText('27 bajas');
  const focusClearance = await preview.evaluate(panel => {
    const toggle = panel.querySelector('summary')!;
    const title = panel.querySelector('h2')!;
    const style = getComputedStyle(toggle);
    return title.getBoundingClientRect().top - toggle.getBoundingClientRect().bottom
      - parseFloat(style.outlineOffset) - parseFloat(style.outlineWidth);
  });
  expect(focusClearance).toBeGreaterThan(0);
  await page.locator('[data-lang="en"]').click();
  await expect(preview.locator('ol')).toContainText('27 kills');
  await expect(preview.locator('p')).toContainText('Never enter your Riot password');
  expect(requests).toEqual([]);
  expect(external).toEqual([]);
});
