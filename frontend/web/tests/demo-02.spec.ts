import fs from 'node:fs';
import path from 'node:path';
import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

const SCREENSHOT_DIR =
  process.env['DEMO_SCREENSHOT_DIR'] ||
  'C:/Users/rayug/.gemini/antigravity/brain/19f352e4-95d9-4853-834c-c43919673523/demo-02-screenshots';

const ALL_ROUTES = [
  '/',
  '/demo',
  '/demo/vinculo',
  '/demo/perfil',
  '/demo/partidas',
  '/demo/informes',
  '/demo/progresion',
  '/demo/final',
  '/privacy',
  '/terms',
];

const VIEWPORTS = [320, 360, 390, 768, 1024, 1366, 1920];

test.describe('SiNaMe AI Coach DEMO-02 static verification', () => {
  test.beforeAll(() => {
    fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });
  });

  test('direct access, reload, riot.txt reservation, zero external network, and full A/B walkthrough + screenshots', async ({
    page,
    request,
  }) => {
    const externalRequests: string[] = [];
    const apiRequests: string[] = [];
    const wsConnections: string[] = [];
    const consoleErrors: string[] = [];
    const pageErrors: string[] = [];
    let faviconStatus = 0;

    page.on('request', (req) => {
      const url = req.url();
      if (!url.startsWith('http://127.0.0.1:4205/') && !url.startsWith('data:')) {
        externalRequests.push(url);
      }
      if (url.includes('/v1/')) {
        apiRequests.push(url);
      }
    });
    page.on('response', (res) => {
      if (res.url().endsWith('/assets/siname-mark.svg')) {
        faviconStatus = res.status();
      }
    });
    page.on('websocket', (ws) => wsConnections.push(ws.url()));
    page.on('console', (msg) => {
      if (msg.type() === 'error') consoleErrors.push(msg.text());
    });
    page.on('pageerror', (err) => pageErrors.push(err.message));

    // 1. /riot.txt must NOT fall back to SPA HTML
    const riotRes = await request.get('/riot.txt');
    expect(riotRes.status()).toBe(404);
    expect(riotRes.headers()['content-type']).toContain('text/plain');
    const riotBody = await riotRes.text();
    expect(riotBody.toLowerCase()).not.toContain('<!doctype');
    expect(riotBody.toLowerCase()).not.toContain('<html');

    // 2. Direct load and reload of every route
    for (const route of ALL_ROUTES) {
      await page.goto(route, { waitUntil: 'networkidle' });
      await expect(page.getByTestId('demo-banner')).toBeVisible();
      await expect(page.getByTestId('riot-disclaimer')).toBeVisible();
      await page.reload({ waitUntil: 'networkidle' });
      await expect(page.getByTestId('demo-banner')).toBeVisible();
    }

    // 3. Landing desktop screenshot (1366x768)
    await page.setViewportSize({ width: 1366, height: 768 });
    await page.goto('/', { waitUntil: 'networkidle' });
    await expect(page.getByTestId('landing-page')).toBeVisible();
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '01_landing_desktop.png'), fullPage: true });

    // 4. Language toggle EN -> ES -> EN
    await page.getByTestId('lang-es').click();
    await expect(page.locator('html')).toHaveAttribute('lang', 'es');
    await page.getByTestId('lang-en').click();
    await expect(page.locator('html')).toHaveAttribute('lang', 'en');

    // 5. Walkthrough: / -> /demo -> /demo/vinculo -> /demo/perfil -> /demo/partidas -> /demo/informes -> /demo/progresion -> /demo/final
    await page.getByTestId('hero-cta-demo').click();
    await expect(page.getByTestId('demo-intro-page')).toBeVisible();

    await page.getByTestId('demo-next-link').click();
    await expect(page.getByTestId('demo-link-page')).toBeVisible();

    await page.getByTestId('demo-next-profile').click();
    await expect(page.getByTestId('demo-profile-page')).toBeVisible();
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '04_demo_profile.png'), fullPage: true });

    await page.getByTestId('demo-next-matches').click();
    await expect(page.getByTestId('demo-matches-page')).toBeVisible();
    await expect(page.locator('[data-testid="demo-matches-table"] tbody tr')).toHaveCount(5);
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '05_demo_matches.png'), fullPage: true });

    await page.getByTestId('demo-next-reports').click();
    await expect(page.getByTestId('demo-reports-page')).toBeVisible();
    await page.getByTestId('load-synthetic-report-btn').click();
    await expect(page.getByTestId('report-detail')).toBeVisible();
    await expect(page.getByTestId('report-priority')).toHaveCount(1);
    await expect(page.getByTestId('report-en-summary')).toContainText('43 kills / 48 deaths');
    await page.getByTestId('reopen-report-btn').click();
    await expect(page.getByTestId('reopen-confirmation')).toContainText('synthetic-report-a-v2');
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '06_demo_report_evidence.png'), fullPage: false });

    // Scroll to drill & limitations inside ReportDetailComponent for screenshot 07
    const drillBlock = page.locator('[data-testid="report-priority"] p', { hasText: 'Ejercicio propuesto:' });
    await drillBlock.scrollIntoViewIfNeeded();
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '07_demo_report_drill.png'), fullPage: false });

    // Step 6: Progression (insufficient_data)
    await page.getByTestId('demo-next-progression').click();
    await expect(page.getByTestId('demo-progression-page')).toBeVisible();
    await expect(page.getByTestId('progression-trend')).toHaveText('insufficient_data');
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '09_demo_progression.png'), fullPage: true });

    // Switch to Profile B (DemoRookie#DEMO2) inside the SPA and verify clean abstention
    await page.getByTestId('shell-profile-select').selectOption('b');
    await page.locator('.step-link', { hasText: '5.' }).click();
    await expect(page.getByTestId('report-not-loaded-yet')).toBeVisible();
    await page.getByTestId('load-synthetic-report-btn').click();
    await expect(page.getByTestId('report-sample')).toContainText('0 partidas analizadas');
    await expect(page.getByTestId('report-en-summary')).toContainText('no_matches_available');
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '08_demo_no_data.png'), fullPage: true });

    // Step 7: Final & Reset
    await page.locator('.step-link', { hasText: '7.' }).click();
    await expect(page.getByTestId('demo-final-page')).toBeVisible();
    await page.getByTestId('final-reset-btn').click();
    await expect(page.getByTestId('reset-confirmation')).toBeVisible();
    await expect(page.getByTestId('active-profile-label')).toContainText('DemoAgent#DEMO1');
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '12_demo_final.png'), fullPage: true });

    // Legal draft routes
    await page.goto('/privacy', { waitUntil: 'networkidle' });
    await expect(page.getByTestId('legal-draft-banner')).toBeVisible();
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '10_privacy.png'), fullPage: true });

    await page.goto('/terms', { waitUntil: 'networkidle' });
    await expect(page.getByTestId('terms-draft-banner')).toBeVisible();
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '11_terms.png'), fullPage: true });

    // Verify isolation & storage invariants
    const storageCounts = await page.evaluate(() => ({
      local: window.localStorage.length,
      session: window.sessionStorage.length,
    }));
    expect(storageCounts.local).toBe(0);
    expect(storageCounts.session).toBe(0);
    expect(faviconStatus).toBe(200);
    expect(externalRequests).toEqual([]);
    expect(apiRequests).toEqual([]);
    expect(wsConnections).toEqual([]);
    expect(consoleErrors).toEqual([]);
    expect(pageErrors).toEqual([]);
  });

  test('responsive across 7 viewports, keyboard table scroll, and reduced motion', async ({
    page,
  }) => {
    test.setTimeout(60000);
    // 1. Mobile landing & navigation screenshots (390x844)
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto('/', { waitUntil: 'networkidle' });
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '02_landing_mobile.png'), fullPage: false });

    await page.getByTestId('mobile-menu-toggle').click();
    await expect(page.getByTestId('mobile-nav')).toBeVisible();
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, '03_mobile_nav.png'), fullPage: false });
    await page.getByTestId('mobile-menu-toggle').click();

    // 2. Check all 7 viewports for zero horizontal overflow across key pages
    for (const width of VIEWPORTS) {
      await page.setViewportSize({ width, height: 844 });
      for (const route of ['/', '/demo/partidas', '/demo/informes', '/privacy']) {
        await page.goto(route, { waitUntil: 'networkidle' });
        const overflow = await page.evaluate(
          () => document.documentElement.scrollWidth - window.innerWidth
        );
        expect(overflow, `Overflow at ${width}px on ${route}`).toBeLessThanOrEqual(0);
      }
    }

    // 3. Keyboard navigation: Skip link & scrollable table region at 390px
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto('/demo/partidas', { waitUntil: 'networkidle' });
    const tableWrap = page.getByTestId('matches-table-wrap');
    await expect(tableWrap).toHaveAttribute('role', 'region');
    await expect(tableWrap).toHaveAttribute('tabindex', '0');
    await tableWrap.focus();
    const beforeScroll = await tableWrap.evaluate((el) => el.scrollLeft);
    await page.keyboard.press('ArrowRight');
    const afterScroll = await tableWrap.evaluate((el) => el.scrollLeft);
    expect(afterScroll).toBeGreaterThan(beforeScroll);

    // 4. Reduced motion check
    await page.emulateMedia({ reducedMotion: 'reduce' });
    await page.goto('/', { waitUntil: 'networkidle' });
    const animDuration = await page.evaluate(() =>
      Number.parseFloat(getComputedStyle(document.querySelector('.demo-btn--primary')!).transitionDuration)
    );
    expect(animDuration).toBeLessThanOrEqual(0.001);
  });

  test('axe WCAG 2.2 AA audit (QA-09 fixed) on desktop and mobile', async ({ page }) => {
    test.setTimeout(90000);
    const auditRoutes = ['/', '/demo', '/demo/partidas', '/demo/informes', '/privacy', '/terms'];
    for (const vp of [
      { width: 1366, height: 768 },
      { width: 390, height: 844 },
    ]) {
      await page.setViewportSize(vp);
      for (const route of auditRoutes) {
        await page.goto(route, { waitUntil: 'networkidle' });
        if (route === '/demo/informes') {
          await page.getByTestId('load-synthetic-report-btn').click();
        }
        const results = await new AxeBuilder({ page })
          .withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa'])
          .analyze();
        expect(results.violations, `Axe violations on ${route} @ ${vp.width}px`).toEqual([]);
      }
    }
  });
});
