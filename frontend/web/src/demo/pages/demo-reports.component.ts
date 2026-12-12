import { ChangeDetectionStrategy, Component, computed, inject } from '@angular/core';
import { RouterLink } from '@angular/router';
import { BentoCardComponent } from '../../app/shared/ui/bento-card/bento-card.component';
import { DemoLangService } from '../demo-lang.service';
import { DemoReportViewComponent } from '../demo-report-view.component';
import { DemoStateService } from '../demo-state.service';

@Component({
  selector: 'app-demo-reports',
  standalone: true,
  imports: [RouterLink, BentoCardComponent, DemoReportViewComponent],
  template: `
    <div class="demo-stack" data-testid="demo-reports-page">
      <div class="demo-page-header">
        <span class="demo-eyebrow">
          {{ i18n.pick('Step 5 · Precomputed v2 Report & Abstention', 'Paso 5 · Informe v2 Precomputado y Abstención') }}
        </span>
        <h1>
          {{
            i18n.pick(
              'Evidence-Backed Coaching Report & Practice Drill',
              'Informe de Coaching Respaldado por Evidencia y Ejercicio'
            )
          }}
        </h1>
        <p class="demo-muted">
          {{ i18n.pick('Loaded strictly from offline OrchestratorAgent JSON fixtures in tab memory', 'Cargado estrictamente desde fixtures JSON offline de OrchestratorAgent en memoria') }}
        </p>
      </div>

      <app-bento-card>
        <div class="reports-body">

          <div class="report-actions">
            <button
              type="button"
              class="demo-btn demo-btn--primary"
              (click)="onLoadReport()"
              data-testid="load-synthetic-report-btn"
            >
              {{
                i18n.pick(
                  'Load Precomputed Synthetic v2 Report',
                  'Mostrar Informe Sintético Precomputado v2'
                )
              }}
            </button>

            @if (state.activeReport()) {
              <button
                type="button"
                class="demo-btn demo-btn--secondary"
                (click)="onReopenReport()"
                data-testid="reopen-report-btn"
              >
                {{
                  i18n.pick(
                    'Reopen by ID (In-Memory Simulation)',
                    'Reabrir por ID (Simulación en Memoria)'
                  )
                }}
              </button>
            }
          </div>

          <p class="demo-muted" data-testid="report-storage-note">
            {{
              i18n.pick(
                'Simulation notice: clicking “Load” reads the frozen v2 JSON fixture for the selected profile and stores the opened reference in tab memory only—zero LLM calls, zero FastAPI requests, and zero database persistence.',
                'Aviso de simulación: al pulsar «Mostrar» se lee el fixture JSON v2 congelado del perfil activo y se registra en memoria de esta pestaña; cero llamadas LLM, cero FastAPI y sin persistencia en base de datos.'
              )
            }}
          </p>

          @if (state.activeReport(); as report) {
            <div class="demo-bento-grid">
              <div class="report-summary-panel" data-testid="report-en-summary">
                @if (state.activeKey() === 'a') {
                  <span class="demo-badge demo-badge--lime">DemoAgent#DEMO1 · combat.low_kd</span>
                  <h2>{{ i18n.pick('Key Findings & Telemetry Boundaries', 'Hallazgos Clave y Límites de Telemetría') }}</h2>
                  <ul class="demo-list">
                    <li>
                      <strong>{{ i18n.pick('Exact integer rule:', 'Regla entera exacta:') }}</strong>
                      43 kills / 48 deaths = 0.8958… (&lt; 0.90 before two-decimal rounding to 0.90).
                    </li>
                    <li>
                      <strong>{{ i18n.pick('Priority cap:', 'Tope de prioridades:') }}</strong>
                      1 priority emitted (strict maximum of 2).
                    </li>
                    <li>
                      <strong>{{ i18n.pick('Provenance:', 'Procedencia:') }}</strong>
                      All 5 matches (synthetic-match-01..05) with agent, map, mode, date, and provider.
                    </li>
                    <li>
                      <strong>{{ i18n.pick('Telemetry limits:', 'Límites de telemetría:') }}</strong>
                      {{
                        i18n.pick(
                          'Economy marked insufficient_data and role marked not_evaluable because round-level telemetry is absent; K/D does not prove aim or positioning.',
                          'Economía marcada insufficient_data y rol not_evaluable por ausencia de telemetría por ronda; el K/D no demuestra puntería ni posicionamiento.'
                        )
                      }}
                    </li>
                  </ul>
                } @else {
                  <span class="demo-badge demo-badge--amber">DemoRookie#DEMO2 · no_matches_available</span>
                  <h2>{{ i18n.pick('Clean Abstention (No Data)', 'Abstención Limpia (Sin Datos)') }}</h2>
                  <ul class="demo-list">
                    <li>
                      <strong>{{ i18n.pick('Sample:', 'Muestra:') }}</strong>
                      0 fetched / 0 analyzed / 0 eligible matches.
                    </li>
                    <li>
                      <strong>{{ i18n.pick('Abstention reason:', 'Motivo de abstención:') }}</strong>
                      <span class="demo-code">{{ abstentionCode() || 'no_matches_available' }}</span>
                    </li>
                    <li>
                      <strong>{{ i18n.pick('Priorities emitted:', 'Prioridades emitidas:') }}</strong>
                      0 (system refuses to fabricate advice or K/D metrics).
                    </li>
                  </ul>
                }

                @if (state.reopenedReport(); as reopened) {
                  <div class="demo-callout" data-testid="reopen-confirmation">
                    <strong>
                      {{
                        i18n.pick(
                          'Reopened from tab memory by ID:',
                          'Reabierto desde memoria de pestaña por ID:'
                        )
                      }}
                      <span class="demo-code">{{ reopened.id }}</span>
                    </strong>
                    <span class="demo-muted">
                      {{
                        i18n.pick(
                          'Static demo note: stored in ephemeral session memory, not in a real PostgreSQL account.',
                          'Nota estática: guardado en memoria efímera de sesión, no en una cuenta PostgreSQL real.'
                        )
                      }}
                    </span>
                  </div>
                }
              </div>

              <div class="report-component-wrap">
                <app-demo-report-view [report]="report" headingLevel="h2"></app-demo-report-view>
              </div>
            </div>
          } @else {
            <div class="empty-report-prompt" data-testid="report-not-loaded-yet">
              <p class="demo-muted">
                {{
                  i18n.pick(
                    'Click “Load Precomputed Synthetic v2 Report” above to inspect the frozen v2 payload rendered by ReportDetailComponent.',
                    'Pulsa «Mostrar Informe Sintético Precomputado v2» arriba para inspeccionar el payload v2 renderizado por ReportDetailComponent.'
                  )
                }}
              </p>
            </div>
          }

          <div class="step-actions">
            <a routerLink="/demo/progresion" class="demo-btn demo-btn--primary" data-testid="demo-next-progression">
              {{ i18n.pick('Continue to Step 6: Progression & Limits', 'Continuar al Paso 6: Progresión y Límites') }}
            </a>
            <a routerLink="/demo/partidas" class="demo-btn demo-btn--ghost">
              {{ i18n.pick('Previous Step', 'Paso Anterior') }}
            </a>
          </div>
        </div>
      </app-bento-card>
    </div>
  `,
  styles: [
    `
      .demo-stack,
      .reports-body {
        display: grid;
        gap: 16px;
      }

      .reports-body h1 {
        font-size: clamp(24px, 3vw, 32px);
      }

      .report-actions,
      .step-actions {
        display: flex;
        flex-wrap: wrap;
        gap: 12px;
      }

      .report-summary-panel,
      .report-component-wrap {
        padding: 18px;
        border-radius: var(--radius-control);
        border: 1px solid var(--color-border);
        background: #0f131d;
        display: grid;
        gap: 12px;
        align-content: start;
      }

      .empty-report-prompt {
        padding: 20px;
        border-radius: var(--radius-control);
        border: 1px dashed var(--color-border-input);
        background: #0f131d;
      }
    `,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DemoReportsComponent {
  readonly i18n = inject(DemoLangService);
  readonly state = inject(DemoStateService);

  readonly abstentionCode = computed(() => {
    const sample = this.state.activeReport()?.payload?.['sample_metadata'];
    if (!sample || typeof sample !== 'object' || Array.isArray(sample)) return null;
    const reason = (sample as Record<string, unknown>)['abstention_reason'];
    return typeof reason === 'string' ? reason : null;
  });

  onLoadReport(): void {
    void this.state.loadPrecomputedReport();
  }

  onReopenReport(): void {
    void this.state.reopenActiveReport();
  }
}
