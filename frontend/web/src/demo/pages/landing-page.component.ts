import { ChangeDetectionStrategy, Component, computed, inject } from '@angular/core';
import { RouterLink } from '@angular/router';
import { BentoCardComponent } from '../../app/shared/ui/bento-card/bento-card.component';
import { DemoLangService } from '../demo-lang.service';
import { DemoReportViewComponent } from '../demo-report-view.component';
import { DemoScrollableTableDirective } from '../demo-scrollable-table.directive';
import { DemoStateService } from '../demo-state.service';

@Component({
  selector: 'app-landing-page',
  standalone: true,
  imports: [RouterLink, BentoCardComponent, DemoReportViewComponent, DemoScrollableTableDirective],
  template: `
    <div class="demo-page" data-testid="landing-page">
      <!-- 1. Hero -->
      <section class="hero-grid" aria-labelledby="hero-heading">
        <div class="hero-copy">
          <span class="demo-eyebrow">
            {{ i18n.pick('Post-Match Tactical Reflection · Pre-Release Demo', 'Reflexión Táctica Post-Partida · Demo Pre-Lanzamiento') }}
          </span>
          <h1 id="hero-heading" class="hero-title">
            {{
              i18n.pick(
                'Deterministic post-match coaching built for competitive integrity.',
                'Coaching determinista post-partida diseñado para la integridad competitiva.'
              )
            }}
          </h1>
          <p class="demo-lead">
            {{
              i18n.pick(
                'SiNaMe AI Coach helps opted-in players review up to five recent completed Competitive matches after the game ends. Every report outputs at most two evidence-backed priorities with exact match provenance, a practice drill, and explicit abstention whenever data is insufficient.',
                'SiNaMe AI Coach ayuda a jugadores con consentimiento explícito a revisar hasta cinco partidas competitivas completadas tras finalizar el encuentro. Cada informe emite como máximo dos prioridades respaldadas por datos con procedencia exacta por partida, ejercicio práctico y abstención explícita cuando falta información.'
              )
            }}
          </p>

          <div class="hero-actions">
            <a routerLink="/demo" class="demo-btn demo-btn--primary" data-testid="hero-cta-demo">
              {{ i18n.pick('Start Interactive Demo', 'Iniciar Demostración Interactiva') }}
            </a>
            <a routerLink="/demo/informes" class="demo-btn demo-btn--secondary">
              {{ i18n.pick('Inspect Sample v2 Report', 'Ver Informe v2 de Ejemplo') }}
            </a>
          </div>

          <ul class="hero-trust-list" aria-label="Core architectural guarantees">
            <li>
              <span class="demo-badge demo-badge--lime">0 LLM calls</span>
              {{ i18n.pick('in coaching reports (pure deterministic v2 rules)', 'en informes de coaching (reglas deterministas v2)') }}
            </li>
            <li>
              <span class="demo-badge demo-badge--violet">Post-match only</span>
              {{ i18n.pick('zero live overlays, timers, or opponent scouting', 'sin overlays en vivo, temporizadores ni scouting de rivales') }}
            </li>
            <li>
              <span class="demo-badge demo-badge--amber">RSO pending</span>
              {{ i18n.pick('all screens below run on fictional synthetic fixtures', 'todas las pantallas funcionan con fixtures sintéticos ficticios') }}
            </li>
          </ul>
        </div>

        <aside class="hero-preview" [attr.aria-label]="i18n.pick('Synthetic v2 report preview', 'Vista previa del informe sintético v2')">
          <div class="preview-header">
            <span class="demo-badge demo-badge--violet">DemoAgent#DEMO1 · EU</span>
            <span class="demo-badge">schema_version: 2</span>
          </div>
          <div class="demo-kv-grid">
            <div class="demo-kv">
              <span class="demo-kv-label">{{ i18n.pick('Eligible Sample', 'Muestra Elegible') }}</span>
              <span class="demo-kv-value">5 / 5</span>
            </div>
            <div class="demo-kv">
              <span class="demo-kv-label">{{ i18n.pick('Exact Integer K/D', 'K/D Entero Exacto') }}</span>
              <span class="demo-kv-value">43 / 48 (0.8958)</span>
            </div>
            <div class="demo-kv">
              <span class="demo-kv-label">{{ i18n.pick('Active Priority', 'Prioridad Activa') }}</span>
              <span class="demo-kv-value">combat.low_kd</span>
            </div>
            <div class="demo-kv">
              <span class="demo-kv-label">{{ i18n.pick('Economy / Role', 'Economía / Rol') }}</span>
              <span class="demo-kv-value">Abstains</span>
            </div>
          </div>
          <p class="demo-muted">
            {{
              i18n.pick(
                'Snapshot frozen offline from the Python OrchestratorAgent v2 engine using synthetic matches synthetic-match-01..05. Displayed rounded value 0.90 comes from 43/48 = 0.8958 < 0.90 before rounding.',
                'Instantánea congelada offline desde el motor Python OrchestratorAgent v2 con partidas sintéticas synthetic-match-01..05. El valor redondeado 0,90 procede de 43/48 = 0,8958 < 0,90 antes de redondear.'
              )
            }}
          </p>
        </aside>
      </section>

      <!-- 2. Real Capabilities Bento -->
      <section aria-labelledby="capabilities-heading" class="section-block">
        <div class="section-head">
          <h2 id="capabilities-heading">
            {{ i18n.pick('Verified Product Capabilities', 'Capacidades Verificadas del Producto') }}
          </h2>
          <p class="demo-muted">
            {{
              i18n.pick(
                'Every claim below corresponds strictly to the implemented engine and static demonstration boundaries.',
                'Cada capacidad descrita corresponde estrictamente al motor implementado y a los límites reales de esta demostración.'
              )
            }}
          </p>
        </div>

        <div class="demo-bento-grid">
          <app-bento-card
            [title]="i18n.pick('1. Deterministic v2 Rule Engine', '1. Motor de Reglas Determinista v2')"
            [subtitle]="i18n.pick('Zero LLM calls · Reproducible selection', 'Cero llamadas LLM · Selección reproducible')"
            variant="highlight"
          >
            <p>
              {{
                i18n.pick(
                  'Selects up to five recent completed Competitive matches while filtering out non-competitive modes, identifiable remakes, 0/0/0 scorelines, invalid timestamps, and duplicates without inspecting wins or K/D during selection.',
                  'Selecciona hasta cinco partidas competitivas completadas recientes filtrando modos no competitivos, remakes identificables, marcadores 0/0/0, fechas inválidas y duplicados sin mirar victorias ni K/D durante el filtrado.'
                )
              }}
            </p>
          </app-bento-card>

          <app-bento-card
            [title]="i18n.pick('2. Evidence-Backed Priority Cap', '2. Límite de Dos Prioridades Respaldadas')"
            [subtitle]="i18n.pick('Exact thresholds · Per-match provenance', 'Umbrales exactos · Procedencia por partida')"
          >
            <p>
              {{
                i18n.pick(
                  'Reports emit at most two priorities. The active combat rule triggers strictly when kills × 10 < deaths × 9 (aggregate K/D < 0.90 prior to display rounding) and links every match ID, agent, map, mode, date, and explicit metric limitation.',
                  'Los informes emiten como máximo dos prioridades. La regla de combate activa se dispara estrictamente cuando bajas × 10 < muertes × 9 (K/D < 0,90 antes del redondeo visual) y adjunta cada partida, agente, mapa, modo, fecha y limitación.'
                )
              }}
            </p>
          </app-bento-card>

          <app-bento-card
            [title]="i18n.pick('3. Training Priorities & Practice Drills', '3. Prioridades y Ejercicios de Entrenamiento')"
            [subtitle]="i18n.pick('Actionable between-match reflection', 'Reflexión práctica entre partidas')"
          >
            <p>
              {{
                i18n.pick(
                  'Each grounded priority pairs a review orientation with a concrete between-match practice drill, avoiding vague advice or unverified claims about aim, positioning, or teammates.',
                  'Cada prioridad respaldada combina una orientación de revisión con un ejercicio concreto entre partidas, evitando consejos genéricos o afirmaciones no verificables sobre puntería o posicionamiento.'
                )
              }}
            </p>
          </app-bento-card>

          <app-bento-card
            [title]="i18n.pick('4. Honest Abstention & Progression', '4. Abstención Honesta y Progresión')"
            [subtitle]="i18n.pick('Never invents scores or trends', 'Nunca inventa puntuaciones ni tendencias')"
            variant="lime"
          >
            <p>
              {{
                i18n.pick(
                  'When matches are missing, deaths equal zero, round economy telemetry is absent, or only one match window exists, the engine explicitly abstains (no_matches_available, insufficient_data, not_evaluable).',
                  'Cuando faltan partidas, las muertes son cero, falta telemetría económica por ronda o solo existe una ventana de análisis, el motor se abstiene explícitamente (no_matches_available, insufficient_data, not_evaluable).'
                )
              }}
            </p>
          </app-bento-card>
        </div>
      </section>

      <!-- 3. How it works -->
      <section aria-labelledby="how-heading" class="section-block">
        <div class="section-head">
          <h2 id="how-heading">
            {{ i18n.pick('How the Post-Match Workflow Operates', 'Cómo Funciona el Flujo Post-Partida') }}
          </h2>
        </div>
        <ol class="steps-grid">
          <li class="step-card">
            <span class="step-num">01</span>
            <h3>{{ i18n.pick('Opt-in Account Ownership (Planned RSO)', 'Titularidad con Opt-in (RSO Previsto)') }}</h3>
            <p>
              {{
                i18n.pick(
                  'In production after Riot approval, players link only their own account via Riot Sign On (OAuth 2.0 / OIDC + PKCE). In this static demo, RSO is shown honestly as pending.',
                  'En producción tras aprobación de Riot, cada jugador vinculará únicamente su propia cuenta vía Riot Sign On (OAuth 2.0 / OIDC + PKCE). En esta demo estática, RSO se muestra honestamente como pendiente.'
                )
              }}
            </p>
          </li>
          <li class="step-card">
            <span class="step-num">02</span>
            <h3>{{ i18n.pick('5-Match Deterministic Selection', 'Selección Determinista de 5 Partidas') }}</h3>
            <p>
              {{
                i18n.pick(
                  'Only completed Competitive matches pass eligibility checks. Non-competitive modes and remakes are excluded before metric aggregation.',
                  'Solo partidas competitivas completadas superan el filtro de elegibilidad. Modos no competitivos y remakes se excluyen antes de agregar métricas.'
                )
              }}
            </p>
          </li>
          <li class="step-card">
            <span class="step-num">03</span>
            <h3>{{ i18n.pick('v2 Report & Between-Match Drill', 'Informe v2 y Ejercicio Entre Partidas') }}</h3>
            <p>
              {{
                i18n.pick(
                  'The rule engine computes exact integer totals, attaches match provenance, limits output to two priorities, and outputs a structured drill.',
                  'El motor calcula sumas enteras exactas, adjunta procedencia por partida, limita la salida a dos prioridades y propone un ejercicio estructurado.'
                )
              }}
            </p>
          </li>
          <li class="step-card">
            <span class="step-num">04</span>
            <h3>{{ i18n.pick('Disjoint Window Progression', 'Progresión en Ventanas Disjuntas') }}</h3>
            <p>
              {{
                i18n.pick(
                  'Prior focus areas are marked resolved only across strictly later, non-overlapping v2 match windows. Single-window samples stay insufficient_data.',
                  'Los focos previos solo se resuelven al comparar ventanas v2 estrictamente posteriores y disjuntas. Con una sola ventana permanece insufficient_data.'
                )
              }}
            </p>
          </li>
        </ol>
      </section>

      <!-- 4. Real Rendered v2 Report Sample + Progression -->
      <section aria-labelledby="sample-report-heading" class="section-block">
        <div class="section-head">
          <h2 id="sample-report-heading">
            {{ i18n.pick('Live Component Preview: Frozen v2 Report & Progression', 'Vista Real del Componente: Informe v2 y Progresión') }}
          </h2>
          <p class="demo-muted">
            {{
              i18n.pick(
                'Rendered directly from the frozen synthetic DemoAgent#DEMO1 fixture (translated view in EN; core Spanish ReportDetailComponent in ES).',
                'Renderizado directamente por el componente real ReportDetailComponent usando el fixture sintético congelado de DemoAgent#DEMO1.'
              )
            }}
          </p>
        </div>

        <div class="demo-bento-grid">
          <app-bento-card
            [title]="i18n.pick('Sample v2 Report (DemoAgent#DEMO1)', 'Ejemplo de Informe v2 (DemoAgent#DEMO1)')"
            [subtitle]="i18n.pick('Exported offline · Zero live API calls', 'Exportado offline · Cero llamadas en vivo')"
          >
            <app-demo-report-view [report]="sampleFixture().report" headingLevel="h3"></app-demo-report-view>
          </app-bento-card>

          <app-bento-card
            [title]="i18n.pick('Conservative Progression & Guardrails', 'Progresión Conservadora y Salvaguardas')"
            [subtitle]="i18n.pick('Disjoint window policy + telemetry limits', 'Política de ventanas disjuntas y límites de telemetría')"
          >
            <div class="progression-preview">
              <div class="demo-kv-grid">
                <div class="demo-kv">
                  <span class="demo-kv-label">{{ i18n.pick('Overall Trend', 'Tendencia Global') }}</span>
                  <span class="demo-kv-value">{{ sampleFixture().progression.overall_trend }}</span>
                </div>
                <div class="demo-kv">
                  <span class="demo-kv-label">{{ i18n.pick('Windows Compared', 'Ventanas Comparadas') }}</span>
                  <span class="demo-kv-value">{{ sampleFixture().progression.total_reports_generated }}</span>
                </div>
              </div>
              <p class="demo-muted">
                {{
                  i18n.pick(
                    'A single synthetic window cannot establish a consolidated trend.',
                    sampleFixture().progression.trajectory_narrative
                  )
                }}
              </p>
              <div class="demo-callout">
                <strong>{{ i18n.pick('What this prevents:', 'Qué evita esta regla:') }}</strong>
                <p class="demo-muted">
                  {{
                    i18n.pick(
                      'No fabricated skill ratings, no fake win-rate promises, and no economy or role grades when round-level telemetry is missing.',
                      'Evita puntuaciones de habilidad inventadas, falsas promesas de rango y notas de economía o rol sin telemetría de rondas.'
                    )
                  }}
                </p>
              </div>
              <div class="preview-cta-row">
                <a routerLink="/demo/progresion" class="demo-btn demo-btn--secondary">
                  {{ i18n.pick('Explore Progression Screen', 'Explorar Pantalla de Progresión') }}
                </a>
                <a routerLink="/demo" class="demo-btn demo-btn--primary">
                  {{ i18n.pick('Open Full 7-Step Demo', 'Abrir Recorrido Completo') }}
                </a>
              </div>
            </div>
          </app-bento-card>
        </div>
      </section>

      <!-- 5. Status Matrix (Available vs Future vs Pending Riot Approval) -->
      <section aria-labelledby="status-heading" class="section-block">
        <div class="section-head">
          <h2 id="status-heading">
            {{ i18n.pick('Honest Feature Status & Roadmap Transparency', 'Estado Real de Funcionalidades y Hoja de Ruta') }}
          </h2>
        </div>

        <div
          class="table-responsive-container"
          [appDemoScrollableTable]="i18n.pick('Product status comparison table', 'Tabla de estado de funcionalidades')"
        >
          <table>
            <caption class="sr-only">
              {{ i18n.pick('Implementation status across static demo, private core product, and pending Riot approvals', 'Estado de implementación entre demo estática, producto privado y autorizaciones pendientes') }}
            </caption>
            <thead>
              <tr>
                <th scope="col">{{ i18n.pick('Capability', 'Capacidad') }}</th>
                <th scope="col">{{ i18n.pick('In This Static Demo (DEMO-02)', 'En Esta Demo Estática (DEMO-02)') }}</th>
                <th scope="col">{{ i18n.pick('In Private Core Product (main)', 'En Producto Principal (main)') }}</th>
                <th scope="col">{{ i18n.pick('Approval / Infra Gate', 'Requisito / Autorización') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td><strong>{{ i18n.pick('Deterministic v2 Engine & Drills', 'Motor Determinista v2 y Ejercicios') }}</strong></td>
                <td><span class="demo-badge demo-badge--lime">{{ i18n.pick('Precomputed JSON fixtures', 'Fixtures JSON precomputados') }}</span></td>
                <td><span class="demo-badge demo-badge--lime">{{ i18n.pick('Implemented & CI verified', 'Implementado y verificado en CI') }}</span></td>
                <td>{{ i18n.pick('Manual real-provider T04 acceptance pending', 'Aceptación manual T04 con proveedor real pendiente') }}</td>
              </tr>
              <tr>
                <td><strong>{{ i18n.pick('Accounts, Isolation & Deletion', 'Cuentas, Aislamiento y Baja') }}</strong></td>
                <td><span class="demo-badge demo-badge--violet">{{ i18n.pick('Ephemeral memory reset only', 'Solo reinicio efímero en memoria') }}</span></td>
                <td><span class="demo-badge demo-badge--lime">{{ i18n.pick('Argon2id, JWT, DELETE /auth/me', 'Argon2id, JWT, DELETE /auth/me') }}</span></td>
                <td>{{ i18n.pick('Public HTTPS hosting & domain pending', 'Alojamiento HTTPS público y dominio pendientes') }}</td>
              </tr>
              <tr>
                <td><strong>{{ i18n.pick('Riot Sign On (RSO) & val-match-v1', 'Riot Sign On (RSO) y val-match-v1') }}</strong></td>
                <td><span class="demo-badge demo-badge--amber">{{ i18n.pick('Informational diagram only', 'Solo diagrama informativo') }}</span></td>
                <td><span class="demo-badge demo-badge--amber">{{ i18n.pick('Not implemented yet', 'No implementado todavía') }}</span></td>
                <td>{{ i18n.pick('Pending Riot Product Registration, Production Key & RSO client', 'Pendiente registro, Production Key y cliente RSO de Riot') }}</td>
              </tr>
              <tr>
                <td><strong>{{ i18n.pick('Separated Educational AI Chat (/coach)', 'Chat IA Educativo Separado (/coach)') }}</strong></td>
                <td><span class="demo-badge">{{ i18n.pick('Excluded (0 external calls)', 'Excluido (0 llamadas externas)') }}</span></td>
                <td><span class="demo-badge demo-badge--violet">{{ i18n.pick('Implemented (strips Riot ID/PUUID)', 'Implementado (sin Riot ID/PUUID)') }}</span></td>
                <td>{{ i18n.pick('Requires Google Gemini Paid Tier + user consent', 'Requiere Google Gemini Paid Tier y consentimiento') }}</td>
              </tr>
              <tr>
                <td><strong>{{ i18n.pick('Domain Verification (/riot.txt) & Legal', 'Verificación (/riot.txt) y Legales') }}</strong></td>
                <td><span class="demo-badge demo-badge--amber">{{ i18n.pick('Draft routes + 404 reserve', 'Rutas borrador + reserva 404') }}</span></td>
                <td><span class="demo-badge">{{ i18n.pick('Pending public surface merge', 'Pendiente de superficie pública') }}</span></td>
                <td>{{ i18n.pick('Lawyer review, owner details & official Riot token', 'Revisión legal, datos titular y token oficial Riot') }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <!-- 6. Responsible Data Handling + Legal + Contact -->
      <section aria-labelledby="data-heading" class="demo-bento-grid">
        <app-bento-card
          [title]="i18n.pick('Responsible Data Handling & Privacy', 'Tratamiento Responsable de Datos y Privacidad')"
          [subtitle]="i18n.pick('Minimization by design · No real user data in DEMO-02', 'Minimización por diseño · Sin datos reales en DEMO-02')"
        >
          <ul class="demo-list">
            <li>
              <strong>{{ i18n.pick('Zero personal data in this demo:', 'Cero datos personales en esta demo:') }}</strong>
              {{
                i18n.pick(
                  'no registration, no analytics trackers, no localStorage/sessionStorage persistence, and zero outbound HTTP requests.',
                  'sin registro, sin rastreadores, sin persistencia en localStorage/sessionStorage y cero peticiones HTTP salientes.'
                )
              }}
            </li>
            <li>
              <strong>{{ i18n.pick('Co-player pseudonymization in core product:', 'Seudonimización de terceros en producto real:') }}</strong>
              {{
                i18n.pick(
                  'other match participants are never exposed as searchable profiles and are pseudonymized on write and read.',
                  'los demás participantes nunca se exponen como perfiles buscables y se seudonimizan al guardar y leer.'
                )
              }}
            </li>
            <li>
              <strong>{{ i18n.pick('Cascading deletion:', 'Borrado en cascada:') }}</strong>
              {{
                i18n.pick(
                  'DELETE /auth/me removes owned reports, links, and orphaned snapshots while preserving shared match records belonging to independent users.',
                  'DELETE /auth/me elimina informes, vínculos e instantáneas huérfanas conservando registros compartidos de otros usuarios.'
                )
              }}
            </li>
          </ul>
          <div class="legal-links-row">
            <a routerLink="/privacy" class="demo-inline-link">
              {{ i18n.pick('Read Privacy Policy (Draft)', 'Leer Política de Privacidad (Borrador)') }}
            </a>
            <a routerLink="/terms" class="demo-inline-link">
              {{ i18n.pick('Read Terms of Service (Draft)', 'Leer Condiciones de Servicio (Borrador)') }}
            </a>
          </div>
        </app-bento-card>

        <app-bento-card
          id="contact"
          [title]="i18n.pick('Contact & Project Ownership (Prepared)', 'Contacto y Titularidad (Preparado)')"
          [subtitle]="i18n.pick('Pre-registration placeholders — not yet published publicly', 'Marcadores previos al registro — aún no publicado')"
        >
          <div class="contact-box">
            <p>
              <strong>{{ i18n.pick('Provisional Public Brand:', 'Marca Pública Provisional:') }}</strong>
              SiNaMe AI Coach
            </p>
            <p>
              <strong>{{ i18n.pick('Target Public Domain:', 'Dominio Público Previsto:') }}</strong>
              <span class="demo-code">[OWNER_TO_COMPLETE: PUBLIC_DOMAIN]</span>
            </p>
            <p>
              <strong>{{ i18n.pick('Support & DevRel Contact:', 'Contacto Soporte y DevRel:') }}</strong>
              <span class="demo-code">[OWNER_TO_COMPLETE: CONTACT_EMAIL]</span>
            </p>
            <p>
              <strong>{{ i18n.pick('Privacy Inquiries:', 'Consultas de Privacidad:') }}</strong>
              <span class="demo-code">[OWNER_TO_COMPLETE: PRIVACY_EMAIL]</span>
            </p>
            <p>
              <strong>{{ i18n.pick('Domain Verification Route:', 'Ruta de Verificación:') }}</strong>
              <span class="demo-code">/riot.txt</span>
              {{
                i18n.pick(
                  '(unprovisioned 404 text/plain until official Riot token is issued)',
                  '(sin aprovisionar, 404 text/plain hasta recibir el token oficial de Riot)'
                )
              }}
            </p>
          </div>
        </app-bento-card>
      </section>
    </div>
  `,
  styles: [
    `
      .hero-grid {
        display: grid;
        grid-template-columns: minmax(0, 1.2fr) minmax(0, 0.9fr);
        gap: 24px;
        align-items: start;
        padding: 28px;
        border-radius: var(--radius-card);
        border: 1px solid var(--demo-border-glow);
        background:
          linear-gradient(145deg, rgba(109, 63, 224, 0.2), rgba(17, 20, 27, 0.96) 58%),
          var(--color-bg-card);
      }

      .hero-copy {
        display: grid;
        gap: 16px;
      }

      .hero-title {
        font-size: clamp(28px, 4.2vw, 46px);
        line-height: 1.1;
      }

      .hero-actions {
        display: flex;
        flex-wrap: wrap;
        gap: 12px;
        padding-top: 4px;
      }

      .hero-trust-list {
        list-style: none;
        padding: 0;
        display: grid;
        gap: 8px;
        font-size: 14px;
        color: var(--color-text-secondary);
      }

      .hero-trust-list li {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        gap: 8px;
      }

      .hero-preview {
        padding: 20px;
        border-radius: var(--radius-control);
        border: 1px solid var(--demo-border-glow);
        background: #10141e;
        display: grid;
        gap: 14px;
      }

      .preview-header {
        display: flex;
        flex-wrap: wrap;
        justify-content: space-between;
        gap: 8px;
      }

      .section-block {
        display: grid;
        grid-template-columns: minmax(0, 1fr);
        gap: 16px;
        min-width: 0;
      }

      .section-block > *,
      .hero-copy,
      .hero-preview {
        min-width: 0;
      }

      .section-head {
        display: grid;
        gap: 6px;
      }

      .section-head h2 {
        font-size: clamp(22px, 2.6vw, 28px);
      }

      .steps-grid {
        list-style: none;
        padding: 0;
        display: grid;
        grid-template-columns: repeat(4, minmax(0, 1fr));
        gap: 14px;
      }

      .step-card {
        padding: 20px;
        border-radius: var(--radius-card);
        border: 1px solid var(--color-border);
        background: var(--color-bg-card);
        display: grid;
        gap: 10px;
        align-content: start;
      }

      .step-num {
        font-family: var(--font-family-display);
        font-size: 24px;
        font-weight: 700;
        color: var(--color-action-primary);
      }

      .step-card h3 {
        font-size: 16px;
      }

      .step-card p {
        font-size: 14px;
        color: var(--color-text-secondary);
      }

      .progression-preview,
      .contact-box {
        display: grid;
        gap: 14px;
      }

      .preview-cta-row,
      .legal-links-row {
        display: flex;
        flex-wrap: wrap;
        gap: 12px;
        padding-top: 8px;
      }

      @media (max-width: 980px) {
        .hero-grid {
          grid-template-columns: minmax(0, 1fr);
        }

        .steps-grid {
          grid-template-columns: repeat(2, minmax(0, 1fr));
        }
      }

      @media (max-width: 600px) {
        .hero-grid {
          padding: 18px;
        }

        .steps-grid {
          grid-template-columns: minmax(0, 1fr);
        }
      }
    `,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class LandingPageComponent {
  readonly i18n = inject(DemoLangService);
  private readonly state = inject(DemoStateService);
  readonly sampleFixture = computed(() => this.state.getSnapshot('a'));
}
