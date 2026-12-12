import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { RouterLink } from '@angular/router';
import { BentoCardComponent } from '../../app/shared/ui/bento-card/bento-card.component';
import { DemoLangService } from '../demo-lang.service';
import { DemoScrollableTableDirective } from '../demo-scrollable-table.directive';

@Component({
  selector: 'app-privacy-page',
  standalone: true,
  imports: [RouterLink, BentoCardComponent, DemoScrollableTableDirective],
  template: `
    <div class="demo-page" data-testid="privacy-page">
      <div class="demo-callout demo-callout--warning" data-testid="legal-draft-banner">
        <span class="demo-badge demo-badge--amber">
          {{ i18n.pick('DRAFT PENDING LEGAL REVIEW — NOT FINAL', 'BORRADOR PENDIENTE DE REVISIÓN JURÍDICA — NO DEFINITIVO') }}
        </span>
        <p>
          {{
            i18n.pick(
              'Adapted from VAC-RIOT-002 Privacy Policy Draft V2. Not reviewed by legal counsel and not published as a final legal notice. Every [OWNER_TO_COMPLETE: ...] placeholder must be filled by the owner before public launch.',
              'Adaptado del borrador VAC-RIOT-002 V2. No ha sido revisado por asesoría jurídica ni constituye publicación definitiva. Todos los marcadores [OWNER_TO_COMPLETE: ...] deben completarse antes de publicar.'
            )
          }}
        </p>
      </div>

      <div class="demo-page-header">
        <span class="demo-eyebrow">
          {{ i18n.pick('Privacy Policy (Draft V2 · Adapted for Static Demo & Future App)', 'Política de Privacidad (Borrador V2 · Demo Estática y App Futura)') }}
        </span>
        <h1>{{ i18n.pick('Privacy Policy — Draft', 'Política de Privacidad — Borrador') }}</h1>
        <p class="demo-muted">
          {{ i18n.pick('Last updated: [OWNER_TO_COMPLETE: EFFECTIVE_DATE]', 'Última actualización: [OWNER_TO_COMPLETE: EFFECTIVE_DATE]') }}
        </p>
      </div>

      <app-bento-card>
        <div class="legal-body">

          <section class="legal-section">
            <h2>{{ i18n.pick('1. Static Demo vs. Future Live Application', '1. Diferencias entre Esta Demo Estática y la Futura Aplicación') }}</h2>
            <div
              class="table-responsive-container"
              [appDemoScrollableTable]="i18n.pick('Static demo vs live product comparison', 'Comparativa demo estática vs producto futuro')"
            >
              <table>
                <caption class="sr-only">
                  {{ i18n.pick('Comparison between static demo and future connected product', 'Comparativa entre demo estática y futura aplicación') }}
                </caption>
                <thead>
                  <tr>
                    <th scope="col">{{ i18n.pick('Dimension', 'Dimensión') }}</th>
                    <th scope="col">{{ i18n.pick('This Static Demo (DEMO-02)', 'Esta Demo Estática (DEMO-02)') }}</th>
                    <th scope="col">{{ i18n.pick('Future Production Product (Pending Launch)', 'Producto Futuro (Pendiente de Lanzamiento)') }}</th>
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <td><strong>{{ i18n.pick('Accounts & Auth', 'Cuentas y Auth') }}</strong></td>
                    <td>{{ i18n.pick('None. No sign-up, no login, no cookies.', 'Ninguna. Sin registro, login ni cookies.') }}</td>
                    <td>{{ i18n.pick('Email, Argon2id password hash, internal UUID, JWT Bearer.', 'Correo, hash Argon2id, UUID interno, JWT Bearer.') }}</td>
                  </tr>
                  <tr>
                    <td><strong>{{ i18n.pick('Riot Data & RSO', 'Datos Riot y RSO') }}</strong></td>
                    <td>{{ i18n.pick('Fictional synthetic JSON fixtures only; zero Riot API calls.', 'Solo fixtures JSON sintéticos ficticios; cero llamadas Riot.') }}</td>
                    <td>{{ i18n.pick('RSO OAuth 2.0/OIDC opt-in, PUUID/Riot ID, val-match-v1 (post-approval).', 'Opt-in vía RSO OAuth 2.0/OIDC, PUUID/Riot ID, val-match-v1 (tras aprobación).') }}</td>
                  </tr>
                  <tr>
                    <td><strong>{{ i18n.pick('External Providers', 'Proveedores Externos') }}</strong></td>
                    <td>{{ i18n.pick('Zero calls to Riot, HenrikDev, Tracker, or Gemini.', 'Cero llamadas a Riot, HenrikDev, Tracker o Gemini.') }}</td>
                    <td>{{ i18n.pick('Riot APIs (+ Gemini Paid Tier for separated /coach chat, stripping Riot ID/PUUID).', 'APIs de Riot (+ Gemini Paid Tier en /coach separado, sin Riot ID/PUUID).') }}</td>
                  </tr>
                  <tr>
                    <td><strong>{{ i18n.pick('Browser Storage', 'Almacenamiento Local') }}</strong></td>
                    <td>{{ i18n.pick('Ephemeral tab memory only; empty localStorage/sessionStorage.', 'Solo memoria efímera de pestaña; localStorage/sessionStorage vacíos.') }}</td>
                    <td>{{ i18n.pick('Strictly necessary session storage only; no ad trackers.', 'Almacenamiento técnico de sesión únicamente; sin rastreadores.') }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </section>

          <section class="legal-section">
            <h2>{{ i18n.pick('2. Data Controller & Pending Owner Fields', '2. Responsable del Tratamiento y Marcadores Pendientes') }}</h2>
            <ul class="demo-list">
              <li><strong>PUBLIC_PRODUCT_NAME:</strong> SiNaMe AI Coach <span class="demo-code">[OWNER_TO_COMPLETE: PUBLIC_PRODUCT_NAME]</span></li>
              <li><strong>PUBLIC_DOMAIN:</strong> <span class="demo-code">[OWNER_TO_COMPLETE: PUBLIC_DOMAIN]</span></li>
              <li><strong>LEGAL_ENTITY_OR_OWNER_NAME:</strong> <span class="demo-code">[OWNER_TO_COMPLETE: LEGAL_ENTITY_OR_OWNER_NAME]</span></li>
              <li><strong>POSTAL_ADDRESS_AND_COUNTRY:</strong> <span class="demo-code">[OWNER_TO_COMPLETE: POSTAL_ADDRESS_AND_COUNTRY]</span></li>
              <li><strong>PRIVACY_EMAIL:</strong> <span class="demo-code">[OWNER_TO_COMPLETE: PRIVACY_EMAIL]</span></li>
              <li><strong>SUPERVISORY_AUTHORITY:</strong> <span class="demo-code">[OWNER_TO_COMPLETE: SUPERVISORY_AUTHORITY]</span></li>
              <li><strong>HOSTING_PROVIDER_AND_REGION:</strong> <span class="demo-code">[OWNER_TO_COMPLETE: HOSTING_PROVIDER_AND_REGION]</span></li>
            </ul>
          </section>

          <section class="legal-section">
            <h2>{{ i18n.pick('3. Planned Data Processing & Minimization (Core Product)', '3. Tratamiento Previsto y Minimización (Producto Principal)') }}</h2>
            <p class="demo-muted">
              {{
                i18n.pick(
                  'In the private core application, co-player identifiers in match payloads are never exposed as searchable profiles and are pseudonymized on write and read (sanitize_match_detail). Deterministic v2 reports make zero LLM calls; optional /coach chat strips Riot ID, PUUID, and region before reaching Google Gemini Paid Tier (no training on customer prompts/outputs). Self-service cascading deletion (DELETE /auth/me) removes owned links, reports, and orphaned snapshots.',
                  'En el producto principal, los identificadores de co-jugadores nunca se exponen como perfiles buscables y se seudonimizan al guardar y leer (sanitize_match_detail). Los informes v2 hacen cero llamadas LLM; el chat /coach retira Riot ID, PUUID y región antes de Google Gemini Paid Tier (sin entrenamiento con prompts/respuestas). DELETE /auth/me elimina vínculos, informes e instantáneas huérfanas.'
                )
              }}
            </p>
          </section>

          <section class="legal-section">
            <h2>{{ i18n.pick('4. Retention Schedules (Pending Owner & Legal Approval)', '4. Plazos de Conservación (Pendientes de Aprobación)') }}</h2>
            <ul class="demo-list">
              <li><strong>Active/inactive user accounts:</strong> <span class="demo-code">[OWNER_TO_COMPLETE: RETENTION_ACCOUNT_ACTIVE_POLICY]</span></li>
              <li><strong>Provider snapshot cache (player_snapshots):</strong> 300-second default TTL with periodic pruning.</li>
              <li><strong>Linked match history:</strong> <span class="demo-code">[OWNER_TO_COMPLETE: RETENTION_MATCH_HISTORY_DAYS]</span></li>
              <li><strong>Coaching reports & progression:</strong> <span class="demo-code">[OWNER_TO_COMPLETE: RETENTION_REPORTS_POLICY]</span></li>
              <li><strong>Technical security logs:</strong> <span class="demo-code">[OWNER_TO_COMPLETE: RETENTION_SECURITY_LOGS_DAYS]</span></li>
            </ul>
          </section>

          <section class="legal-section">
            <h2>{{ i18n.pick('5. Independence from Riot Games', '5. Independencia respecto a Riot Games') }}</h2>
            <p class="demo-muted">
              SiNaMe AI Coach isn't endorsed by Riot Games and doesn't reflect the views or opinions
              of Riot Games or anyone officially involved in producing or managing Riot Games
              properties. Riot Games, and all associated properties are trademarks or registered
              trademarks of Riot Games, Inc.
            </p>
          </section>

          <div class="legal-actions">
            <a routerLink="/terms" class="demo-btn demo-btn--secondary">
              {{ i18n.pick('View Terms of Service (Draft)', 'Ver Condiciones de Servicio (Borrador)') }}
            </a>
            <a routerLink="/demo" class="demo-btn demo-btn--primary">
              {{ i18n.pick('Open Interactive Demo', 'Abrir Demo Interactiva') }}
            </a>
          </div>
        </div>
      </app-bento-card>
    </div>
  `,
  styles: [
    `
      .legal-body {
        display: grid;
        gap: 20px;
      }

      .legal-body h1 {
        font-size: clamp(24px, 3vw, 34px);
      }

      .legal-section {
        display: grid;
        gap: 10px;
      }

      .legal-section h2 {
        font-size: 18px;
        color: #dfd6ff;
      }

      .legal-actions {
        display: flex;
        flex-wrap: wrap;
        gap: 12px;
      }
    `,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class PrivacyPageComponent {
  readonly i18n = inject(DemoLangService);
}
