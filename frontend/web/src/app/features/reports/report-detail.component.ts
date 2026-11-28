import { ChangeDetectionStrategy, Component, Input } from '@angular/core';
import { CoachingReportDetailResponse } from '../../core/api/api-models';

type Focus = 'combat' | 'economy' | 'role';

interface EvidenceView {
  focus: Focus;
  text: string;
}

export interface PriorityView {
  conclusion: string;
  evidence: string[];
  exercise: string | null;
}

function text(value: unknown): string | null {
  return typeof value === 'string' && value.trim() ? value.trim() : null;
}

function number(value: unknown): number | null {
  return typeof value === 'number' && Number.isFinite(value) ? value : null;
}

function focusOf(value: string): Focus | null {
  if (/^(Combate|Mecánica):/i.test(value)) return 'combat';
  if (/^(Economía|Finanzas):/i.test(value)) return 'economy';
  if (/^Rol\b/i.test(value)) return 'role';
  return null;
}

function evidenceView(raw: Record<string, unknown>): EvidenceView | null {
  if (raw['status'] === 'insufficient_data') return null;
  const metric = text(raw['metric'] ?? raw['stat']);
  const value = number(raw['value']);
  if (metric && value !== null) {
    const label: Record<string, string> = {
      kd_ratio: 'K/D',
      kda_ratio: 'KDA',
      assist_death_ratio: 'Asistencias por muerte',
      assists: 'Asistencias',
      kd: 'K/D',
    };
    if (label[metric]) return { focus: 'combat', text: `${label[metric]}: ${value}` };
  }
  const economy = number(raw['economy_rating']);
  if (economy !== null) {
    const hasObservedPurchase = ['eco_rounds', 'force_buys', 'semi_buys', 'full_buys'].some(
      (key) => (number(raw[key]) ?? 0) > 0
    );
    if (hasObservedPurchase) {
      const forced = number(raw['force_buys']);
      return {
        focus: 'economy',
        text: `Valoración económica: ${economy}/100${forced !== null ? ` · compras forzadas: ${forced}` : ''}`,
      };
    }
  }
  const role = number(raw['role_score']);
  if (role !== null && text(raw['role'])) {
    return { focus: 'role', text: `Rol ${raw['role']}: ${role}/100` };
  }
  return null;
}

type ReportSource = Pick<CoachingReportDetailResponse, 'payload' | 'evidence'>;

export function evidencedPriorities(report: ReportSource): PriorityView[] {
  const rawEvidence = report.evidence?.length ? report.evidence : report.payload?.['evidence'];
  const evidence = Array.isArray(rawEvidence)
    ? rawEvidence
        .filter(
          (item): item is Record<string, unknown> =>
            !!item && typeof item === 'object' && !Array.isArray(item)
        )
        .map(evidenceView)
        .filter((item): item is EvidenceView => item !== null)
    : [];
  const flaws = report.payload?.['critical_flaws'];
  const drills = report.payload?.['training_plan'];
  if (!Array.isArray(flaws)) return [];
  return flaws
    .flatMap((value): PriorityView[] => {
      const conclusion = text(value);
      const focus = conclusion ? focusOf(conclusion) : null;
      if (!conclusion || !focus) return [];
      const supporting = evidence.filter((item) => item.focus === focus).map((item) => item.text);
      if (!supporting.length) return [];
      const exercise = Array.isArray(drills)
        ? (drills.map(text).find((item) => item && focusOf(item) === focus) ?? null)
        : null;
      return [{ conclusion, evidence: supporting, exercise }];
    })
    .slice(0, 2);
}

@Component({
  selector: 'app-report-detail',
  standalone: true,
  template: `
    <section class="detail" aria-labelledby="report-detail-heading" data-testid="report-detail">
      <h2 id="report-detail-heading">Informe seleccionado</h2>
      @if (hasEvidence) {
        @if (summary) {
          <h3>Conclusión general</h3>
          <p data-testid="report-conclusion">{{ summary }}</p>
        }
        @if (priorities.length) {
          <h3>Plan de mejora · hasta dos prioridades</h3>
          <ol>
            @for (priority of priorities; track priority.conclusion) {
              <li class="priority" data-testid="report-priority">
                <h4>{{ priority.conclusion }}</h4>
                <p><strong>Evidencia registrada</strong></p>
                <ul>
                  @for (item of priority.evidence; track item) {
                    <li>{{ item }}</li>
                  }
                </ul>
                @if (priority.exercise) {
                  <p><strong>Ejercicio propuesto:</strong> {{ priority.exercise }}</p>
                } @else {
                  <p>No hay ejercicio específico registrado para esta prioridad.</p>
                }
              </li>
            }
          </ol>
        } @else {
          <p data-testid="no-priorities">No hay prioridades vinculadas a evidencias suficientes.</p>
        }
        <h3>Muestra</h3>
        @if (sample !== null) {
          <p data-testid="report-sample">{{ sample }} partidas analizadas, según el informe.</p>
        } @else {
          <p data-testid="report-sample-unknown">
            El informe no indica cuántas partidas componen la muestra.
          </p>
        }
      } @else {
        <p data-testid="insufficient-report">
          Información insuficiente: este informe no contiene evidencias cuantificables para
          presentar conclusiones o un plan personalizado.
        </p>
      }
    </section>
  `,
  styles: [
    `
      .detail {
        display: grid;
        gap: 12px;
      }
      h2,
      h3,
      h4,
      p,
      ol,
      ul {
        margin: 0;
      }
      h2 {
        font-size: 1.25rem;
      }
      h3 {
        font-size: 1.05rem;
        margin-top: 12px;
      }
      ol,
      ul {
        padding-left: 24px;
      }
      .priority {
        margin: 12px 0;
        padding: 12px;
        border: 1px solid var(--color-border);
        border-radius: var(--radius-sm);
      }
      .priority p {
        margin-top: 8px;
      }
    `,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ReportDetailComponent {
  @Input({ required: true }) report!: CoachingReportDetailResponse;

  get evidence(): EvidenceView[] {
    const values = this.report.evidence?.length
      ? this.report.evidence
      : this.report.payload?.['evidence'];
    return Array.isArray(values)
      ? values
          .filter(
            (item): item is Record<string, unknown> =>
              !!item && typeof item === 'object' && !Array.isArray(item)
          )
          .map(evidenceView)
          .filter((item): item is EvidenceView => item !== null)
      : [];
  }

  get hasEvidence(): boolean {
    return this.evidence.length > 0;
  }

  get summary(): string | null {
    return this.hasEvidence
      ? text(this.report.payload?.['executive_summary'] ?? this.report.payload?.['summary'])
      : null;
  }

  get sample(): number | null {
    const value = number(this.report.payload?.['sample_matches']);
    return value !== null && Number.isInteger(value) && value > 0 ? value : null;
  }

  get priorities(): PriorityView[] {
    return evidencedPriorities(this.report);
  }
}
