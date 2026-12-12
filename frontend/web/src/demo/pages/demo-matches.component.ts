import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { BentoCardComponent } from '../../app/shared/ui/bento-card/bento-card.component';
import { DemoLangService } from '../demo-lang.service';
import { DemoScrollableTableDirective } from '../demo-scrollable-table.directive';
import { DemoStateService } from '../demo-state.service';

@Component({
  selector: 'app-demo-matches',
  standalone: true,
  imports: [RouterLink, BentoCardComponent, DemoScrollableTableDirective],
  template: `
    <div class="demo-stack" data-testid="demo-matches-page">
      <div class="demo-page-header">
        <span class="demo-eyebrow">
          {{ i18n.pick('Step 4 · Synthetic Match History', 'Paso 4 · Historial Sintético de Partidas') }}
        </span>
        <h1>
          {{
            i18n.pick(
              'Eligible Competitive Match Sample',
              'Muestra de Partidas Competitivas Elegibles'
            )
          }}
        </h1>
        <p class="demo-muted">
          {{
            state.activeMeta().gameName +
            '#' +
            state.activeMeta().tagLine +
            ' · ' +
            i18n.pick('Fictional provider=synthetic records', 'Registros ficticios provider=synthetic')
          }}
        </p>
      </div>

      <app-bento-card>
        <div class="matches-body">

          <div class="demo-callout">
            <strong>{{ i18n.pick('Deterministic Eligibility Filter:', 'Filtro Determinista de Elegibilidad:') }}</strong>
            <p class="demo-muted">
              {{
                i18n.pick(
                  'Before any metric is computed, the v2 selector retains up to 5 completed Competitive matches and excludes non-competitive modes, identifiable remakes, 0/0/0 scorelines, invalid timestamps, and duplicates without inspecting win/loss or K/D.',
                  'Antes de calcular métricas, el selector v2 conserva hasta 5 partidas competitivas completadas y excluye modos no competitivos, remakes identificables, marcadores 0/0/0, fechas inválidas y duplicados sin inspeccionar victorias ni K/D.'
                )
              }}
            </p>
          </div>

          @if (state.matches().length > 0) {
            <div class="filter-bar" role="group" [attr.aria-label]="i18n.pick('Outcome filter', 'Filtro por resultado')">
              <button
                type="button"
                class="filter-btn"
                [class.is-active]="outcomeFilter() === 'all'"
                [attr.aria-pressed]="outcomeFilter() === 'all'"
                (click)="outcomeFilter.set('all')"
              >
                {{ i18n.pick('All', 'Todas') }} ({{ state.matches().length }})
              </button>
              <button
                type="button"
                class="filter-btn"
                [class.is-active]="outcomeFilter() === 'Victory'"
                [attr.aria-pressed]="outcomeFilter() === 'Victory'"
                (click)="outcomeFilter.set('Victory')"
              >
                {{ i18n.pick('Victory', 'Victoria') }}
              </button>
              <button
                type="button"
                class="filter-btn"
                [class.is-active]="outcomeFilter() === 'Defeat'"
                [attr.aria-pressed]="outcomeFilter() === 'Defeat'"
                (click)="outcomeFilter.set('Defeat')"
              >
                {{ i18n.pick('Defeat', 'Derrota') }}
              </button>
            </div>

            <div
              class="table-responsive-container"
              [appDemoScrollableTable]="i18n.pick('Synthetic match history table', 'Tabla de historial sintético')"
              data-testid="matches-table-wrap"
            >
              <table data-testid="demo-matches-table">
                <caption class="sr-only">
                  {{ i18n.pick('Five synthetic Competitive matches for DemoAgent#DEMO1', 'Cinco partidas competitivas sintéticas de DemoAgent#DEMO1') }}
                </caption>
                <thead>
                  <tr>
                    <th scope="col">{{ i18n.pick('Match ID', 'ID Partida') }}</th>
                    <th scope="col">{{ i18n.pick('Outcome', 'Resultado') }}</th>
                    <th scope="col">{{ i18n.pick('Map', 'Mapa') }}</th>
                    <th scope="col">{{ i18n.pick('Agent', 'Agente') }}</th>
                    <th scope="col">{{ i18n.pick('Mode', 'Modo') }}</th>
                    <th scope="col">{{ i18n.pick('Score', 'Marcador') }}</th>
                    <th scope="col">K / D / A</th>
                    <th scope="col">{{ i18n.pick('Provider', 'Proveedor') }}</th>
                  </tr>
                </thead>
                <tbody>
                  @for (match of filteredMatches(); track match.match_id) {
                    <tr>
                      <td><span class="demo-code">{{ match.match_id }}</span></td>
                      <td>
                        <span
                          class="outcome-pill"
                          [class.outcome-win]="match.result === 'Victory'"
                          [class.outcome-loss]="match.result !== 'Victory'"
                        >
                          {{ match.result }}
                        </span>
                      </td>
                      <td>{{ match.map_name }}</td>
                      <td>{{ match.agent_name }}</td>
                      <td>{{ match.mode }}</td>
                      <td>{{ match.round_score || '—' }}</td>
                      <td><strong>{{ match.kills }} / {{ match.deaths }} / {{ match.assists }}</strong></td>
                      <td>{{ match.provider || 'synthetic' }}</td>
                    </tr>
                  }
                </tbody>
              </table>
            </div>

            <p class="demo-muted" data-testid="matches-totals">
              {{
                i18n.pick(
                  'Aggregate integer totals across all 5 synthetic matches: 43 kills / 48 deaths / 20 assists.',
                  'Sumas enteras agregadas en las 5 partidas sintéticas: 43 bajas / 48 muertes / 20 asistencias.'
                )
              }}
            </p>
          } @else {
            <div class="empty-matches" data-testid="matches-empty-state">
              <span class="demo-badge demo-badge--amber">{{ i18n.pick('0 matches available', '0 partidas disponibles') }}</span>
              <p>
                {{
                  i18n.pick(
                    'DemoRookie#DEMO2 has no recorded matches in this synthetic fixture. When you open Step 5 (v2 Report), the engine will abstain cleanly with no_matches_available instead of inventing statistics.',
                    'DemoRookie#DEMO2 no tiene partidas registradas en este fixture sintético. En el Paso 5 (Informe v2), el motor se abstendrá con no_matches_available sin inventar estadísticas.'
                  )
                }}
              </p>
            </div>
          }

          <div class="step-actions">
            <a routerLink="/demo/informes" class="demo-btn demo-btn--primary" data-testid="demo-next-reports">
              {{ i18n.pick('Continue to Step 5: Evidence-Backed v2 Report', 'Continuar al Paso 5: Informe v2 con Evidencia') }}
            </a>
            <a routerLink="/demo/perfil" class="demo-btn demo-btn--ghost">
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
      .matches-body {
        display: grid;
        gap: 16px;
      }

      .matches-body h1 {
        font-size: clamp(24px, 3vw, 32px);
      }

      .filter-bar {
        display: flex;
        flex-wrap: wrap;
        gap: 8px;
      }

      .filter-btn {
        min-height: var(--min-touch-target);
        padding: 0 14px;
        border-radius: var(--radius-nav);
        border: 1px solid var(--color-border-input);
        background: #0f131d;
        color: var(--color-text-secondary);
        font-size: 14px;
        font-weight: 600;
      }

      .filter-btn.is-active {
        background: var(--demo-violet);
        border-color: var(--demo-violet-bright);
        color: #ffffff;
      }

      .outcome-pill {
        font-weight: 700;
      }

      .outcome-win {
        color: var(--color-status-victory);
      }

      .outcome-loss {
        color: var(--color-status-defeat);
      }

      .empty-matches {
        padding: 20px;
        border-radius: var(--radius-control);
        border: 1px dashed var(--color-border-input);
        background: #0f131d;
        display: grid;
        gap: 10px;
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
export class DemoMatchesComponent {
  readonly i18n = inject(DemoLangService);
  readonly state = inject(DemoStateService);
  readonly outcomeFilter = signal<'all' | 'Victory' | 'Defeat'>('all');

  readonly filteredMatches = computed(() => {
    const filter = this.outcomeFilter();
    const list = this.state.matches();
    return filter === 'all' ? list : list.filter((m) => m.result === filter);
  });
}
