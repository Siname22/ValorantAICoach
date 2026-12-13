import { DOCUMENT, Injector, runInInjectionContext } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { ReportDetailComponent } from '../../features/reports/report-detail.component';
import { formatRateLimitMessage, formatUnavailableMessage } from '../api/api-error.util';
import { LanguageService } from './language.service';

describe('LanguageService', () => {
  const key = 'siname.language';
  let previous: string | null;
  let previousLang: string;

  beforeEach(() => {
    previous = localStorage.getItem(key);
    previousLang = document.documentElement.lang;
    localStorage.removeItem(key);
  });

  afterEach(() => {
    if (previous === null) localStorage.removeItem(key);
    else localStorage.setItem(key, previous);
    document.documentElement.lang = previousLang;
  });

  it('defaults to Spanish and persists only the explicit language choice', () => {
    const language = TestBed.inject(LanguageService);
    expect(language.lang()).toBe('es');
    expect(document.documentElement.lang).toBe('es');
    expect(localStorage.getItem(key)).toBeNull();
    const writes = spyOn(Storage.prototype, 'setItem').and.callThrough();
    const message = language.message<string>('');
    message.set('Recargando', 'Reloading');
    expect(message()).toBe('Recargando');
    language.setLanguage('en');
    expect(document.documentElement.lang).toBe('en');
    expect(message()).toBe('Reloading');
    message.set('Texto externo');
    expect(message()).toBe('Texto externo');
    expect(writes.calls.allArgs()).toEqual([[key, 'en']]);
    TestBed.resetTestingModule();
    expect(TestBed.inject(LanguageService).lang()).toBe('en');
  });

  it('ignores an unknown saved choice', () => {
    localStorage.setItem(key, 'xx');
    expect(TestBed.inject(LanguageService).lang()).toBe('es');
  });

  it('works in memory if browser storage is unavailable', () => {
    // Keep the failure local to this service. Jasmine teardown may restore a previous choice.
    const storage = jasmine.createSpyObj<Storage>('storage', ['getItem', 'setItem']);
    storage.getItem.and.throwError('Storage unavailable');
    storage.setItem.and.throwError('Storage unavailable');
    const page = { documentElement: document.documentElement, defaultView: { localStorage: storage } };
    const injector = Injector.create({ providers: [{ provide: DOCUMENT, useValue: page }] });
    const language = runInInjectionContext(injector, () => new LanguageService());
    expect(storage.getItem).toHaveBeenCalledWith(key);
    expect(language.lang()).toBe('es');
    language.setLanguage('en');
    expect(document.documentElement.lang).toBe('en');
    expect(language.lang()).toBe('en');
    expect(storage.setItem).toHaveBeenCalledWith(key, 'en');
    injector.destroy();
  });

  it('keeps service error codes and retry intervals', () => {
    const err = { error: { retry_after: 7.5 } };
    expect(formatRateLimitMessage(err)).toContain('Reintenta en 8 s.');
    expect(formatRateLimitMessage(err, undefined, 'en')).toContain('(429). Retry in 8 s.');
    expect(formatUnavailableMessage('Match data', 'en')).toContain('unavailable (503)');
  });

  it('translates evidence in place and preserves report content', () => {
    const fixture = TestBed.createComponent(ReportDetailComponent);
    const evidence = [{ metric: 'kd_ratio', numerator: 43, denominator: 48, scope: 'player_sample' }];
    const priority = { area: 'combat', evidence, conclusion: 'Texto del informe' };
    fixture.componentRef.setInput('report', { payload: { grounded_priorities: [priority] }, evidence });
    fixture.detectChanges();
    const view = fixture.nativeElement as HTMLElement;
    expect(view.textContent).toContain('43 bajas / 48 muertes');
    TestBed.inject(LanguageService).setLanguage('en');
    fixture.detectChanges();
    expect(view.textContent).toContain('Selected report');
    expect(view.textContent).toContain('43 kills / 48 deaths');
    expect(view.textContent).toContain('Texto del informe');
    TestBed.inject(LanguageService).setLanguage('es');
    fixture.detectChanges();
    expect(view.textContent).toContain('Informe seleccionado');
    expect(view.textContent).toContain('43 bajas / 48 muertes');
  });
});
