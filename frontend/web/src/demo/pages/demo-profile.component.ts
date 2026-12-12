import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { RouterLink } from '@angular/router';
import { BentoCardComponent } from '../../app/shared/ui/bento-card/bento-card.component';
import { DemoLangService } from '../demo-lang.service';
import { DemoStateService } from '../demo-state.service';
import { DemoProfileKey } from '../synthetic-demo-api.service';

@Component({
  selector: 'app-demo-profile',
  standalone: true,
  imports: [RouterLink, BentoCardComponent],
  template: `
    <div class="demo-stack" data-testid="demo-profile-page">
      <div class="demo-page-header">
        <span class="demo-eyebrow">
          {{ i18n.pick('Step 3 · Closed Fictional Profile Selector', 'Paso 3 · Selector Cerrado de Perfiles Ficticios') }}
        </span>
        <h1>{{ i18n.pick('Choose One of Two Synthetic Test Personas', 'Elige Entre Dos Perfiles Sintéticos de Prueba') }}</h1>
        <p class="demo-muted">
          {{ i18n.pick('Switching profiles clears any previously open report in memory', 'Al cambiar de perfil se limpia cualquier informe abierto en memoria') }}
        </p>
      </div>

      <app-bento-card>
        <div class="profile-body">
          <p class="demo-muted">
            {{
              i18n.pick(
                'No arbitrary Riot ID search field exists here. Only the two precomputed synthetic fixtures below are permitted by SyntheticDemoApiService.',
                'No existe buscador libre de Riot IDs. SyntheticDemoApiService solo permite los dos fixtures sintéticos precomputados.'
              )
            }}
          </p>

          <div class="demo-bento-grid">
            <article
              class="persona-card"
              [class.is-selected]="state.activeKey() === 'a'"
              data-testid="persona-card-a"
            >
              <div class="persona-head">
                <span class="demo-badge demo-badge--lime">Profile A · EU</span>
                <strong>DemoAgent#DEMO1</strong>
              </div>
              <p class="demo-muted">
                {{
                  i18n.pick(
                    '5 synthetic Competitive matches (Jett, Sova, Omen, Sage, Raze). Exact integer totals: 43 kills / 48 deaths (0.8958 < 0.90), triggering combat.low_kd with full match provenance and a practice drill.',
                    '5 partidas competitivas sintéticas (Jett, Sova, Omen, Sage, Raze). Sumas exactas: 43 bajas / 48 muertes (0,8958 < 0,90), activando combat.low_kd con procedencia completa y ejercicio.'
                  )
                }}
              </p>
              <button
                type="button"
                class="demo-btn"
                [class.demo-btn--primary]="state.activeKey() === 'a'"
                [class.demo-btn--secondary]="state.activeKey() !== 'a'"
                [attr.aria-pressed]="state.activeKey() === 'a'"
                (click)="choose('a')"
                data-testid="select-profile-a"
              >
                {{
                  state.activeKey() === 'a'
                    ? i18n.pick('Active: DemoAgent#DEMO1', 'Activo: DemoAgent#DEMO1')
                    : i18n.pick('Select DemoAgent#DEMO1', 'Seleccionar DemoAgent#DEMO1')
                }}
              </button>
            </article>

            <article
              class="persona-card"
              [class.is-selected]="state.activeKey() === 'b'"
              data-testid="persona-card-b"
            >
              <div class="persona-head">
                <span class="demo-badge demo-badge--violet">Profile B · NA</span>
                <strong>DemoRookie#DEMO2</strong>
              </div>
              <p class="demo-muted">
                {{
                  i18n.pick(
                    '0 matches available. Demonstrates strict honest abstention (abstention_reason: no_matches_available), null K/D, 0 priorities, and no invented personalized plan.',
                    '0 partidas disponibles. Demuestra la abstención estricta y honesta (abstention_reason: no_matches_available), K/D nulo, 0 prioridades y ausencia de plan inventado.'
                  )
                }}
              </p>
              <button
                type="button"
                class="demo-btn"
                [class.demo-btn--primary]="state.activeKey() === 'b'"
                [class.demo-btn--secondary]="state.activeKey() !== 'b'"
                [attr.aria-pressed]="state.activeKey() === 'b'"
                (click)="choose('b')"
                data-testid="select-profile-b"
              >
                {{
                  state.activeKey() === 'b'
                    ? i18n.pick('Active: DemoRookie#DEMO2', 'Activo: DemoRookie#DEMO2')
                    : i18n.pick('Select DemoRookie#DEMO2', 'Seleccionar DemoRookie#DEMO2')
                }}
              </button>
            </article>
          </div>

          <div class="step-actions">
            <a routerLink="/demo/partidas" class="demo-btn demo-btn--primary" data-testid="demo-next-matches">
              {{ i18n.pick('Continue to Step 4: Match History', 'Continuar al Paso 4: Historial de Partidas') }}
            </a>
            <a routerLink="/demo/vinculo" class="demo-btn demo-btn--ghost">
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
      .profile-body {
        display: grid;
        gap: 18px;
      }

      .profile-body h1 {
        font-size: clamp(24px, 3vw, 32px);
      }

      .persona-card {
        padding: 20px;
        border-radius: var(--radius-control);
        border: 1px solid var(--color-border);
        background: #0f131d;
        display: grid;
        gap: 14px;
        align-content: space-between;
      }

      .persona-card.is-selected {
        border-color: var(--color-action-primary);
        box-shadow: 0 0 0 1px rgba(198, 255, 61, 0.25);
      }

      .persona-head {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        justify-content: space-between;
        gap: 10px;
      }

      .persona-head strong {
        font-family: var(--font-family-display);
        font-size: 20px;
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
export class DemoProfileComponent {
  readonly i18n = inject(DemoLangService);
  readonly state = inject(DemoStateService);

  choose(key: DemoProfileKey): void {
    void this.state.selectProfile(key);
  }
}
