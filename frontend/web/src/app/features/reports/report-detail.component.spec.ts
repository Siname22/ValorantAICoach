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
        sample_matches: 2,
        grounded_priorities: [
          {
            area: 'combat',
            conclusion: 'K/D observado: 0.8',
            evidence: [{ metric: 'kd_ratio', value: 0.8 }],
            exercise: 'práctica de duelos',
          },
          {
            area: 'economy',
            conclusion: 'Compra forzada registrada',
            evidence: [{ type: 'force_buy_risk', round: 2, remaining: 200 }],
            exercise: 'revisar compra',
          },
          {
            area: 'role',
            conclusion: 'Rol: revisar apoyo',
            evidence: [{ role: 'Initiator', role_score: 60 }],
            exercise: 'práctica de apoyo',
          },
        ],
      },
      evidence: [
        { metric: 'kd_ratio', value: 0.8 },
        { economy_rating: 55, force_buys: 2 },
        { role: 'Initiator', role_score: 60 },
      ],
    });
    expect(view.querySelectorAll('[data-testid="report-priority"]').length).toBe(2);
    expect(view.textContent).toContain('K/D: 0.8');
    expect(view.textContent).toContain('200 créditos restantes');
    expect(view.textContent).toContain('práctica de duelos');
    expect(view.textContent).toContain('2 partidas analizadas');
    expect(view.textContent).not.toContain('Rol: revisar apoyo');
  });

  it('omits unsupported conclusions and exercises from a partial report', () => {
    const view = render({
      id: 'report-b',
      payload: {
        grounded_priorities: [
          {
            area: 'combat',
            conclusion: 'K/D observado: 0.9',
            evidence: [{ metric: 'kd_ratio', value: 0.9 }],
            exercise: 'práctica de duelos',
          },
          {
            area: 'economy',
            conclusion: 'Economía sin soporte',
            evidence: [],
            exercise: 'revisar compra',
          },
        ],
      },
      evidence: [{ metric: 'kd_ratio', value: 0.9 }, { status: 'insufficient_data' }],
    });
    expect(view.querySelectorAll('[data-testid="report-priority"]').length).toBe(1);
    expect(view.textContent).toContain('K/D observado: 0.9');
    expect(view.textContent).not.toContain('Economía sin soporte');
    expect(view.textContent).not.toContain('revisar compra');
    expect(view.querySelector('[data-testid="report-sample-unknown"]')).toBeTruthy();
  });

  it('abstains when the report contains no measurable evidence', () => {
    const view = render({
      id: 'report-c',
      payload: {
        executive_summary: 'Conclusión sin soporte',
        grounded_priorities: [],
      },
      evidence: [{ metric: 'kd_ratio', value: 0.7 }],
    });
    expect(view.querySelector('[data-testid="no-priorities"]')).toBeTruthy();
    expect(view.textContent).not.toContain('Conclusión sin soporte');
    expect(view.textContent).not.toContain('consejo sin soporte');
  });

  it('shows a known zero sample even without evidence', () => {
    const view = render({ id: 'report-d', payload: { sample_matches: 0 }, evidence: [] });
    expect(view.querySelector('[data-testid="report-sample"]')?.textContent).toContain(
      '0 partidas'
    );
    expect(view.querySelector('[data-testid="insufficient-report"]')).toBeTruthy();
  });

  it('recognizes the older econ_rating evidence shape as an observation', () => {
    const view = render({ id: 'report-e', payload: {}, evidence: [{ econ_rating: 65 }] });
    expect(view.textContent).toContain('Valoración económica: 65/100');
  });

  it('shows v2 aggregate provenance and limitations without assigning the ratio to one agent', () => {
    const view = render({
      id: 'report-v2',
      schema_version: 2,
      payload: {
        sample_matches: 2,
        sample_metadata: { analyzed_matches: 2, modes_included: ['Competitive'],
          window_start: '2026-12-01T10:00:00Z', window_end: '2026-12-02T10:00:00Z' },
        economy_status: 'insufficient_data',
        grounded_priorities: [{
          id: 'combat.low_kd', area: 'combat', scope: 'player_sample',
          conclusion: 'K/D agregado 0.8',
          recommendation: 'Revisa las partidas.', exercise: 'Anota el contexto.',
          limitations: ['El marcador no demuestra la causa.'],
          evidence: [{ id: 'combat.aggregate_kd', kind: 'calculated_metric', metric: 'kd_ratio',
            value: 0.8, numerator: 8, denominator: 10, scope: 'player_sample',
            provenance: [
              { match_id: 'm1', agent_name: 'Jett', map_name: 'Ascent', mode: 'Competitive',
                provider: 'henrik', timestamp: '2026-12-01T10:00:00Z', role: 'Duelist' },
              { match_id: 'm2', agent_name: 'Sova', map_name: 'Bind', mode: 'Competitive',
                provider: 'henrik', timestamp: '2026-12-02T10:00:00Z', role: 'Initiator' },
            ] }],
        }],
      },
      evidence: [{ metric: 'kd_ratio', value: 0.8, numerator: 8, denominator: 10 }],
    });
    expect(view.textContent).toContain('Competitive');
    expect(view.textContent).toContain('8 bajas / 10 muertes');
    expect(view.textContent).toContain('m1');
    expect(view.textContent).toContain('m2');
    expect(view.textContent).toContain('Jett');
    expect(view.textContent).toContain('Sova');
    expect(view.textContent).toContain('Ascent');
    expect(view.textContent).toContain('henrik');
    expect(view.textContent).toContain('01/12/2026');
    expect(view.textContent).toContain('Revisa las partidas.');
    expect(view.textContent).toContain('El marcador no demuestra la causa.');
    expect(view.textContent).toContain('Sin telemetría económica suficiente');
  });

  it('shows a linked priority when the top-level evidence list is absent', () => {
    const view = render({
      id: 'report-linked-only', schema_version: 2,
      payload: { sample_matches: 1, grounded_priorities: [{
        id: 'combat.low_kd', area: 'combat', conclusion: 'K/D agregado 0.8',
        evidence: [{ metric: 'kd_ratio', value: 0.8, numerator: 8, denominator: 10 }],
      }] },
      evidence: [],
    });
    expect(view.querySelectorAll('[data-testid="report-priority"]').length).toBe(1);
    expect(view.querySelector('[data-testid="insufficient-report"]')).toBeNull();
  });

  it('explains a rounded 0.90 priority using the underlying counts', () => {
    const view = render({
      id: 'report-boundary', schema_version: 2,
      payload: { sample_matches: 1, grounded_priorities: [{
        id: 'combat.low_kd', area: 'combat', conclusion: 'K/D agregado 0.90',
        evidence: [{ metric: 'kd_ratio', value: 0.9, numerator: 43, denominator: 48 }],
      }] },
      evidence: [],
    });
    expect(view.textContent).toContain('43 bajas / 48 muertes');
    expect(view.textContent).toContain('sin redondear 0.8958');
  });
});
