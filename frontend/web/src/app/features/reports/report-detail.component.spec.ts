import { TestBed } from '@angular/core/testing';
import { CoachingReportDetailResponse } from '../../core/api/api-models';
import { ReportDetailComponent } from './report-detail.component';

describe('ReportDetailComponent', () => {
  function render(report: CoachingReportDetailResponse): HTMLElement {
    const fixture = TestBed.createComponent(ReportDetailComponent);
    fixture.componentInstance.report = report;
    fixture.detectChanges();
    return fixture.nativeElement as HTMLElement;
  }

  it('shows no more than two evidenced priorities, exercises and the observed sample', () => {
    const view = render({
      id: 'report-a',
      payload: {
        executive_summary: 'Síntesis observada',
        sample_matches: 2,
        critical_flaws: [
          'Combate: mejorar duelos',
          'Economía: revisar compras',
          'Rol: revisar apoyo',
        ],
        training_plan: [
          'Mecánica: práctica de duelos',
          'Finanzas: revisar compra',
          'Rol: práctica de apoyo',
        ],
      },
      evidence: [
        { metric: 'kd_ratio', value: 0.8 },
        { economy_rating: 55, force_buys: 2 },
        { role: 'Initiator', role_score: 60 },
      ],
    });
    expect(view.querySelectorAll('[data-testid="report-priority"]').length).toBe(2);
    expect(view.textContent).toContain('Síntesis observada');
    expect(view.textContent).toContain('K/D: 0.8');
    expect(view.textContent).toContain('Valoración económica: 55/100 · compras forzadas: 2');
    expect(view.textContent).toContain('práctica de duelos');
    expect(view.textContent).toContain('2 partidas analizadas');
    expect(view.textContent).not.toContain('Rol: revisar apoyo');
  });

  it('omits unsupported conclusions and exercises from a partial report', () => {
    const view = render({
      id: 'report-b',
      payload: {
        executive_summary: 'Síntesis parcial',
        critical_flaws: ['Combate: revisar duelos', 'Economía: revisar compras'],
        training_plan: ['Mecánica: práctica de duelos', 'Finanzas: revisar compra'],
      },
      evidence: [{ metric: 'kd_ratio', value: 0.9 }, { status: 'insufficient_data' }],
    });
    expect(view.querySelectorAll('[data-testid="report-priority"]').length).toBe(1);
    expect(view.textContent).toContain('Combate: revisar duelos');
    expect(view.textContent).not.toContain('Economía: revisar compras');
    expect(view.textContent).not.toContain('Finanzas: revisar compra');
    expect(view.querySelector('[data-testid="report-sample-unknown"]')).toBeTruthy();
  });

  it('abstains when the report contains no measurable evidence', () => {
    const view = render({
      id: 'report-c',
      payload: {
        executive_summary: 'Conclusión sin soporte',
        critical_flaws: ['Combate: afirmación sin soporte'],
        training_plan: ['Mecánica: consejo sin soporte'],
      },
      evidence: [{ status: 'insufficient_data', reason: 'No data' }],
    });
    expect(view.querySelector('[data-testid="insufficient-report"]')).toBeTruthy();
    expect(view.textContent).not.toContain('Conclusión sin soporte');
    expect(view.textContent).not.toContain('consejo sin soporte');
  });
});
