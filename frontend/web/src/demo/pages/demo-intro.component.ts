import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { RouterLink } from '@angular/router';
import { BentoCardComponent } from '../../app/shared/ui/bento-card/bento-card.component';
import { DemoLangService } from '../demo-lang.service';

@Component({
  selector: 'app-demo-intro',
  standalone: true,
  imports: [RouterLink, BentoCardComponent],
  template: `
    <div class="demo-stack" data-testid="demo-intro-page">
      <div class="demo-page-header">
        <span class="demo-eyebrow">
          {{ i18n.pick('Step 1 · Guided Synthetic Entry (No Registration)', 'Paso 1 · Entrada Guiada Sintética (Sin Registro)') }}
        </span>
        <h1>
          {{
            i18n.pick(
              'Explore SiNaMe AI Coach with fictional precomputed data.',
              'Explora SiNaMe AI Coach con datos sintéticos precomputados.'
            )
          }}
        </h1>
        <p class="demo-muted">
          {{ i18n.pick('Local in-memory walkthrough · Zero network calls', 'Recorrido local en memoria · Cero llamadas de red') }}
        </p>
      </div>

      <app-bento-card variant="highlight">
        <div class="intro-body">
          <p class="demo-lead">
            {{
              i18n.pick(
                'In the private production app, players sign in with email and Argon2id-protected credentials before managing their own linked profile. This public static demo removes sign-up and login forms so reviewers can inspect every post-match screen without creating personal data.',
                'En la aplicación real, cada jugador inicia sesión con su cuenta protegida con Argon2id antes de gestionar su perfil. Esta demo estática pública elimina el registro real para que cualquier revisor inspeccione el flujo completo sin aportar datos personales.'
              )
            }}
          </p>

          <div class="demo-bento-grid">
            <div class="demo-callout">
              <strong>{{ i18n.pick('What happens in this demo:', 'Qué ocurre en esta demo:') }}</strong>
              <ul class="demo-list">
                <li>
                  {{
                    i18n.pick(
                      'All payloads come from frozen JSON fixtures exported offline by the Python v2 OrchestratorAgent.',
                      'Todos los datos proceden de fixtures JSON congelados offline por el motor Python OrchestratorAgent v2.'
                    )
                  }}
                </li>
                <li>
                  {{
                    i18n.pick(
                      'A fail-closed HttpClient interceptor blocks any outbound network request.',
                      'Un interceptor HttpClient fail-closed bloquea cualquier petición de red saliente.'
                    )
                  }}
                </li>
                <li>
                  {{
                    i18n.pick(
                      'Session state lives strictly in tab memory (no localStorage, no sessionStorage, no cookies).',
                      'El estado de sesión vive únicamente en memoria de la pestaña (sin localStorage, sessionStorage ni cookies).'
                    )
                  }}
                </li>
              </ul>
            </div>

            <div class="demo-callout demo-callout--warning">
              <strong>{{ i18n.pick('What is intentionally excluded:', 'Qué queda excluido intencionadamente:') }}</strong>
              <ul class="demo-list">
                <li>{{ i18n.pick('No Riot API, HenrikDev, Tracker, or Gemini API calls.', 'Sin llamadas a Riot API, HenrikDev, Tracker ni Gemini.') }}</li>
                <li>{{ i18n.pick('No arbitrary Riot ID search box or third-party lookups.', 'Sin buscador libre de Riot IDs ni consultas de terceros.') }}</li>
                <li>{{ i18n.pick('No live RSO OAuth connection yet (shown transparently in Step 2).', 'Sin conexión OAuth RSO real aún (explicado con transparencia en el Paso 2).') }}</li>
              </ul>
            </div>
          </div>

          <div class="step-actions">
            <a routerLink="/demo/vinculo" class="demo-btn demo-btn--primary" data-testid="demo-next-link">
              {{ i18n.pick('Continue to Step 2: Future RSO Link', 'Continuar al Paso 2: Vínculo RSO Previsto') }}
            </a>
            <a routerLink="/" class="demo-btn demo-btn--ghost">
              {{ i18n.pick('Back to Overview', 'Volver a la Portada') }}
            </a>
          </div>
        </div>
      </app-bento-card>
    </div>
  `,
  styles: [
    `
      .demo-stack,
      .intro-body {
        display: grid;
        gap: 18px;
      }

      .intro-body h1 {
        font-size: clamp(24px, 3.2vw, 34px);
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
export class DemoIntroComponent {
  readonly i18n = inject(DemoLangService);
}
