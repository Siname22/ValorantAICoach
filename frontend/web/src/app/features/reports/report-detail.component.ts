import { LanguageService, type Language } from '../../core/i18n/language.service';
import { ChangeDetectionStrategy, Component, inject, Input } from '@angular/core';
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

function evidenceView(raw: Record<string, unknown>, lang: Language): EvidenceView | null {
  const en = lang === 'en';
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
      ? `; ${numerator}/${denominator} ≈ ${exact.toFixed(4)} (< ${en ? '0.90' : '0,90'})` : '';
    const scope = text(raw['scope']);
    const provenance = Array.isArray(raw['provenance']) ? raw['provenance'] : [];
    const first = provenance[0];
    const source = first && typeof first === 'object' && !Array.isArray(first)
      ? first as Record<string, unknown> : {};
    const label = scope === 'player_sample' ? (lang === 'en' ? 'Player · aggregate sample: ' : 'Jugador · muestra agregada: ')
      : scope === 'match' ? `${en ? 'Match' : 'Partida'}${text(source['match_id']) ? ` ${text(source['match_id'])}` : ''}${text(source['agent_name']) ? ` · ${text(source['agent_name'])}` : ''}: ` : '';
    return {
      focus: 'combat',
      text: denominator === 0
        ? `${label}${en ? 'Undefined K/D' : 'K/D indefinido'} (${numerator} ${en ? 'kills' : 'bajas'} / 0 ${en ? 'deaths' : 'muertes'})`
        : `${label}K/D: ${value ?? exact?.toFixed(2)} (${numerator} ${en ? 'kills' : 'bajas'} / ${denominator} ${en ? 'deaths' : 'muertes'}${roundingNote})`,
    };
  }
  if (metric && value !== null) {
    const label: Record<string, string> = {
      kd_ratio: 'K/D',
      kda_ratio: 'KDA',
      assist_death_ratio: (lang === 'en' ? 'Assists per death' : 'Asistencias por muerte'),
      assists: (lang === 'en' ? 'Assists' : 'Asistencias'),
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
        text: `${en ? 'Economy rating' : 'Valoración económica'}: ${economy}/100${forced !== null ? ` · ${en ? 'force buys' : 'compras forzadas'}: ${forced}` : ''}`,
      };
    }
  }
  if (raw['type'] === 'force_buy_risk' && number(raw['remaining']) !== null) {
    return { focus: 'economy', text: `${en ? 'Force buy' : 'Compra forzada'}: ${raw['remaining']} ${en ? 'credits remaining' : 'créditos restantes'}` };
  }
  const role = number(raw['role_score']);
  if (role !== null && text(raw['role'])) {
    return { focus: 'role', text: `${en ? 'Role ' : 'Rol '}${raw['role']}: ${role}/100` };
  }
  return null;
}

type ReportSource = Pick<CoachingReportDetailResponse, 'payload' | 'evidence'>;

export function evidencedPriorities(report: ReportSource, lang: Language = 'es'): PriorityView[] {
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
        .map((item) => evidenceView(item, lang))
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
        scope: text(priority['scope']) === 'player_sample' ? (lang === 'en' ? 'Player · aggregate sample' : 'Jugador · muestra agregada') : text(priority['scope']),
        provenance: [...new Set(provenance)] }];
    })
    .slice(0, 2);
}

@Component({
  selector: 'app-report-detail',
  standalone: true,
  template: `
    <section class="detail" aria-labelledby="report-detail-heading" data-testid="report-detail">
      <h2 id="report-detail-heading">{{ language.text('Informe seleccionado', 'Selected report') }}</h2>
      @if (hasEvidence) {
        @if (priorities.length) {
          <h3>{{ language.text('Plan de mejora · hasta dos prioridades', 'Improvement plan · up to two priorities') }}</h3>
          <ol>
            @for (priority of priorities; track $index) {
              <li class="priority" data-testid="report-priority">
                <span class="nt-label">{{ language.text('Diagnóstico del coach', 'Coach assessment') }}</span>
                <h4>{{ priority.conclusion }}</h4>
                @if (priority.scope) { <p><strong>{{ language.text('Alcance:', 'Scope:') }}</strong> {{ priority.scope }}</p> }
                <p><strong>{{ language.text('Evidencia registrada', 'Recorded evidence') }}</strong></p>
                <ul>
                  @for (item of priority.evidence; track $index) {
                    <li>{{ item }}</li>
                  }
                </ul>
                @if (priority.provenance.length) {
                  <p><strong>{{ language.text('Partidas que contribuyen:', 'Contributing matches:') }}</strong> {{ priority.provenance.join(', ') }}</p>
                }
                @if (priority.recommendation) {
                  <p><strong>{{ language.text('Orientación:', 'Guidance:') }}</strong> {{ priority.recommendation }}</p>
                }
                @if (priority.exercise) {
                  <p class="practice"><strong>{{ language.text('Ejercicio propuesto:', 'Suggested drill:') }}</strong> {{ priority.exercise }}</p>
                } @else {
                  <p>{{ language.text('No hay ejercicio específico registrado para esta prioridad.', 'No specific drill was recorded for this priority.') }}</p>
                }
                @if (priority.limitations.length) {
                  <p class="limits"><strong>{{ language.text('Limitaciones:', 'Limitations:') }}</strong> {{ priority.limitations.join(' ') }}</p>
                }
              </li>
            }
          </ol>
        } @else {
          <p data-testid="no-priorities">
            {{ language.text('No hay conclusiones vinculadas explícitamente a evidencias suficientes.', 'There are no conclusions explicitly supported by sufficient evidence.') }}
          </p>
        }
        @if (evidence.length) {
          <h3>{{ language.text('Observaciones registradas', 'Recorded observations') }}</h3>
          <ul data-testid="report-observations">
            @for (item of evidence; track $index) {
              <li>{{ item.text }}</li>
            }
          </ul>
        }
      } @else {
        <p data-testid="insufficient-report">
          {{ language.text('Información insuficiente: este informe no contiene evidencias cuantificables para presentar conclusiones o un plan personalizado.', 'Insufficient data. This report lacks measurable evidence to support conclusions or a personalized plan.') }}
        </p>
      }
      <h3>{{ language.text('Muestra', 'Sample') }}</h3>
      @if (sample !== null) {
        <p data-testid="report-sample">{{ sample }} {{ language.text('partidas analizadas, según el informe.', 'matches analyzed, according to the report.') }}</p>
      } @else {
        <p data-testid="report-sample-unknown">
          {{ language.text('El informe no indica cuántas partidas componen la muestra.', 'The report does not specify the sample size.') }}
        </p>
      }
      @if (modes.length) { <p>{{ language.text('Modos analizados:', 'Modes analyzed:') }} {{ modes.join(', ') }}</p> }
      @if (window) { <p>{{ language.text('Ventana temporal:', 'Time window:') }} {{ window }}</p> }
      @if (economyInsufficient) {
        <p>{{ language.text('Sin telemetría económica suficiente para emitir prioridades de compras.', 'Not enough economy data to prioritize purchases.') }}</p>
      }
      @if (roleNotEvaluable) {
        <p>{{ language.text('El marcador no permite evaluar el desempeño de rol.', 'The scoreboard alone cannot establish role performance.') }}</p>
      }
      @if (abstentionReason) { <p>{{ language.text('Motivo de abstención:', 'Reason for withholding a recommendation:') }} {{ abstentionReason }}</p> }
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
  readonly language = inject(LanguageService);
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
          .map((item) => evidenceView(item, this.language.lang()))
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
    return evidencedPriorities(this.report, this.language.lang());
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
    if (reason === 'no_matches_available') return this.language.text('No hay partidas disponibles para analizar.', 'There are no matches to analyze.');
    if (reason === 'no_eligible_matches') {
      const fetched = count(record['fetched_matches']);
      if (fetched === 0) return this.language.text('No hay partidas disponibles para analizar.', 'There are no matches to analyze.');
      if (fetched === null) return this.language.text('No se puede determinar si faltan partidas o si no son elegibles.', 'Cannot tell whether matches are missing or ineligible.');
      return this.language.text('No hay partidas elegibles en la muestra recuperada.', 'There are no eligible matches in the retrieved sample.');
    }
    if (reason === 'aggregate_kd_undefined') return this.language.text('K/D indefinido: ninguna partida seleccionada registra muertes.', 'Undefined K/D: no deaths recorded in the selected matches.');
    if (reason === 'no_priority_threshold_met') return this.language.text('La muestra no activa la heurística de prioridad disponible.', 'The sample does not meet the priority criteria.');
    return reason;
  }
}
