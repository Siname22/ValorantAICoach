import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { RouterLink } from '@angular/router';
import { BentoCardComponent } from '../../app/shared/ui/bento-card/bento-card.component';
import { DemoLangService } from '../demo-lang.service';

@Component({
  selector: 'app-demo-link',
  standalone: true,
  imports: [RouterLink, BentoCardComponent],
  template: `
    <div class="demo-stack" data-testid="demo-link-page">
      <div class="demo-page-header">
        <span class="demo-eyebrow">
          {{ i18n.pick('Step 2 · Planned Riot Sign On (RSO) & Explicit Opt-In Flow', 'Paso 2 · Flujo Previsto de Riot Sign On (RSO) y Opt-In') }}
        </span>
        <h1>{{ i18n.pick('How Player Ownership Will Be Verified After Approval', 'Cómo se Verificará la Titularidad Tras la Aprobación') }}</h1>
        <p class="demo-muted">
          {{ i18n.pick('Pending Riot Developer Portal approval — Not connected in this demo', 'Pendiente de aprobación en Riot Developer Portal — No conectado en esta demo') }}
        </p>
      </div>

      <app-bento-card>
        <div class="link-body">

          <div class="demo-callout demo-callout--warning">
            <span class="demo-badge demo-badge--amber">
              {{ i18n.pick('HONEST STATUS: RSO NOT YET CONNECTED', 'ESTADO HONESTO: RSO NO CONECTADO TODAVÍA') }}
            </span>
            <p>
              {{
                i18n.pick(
                  'RSO OAuth 2.0 / OIDC client credentials are issued only after Production API Key approval. This page shows the exact planned flow without faking an active Riot login button or consent grant.',
                  'Las credenciales de cliente RSO OAuth 2.0 / OIDC se emiten únicamente tras aprobarse la Production API Key. Esta pantalla muestra el flujo previsto sin simular un inicio de sesión Riot activo.'
                )
              }}
            </p>
          </div>

          <ol class="flow-diagram" aria-label="Planned RSO authorization sequence">
            <li class="flow-node">
              <span class="flow-step">1</span>
              <strong>{{ i18n.pick('App Session', 'Sesión en la App') }}</strong>
              <p>{{ i18n.pick('Player signs in and reviews opt-in privacy notice.', 'El jugador inicia sesión y revisa el aviso de opt-in.') }}</p>
            </li>
            <li class="flow-node">
              <span class="flow-step">2</span>
              <strong>{{ i18n.pick('RSO PKCE + state', 'RSO PKCE + state') }}</strong>
              <p>{{ i18n.pick('Redirects to auth.riotgames.com (openid, offline_access).', 'Redirección a auth.riotgames.com (openid, offline_access).') }}</p>
            </li>
            <li class="flow-node">
              <span class="flow-step">3</span>
              <strong>{{ i18n.pick('Owner PUUID & Shard', 'PUUID y Shard Propios') }}</strong>
              <p>{{ i18n.pick('Backend resolves accounts/me and active-shards server-side.', 'El backend resuelve accounts/me y active-shards en servidor.') }}</p>
            </li>
            <li class="flow-node">
              <span class="flow-step">4</span>
              <strong>{{ i18n.pick('Completed Matches Only', 'Solo Partidas Completadas') }}</strong>
              <p>{{ i18n.pick('val-match-v1 fetches only the opted-in owner’s completed matches.', 'val-match-v1 consulta solo partidas completadas del titular.') }}</p>
            </li>
          </ol>

          <div class="step-actions">
            <a routerLink="/demo/perfil" class="demo-btn demo-btn--primary" data-testid="demo-next-profile">
              {{ i18n.pick('Continue to Step 3: Select Synthetic Profile', 'Continuar al Paso 3: Elegir Perfil Sintético') }}
            </a>
            <a routerLink="/demo" class="demo-btn demo-btn--ghost">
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
      .link-body {
        display: grid;
        gap: 18px;
      }

      .link-body h1 {
        font-size: clamp(24px, 3vw, 32px);
      }

      .flow-diagram {
        list-style: none;
        padding: 0;
        display: grid;
        grid-template-columns: repeat(4, minmax(0, 1fr));
        gap: 12px;
      }

      .flow-node {
        padding: 16px;
        border-radius: var(--radius-control);
        border: 1px solid var(--demo-border-glow);
        background: #0f131d;
        display: grid;
        gap: 6px;
        align-content: start;
      }

      .flow-step {
        width: 28px;
        height: 28px;
        border-radius: 50%;
        display: inline-flex;
        align-items: center;
        justify-content: center;
        background: var(--demo-violet);
        color: #ffffff;
        font-family: var(--font-family-display);
        font-weight: 700;
        font-size: 13px;
      }

      .flow-node p {
        font-size: 13px;
        color: var(--color-text-secondary);
      }

      .step-actions {
        display: flex;
        flex-wrap: wrap;
        gap: 12px;
      }

      @media (max-width: 900px) {
        .flow-diagram {
          grid-template-columns: repeat(2, minmax(0, 1fr));
        }
      }

      @media (max-width: 560px) {
        .flow-diagram {
          grid-template-columns: minmax(0, 1fr);
        }
      }
    `,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DemoLinkComponent {
  readonly i18n = inject(DemoLangService);
}
