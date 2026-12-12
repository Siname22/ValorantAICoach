import { HttpClient, provideHttpClient, withInterceptors } from '@angular/common/http';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { firstValueFrom } from 'rxjs';
import { routes } from '../app/app.routes';
import { ApiClientService } from '../app/core/api/api-client.service';
import { DEMO_MODE, DEMO_RESET } from './demo-mode.token';
import { demoBlockAllHttpInterceptor } from './demo-network-block.interceptor';
import { DemoLangService } from './demo-lang.service';
import { DemoReportViewComponent } from './demo-report-view.component';
import { DemoRootComponent } from './demo-root.component';
import { DemoStateService } from './demo-state.service';
import { demoRoutes } from './demo.routes';
import { LandingPageComponent } from './pages/landing-page.component';
import { PrivacyPageComponent } from './pages/privacy-page.component';
import { SyntheticDemoApiService } from './synthetic-demo-api.service';

interface DemoReportPayload {
  sample_matches: number;
  sample_metadata: { fetched_matches: number; abstention_reason: string | null };
  aggregate_metrics: { kd_ratio: number | null };
  grounded_priorities: { id: string; evidence: { provenance: unknown[] }[] }[];
}

describe('DEMO-02 isolated presentation & synthetic demo', () => {
  let api: SyntheticDemoApiService;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [DemoRootComponent, LandingPageComponent, PrivacyPageComponent, DemoReportViewComponent],
      providers: [
        provideRouter(demoRoutes),
        provideHttpClient(withInterceptors([demoBlockAllHttpInterceptor])),
        SyntheticDemoApiService,
        { provide: ApiClientService, useExisting: SyntheticDemoApiService },
        { provide: DEMO_MODE, useValue: true },
        {
          provide: DEMO_RESET,
          useFactory: (service: SyntheticDemoApiService) => () => service.reset(),
          deps: [SyntheticDemoApiService],
        },
      ],
    }).compileComponents();
    api = TestBed.inject(SyntheticDemoApiService);
  });

  it('keeps demo routes completely separated from production routes', () => {
    const topDemoPaths = demoRoutes.map((route) => route.path);
    expect(topDemoPaths).toEqual(['', 'demo', 'privacy', 'terms', '**']);
    const demoChildren = demoRoutes.find((route) => route.path === 'demo')?.children?.map((c) => c.path);
    expect(demoChildren).toEqual(['', 'vinculo', 'perfil', 'partidas', 'informes', 'progresion', 'final']);

    // Production app routes must remain untouched and protected
    expect(routes.some((route) => route.path === 'coach')).toBeTrue();
    expect(routes.some((route) => route.path === 'marcador')).toBeTrue();
    expect(routes.some((route) => route.path === 'privacy')).toBeFalse();
    expect(routes.find((route) => route.path === 'informes')?.canActivate?.length).toBe(1);
  });

  it('verifies DemoAgent#DEMO1 43/48 K/D boundary report and in-memory reopen', async () => {
    const matches = await firstValueFrom(api.getPlayerMatches('DemoAgent', 'DEMO1', 5, 'eu'));
    expect(matches.matches.length).toBe(5);
    expect(matches.matches.reduce((sum, m) => sum + m.kills, 0)).toBe(43);
    expect(matches.matches.reduce((sum, m) => sum + m.deaths, 0)).toBe(48);

    const report = await firstValueFrom(api.generateCoachingReport('DemoAgent', 'DEMO1', 5, 'eu'));
    const payload = report.payload as unknown as DemoReportPayload;
    expect(report.schema_version).toBe(2);
    expect(payload.sample_matches).toBe(5);
    expect(payload.aggregate_metrics.kd_ratio).toBe(0.9);
    expect(43 * 10).toBeLessThan(48 * 9);
    expect(payload.grounded_priorities.map((p) => p.id)).toEqual(['combat.low_kd']);
    expect(payload.grounded_priorities[0].evidence[0].provenance.length).toBe(5);

    const reopened = await firstValueFrom(api.getCoachingReport('DemoAgent', 'DEMO1', report.id, 'eu'));
    expect(reopened.id).toBe(report.id);
    await expectAsync(firstValueFrom(api.getCoachingReport('DemoRookie', 'DEMO2', report.id, 'na'))).toBeRejected();
  });

  it('verifies DemoRookie#DEMO2 abstention and ephemeral reset', async () => {
    const empty = await firstValueFrom(api.generateCoachingReport('DemoRookie', 'DEMO2', 5, 'na'));
    const payload = empty.payload as unknown as DemoReportPayload;
    expect(payload.sample_matches).toBe(0);
    expect(payload.sample_metadata.fetched_matches).toBe(0);
    expect(payload.sample_metadata.abstention_reason).toBe('no_matches_available');
    expect(payload.aggregate_metrics.kd_ratio).toBeNull();
    expect(payload.grounded_priorities).toEqual([]);

    const prog = await firstValueFrom(api.getPlayerProgression('DemoRookie', 'DEMO2', 'na'));
    expect(prog.overall_trend).toBe('insufficient_data');

    api.reset();
    const list = await firstValueFrom(api.getCoachingReports('DemoRookie', 'DEMO2', 5, 'na'));
    expect(list.count).toBe(0);
  });

  it('fails closed on arbitrary identities, mutating methods, and all HttpClient requests', async () => {
    await expectAsync(firstValueFrom(api.getPlayer('RealPlayer', 'NA1', 'na'))).toBeRejected();
    await expectAsync(firstValueFrom(api.chat({ message: 'hi' }))).toBeRejected();
    await expectAsync(firstValueFrom(api.login({ email: 'a@b.c', password: 'pw' }))).toBeRejected();
    await expectAsync(firstValueFrom(api.deleteMe())).toBeRejected();
    await expectAsync(firstValueFrom(api.syncPlayer('DemoAgent', 'DEMO1', 'eu'))).toBeRejected();

    const http = TestBed.inject(HttpClient);
    await expectAsync(firstValueFrom(http.get('/v1/players/Other/REAL'))).toBeRejectedWithError(/Demo HTTP request blocked/);
    await expectAsync(firstValueFrom(http.get('https://api.henrikdev.xyz/valorant/v1'))).toBeRejectedWithError(/Demo HTTP request blocked/);
  });

  it('resolves QA-09 & P2-05 (aside landmark, no header[role="status"]) and translates frozen v2 report in EN', async () => {
    const rootFixture = TestBed.createComponent(DemoRootComponent);
    rootFixture.detectChanges();
    const rootEl = rootFixture.nativeElement as HTMLElement;
    expect(rootEl.querySelector('header[role="status"]')).toBeNull();
    expect(rootEl.querySelector('aside [data-testid="demo-banner"]')).not.toBeNull();
    expect(rootEl.querySelector('[data-testid="riot-disclaimer"]')?.textContent).toContain(
      "SiNaMe AI Coach isn't endorsed by Riot Games"
    );

    const state = TestBed.inject(DemoStateService);
    const i18n = TestBed.inject(DemoLangService);
    i18n.setLang('en');
    await state.selectProfile('a');
    const landingFixture = TestBed.createComponent(LandingPageComponent);
    landingFixture.detectChanges();
    const landingText = (landingFixture.nativeElement as HTMLElement).textContent ?? '';
    expect(landingText).toContain('43/48');
    expect(landingText).toContain('Proposed drill:');
    expect(landingText).toContain('Log kills, deaths, and the context of each engagement');

    const reportViewFixture = TestBed.createComponent(DemoReportViewComponent);
    reportViewFixture.componentRef.setInput('report', state.getSnapshot('b').report);
    reportViewFixture.detectChanges();
    expect((reportViewFixture.nativeElement as HTMLElement).textContent).toContain(
      'no_matches_available'
    );

    i18n.setLang('es');
    reportViewFixture.detectChanges();
    expect((reportViewFixture.nativeElement as HTMLElement).textContent).toContain(
      'No hay partidas disponibles para analizar.'
    );

    i18n.setLang('en');
    const privacyFixture = TestBed.createComponent(PrivacyPageComponent);
    privacyFixture.detectChanges();
    expect((privacyFixture.nativeElement as HTMLElement).textContent).toContain(
      'DRAFT PENDING LEGAL REVIEW'
    );
  });
});
