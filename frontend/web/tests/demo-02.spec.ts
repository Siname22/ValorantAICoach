import fs from 'node:fs';
import path from 'node:path';
import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

const FIX_SCREENSHOT_DIR =
  process.env['DEMO_FIX_SCREENSHOT_DIR'] ||
  path.resolve('test-results', 'demo-captures');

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

test.describe('SiNaMe AI Coach DEMO-02 CSP & accessibility verification', () => {
  test.beforeAll(() => {
    fs.mkdirSync(FIX_SCREENSHOT_DIR, { recursive: true });
  });

  test('enforces strict CSP without inline scripts, loads global CSS, serves riot.txt 404, and captures EN CSP walkthrough', async ({
    page,
    request,
  }) => {
    test.setTimeout(90000);
    const externalRequests: string[] = [];
    const apiRequests: string[] = [];
    const wsConnections: string[] = [];
    const consoleErrors: string[] = [];
    const pageErrors: string[] = [];
    let faviconStatus = 0;
    let landingCspHeader = '';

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
      if (res.url() === 'http://127.0.0.1:4205/') {
        landingCspHeader = res.headers()['content-security-policy'] || '';
      }
      if (res.url().endsWith('/assets/siname-mark.svg')) {
        faviconStatus = res.status();
      }
    });
    page.on('websocket', (ws) => wsConnections.push(ws.url()));
    page.on('console', (msg) => {
      if (msg.type() === 'error') consoleErrors.push(msg.text());
    });
    page.on('pageerror', (err) => pageErrors.push(err.message));

    // 1. /riot.txt must return 404 text/plain without SPA fallback
    const riotRes = await request.get('/riot.txt');
    expect(riotRes.status()).toBe(404);
    expect(riotRes.headers()['content-type']).toContain('text/plain');
    const riotBody = await riotRes.text();
    expect(riotBody.toLowerCase()).not.toContain('<html');

    // 2. Direct load and reload of every route + heading hierarchy H1-first check (P2-02)
    for (const route of ALL_ROUTES) {
      await page.goto(route, { waitUntil: 'networkidle' });
      await expect(page.getByTestId('demo-banner')).toBeVisible();
      await expect(page.getByTestId('riot-disclaimer')).toBeVisible();

      const headingCheck = await page.evaluate(() => {
        const headings = Array.from(document.querySelectorAll('main h1, main h2'));
        return {
          h1Count: document.querySelectorAll('main h1').length,
          firstTag: headings[0]?.tagName ?? null,
        };
      });
      expect(headingCheck.h1Count, `Single H1 on ${route}`).toBe(1);
      expect(headingCheck.firstTag, `H1 before H2 on ${route}`).toBe('H1');

      await page.reload({ waitUntil: 'networkidle' });
      await expect(page.getByTestId('demo-banner')).toBeVisible();
    }

    // 3. P1-01 CSP & active CSS verification on desktop landing (1366x768)
    await page.setViewportSize({ width: 1366, height: 768 });
    await page.goto('/', { waitUntil: 'networkidle' });
    expect(landingCspHeader).toContain("script-src 'self'");
    const scriptDirective = landingCspHeader
      .split(';')
      .find((d) => d.trim().startsWith('script-src'))
      ?.trim();
    expect(scriptDirective).toBe("script-src 'self'");

    const cspDomCheck = await page.evaluate(() => {
      const inlineScripts = Array.from(document.querySelectorAll('script')).filter((s) => !s.src);
      const links = Array.from(document.querySelectorAll<HTMLLinkElement>('link[rel="stylesheet"]'));
      const btn = document.querySelector<HTMLElement>('.demo-btn--primary');
      return {
        inlineScriptCount: inlineScripts.length,
        stylesheets: links.map((l) => ({
          href: l.getAttribute('href'),
          media: l.getAttribute('media'),
          hasBeasties: l.hasAttribute('data-beasties-media'),
          rules: l.sheet ? l.sheet.cssRules.length : 0,
        })),
        bodyBg: getComputedStyle(document.body).backgroundColor,
        btnBg: btn ? getComputedStyle(btn).backgroundColor : null,
        btnColor: btn ? getComputedStyle(btn).color : null,
      };
    });
    expect(cspDomCheck.inlineScriptCount).toBe(0);
    expect(cspDomCheck.stylesheets.length).toBeGreaterThan(0);
    for (const sheet of cspDomCheck.stylesheets) {
      expect(sheet.media).toBeNull();
      expect(sheet.hasBeasties).toBe(false);
      expect(sheet.rules).toBeGreaterThan(10);
    }
    expect(cspDomCheck.bodyBg).toBe('rgb(8, 10, 18)');
    expect(cspDomCheck.btnBg).toBe('rgb(198, 255, 61)');
    expect(cspDomCheck.btnColor).toBe('rgb(8, 10, 18)');

    // Verify EN landing has no Spanish report leakage (P2-01 / P2-04)
    const landingText = await page.locator('main').innerText();
    expect(landingText).toContain('Proposed drill:');
    expect(landingText).toContain('Log kills, deaths, and the context of each engagement');
    expect(landingText).not.toContain('Informe seleccionado');
    expect(landingText).not.toContain('Una sola ventana sintética');

    await page.screenshot({ path: path.join(FIX_SCREENSHOT_DIR, '01_landing_desktop_csp.png'), fullPage: true });

    // 4. Full EN walkthrough + bilingual ES toggle + CSP screenshots
    await page.getByTestId('hero-cta-demo').click();
    await expect(page.getByTestId('demo-intro-page')).toBeVisible();
    await page.getByTestId('demo-next-link').click();
    await expect(page.getByTestId('demo-link-page')).toBeVisible();
    await page.getByTestId('demo-next-profile').click();
    await expect(page.getByTestId('demo-profile-page')).toBeVisible();
    await page.getByTestId('demo-next-matches').click();
    await expect(page.locator('[data-testid="demo-matches-table"] tbody tr')).toHaveCount(5);

    await page.getByTestId('demo-next-reports').click();
    await page.getByTestId('load-synthetic-report-btn').click();
    await expect(page.getByTestId('report-detail')).toBeVisible();
    const reportEnText = await page.getByTestId('report-detail').innerText();
    expect(reportEnText).toContain('Proposed drill:');
    expect(reportEnText).toContain('43 kills / 48 deaths');
    expect(reportEnText).not.toContain('Informe seleccionado');
    expect(reportEnText).not.toContain('Ejercicio propuesto:');
    await page.getByTestId('reopen-report-btn').click();
    await expect(page.getByTestId('reopen-confirmation')).toContainText('synthetic-report-a-v2');
    await page.screenshot({ path: path.join(FIX_SCREENSHOT_DIR, '03_report_en_csp.png'), fullPage: false });

    const drillEl = page.locator('[data-testid="report-priority"] p', { hasText: 'Proposed drill:' });
    await drillEl.scrollIntoViewIfNeeded();
    await page.screenshot({ path: path.join(FIX_SCREENSHOT_DIR, '04_drill_en_csp.png'), fullPage: false });

    // Check ES toggle on reports
    await page.getByTestId('lang-es').click();
    await expect(page.getByTestId('report-detail')).toContainText('Informe seleccionado');
    await page.getByTestId('lang-en').click();
    await expect(page.getByTestId('report-detail')).toContainText('Selected Report');

    // Progression EN (P2-04)
    await page.getByTestId('demo-next-progression').click();
    await expect(page.getByTestId('progression-trend')).toHaveText('insufficient_data');
    await expect(page.getByTestId('progression-narrative')).toContainText(
      'A single synthetic window cannot establish a consolidated trend.'
    );
    await page.screenshot({ path: path.join(FIX_SCREENSHOT_DIR, '06_progression_en_csp.png'), fullPage: true });

    // Profile B abstention EN
    await page.getByTestId('shell-profile-select').selectOption('b');
    await page.locator('.step-link', { hasText: '5.' }).click();
    await page.getByTestId('load-synthetic-report-btn').click();
    await expect(page.getByTestId('report-sample')).toContainText('0 matches analyzed');
    await expect(page.getByTestId('report-detail')).toContainText('no_matches_available');
    await page.screenshot({ path: path.join(FIX_SCREENSHOT_DIR, '05_no_data_en_csp.png'), fullPage: true });

    // Final reset
    await page.locator('.step-link', { hasText: '7.' }).click();
    await page.getByTestId('final-reset-btn').click();
    await expect(page.getByTestId('active-profile-label')).toContainText('DemoAgent#DEMO1');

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

  test('responsive across 7 viewports, EN mobile table hint, keyboard scroll, and reduced motion', async ({
    page,
  }) => {
    test.setTimeout(240000);
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto('/', { waitUntil: 'networkidle' });
    await page.screenshot({ path: path.join(FIX_SCREENSHOT_DIR, '02_landing_mobile_csp.png'), fullPage: false });

    for (const width of VIEWPORTS) {
      await page.setViewportSize({ width, height: 844 });
      for (const route of ALL_ROUTES) {
        await page.goto(route, { waitUntil: 'networkidle' });
        if (route === '/demo/informes') await page.getByTestId('load-synthetic-report-btn').click();
        const overflow = await page.evaluate(
          () => document.documentElement.scrollWidth - window.innerWidth
        );
        expect(overflow, `Overflow at ${width}px on ${route}`).toBeLessThanOrEqual(0);
        await page.getByTestId('lang-es').click();
        await expect(page.locator('html')).toHaveAttribute('lang', 'es');
        const spanishOverflow = await page.evaluate(
          () => document.documentElement.scrollWidth - window.innerWidth
        );
        expect(spanishOverflow, `Spanish overflow at ${width}px on ${route}`).toBeLessThanOrEqual(0);
      }
    }

    // Mobile table scroll & EN hint (P2-04) at 390px
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto('/demo/partidas', { waitUntil: 'networkidle' });
    const tableWrap = page.getByTestId('matches-table-wrap');
    await expect(tableWrap).toHaveAttribute('role', 'region');
    await expect(tableWrap).toHaveAttribute('tabindex', '0');
    await expect(tableWrap).toHaveAttribute('aria-label', /Scroll horizontally to view all columns/);
    const beforeContent = await tableWrap.evaluate(
      (el) => getComputedStyle(el, '::before').content
    );
    expect(beforeContent).toContain('Scroll horizontally to view all columns');
    await tableWrap.focus();
    const beforeScroll = await tableWrap.evaluate((el) => el.scrollLeft);
    await page.keyboard.press('ArrowRight');
    // Chrome applies keyboard scrolling over multiple animation frames.
    await expect.poll(() => tableWrap.evaluate((el) => el.scrollLeft)).toBeGreaterThan(beforeScroll);

    await page.emulateMedia({ reducedMotion: 'reduce' });
    await page.goto('/', { waitUntil: 'networkidle' });
    const animDuration = await page.evaluate(() =>
      Number.parseFloat(getComputedStyle(document.querySelector('.demo-btn--primary')!).transitionDuration)
    );
    expect(animDuration).toBeLessThanOrEqual(0.001);
  });

  test('keyboard, focus, menu, fragments and synthetic profile switching', async ({page}) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto('/', { waitUntil: 'networkidle' });
    await page.keyboard.press('Tab');
    await expect(page.locator('.skip-link')).toBeFocused();
    await page.keyboard.press('Enter');
    await expect(page.locator('main')).toBeFocused();
    await page.locator('a[href="/#sample"]').click();
    await expect(page.locator('#sample')).toBeFocused();
    await expect(page.locator('#sample-heading')).toBeInViewport();
    const menu=page.getByTestId('mobile-menu-toggle');
    await menu.click();
    await expect(menu).toHaveAttribute('aria-expanded','true');
    await page.keyboard.press('Tab');
    await expect(page.getByTestId('mobile-nav').locator('a').first()).toBeFocused();
    await page.keyboard.press('Escape');
    await expect(menu).toBeFocused();
    await expect(menu).toHaveAttribute('aria-expanded','false');
    await page.getByTestId('lang-es').click();
    await page.getByTestId('hero-cta-demo').click();
    await expect(page.locator('h1')).toBeFocused();
    await expect(page).toHaveTitle(/Antes de empezar/);
    await page.getByTestId('demo-next-link').click();
    await page.getByTestId('demo-next-profile').click();
    await page.getByTestId('select-profile-b').click();
    await page.getByTestId('demo-next-matches').click();
    await expect(page.getByTestId('matches-empty-state')).toContainText('DemoRookie');
    await page.getByTestId('demo-next-reports').click();
    await page.getByTestId('load-synthetic-report-btn').click();
    await expect(page.getByTestId('report-detail')).toContainText('No hay partidas disponibles');
    await expect(page.getByTestId('report-priority')).toHaveCount(0);
    await page.getByTestId('shell-profile-select').selectOption('a');
    await expect(page.getByTestId('report-not-loaded-yet')).toBeVisible();
    await page.getByTestId('load-synthetic-report-btn').click();
    await expect(page.getByTestId('report-priority')).toContainText('Ejercicio propuesto');
    await page.getByTestId('demo-next-progression').click();
    await expect(page.getByTestId('progression-narrative')).toContainText('Una sola ventana');
    await page.getByTestId('demo-next-final').click();
    await page.getByTestId('final-reset-btn').click();
    await expect(page.getByTestId('reset-confirmation')).toContainText('Informes borrados');
    await page.locator('footer a[href="/#contact"]').click();
    await expect(page.locator('#contact')).toBeFocused();
    await expect(page.locator('#contact h3')).toBeInViewport();
  });

  test('axe WCAG 2.2 AA and best-practice (P2-05 region fixed) audit on desktop and mobile', async ({
    page,
  }) => {
    test.setTimeout(90000);
    const auditRoutes = ALL_ROUTES;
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
          .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice'])
          .analyze();
        expect(results.violations, `Axe violations on ${route} @ ${vp.width}px`).toEqual([]);
      }
    }
  });
});
