import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { RouterLink } from '@angular/router';
import { BentoCardComponent } from '../../app/shared/ui/bento-card/bento-card.component';
import { DemoLangService } from '../demo-lang.service';
import { DemoStateService } from '../demo-state.service';

@Component({
  selector: 'app-demo-progression',
  standalone: true,
  imports: [RouterLink, BentoCardComponent],
  template: `
    <div class="demo-stack" data-testid="demo-progression-page">
      <div class="demo-page-header">
        <span class="demo-eyebrow">
          {{ i18n.pick('Step 6 · Conservative Progression & Telemetry Limits', 'Paso 6 · Progresión Conservadora y Límites de Telemetría') }}
        </span>
        <h1>
          {{
            i18n.pick(
              'Why Progression Remains insufficient_data on a Single Window',
              'Por Qué la Progresión Permanece en insufficient_data con Una Sola Ventana'
            )
          }}
        </h1>
        <p class="demo-muted">
          {{
            state.activeMeta().gameName +
            '#' +
            state.activeMeta().tagLine +
            ' · ' +
            i18n.pick('Single-window policy: never invents trends', 'Política de ventana única: nunca inventa tendencias')
          }}
        </p>
      </div>

      <app-bento-card>
        <div class="prog-body">

          @if (state.progression(); as prog) {
            <div class="demo-kv-grid">
              <div class="demo-kv">
                <span class="demo-kv-label">{{ i18n.pick('Overall Trend', 'Tendencia Global') }}</span>
                <span class="demo-kv-value" data-testid="progression-trend">{{ prog.overall_trend }}</span>
              </div>
              <div class="demo-kv">
                <span class="demo-kv-label">{{ i18n.pick('Matches Analyzed', 'Partidas Analizadas') }}</span>
                <span class="demo-kv-value">{{ prog.total_matches_analyzed }}</span>
              </div>
              <div class="demo-kv">
                <span class="demo-kv-label">{{ i18n.pick('Resolved Focus Areas', 'Focos Resueltos') }}</span>
                <span class="demo-kv-value">{{ prog.resolved_focus_areas?.length ?? 0 }}</span>
              </div>
              <div class="demo-kv">
                <span class="demo-kv-label">{{ i18n.pick('K/D Trend Metric', 'Métrica Tendencia K/D') }}</span>
                <span class="demo-kv-value">{{ prog.kd_metric.trend }}</span>
              </div>
            </div>

            <div class="demo-callout">
              <strong>{{ i18n.pick('Recorded Narrative:', 'Narrativa Registrada:') }}</strong>
              <p data-testid="progression-narrative">{{ narrativeText(prog.trajectory_narrative) }}</p>
            </div>
          }

          <div class="demo-bento-grid">
            <div class="limit-card">
              <h2>{{ i18n.pick('Disjoint Window Rule', 'Regla de Ventanas Disjuntas') }}</h2>
              <p class="demo-muted">
                {{
                  i18n.pick(
                    'A prior K/D focus area is only marked resolved across strictly later, non-overlapping v2 match windows. Overlapping or single-window snapshots intentionally stay insufficient_data.',
                    'Un foco K/D previo solo se marca como resuelto comparando ventanas v2 estrictamente posteriores y disjuntas. Con una sola ventana permanece en insufficient_data.'
                  )
                }}
              </p>
            </div>

            <div class="limit-card">
              <h2>{{ i18n.pick('Telemetry Boundaries', 'Fronteras de Telemetría') }}</h2>
              <p class="demo-muted">
                {{
                  i18n.pick(
                    'When round-level economy or spatial utility telemetry is unavailable, economy stays insufficient_data and aggregate role scoring stays not_evaluable. No VOD analysis or live overlays exist.',
                    'Sin telemetría económica por ronda o utilidad espacial, economía permanece insufficient_data y rol not_evaluable. No hay análisis de vídeo ni overlays en vivo.'
                  )
                }}
              </p>
            </div>
          </div>

          <div class="step-actions">
            <a routerLink="/demo/final" class="demo-btn demo-btn--primary" data-testid="demo-next-final">
              {{ i18n.pick('Continue to Step 7: Account Controls & Reset', 'Continuar al Paso 7: Controles de Cuenta y Reinicio') }}
            </a>
            <a routerLink="/demo/informes" class="demo-btn demo-btn--ghost">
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
      .prog-body {
        display: grid;
        gap: 16px;
      }

      .prog-body h1 {
        font-size: clamp(24px, 3vw, 32px);
      }

      .limit-card {
        padding: 18px;
        border-radius: var(--radius-control);
        border: 1px solid var(--color-border);
        background: #0f131d;
        display: grid;
        gap: 8px;
      }

      .step-actions {
        display: flex;
        flex-wrap: wrap;
        gap: 12px;
      }
    `,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DemoProgressionComponent {
  readonly i18n = inject(DemoLangService);
  readonly state = inject(DemoStateService);

  narrativeText(raw: string): string {
    if (!this.i18n.isEn()) return raw;
    if (raw === 'Una sola ventana sintética no permite establecer una tendencia consolidada.') {
      return 'A single synthetic window cannot establish a consolidated trend.';
    }
    if (raw === 'Sin partidas sintéticas disponibles; no hay tendencia evaluable.') {
      return 'No synthetic matches available; no evaluable trend.';
    }
    return raw;
  }
}
