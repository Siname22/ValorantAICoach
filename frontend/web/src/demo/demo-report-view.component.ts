import { ChangeDetectionStrategy, Component, computed, inject, input } from '@angular/core';
import { CoachingReportDetailResponse } from '../app/core/api/api-models';
import {
  PriorityView,
  ReportDetailComponent,
  evidencedPriorities,
} from '../app/features/reports/report-detail.component';
import { DemoLangService } from './demo-lang.service';

const EN_COPY_MAP: Record<string, string> = {
  'K/D agregado 0.90 (43/48 = 0.8958 sin redondear) en 5 partidas seleccionadas.':
    'Aggregate K/D 0.90 (43/48 = 0.8958 before rounding) across 5 selected matches.',
  'Orientación general: revisa las partidas seleccionadas para identificar situaciones concretas antes de cambiar tu juego.':
    'General guidance: review the selected matches to identify concrete situations before changing your playstyle.',
  'Anota en una revisión de partidas las bajas y muertes y el contexto de cada enfrentamiento.':
    'Log kills, deaths, and the context of each engagement during post-match review.',
  'El marcador no demuestra puntería, posicionamiento, tradeos ni uso de habilidades.':
    'The scoreboard does not prove aim, positioning, trading, or utility usage.',
  'El umbral K/D 0,90 es una heurística, no un diagnóstico universal.':
    'The 0.90 K/D threshold is a descriptive heuristic, not a universal diagnosis.',
  'Jugador · muestra agregada': 'Player · aggregate sample',
};

function translateText(raw: string | null): string | null {
  if (!raw) return raw;
  if (EN_COPY_MAP[raw]) return EN_COPY_MAP[raw];
  return raw
    .replace('Jugador · muestra agregada: ', 'Player · aggregate sample: ')
    .replace(/^Partida /, 'Match ')
    .replace(' bajas / ', ' kills / ')
    .replace(' muertes', ' deaths')
    .replace('(< 0,90)', '(< 0.90)');
}

function asText(value: unknown): string | null {
  return typeof value === 'string' && value.trim() ? value.trim() : null;
}

function asNumber(value: unknown): number | null {
  return typeof value === 'number' && Number.isFinite(value) ? value : null;
}

function asCount(value: unknown): number | null {
  const parsed = asNumber(value);
  return parsed !== null && Number.isInteger(parsed) && parsed >= 0 ? parsed : null;
}

function formatDateEn(value: unknown): string | null {
  if (typeof value !== 'string' && typeof value !== 'number') return null;
  const date = new Date(typeof value === 'number' && value < 10 ** 11 ? value * 1000 : value);
  if (Number.isNaN(date.getTime())) return null;
  return date.toISOString().slice(0, 10);
}

interface ObservationEn {
  text: string;
}

function observationEn(raw: Record<string, unknown>): ObservationEn | null {
  if (raw['status'] === 'insufficient_data') return null;
  const metric = asText(raw['metric'] ?? raw['stat']);
  const value = asNumber(raw['value']);
  const numerator = asCount(raw['numerator']);
  const denominator = asCount(raw['denominator']);
  if (metric === 'kd_ratio' && numerator !== null && denominator !== null) {
    const exact = denominator > 0 ? numerator / denominator : null;
    const roundingNote =
      exact !== null && numerator * 10 < denominator * 9 && Math.round(exact * 100) >= 90
        ? `; ${numerator}/${denominator} ≈ ${exact.toFixed(4)} (< 0.90)`
        : '';
    const scope = asText(raw['scope']);
    const provenance = Array.isArray(raw['provenance']) ? raw['provenance'] : [];
    const first = provenance[0];
    const source =
      first && typeof first === 'object' && !Array.isArray(first)
        ? (first as Record<string, unknown>)
        : {};
    const label =
      scope === 'player_sample'
        ? 'Player · aggregate sample: '
        : scope === 'match'
          ? `Match${asText(source['match_id']) ? ` ${asText(source['match_id'])}` : ''}${asText(source['agent_name']) ? ` · ${asText(source['agent_name'])}` : ''}: `
          : '';
    return {
      text:
        denominator === 0
          ? `${label}Undefined K/D (${numerator} kills / 0 deaths)`
          : `${label}K/D: ${value ?? exact?.toFixed(2)} (${numerator} kills / ${denominator} deaths${roundingNote})`,
    };
  }
  return null;
}

@Component({
  selector: 'app-demo-report-view',
  standalone: true,
  imports: [ReportDetailComponent],
  template: `
    @if (i18n.isEn()) {
      <section class="detail" aria-labelledby="demo-report-detail-heading" data-testid="report-detail">
        @if (headingLevel() === 'h2') {
          <h2 id="demo-report-detail-heading">Selected Report (Translated Frozen v2 Fixture)</h2>
        } @else {
          <h3 id="demo-report-detail-heading">Selected Report (Translated Frozen v2 Fixture)</h3>
        }

        @if (hasEvidence()) {
          @if (prioritiesEn().length) {
            <p class="subhead">Improvement plan · up to two priorities</p>
            <ol>
              @for (priority of prioritiesEn(); track $index) {
                <li class="priority" data-testid="report-priority">
                  <p class="priority-title"><strong>{{ priority.conclusion }}</strong></p>
                  @if (priority.scope) {
                    <p><strong>Scope:</strong> {{ priority.scope }}</p>
                  }
                  <p><strong>Recorded evidence</strong></p>
                  <ul>
                    @for (item of priority.evidence; track $index) {
                      <li>{{ item }}</li>
                    }
                  </ul>
                  @if (priority.provenance.length) {
                    <p><strong>Contributing matches:</strong> {{ priority.provenance.join(', ') }}</p>
                  }
                  @if (priority.recommendation) {
                    <p><strong>Guidance:</strong> {{ priority.recommendation }}</p>
                  }
                  @if (priority.exercise) {
                    <p><strong>Proposed drill:</strong> {{ priority.exercise }}</p>
                  } @else {
                    <p>No specific drill recorded for this priority.</p>
                  }
                  @if (priority.limitations.length) {
                    <p><strong>Limitations:</strong> {{ priority.limitations.join(' ') }}</p>
                  }
                </li>
              }
            </ol>
          } @else {
            <p data-testid="no-priorities">
              No conclusions explicitly linked to sufficient evidence.
            </p>
          }

          @if (observationsEn().length) {
            <p class="subhead">Recorded observations</p>
            <ul data-testid="report-observations">
              @for (item of observationsEn(); track $index) {
                <li>{{ item.text }}</li>
              }
            </ul>
          }
        } @else {
          <p data-testid="insufficient-report">
            Insufficient information: this report contains no quantifiable evidence to present
            conclusions or a personalized plan.
          </p>
        }

        <p class="subhead">Sample</p>
        @if (sample() !== null) {
          <p data-testid="report-sample">{{ sample() }} matches analyzed, per the frozen v2 report.</p>
        } @else {
          <p data-testid="report-sample-unknown">
            The report does not specify how many matches compose the sample.
          </p>
        }
        @if (modes().length) {
          <p>Modes analyzed: {{ modes().join(', ') }}</p>
        }
        @if (windowLabel()) {
          <p>Time window: {{ windowLabel() }}</p>
        }
        @if (economyInsufficient()) {
          <p>Insufficient round economy telemetry to issue purchasing priorities (insufficient_data).</p>
        }
        @if (roleNotEvaluable()) {
          <p>Scoreboard telemetry does not permit aggregate role evaluation (not_evaluable).</p>
        }
        @if (abstentionReasonEn()) {
          <p>Abstention reason: {{ abstentionReasonEn() }}</p>
        }
      </section>
    } @else {
      <app-report-detail [report]="report()"></app-report-detail>
    }
  `,
  styles: [
    `
      .detail {
        display: grid;
        gap: 12px;
      }
      h2,
      h3,
      p,
      ol,
      ul {
        margin: 0;
      }
      h2 {
        font-size: 1.25rem;
      }
      h3 {
        font-size: 1.08rem;
      }
      .subhead {
        font-family: var(--font-family-display);
        font-size: 1.02rem;
        font-weight: 700;
        color: var(--color-text-primary);
        margin-top: 8px;
      }
      ol,
      ul {
        padding-left: 24px;
      }
      .priority {
        margin: 8px 0;
        padding: 14px;
        border: 1px solid var(--color-border);
        border-radius: var(--radius-control);
        background: rgba(11, 13, 18, 0.45);
      }
      .priority p {
        margin-top: 8px;
      }
      .priority-title {
        margin-top: 0;
        font-family: var(--font-family-display);
        font-size: 1.02rem;
        color: #e4ddff;
      }
    `,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DemoReportViewComponent {
  readonly i18n = inject(DemoLangService);
  readonly report = input.required<CoachingReportDetailResponse>();
  readonly headingLevel = input<'h2' | 'h3'>('h3');

  readonly rawPriorities = computed(() => evidencedPriorities(this.report()));

  readonly prioritiesEn = computed<PriorityView[]>(() =>
    this.rawPriorities().map((p) => ({
      ...p,
      conclusion: translateText(p.conclusion) ?? p.conclusion,
      scope: translateText(p.scope),
      evidence: p.evidence.map((e) => translateText(e) ?? e),
      recommendation: translateText(p.recommendation),
      exercise: translateText(p.exercise),
      limitations: p.limitations.map((l) => translateText(l) ?? l),
    }))
  );

  readonly observationsEn = computed<ObservationEn[]>(() => {
    const rep = this.report();
    const values = rep.evidence?.length ? rep.evidence : rep.payload?.['evidence'];
    return Array.isArray(values)
      ? values
          .filter(
            (item): item is Record<string, unknown> =>
              !!item && typeof item === 'object' && !Array.isArray(item)
          )
          .map(observationEn)
          .filter((item): item is ObservationEn => item !== null)
      : [];
  });

  readonly hasEvidence = computed(
    () => this.observationsEn().length > 0 || this.prioritiesEn().length > 0
  );

  readonly sample = computed(() => {
    const val = asNumber(this.report().payload?.['sample_matches']);
    return val !== null && Number.isInteger(val) && val >= 0 ? val : null;
  });

  readonly modes = computed(() => {
    const sample = this.report().payload?.['sample_metadata'];
    if (!sample || typeof sample !== 'object' || Array.isArray(sample)) return [];
    const modes = (sample as Record<string, unknown>)['modes_included'];
    return Array.isArray(modes) ? modes.filter((item): item is string => !!asText(item)) : [];
  });

  readonly economyInsufficient = computed(
    () => this.report().payload?.['economy_status'] === 'insufficient_data'
  );

  readonly roleNotEvaluable = computed(
    () => this.report().payload?.['role_status'] === 'not_evaluable'
  );

  readonly windowLabel = computed(() => {
    const sample = this.report().payload?.['sample_metadata'];
    if (!sample || typeof sample !== 'object' || Array.isArray(sample)) return null;
    const record = sample as Record<string, unknown>;
    const start = formatDateEn(record['window_start']);
    const end = formatDateEn(record['window_end']);
    return start && end ? `${start} – ${end}` : null;
  });

  readonly abstentionReasonEn = computed(() => {
    const sample = this.report().payload?.['sample_metadata'];
    if (!sample || typeof sample !== 'object' || Array.isArray(sample)) return null;
    const record = sample as Record<string, unknown>;
    const reason = asText(record['abstention_reason']);
    if (reason === 'no_matches_available') return 'no_matches_available (No matches available to analyze).';
    if (reason === 'no_eligible_matches') {
      const fetched = asCount(record['fetched_matches']);
      if (fetched === 0) return 'No matches available to analyze.';
      if (fetched === null) return 'Cannot determine if matches are missing or ineligible.';
      return 'No eligible matches in the retrieved sample.';
    }
    if (reason === 'aggregate_kd_undefined') return 'Undefined K/D: no selected match records deaths.';
    if (reason === 'no_priority_threshold_met') return 'The sample does not trigger an available priority heuristic.';
    return reason;
  });
}
