import { ChangeDetectionStrategy, Component, Input } from '@angular/core';
import { CoachingReportDetailResponse } from '../../core/api/api-models';

type Focus = 'combat' | 'economy' | 'role';

interface EvidenceView {
  focus: Focus;
  text: string;
}

export interface PriorityView {
  focus: Focus;
  conclusion: string;
  evidence: string[];
  exercise: string | null;
  recommendation: string | null;
  limitations: string[];
  scope: string | null;
  provenance: string[];
}

function text(value: unknown): string | null {
  return typeof value === 'string' && value.trim() ? value.trim() : null;
}

function number(value: unknown): number | null {
  return typeof value === 'number' && Number.isFinite(value) ? value : null;
}

function count(value: unknown): number | null {
  const parsed = number(value);
  return parsed !== null && Number.isInteger(parsed) && parsed >= 0 ? parsed : null;
}

function dateLabel(value: unknown): string | null {
  if (typeof value !== 'string' && typeof value !== 'number') return null;
  const date = new Date(typeof value === 'number' && value < 10 ** 11 ? value * 1000 : value);
  if (Number.isNaN(date.getTime())) return null;
  const [year, month, day] = date.toISOString().slice(0, 10).split('-');
  return `${day}/${month}/${year}`;
}

function evidenceView(raw: Record<string, unknown>): EvidenceView | null {
  if (raw['status'] === 'insufficient_data') return null;
  const metric = text(raw['metric'] ?? raw['stat']);
  const value = number(raw['value']);
  const numerator = count(raw['numerator']);
  const denominator = count(raw['denominator']);
  if (metric === 'kd_ratio' && (raw['numerator'] != null || raw['denominator'] != null)
    && (numerator === null || denominator === null)) return null;
  if (metric === 'kd_ratio' && numerator !== null && denominator !== null) {
    const exact = denominator > 0 ? numerator / denominator : null;
    const roundingNote = exact !== null && numerator * 10 < denominator * 9
      && Math.round(exact * 100) >= 90
      ? `; ${numerator}/${denominator} ≈ ${exact.toFixed(4)} (< 0,90)` : '';
    const scope = text(raw['scope']);
    const provenance = Array.isArray(raw['provenance']) ? raw['provenance'] : [];
    const first = provenance[0];
    const source = first && typeof first === 'object' && !Array.isArray(first)
      ? first as Record<string, unknown> : {};
    const label = scope === 'player_sample' ? 'Jugador · muestra agregada: '
      : scope === 'match' ? `Partida${text(source['match_id']) ? ` ${text(source['match_id'])}` : ''}${text(source['agent_name']) ? ` · ${text(source['agent_name'])}` : ''}: ` : '';
    return {
      focus: 'combat',
      text: denominator === 0
        ? `${label}K/D indefinido (${numerator} bajas / 0 muertes)`
        : `${label}K/D: ${value ?? exact?.toFixed(2)} (${numerator} bajas / ${denominator} muertes${roundingNote})`,
    };
  }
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
  const economy = number(raw['economy_rating'] ?? raw['econ_rating']);
  if (economy !== null) {
    const hasObservedPurchase = ['eco_rounds', 'force_buys', 'semi_buys', 'full_buys'].some(
      (key) => (number(raw[key]) ?? 0) > 0
    );
    if (hasObservedPurchase || number(raw['econ_rating']) !== null) {
      const forced = number(raw['force_buys']);
      return {
        focus: 'economy',
        text: `Valoración económica: ${economy}/100${forced !== null ? ` · compras forzadas: ${forced}` : ''}`,
      };
    }
  }
  if (raw['type'] === 'force_buy_risk' && number(raw['remaining']) !== null) {
    return { focus: 'economy', text: `Compra forzada: ${raw['remaining']} créditos restantes` };
  }
  const role = number(raw['role_score']);
  if (role !== null && text(raw['role'])) {
    return { focus: 'role', text: `Rol ${raw['role']}: ${role}/100` };
  }
  return null;
}

type ReportSource = Pick<CoachingReportDetailResponse, 'payload' | 'evidence'>;

export function evidencedPriorities(report: ReportSource): PriorityView[] {
  const linked = report.payload?.['grounded_priorities'];
  if (!Array.isArray(linked)) return [];
  return linked
    .flatMap((value): PriorityView[] => {
      if (!value || typeof value !== 'object' || Array.isArray(value)) return [];
      const priority = value as Record<string, unknown>;
      const focus = priority['area'];
      if (focus !== 'combat' && focus !== 'economy' && focus !== 'role') return [];
      const conclusion = text(priority['conclusion']);
      const raw = priority['evidence'];
      if (!conclusion || !Array.isArray(raw)) return [];
      const supporting = raw
        .filter(
          (item): item is Record<string, unknown> =>
            !!item && typeof item === 'object' && !Array.isArray(item)
        )
        .map(evidenceView)
        .filter((item): item is EvidenceView => item !== null && item.focus === focus)
        .map((item) => item.text);
      if (!supporting.length) return [];
      const provenance = raw.flatMap((item): string[] => {
        if (!item || typeof item !== 'object' || Array.isArray(item)) return [];
        const sources = (item as Record<string, unknown>)['provenance'];
        if (!Array.isArray(sources)) return [];
        return sources.flatMap((source): string[] => {
          if (!source || typeof source !== 'object' || Array.isArray(source)) return [];
          const record = source as Record<string, unknown>;
          const id = text(record['match_id']);
          const agent = text(record['agent_name']);
          const details = [agent, text(record['role']), text(record['map_name']),
            text(record['mode']), text(record['provider']), dateLabel(record['timestamp'])]
            .filter((part): part is string => part !== null);
          return id ? [`${id}${details.length ? ` (${details.join(' · ')})` : ''}`] : [];
        });
      });
      const limitations = Array.isArray(priority['limitations'])
        ? priority['limitations'].filter((item): item is string => !!text(item))
        : [];
      return [{ focus, conclusion, evidence: supporting, exercise: text(priority['exercise']),
        recommendation: text(priority['recommendation']), limitations,
        scope: text(priority['scope']) === 'player_sample' ? 'Jugador · muestra agregada' : text(priority['scope']),
        provenance: [...new Set(provenance)] }];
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
        @if (priorities.length) {
          <h3>Plan de mejora · hasta dos prioridades</h3>
          <ol>
            @for (priority of priorities; track $index) {
              <li class="priority" data-testid="report-priority">
                <h4>{{ priority.conclusion }}</h4>
                @if (priority.scope) { <p><strong>Alcance:</strong> {{ priority.scope }}</p> }
                <p><strong>Evidencia registrada</strong></p>
                <ul>
                  @for (item of priority.evidence; track $index) {
                    <li>{{ item }}</li>
                  }
                </ul>
                @if (priority.provenance.length) {
                  <p><strong>Partidas que contribuyen:</strong> {{ priority.provenance.join(', ') }}</p>
                }
                @if (priority.recommendation) {
                  <p><strong>Orientación:</strong> {{ priority.recommendation }}</p>
                }
                @if (priority.exercise) {
                  <p><strong>Ejercicio propuesto:</strong> {{ priority.exercise }}</p>
                } @else {
                  <p>No hay ejercicio específico registrado para esta prioridad.</p>
                }
                @if (priority.limitations.length) {
                  <p><strong>Limitaciones:</strong> {{ priority.limitations.join(' ') }}</p>
                }
              </li>
            }
          </ol>
        } @else {
          <p data-testid="no-priorities">
            No hay conclusiones vinculadas explícitamente a evidencias suficientes.
          </p>
        }
        @if (evidence.length) {
          <h3>Observaciones registradas</h3>
          <ul data-testid="report-observations">
            @for (item of evidence; track $index) {
              <li>{{ item.text }}</li>
            }
          </ul>
        }
      } @else {
        <p data-testid="insufficient-report">
          Información insuficiente: este informe no contiene evidencias cuantificables para
          presentar conclusiones o un plan personalizado.
        </p>
      }
      <h3>Muestra</h3>
      @if (sample !== null) {
        <p data-testid="report-sample">{{ sample }} partidas analizadas, según el informe.</p>
      } @else {
        <p data-testid="report-sample-unknown">
          El informe no indica cuántas partidas componen la muestra.
        </p>
      }
      @if (modes.length) { <p>Modos analizados: {{ modes.join(', ') }}</p> }
      @if (window) { <p>Ventana temporal: {{ window }}</p> }
      @if (economyInsufficient) {
        <p>Sin telemetría económica suficiente para emitir prioridades de compras.</p>
      }
      @if (roleNotEvaluable) {
        <p>El marcador no permite evaluar el desempeño de rol.</p>
      }
      @if (abstentionReason) { <p>Motivo de abstención: {{ abstentionReason }}</p> }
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
    return this.evidence.length > 0 || this.priorities.length > 0;
  }

  get sample(): number | null {
    const value = number(this.report.payload?.['sample_matches']);
    return value !== null && Number.isInteger(value) && value >= 0 ? value : null;
  }

  get priorities(): PriorityView[] {
    return evidencedPriorities(this.report);
  }

  get modes(): string[] {
    const sample = this.report.payload?.['sample_metadata'];
    if (!sample || typeof sample !== 'object' || Array.isArray(sample)) return [];
    const modes = (sample as Record<string, unknown>)['modes_included'];
    return Array.isArray(modes) ? modes.filter((item): item is string => !!text(item)) : [];
  }

  get economyInsufficient(): boolean {
    return this.report.payload?.['economy_status'] === 'insufficient_data';
  }

  get roleNotEvaluable(): boolean {
    return this.report.payload?.['role_status'] === 'not_evaluable';
  }

  get window(): string | null {
    const sample = this.report.payload?.['sample_metadata'];
    if (!sample || typeof sample !== 'object' || Array.isArray(sample)) return null;
    const record = sample as Record<string, unknown>;
    const start = dateLabel(record['window_start']);
    const end = dateLabel(record['window_end']);
    return start && end ? `${start} – ${end}` : null;
  }

  get abstentionReason(): string | null {
    const sample = this.report.payload?.['sample_metadata'];
    if (!sample || typeof sample !== 'object' || Array.isArray(sample)) return null;
    const record = sample as Record<string, unknown>;
    const reason = text(record['abstention_reason']);
    if (reason === 'no_matches_available') return 'No hay partidas disponibles para analizar.';
    if (reason === 'no_eligible_matches') {
      const fetched = count(record['fetched_matches']);
      if (fetched === 0) return 'No hay partidas disponibles para analizar.';
      if (fetched === null) return 'No se puede determinar si faltan partidas o si no son elegibles.';
      return 'No hay partidas elegibles en la muestra recuperada.';
    }
    if (reason === 'aggregate_kd_undefined') return 'K/D indefinido: ninguna partida seleccionada registra muertes.';
    if (reason === 'no_priority_threshold_met') return 'La muestra no activa la heurística de prioridad disponible.';
    return reason;
  }
}
