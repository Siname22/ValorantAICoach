import { TestBed, fakeAsync, tick } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { of, Subject, throwError } from 'rxjs';
import { ReportsComponent, toReportSummary } from './reports.component';
import { ApiClientService } from '../../core/api/api-client.service';
import { ActivePlayerService } from '../../core/player/active-player.service';
import { TokenService } from '../../core/auth/token.service';
import { CoachingReportDetailResponse, CoachingReportSummary } from '../../core/api/api-models';

describe('ReportsComponent', () => {
  it('accepts a nullable date from the regenerated report contract', () => {
    expect(toReportSummary({ id: 'legacy', created_at: null, payload: {} }).created_at)
      .toBeUndefined();
  });
  let apiSpy: jasmine.SpyObj<ApiClientService>;
  let active: ActivePlayerService;

  function create(withPlayer = true) {
    if (withPlayer) {
      active.set({ gameName: 'Alpha', tagLine: 'EU1', region: 'eu' });
    }
    const fixture = TestBed.createComponent(ReportsComponent);
    fixture.detectChanges();
    return fixture;
  }

  beforeEach(async () => {
    sessionStorage.clear();
    apiSpy = jasmine.createSpyObj('ApiClientService', [
      'getCoachingReports',
      'getPlayerProgression',
      'getCoachingReport',
      'generateCoachingReport',
    ]);
    apiSpy.getCoachingReports.and.returnValue(of({ reports: [], count: 0 }));
    apiSpy.getPlayerProgression.and.returnValue(throwError(() => new Error('unavailable')));
    apiSpy.getCoachingReport.and.callFake((_name, _tag, id) => of({ id, payload: {}, evidence: [] }));

    await TestBed.configureTestingModule({
      imports: [ReportsComponent],
      providers: [provideRouter([]), { provide: ApiClientService, useValue: apiSpy }],
    }).compileComponents();
    active = TestBed.inject(ActivePlayerService);
  });

  afterEach(() => sessionStorage.clear());

  it('never renders the demo identity, demo report or fixed figures', () => {
    const f = create();
    const text = f.nativeElement.textContent;
    expect(text).not.toContain('TenZ');
    expect(text).not.toContain('report-demo');
    expect(text).not.toContain('Optimización de disciplina económica');
    expect(text).not.toContain('74%');
    expect(text).not.toContain('89%');
    expect(text).not.toContain('A-');
    expect(text).not.toContain('+12.4');
  });

  it('does not show fixed agent advice without report evidence', () => {
    const text = create().nativeElement.textContent;
    expect(text).not.toContain('Supervisa la disciplina');
    expect(text).toContain('Selecciona un informe');
  });

  it('loads the report history from the API for the selected player and region', () => {
    apiSpy.getCoachingReports.and.returnValue(
      of({
        reports: [
          {
            id: 'r-1',
            created_at: '2026-11-20T10:00:00Z',
            payload: {
              executive_summary: 'Resumen real',
              key_strengths: ['Buen uso de utilidad'],
              critical_flaws: ['Economía irregular'],
            },
          },
          { id: 'r-2', created_at: '2026-11-19T10:00:00Z', summary: 'Otro', strengths: '', weaknesses: '' },
        ],
        count: 2,
      })
    );
    const f = create();
    expect(apiSpy.getCoachingReports).toHaveBeenCalledWith('Alpha', 'EU1', 20, 'eu');
    expect(apiSpy.getPlayerProgression).toHaveBeenCalledWith('Alpha', 'EU1', 'eu');
    expect(f.componentInstance.reports().map((r) => r.id)).toEqual(['r-1', 'r-2']);
    const text = f.nativeElement.textContent;
    expect(apiSpy.getCoachingReport).toHaveBeenCalledWith('Alpha', 'EU1', 'r-1', 'eu');
    expect(text).toContain('Informe guardado');
    expect(text).toContain('Alpha#EU1');
  });

  it('shows an explicit empty state when the player has no reports', () => {
    const f = create();
    expect(f.nativeElement.querySelector('[data-testid="empty-history"]')).toBeTruthy();
    expect(f.componentInstance.reports().length).toBe(0);
  });

  it('shows a loading state while the history is pending', () => {
    const pending = new Subject<{ reports: CoachingReportSummary[]; count: number }>();
    apiSpy.getCoachingReports.and.returnValue(pending);
    const f = create();
    expect(f.nativeElement.querySelector('[data-testid="loading"]')).toBeTruthy();
  });

  it('ignores late history from an earlier selection of the same identity', () => {
    const old = new Subject<{ reports: CoachingReportSummary[]; count: number }>();
    apiSpy.getCoachingReports.and.returnValues(
      old,
      of({ reports: [{ id: 'current', summary: 'Actual' }], count: 1 })
    );
    const f = create();
    active.set({ gameName: 'Alpha', tagLine: 'EU1', region: 'na' });
    f.componentInstance.loadHistory();
    old.next({ reports: [{ id: 'old', summary: 'Anterior' }], count: 1 });
    expect(f.componentInstance.reports().map((report) => report.id)).toEqual(['current']);
  });

  it('shows an error and no fabricated reports when the history request fails', () => {
    apiSpy.getCoachingReports.and.returnValue(throwError(() => new Error('503')));
    const f = create();
    expect(f.nativeElement.querySelector('[data-testid="history-error"]')).toBeTruthy();
    expect(f.componentInstance.reports()).toEqual([]);
    expect(f.nativeElement.querySelector('.report-item')).toBeNull();
    expect(f.nativeElement.textContent).not.toContain('TenZ');
  });

  it('asks to select a player and does not call the API when none is selected', () => {
    const f = create(false);
    expect(apiSpy.getCoachingReports).not.toHaveBeenCalled();
    expect(f.nativeElement.querySelector('[data-testid="no-player"]')).toBeTruthy();
    expect(f.nativeElement.querySelector('button.btn-primary').disabled).toBeTrue();
  });

  it('generates a report for the active player and region and prepends it', () => {
    apiSpy.generateCoachingReport.and.returnValue(
      of({
        id: 'new-1',
        payload: { executive_summary: 'Nuevo', key_strengths: ['A'], critical_flaws: ['B'] },
        created_at: '2026-11-25T10:00:00Z',
      } satisfies CoachingReportDetailResponse)
    );
    const f = create();
    f.componentInstance.onGenerateReport();
    expect(apiSpy.generateCoachingReport).toHaveBeenCalledWith('Alpha', 'EU1', 5, 'eu');
    expect(f.componentInstance.reports()[0].id).toBe('new-1');
    expect(f.componentInstance.statusMessage()).toContain('éxito');
  });

  it('does not let an earlier history response hide a newly generated report', () => {
    const pending = new Subject<{ reports: CoachingReportSummary[]; count: number }>();
    apiSpy.getCoachingReports.and.returnValue(pending);
    apiSpy.generateCoachingReport.and.returnValue(of({
      id: 'fresh-report', payload: { executive_summary: 'Nuevo' },
      created_at: '2026-11-25T10:00:00Z',
    } satisfies CoachingReportDetailResponse));
    const f = create();
    f.componentInstance.onGenerateReport();
    pending.next({ reports: [], count: 0 });
    expect(f.componentInstance.reports().map((report) => report.id)).toEqual(['fresh-report']);
  });

  it('does not claim success when the backend returns no report', () => {
    apiSpy.generateCoachingReport.and.returnValue(of({ status: 'insufficient_data' } as CoachingReportDetailResponse));
    const f = create();
    f.componentInstance.onGenerateReport();
    expect(f.componentInstance.reports().length).toBe(0);
    expect(f.componentInstance.statusMessage()).not.toContain('éxito');
  });

  it('surfaces the API error when generation fails', () => {
    apiSpy.generateCoachingReport.and.returnValue(
      throwError(() => ({ error: { detail: 'Sin partidas suficientes' } }))
    );
    const f = create();
    f.componentInstance.onGenerateReport();
    expect(f.componentInstance.statusMessage()).toBe('Sin partidas suficientes');
    expect(f.componentInstance.reports().length).toBe(0);
  });

  it('shows the generated response without claiming persistence when storage is unavailable', () => {
    apiSpy.generateCoachingReport.and.returnValue(of({ id: 'ephemeral', payload: { sample_matches: 0 }, evidence: [] }));
    apiSpy.getCoachingReport.and.returnValue(throwError(() => new Error('404')));
    const f = create();
    f.componentInstance.onGenerateReport();
    f.detectChanges();
    expect(f.componentInstance.selectedReport()?.id).toBe('ephemeral');
    expect(f.componentInstance.reports()).toEqual([]);
    expect(f.componentInstance.statusMessage()).toContain('guardado');
    expect(f.nativeElement.querySelector('[data-testid="detail-error"]')).toBeNull();
  });

  it('keeps an explicit saved-report selection when generation finishes later', () => {
    const pending = new Subject<CoachingReportDetailResponse>();
    apiSpy.getCoachingReports.and.returnValue(of({ reports: [{ id: 'saved', payload: {} }], count: 1 }));
    apiSpy.generateCoachingReport.and.returnValue(pending);
    const f = create();
    f.componentInstance.onGenerateReport();
    f.componentInstance.openReport('saved');
    pending.next({ id: 'new', payload: { sample_matches: 1 }, evidence: [] });
    expect(f.componentInstance.selectedReport()?.id).toBe('saved');
  });

  it('offers retry after a report detail request times out', fakeAsync(() => {
    apiSpy.getCoachingReports.and.returnValue(of({ reports: [{ id: 'saved', payload: {} }], count: 1 }));
    apiSpy.getCoachingReport.and.returnValue(new Subject<CoachingReportDetailResponse>());
    const f = create();
    expect(f.componentInstance.loadingDetail()).toBeTrue();
    tick(15_001);
    f.detectChanges();
    expect(f.componentInstance.loadingDetail()).toBeFalse();
    expect(f.nativeElement.querySelector('[data-testid="detail-error"]')).toBeTruthy();
  }));

  it('shows a recoverable error when an older report cannot be retrieved by ID', () => {
    apiSpy.getCoachingReports.and.returnValue(of({ reports: [{ id: 'saved', payload: {} }], count: 1 }));
    apiSpy.getCoachingReport.and.returnValue(throwError(() => new Error('404')));
    const f = create();
    expect(f.nativeElement.querySelector('[data-testid="detail-error"]')).toBeTruthy();
    expect(f.componentInstance.selectedReport()).toBeNull();
  });

  it('ignores an older region detail response after changing player selection', () => {
    const old = new Subject<CoachingReportDetailResponse>();
    apiSpy.getCoachingReports.and.returnValues(
      of({ reports: [{ id: 'old', payload: {} }], count: 1 }),
      of({ reports: [{ id: 'current', payload: {} }], count: 1 })
    );
    apiSpy.getCoachingReport.and.returnValues(old, of({ id: 'current', payload: {}, evidence: [] }));
    const f = create();
    active.set({ gameName: 'Beta', tagLine: 'TAG', region: 'na' });
    f.detectChanges();
    old.next({ id: 'old', payload: { executive_summary: 'Stale' }, evidence: [] });
    expect(apiSpy.getCoachingReport).toHaveBeenCalledWith('Beta', 'TAG', 'current', 'na');
    expect(f.componentInstance.selectedReport()?.id).toBe('current');
    expect(f.nativeElement.textContent).not.toContain('Stale');
  });

  it('clears report data when the account signs out and ignores its late response', () => {
    const pending = new Subject<CoachingReportDetailResponse>();
    apiSpy.getCoachingReports.and.returnValue(of({ reports: [{ id: 'private', payload: {} }], count: 1 }));
    apiSpy.getCoachingReport.and.returnValue(pending);
    const f = create();
    const token = TestBed.inject(TokenService);
    token.setToken('session-a');
    f.detectChanges();
    token.clearToken();
    f.detectChanges();
    pending.next({ id: 'private', payload: { executive_summary: 'Private' }, evidence: [] });
    expect(f.componentInstance.selectedReport()).toBeNull();
    expect(f.componentInstance.reports()).toEqual([]);
    expect(f.nativeElement.textContent).not.toContain('Private');
  });

  it('separates two accounts even if they select the same player and region', () => {
    const old = new Subject<{ reports: CoachingReportSummary[]; count: number }>();
    apiSpy.getCoachingReports.and.returnValues(
      old, of({ reports: [{ id: 'second-account', payload: {} }], count: 1 })
    );
    const token = TestBed.inject(TokenService);
    token.setToken('account-a');
    const f = create();
    token.setToken('account-b');
    f.detectChanges();
    old.next({ reports: [{ id: 'first-account', payload: {} }], count: 1 });
    expect(f.componentInstance.reports().map((report) => report.id)).toEqual(['second-account']);
    expect(f.componentInstance.selectedReport()?.id).toBe('second-account');
  });

  it('ignores a generated report returned after the player and region change', () => {
    const pending = new Subject<CoachingReportDetailResponse>();
    apiSpy.generateCoachingReport.and.returnValue(pending);
    const f = create();
    f.componentInstance.onGenerateReport();
    active.set({ gameName: 'Beta', tagLine: 'TAG', region: 'na' });
    f.detectChanges();
    pending.next({ id: 'old', payload: { executive_summary: 'Stale' }, evidence: [] });
    expect(f.componentInstance.reports()).toEqual([]);
    expect(f.componentInstance.selectedReport()).toBeNull();
    expect(f.componentInstance.generating()).toBeFalse();
    expect(f.nativeElement.textContent).not.toContain('Stale');
  });

  it('shows explicit HTTP 429 and 503 messages for history and generation failures', () => {
    apiSpy.getCoachingReports.and.returnValue(throwError(() => ({ status: 429 })));
    const f = create();
    expect(f.componentInstance.historyError()).toContain('429');

    apiSpy.getCoachingReports.and.returnValue(throwError(() => ({ status: 503 })));
    f.componentInstance.loadHistory();
    expect(f.componentInstance.historyError()).toContain('503');

    apiSpy.generateCoachingReport.and.returnValue(throwError(() => ({ status: 429 })));
    f.componentInstance.onGenerateReport();
    expect(f.componentInstance.statusMessage()).toContain('429');

    apiSpy.generateCoachingReport.and.returnValue(throwError(() => ({ status: 503 })));
    f.componentInstance.onGenerateReport();
    expect(f.componentInstance.statusMessage()).toContain('503');
  });
});
