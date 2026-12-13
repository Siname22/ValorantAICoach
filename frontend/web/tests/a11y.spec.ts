import { test, expect } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import {
  buildSyntheticReport,
  installLocalOnlyGuard,
  jsonRoute,
  seedSyntheticSession,
  SYNTHETIC_MATCHES,
  SYNTHETIC_PROGRESSION,
  SYNTHETIC_REPORT_ID,
  SYNTHETIC_USER,
} from './t07-fixtures';

test.describe('Valorant AI Coach - WCAG 2.2 AA Accessibility Audits', () => {
  const routes = ['/resumen', '/partidas', '/informes', '/coach', '/marcador', '/cuenta'];

  for (const routePath of routes) {
    test(`Route ${routePath} passes axe-core WCAG 2.2 AA rules without horizontal overflow`, async ({ page }) => {
      const externalRequests: string[] = [];
      await seedSyntheticSession(page, { withActivePlayer: true });
      await installLocalOnlyGuard(page, externalRequests);

      await page.route('**/v1/**', async (route) => {
        const url = new URL(route.request().url());
        if (url.pathname === '/v1/auth/me') return jsonRoute(route, 200, SYNTHETIC_USER);
        if (url.pathname === '/v1/auth/me/accounts') return jsonRoute(route, 200, []);
        if (url.pathname.endsWith('/matches')) {
          return jsonRoute(route, 200, { matches: SYNTHETIC_MATCHES, count: SYNTHETIC_MATCHES.length });
        }
        if (url.pathname.endsWith('/reports')) {
          const rep = buildSyntheticReport(SYNTHETIC_REPORT_ID);
          return jsonRoute(route, 200, { reports: [rep], count: 1 });
        }
        if (url.pathname.includes('/reports/')) {
          return jsonRoute(route, 200, buildSyntheticReport(SYNTHETIC_REPORT_ID));
        }
        if (url.pathname.endsWith('/progression')) {
          return jsonRoute(route, 200, SYNTHETIC_PROGRESSION);
        }
        return jsonRoute(route, 404, { detail: 'Synthetic mock' });
      });

      await page.emulateMedia({ reducedMotion: 'reduce' });
      await page.goto(routePath);

      // Verify skip link, landmarks, and no horizontal overflow
      const skipLink = page.locator('a.skip-link');
      await expect(skipLink).toBeAttached();
      await expect(skipLink).toHaveAttribute('href', '#main-content');
      await expect(page.locator('nav[aria-label]')).toBeAttached();
      await expect(page.locator('main#main-content')).toBeAttached();
      await page.evaluate(() =>
        Promise.all(document.getAnimations().map((animation) => animation.finished.catch(() => undefined)))
      );

      const overflowFree = await page.evaluate(
        () => document.documentElement.scrollWidth <= document.documentElement.clientWidth
      );
      expect(overflowFree, `${routePath} horizontal overflow`).toBe(true);

      const accessibilityScanResults = await new AxeBuilder({ page })
        .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'])
        .analyze();

      expect(accessibilityScanResults.violations).toEqual([]);
      expect(externalRequests).toEqual([]);
    });
  }

  test('Skip to content link becomes visible on keyboard focus and moves focus to #main-content', async ({ page }) => {
    await page.goto('/resumen');
    await page.keyboard.press('Tab');

    const skipLink = page.locator('a.skip-link');
    await expect(skipLink).toBeFocused();

    await page.keyboard.press('Enter');
    const mainContent = page.locator('main#main-content');
    await expect(mainContent).toBeFocused();
  });

  test('Primary controls meet 44x44px minimum target size and local favicon loads cleanly', async ({ page }) => {
    await page.goto('/resumen');

    const iconHref = await page.locator('link[rel="icon"]').getAttribute('href');
    expect(iconHref).toBe('assets/siname-mark.svg');
    const iconResponse = await page.request.get(`/${iconHref}`);
    expect(iconResponse.status()).toBe(200);
    expect(await iconResponse.text()).toContain('<svg');

    const primaryButtons = page.locator('button.btn-primary');
    const count = await primaryButtons.count();

    for (let i = 0; i < count; i++) {
      const btn = primaryButtons.nth(i);
      const box = await btn.boundingBox();
      if (box) {
        expect(box.height).toBeGreaterThanOrEqual(44);
        expect(box.width).toBeGreaterThanOrEqual(44);
      }
    }
  });
});
