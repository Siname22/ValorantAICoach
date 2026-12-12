import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { RouterLink } from '@angular/router';
import { BentoCardComponent } from '../../app/shared/ui/bento-card/bento-card.component';
import { DemoLangService } from '../demo-lang.service';
import { DemoStateService } from '../demo-state.service';

@Component({
  selector: 'app-demo-final',
  standalone: true,
  imports: [RouterLink, BentoCardComponent],
  template: `
    <div class="demo-stack" data-testid="demo-final-page">
      <div class="demo-page-header">
        <span class="demo-eyebrow">
          {{ i18n.pick('Step 7 · Session Reset & Planned Real Account Controls', 'Paso 7 · Reinicio de Sesión y Controles Reales Previstos') }}
        </span>
        <h1>{{ i18n.pick('End of Guided Walkthrough', 'Fin del Recorrido Guiado') }}</h1>
        <p class="demo-muted">
          {{ i18n.pick('Transparent boundary between ephemeral demo reset and production DELETE /auth/me', 'Separación clara entre reinicio efímero de demo y borrado real DELETE /auth/me') }}
        </p>
      </div>

      <app-bento-card>
        <div class="final-body">

          <div class="demo-bento-grid">
            <div class="demo-callout">
              <strong>{{ i18n.pick('Reset This Static Demo', 'Reiniciar Esta Demo Estática') }}</strong>
              <p class="demo-muted">
                {{
                  i18n.pick(
                    'Clears the ephemeral in-memory opened reports list and restores DemoAgent#DEMO1 as the active synthetic profile. No server call or database mutation occurs.',
                    'Limpia la lista efímera de informes abiertos en memoria y restablece DemoAgent#DEMO1 como perfil sintético activo. No ejecuta llamadas al servidor.'
                  )
                }}
              </p>
              <div>
                <button
                  type="button"
                  class="demo-btn demo-btn--primary"
                  (click)="onReset()"
                  data-testid="final-reset-btn"
                >
                  {{ i18n.pick('Reset Demonstration State', 'Restablecer Estado de la Demostración') }}
                </button>
              </div>
              @if (state.lastActionStatus() === 'reset') {
                <p class="reset-ok" data-testid="reset-confirmation">
                  {{
                    i18n.pick(
                      'Demonstration state cleared (reset #' + state.resetCount() + '). Active profile restored to DemoAgent#DEMO1.',
                      'Estado de la demostración limpiado (reinicio #' + state.resetCount() + '). Perfil activo restaurado a DemoAgent#DEMO1.'
                    )
                  }}
                </p>
              }
            </div>

            <div class="demo-callout demo-callout--warning">
              <strong>{{ i18n.pick('In the Production Application (Core Product)', 'En la Aplicación Real (Producto Principal)') }}</strong>
              <ul class="demo-list">
                <li>
                  {{
                    i18n.pick(
                      'Players can unlink their Riot account or revoke RSO opt-in consent at any time.',
                      'Cada jugador puede desvincular su cuenta Riot o revocar su consentimiento RSO en cualquier momento.'
                    )
                  }}
                </li>
                <li>
                  {{
                    i18n.pick(
                      'DELETE /auth/me performs transactional cascading deletion (invalidating JWTs and purging owned reports/links while preserving shared records owned by other users).',
                      'DELETE /auth/me ejecuta borrado transaccional en cascada (invalida JWTs y purga informes/vínculos propios conservando registros compartidos de terceros).'
                    )
                  }}
                </li>
                <li>
                  {{
                    i18n.pick(
                      'Riot GDPR deletion notices will automatically purge or anonymize matching PUUID records once RSO is live.',
                      'Las notificaciones RGPD propagadas por Riot purgarán o anonimizarán automáticamente los registros del PUUID cuando RSO esté activo.'
                    )
                  }}
                </li>
              </ul>
            </div>
          </div>

          <div class="step-actions">
            <a routerLink="/privacy" class="demo-btn demo-btn--secondary">
              {{ i18n.pick('Review Privacy Policy (Draft)', 'Revisar Privacidad (Borrador)') }}
            </a>
            <a routerLink="/terms" class="demo-btn demo-btn--secondary">
              {{ i18n.pick('Review Terms of Service (Draft)', 'Revisar Condiciones (Borrador)') }}
            </a>
            <a routerLink="/" class="demo-btn demo-btn--ghost">
              {{ i18n.pick('Return to Landing Page', 'Volver a la Portada') }}
            </a>
          </div>
        </div>
      </app-bento-card>
    </div>
  `,
  styles: [
    `
      .demo-stack,
      .final-body {
        display: grid;
        gap: 18px;
      }

      .final-body h1 {
        font-size: clamp(24px, 3vw, 32px);
      }

      .reset-ok {
        color: var(--color-status-victory);
        font-size: 14px;
        font-weight: 600;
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
export class DemoFinalComponent {
  readonly i18n = inject(DemoLangService);
  readonly state = inject(DemoStateService);

  onReset(): void {
    void this.state.resetDemo();
  }
}
