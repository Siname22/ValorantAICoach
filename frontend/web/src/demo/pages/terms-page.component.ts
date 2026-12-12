import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { RouterLink } from '@angular/router';
import { BentoCardComponent } from '../../app/shared/ui/bento-card/bento-card.component';
import { DemoLangService } from '../demo-lang.service';

@Component({
  selector: 'app-terms-page',
  standalone: true,
  imports: [RouterLink, BentoCardComponent],
  template: `
    <div class="demo-page" data-testid="terms-page">
      <div class="demo-callout demo-callout--warning" data-testid="terms-draft-banner">
        <span class="demo-badge demo-badge--amber">
          {{ i18n.pick('DRAFT PENDING LEGAL REVIEW — NOT FINAL', 'BORRADOR PENDIENTE DE REVISIÓN JURÍDICA — NO DEFINITIVO') }}
        </span>
        <p>
          {{
            i18n.pick(
              'Adapted from VAC-RIOT-002 Terms of Service Draft V2. Definitive publication remains blocked until all [OWNER_TO_COMPLETE: ...] placeholders are resolved and legally reviewed.',
              'Adaptado del borrador VAC-RIOT-002 V2. La publicación definitiva queda bloqueada hasta completar los marcadores [OWNER_TO_COMPLETE: ...] y validar el texto jurídicamente.'
            )
          }}
        </p>
      </div>

      <div class="demo-page-header">
        <span class="demo-eyebrow">
          {{ i18n.pick('Terms of Service (Draft V2 · Static Demo & Future Product)', 'Condiciones de Servicio (Borrador V2 · Demo Estática y Producto Futuro)') }}
        </span>
        <h1>{{ i18n.pick('Terms of Service — Draft', 'Condiciones de Servicio — Borrador') }}</h1>
        <p class="demo-muted">
          {{ i18n.pick('Last updated: [OWNER_TO_COMPLETE: EFFECTIVE_DATE]', 'Última actualización: [OWNER_TO_COMPLETE: EFFECTIVE_DATE]') }}
        </p>
      </div>

      <app-bento-card>
        <div class="legal-body">

          <section class="legal-section">
            <h2>{{ i18n.pick('1. Provider Identification (Pending Owner Completion)', '1. Identidad del Prestador (Pendiente de Completar)') }}</h2>
            <ul class="demo-list">
              <li><strong>PUBLIC_PRODUCT_NAME:</strong> SiNaMe AI Coach <span class="demo-code">[OWNER_TO_COMPLETE: PUBLIC_PRODUCT_NAME]</span></li>
              <li><strong>PUBLIC_DOMAIN:</strong> <span class="demo-code">[OWNER_TO_COMPLETE: PUBLIC_DOMAIN]</span></li>
              <li><strong>LEGAL_ENTITY_OR_OWNER_NAME:</strong> <span class="demo-code">[OWNER_TO_COMPLETE: LEGAL_ENTITY_OR_OWNER_NAME]</span></li>
              <li><strong>POSTAL_ADDRESS_AND_COUNTRY:</strong> <span class="demo-code">[OWNER_TO_COMPLETE: POSTAL_ADDRESS_AND_COUNTRY]</span></li>
              <li><strong>CONTACT_EMAIL:</strong> <span class="demo-code">[OWNER_TO_COMPLETE: CONTACT_EMAIL]</span></li>
              <li><strong>GOVERNING_LAW_AND_COURTS:</strong> <span class="demo-code">[OWNER_TO_COMPLETE: GOVERNING_LAW_AND_COURTS]</span></li>
              <li><strong>TAX_ID_IF_COMMERCIAL (if paid plans exist in future):</strong> <span class="demo-code">[OWNER_TO_COMPLETE: TAX_ID_IF_COMMERCIAL]</span></li>
            </ul>
          </section>

          <section class="legal-section">
            <h2>{{ i18n.pick('2. Scope: Static Demo vs. Future Live Service', '2. Alcance: Demo Estática frente a Servicio Real Futuro') }}</h2>
            <p class="demo-muted">
              {{
                i18n.pick(
                  'This static presentation (DEMO-02) provides read-only inspection of precomputed synthetic fixtures with zero user accounts, zero live Riot API calls, and zero external providers. Live account linking via Riot Sign On (RSO) and personal match retrieval apply only after Riot Developer Portal approval and final legal publication.',
                  'Esta presentación estática (DEMO-02) ofrece inspección en solo lectura con fixtures sintéticos precomputados, sin cuentas de usuario, sin llamadas a Riot API y sin proveedores externos. La vinculación real vía RSO y consulta de partidas solo operarán tras la aprobación de Riot y la publicación legal definitiva.'
                )
              }}
            </p>
          </section>

          <section class="legal-section">
            <h2>{{ i18n.pick('3. Strictly Post-Match Coaching & Telemetry Limits', '3. Coaching Estrictamente Post-Partida y Límites') }}</h2>
            <ul class="demo-list">
              <li>
                <strong>{{ i18n.pick('No real-time assistance:', 'Sin asistencia en tiempo real:') }}</strong>
                {{
                  i18n.pick(
                    'no live overlays, Spike timers, mid-match alerts, or client automation.',
                    'sin overlays en directo, temporizadores de Spike, alertas en partida ni automatización.'
                  )
                }}
              </li>
              <li>
                <strong>{{ i18n.pick('Descriptive heuristics & abstention:', 'Heurísticas descriptivas y abstención:') }}</strong>
                {{
                  i18n.pick(
                    'rules such as aggregate K/D < 0.90 do not prove root causes like aim or positioning. When round telemetry or compatible matches are missing, the system abstains explicitly. No rank or win guarantees are made.',
                    'reglas como K/D < 0,90 no demuestran causas como puntería o posicionamiento. Si falta telemetría o muestra, el sistema se abstiene. No garantiza victorias ni subidas de rango.'
                  )
                }}
              </li>
              <li>
                <strong>{{ i18n.pick('Prohibited uses:', 'Usos prohibidos:') }}</strong>
                {{
                  i18n.pick(
                    'live competitive advantage, opponent scouting, streamer-mode exposure, scraping, rate-limit evasion, betting/gambling, account trading, or boosting.',
                    'ventajas en partida, scouting de rivales, exposición de streamer mode, scraping, elusión de cuotas, apuestas, compraventa o boosting.'
                  )
                }}
              </li>
            </ul>
          </section>

          <section class="legal-section">
            <h2>{{ i18n.pick('4. Pre-Release Free Model & Future Monetization Policy', '4. Modelo Gratuito Pre-Lanzamiento y Política Futura') }}</h2>
            <p class="demo-muted">
              {{
                i18n.pick(
                  'Currently 100% free, ad-free, and with no payment gateway. Any future optional tier is strictly contingent on Riot Developer Portal Approved/Acknowledged status, preserves a functional free tier, and covers only transformative coaching value—never raw Riot data resale.',
                  'Actualmente 100 % gratuito, sin publicidad y sin pasarela de pagos. Cualquier plan futuro opcional queda condicionado al estado Approved/Acknowledged de Riot, mantendrá un nivel gratuito funcional y cubrirá solo valor añadido transformativo (nunca reventa de datos Riot).'
                )
              }}
            </p>
          </section>

          <section class="legal-section">
            <h2>{{ i18n.pick('5. Riot Games Independence Disclaimer', '5. Aviso de Independencia respecto a Riot Games') }}</h2>
            <p class="demo-muted">
              SiNaMe AI Coach isn't endorsed by Riot Games and doesn't reflect the views or opinions
              of Riot Games or anyone officially involved in producing or managing Riot Games
              properties. Riot Games, and all associated properties are trademarks or registered
              trademarks of Riot Games, Inc.
            </p>
          </section>

          <div class="legal-actions">
            <a routerLink="/privacy" class="demo-btn demo-btn--secondary">
              {{ i18n.pick('View Privacy Policy (Draft)', 'Ver Política de Privacidad (Borrador)') }}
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
export class TermsPageComponent {
  readonly i18n = inject(DemoLangService);
}
