import { ChangeDetectionStrategy, Component, computed, effect, inject, OnInit, signal, untracked } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { BentoCardComponent } from '../../shared/ui/bento-card/bento-card.component';
import { ScrollableTableDirective } from '../../shared/ui/scrollable-table.directive';
import { I18N_ES } from '../../core/i18n/es';
import { ApiClientService } from '../../core/api/api-client.service';
import { formatRateLimitMessage, formatUnavailableMessage } from '../../core/api/api-error.util';
import { ActivePlayerService, parseRiotId } from '../../core/player/active-player.service';
import { evidencedPriorities } from '../reports/report-detail.component';
import { TokenService } from '../../core/auth/token.service';
import {
  PlayerProfile,
  PlayerMatch,
  CoachingReportSummary,
} from '../../core/api/api-models';

@Component({
  selector: 'app-summary',
  standalone: true,
  imports: [CommonModule, FormsModule, BentoCardComponent, ScrollableTableDirective],
  template: `
    <div class="bento-grid">
      <!-- 1. Hero Card (Full Width): H1 + Search Form (role="search") -->
      <app-bento-card span="full" customId="hero-heading">
        <div class="hero-content">
          <h1 id="hero-heading" class="hero-title">
            {{ i18n.hero.titlePrefix }}
            <span class="highlight-lime">{{ i18n.hero.titleHighlight }}</span>
            {{ i18n.hero.titleSuffix }}
          </h1>

          <form class="hero-search-form" role="search" (ngSubmit)="onSearch()">
            <div class="input-field">
              <label for="riot-id-search" class="input-label">
                {{ i18n.hero.searchLabel }}
              </label>
              <input
                id="riot-id-search"
                type="text"
                name="riotId"
                [(ngModel)]="searchQuery"
                [placeholder]="i18n.hero.searchPlaceholder"
                class="search-input"
                aria-describedby="search-hint"
                required
              />
              <span id="search-hint" class="sr-only">Introduce tu nombre de invocador y lema separados por almohadilla (ej. TenZ#0001).</span>
            </div>

            <div class="input-field region-field">
              <label for="region-select" class="input-label">
                {{ i18n.hero.regionLabel }}
              </label>
              <select
                id="region-select"
                name="region"
                [(ngModel)]="selectedRegion"
                class="region-select"
                [attr.aria-label]="i18n.hero.regionAriaLabel"
              >
                <option value="eu">EU (Europa)</option>
                <option value="na">NA (Norteamérica)</option>
                <option value="ap">AP (Asia-Pacífico)</option>
                <option value="kr">KR (Corea)</option>
                <option value="latam">LATAM (Latinoamérica)</option>
                <option value="br">BR (Brasil)</option>
              </select>
            </div>

            <button type="submit" class="btn-primary hero-btn">
              {{ loading() ? 'ACTUALIZAR BÚSQUEDA' : i18n.hero.searchButton }}
            </button>

            @if (playerProfile()) {
              <button
                type="button"
                class="btn-sync"
                (click)="onSync()"
                [disabled]="syncing()"
                aria-label="Sincronizar partidas recientes desde Riot"
              >
                {{ syncing() ? 'Sincronizando...' : '↻ Sincronizar' }}
              </button>
            }
          </form>

          @if (errorMessage()) {
            <p class="search-error" role="alert" aria-live="polite">
              {{ errorMessage() }}
            </p>
          }
          @if (dataError()) {
            <p class="search-error" role="alert">{{ dataError() }}</p>
          }

          @if (syncMessage()) {
            <p class="sync-status" role="status" aria-live="polite">
              {{ syncMessage() }}
            </p>
          }
        </div>
      </app-bento-card>

      <!-- 2. ACS Medio (Violet #6D3FE0 with white text) -->
      <app-bento-card
        variant="highlight"
        [title]="i18n.bento.acsCard.title"
        [subtitle]="i18n.bento.acsCard.subtitle"
      >
        <div class="metric-display">
          <span class="featured-number">{{ calculatedAcs() !== null ? calculatedAcs() : '—' }}</span>
          @if (calculatedAcs() !== null) {
            <div class="metric-diff" aria-label="Media basada en partidas analizadas">
              <span class="diff-tag">Calculado con partidas disponibles</span>
            </div>
          } @else {
            <div class="metric-diff" aria-label="Sin datos de combate suficientes">
              <span class="diff-tag">{{ i18n.bento.acsCard.noData }}</span>
            </div>
          }
        </div>
      </app-bento-card>

      <!-- 3. Plan de Mejora (Ordered list <ol>) -->
      <app-bento-card
        [title]="i18n.bento.planCard.title"
        [subtitle]="i18n.bento.planCard.subtitle"
      >
        @if (latestPlanItems().length > 0) {
          <ol class="plan-list" aria-label="Pasos de mejora recomendados por el coach">
            @for (item of latestPlanItems(); track item.title) {
              <li class="plan-item">
                <strong>{{ item.title }}:</strong> {{ item.description }}
              </li>
            }
          </ol>
        } @else {
          <p class="empty-plan" role="status">{{ planEmptyMessage() }}</p>
        }
      </app-bento-card>

      <!-- 4. Economía por Ronda (Ambas vistas: Tendencia y Ronda a ronda) -->
      <app-bento-card
        [title]="i18n.bento.economyCard.title"
        [subtitle]="i18n.bento.economyCard.subtitle"
      >
        <div class="economy-container">
          <div class="economy-view-switch" role="tablist" aria-label="Modo de visualización económica">
            <button
              type="button"
              role="tab"
              [attr.aria-selected]="economyMode() === 'trend'"
              id="tab-econ-trend"
              aria-controls="panel-econ-chart"
              class="econ-tab-btn"
              [class.active]="economyMode() === 'trend'"
              (click)="economyMode.set('trend')"
            >
              Tendencia Global
            </button>
            <button
              type="button"
              role="tab"
              [attr.aria-selected]="economyMode() === 'rounds'"
              id="tab-econ-rounds"
              aria-controls="panel-econ-chart"
              class="econ-tab-btn"
              [class.active]="economyMode() === 'rounds'"
              (click)="economyMode.set('rounds')"
            >
              Ronda por Ronda
            </button>
          </div>

          <div id="panel-econ-chart" role="tabpanel" [attr.aria-labelledby]="economyMode() === 'trend' ? 'tab-econ-trend' : 'tab-econ-rounds'">
            @if (economyMode() === 'trend') {
              <p class="chart-text-description" id="econ-trend-desc">
                {{ economyTrendSummary() }}
              </p>
            } @else {
              <p class="chart-text-description" id="econ-rounds-desc">
                {{ economyRoundsSummary() }}
              </p>
            }
          </div>
        </div>
      </app-bento-card>

      <!-- 5. Últimas Partidas (Full Width, Semantic Table with Caption, th scope) -->
      <app-bento-card span="full" [title]="i18n.bento.matchesCard.title">
        <div class="table-responsive-container" appScrollableTable="Historial de las últimas partidas">
          <table aria-describedby="matches-caption">
            <caption id="matches-caption" class="sr-only">{{ i18n.bento.matchesCard.caption }}</caption>
            <thead>
              <tr>
                <th scope="col">{{ i18n.bento.matchesCard.colResult }}</th>
                <th scope="col">{{ i18n.bento.matchesCard.colMap }}</th>
                <th scope="col">{{ i18n.bento.matchesCard.colAgent }}</th>
                <th scope="col">{{ i18n.bento.matchesCard.colScore }}</th>
                <th scope="col">{{ i18n.bento.matchesCard.colKda }}</th>
                <th scope="col">{{ i18n.bento.matchesCard.colAcs }}</th>
              </tr>
            </thead>
            <tbody>
              @if (matches().length > 0) {
                @for (m of matches(); track m.match_id) {
                  <tr>
                    <th scope="row">
                      <span [class.text-victory]="m.result === 'Victory'" [class.text-defeat]="m.result !== 'Victory'">
                        {{ m.result === 'Victory' ? i18n.bento.matchesCard.victory : i18n.bento.matchesCard.defeat }}
                      </span>
                    </th>
                    <td>{{ m.map_name }}</td>
                    <td>{{ m.agent_name }}</td>
                    <td>{{ m.round_score || '—' }}</td>
                    <td>{{ m.kills }} / {{ m.deaths }} / {{ m.assists }}</td>
                    <td>{{ matchAcs(m) ?? '—' }}</td>
                  </tr>
                }
              } @else if (playerProfile()) {
                <tr>
                  <td colspan="6" class="empty-matches-cell">{{ i18n.bento.matchesCard.empty }}</td>
                </tr>
              } @else {
                <tr><td colspan="6" class="empty-matches-cell">Busca un jugador para ver sus partidas.</td></tr>
              }
            </tbody>
          </table>
        </div>
      </app-bento-card>

      <!-- 6. Role Coach (Variant Lime) -->
      <app-bento-card
        variant="lime"
        [title]="i18n.bento.roleCoachCard.title"
        [subtitle]="i18n.bento.roleCoachCard.subtitle"
      >
        <div class="role-coach-content">
          <p class="role-summary">
            {{ roleCoachSummary() }}
          </p>
        </div>
      </app-bento-card>

      <!-- 7. Subida de Marcador (Spans 2 columns, Dashed border, Native button control) -->
      <app-bento-card
        [span]="2"
        [title]="i18n.bento.uploadCard.title"
        [subtitle]="i18n.bento.uploadCard.subtitle"
      >
        <input
          #fileInput
          type="file"
          accept="image/png, image/jpeg, image/webp"
          (change)="onFileSelected($event)"
          class="sr-only"
          id="scoreboard-file-upload"
          aria-label="Seleccionar captura de pantalla del marcador"
          tabindex="-1"
        />
        <button
          type="button"
          class="upload-zone-btn"
          (click)="fileInput.click()"
          aria-label="Abrir selector para subir captura de pantalla del marcador"
        >
          <div class="upload-prompt" aria-hidden="true">
            <span class="upload-icon">📷</span>
            <span class="upload-text">{{ i18n.bento.uploadCard.subtitle }}</span>
            <span class="upload-subtext">{{ i18n.bento.uploadCard.formats }}</span>
          </div>
          @if (uploadedFileName()) {
            <p class="upload-status" role="status" aria-live="polite">
              Archivo seleccionado: <strong>{{ uploadedFileName() }}</strong>
            </p>
          }
        </button>
      </app-bento-card>
    </div>
  `,
  styles: [`
    .bento-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(min(100%, 300px), 1fr));
      gap: var(--main-gap);
    }

    /* 1. Hero Content */
    .hero-content {
      display: flex;
      flex-direction: column;
      gap: 20px;
    }

    .hero-title {
      font-size: clamp(32px, 5vw, var(--font-size-h1));
      color: var(--color-text-primary);
    }

    .highlight-lime {
      color: var(--color-action-primary);
    }

    .hero-search-form {
      display: flex;
      flex-wrap: wrap;
      align-items: flex-end;
      gap: 12px;
    }

    .input-field {
      flex: 1;
      min-width: 280px;
      display: flex;
      flex-direction: column;
      gap: 6px;
    }

    .region-field {
      flex: 0 1 180px;
      min-width: 140px;
    }

    .input-label {
      font-size: 13px;
      font-weight: 600;
      color: var(--color-text-secondary);
    }

    .search-input,
    .region-select {
      background-color: var(--color-bg-page);
      border: 1px solid var(--color-border-input);
      border-radius: var(--radius-control);
      padding: 0 16px;
      color: var(--color-text-primary);
      min-height: var(--min-touch-target);
      transition: border-color var(--transition-fast);
      font-family: inherit;
      font-size: 14px;
    }

    .region-select {
      cursor: pointer;
    }

    .search-input:focus-visible,
    .region-select:focus-visible {
      border-color: var(--color-focus);
      outline: 2px solid var(--color-focus);
      outline-offset: 2px;
    }

    .hero-btn {
      min-width: 130px;
    }

    .btn-sync {
      background: transparent;
      border: 1px solid var(--color-border);
      color: var(--color-text);
      font-family: var(--font-body);
      font-size: 14px;
      font-weight: 600;
      padding: 0 16px;
      border-radius: var(--radius-sm);
      min-height: var(--min-touch-target);
      cursor: pointer;
      transition: border-color var(--transition-fast), color var(--transition-fast);
    }

    .btn-sync:hover {
      border-color: var(--color-primary);
      color: var(--color-primary);
    }

    .btn-sync:focus-visible {
      outline: 3px solid var(--color-focus);
      outline-offset: 3px;
    }

    .search-error {
      color: var(--color-status-defeat);
      font-size: 13px;
    }

    .sync-status {
      color: var(--color-win);
      font-size: 13px;
    }

    /* 2. Metric Display */
    .metric-display {
      display: flex;
      flex-direction: column;
      gap: 8px;
    }

    .featured-number {
      font-family: var(--font-family-display);
      font-size: var(--font-size-featured);
      font-weight: 700;
      line-height: 1;
      color: var(--color-card-highlight-text);
    }

    .diff-tag.positive {
      font-size: 13px;
      font-weight: 600;
      color: #D1BFFF;
    }

    /* 3. Plan List */
    .plan-list {
      padding-left: 20px;
      display: flex;
      flex-direction: column;
      gap: 10px;
    }

    .plan-item {
      font-size: 14px;
      color: var(--color-text-primary);
      line-height: 1.4;
    }

    /* 4. Economy Container */
    .economy-container {
      display: flex;
      flex-direction: column;
      gap: 12px;
    }

    .economy-view-switch {
      display: flex;
      gap: 8px;
      border-bottom: 1px solid var(--color-border);
      padding-bottom: 6px;
    }

    .econ-tab-btn {
      background: transparent;
      border: none;
      color: var(--color-text-secondary);
      font-size: 13px;
      font-weight: 600;
      padding: 4px 10px;
      border-radius: var(--radius-xs);
      cursor: pointer;
      min-height: 36px;
      transition: color var(--transition-fast), background-color var(--transition-fast);
    }

    .econ-tab-btn.active {
      color: var(--color-bg-page);
      background-color: var(--color-action-primary);
    }

    .econ-tab-btn:focus-visible {
      outline: 3px solid var(--color-focus);
      outline-offset: 3px;
    }

    .economy-chart-svg {
      width: 100%;
      height: 70px;
      overflow: visible;
    }

    .chart-text-description {
      font-size: 13px;
      color: var(--color-text-secondary);
      line-height: 1.4;
    }

    /* 5. Matches Table Results */
    .text-victory {
      color: var(--color-status-victory);
      font-weight: 700;
    }

    .text-defeat {
      color: var(--color-status-defeat);
      font-weight: 700;
    }

    /* 6. Role Coach Content */
    .role-coach-content {
      font-size: 14px;
      color: var(--color-action-text);
      line-height: 1.5;
    }

    /* 7. Upload Zone Native Button */
    .upload-zone-btn {
      width: 100%;
      background: transparent;
      border: 2px dashed var(--color-border-upload);
      border-radius: var(--radius-control);
      padding: 24px 16px;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      gap: 10px;
      cursor: pointer;
      min-height: 120px;
      transition: border-color var(--transition-fast), background-color var(--transition-fast);
      color: inherit;
    }

    .upload-zone-btn:hover {
      border-color: var(--color-action-primary);
      background-color: rgba(198, 255, 61, 0.03);
    }

    .upload-zone-btn:focus-visible {
      outline: 3px solid var(--color-focus);
      outline-offset: 3px;
      border-color: var(--color-action-primary);
    }

    .upload-prompt {
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 6px;
    }

    .upload-icon {
      font-size: 28px;
    }

    .upload-text {
      font-size: 14px;
      font-weight: 600;
      color: var(--color-text);
      text-align: center;
    }

    .upload-subtext {
      font-size: 12px;
      color: var(--color-text-secondary);
    }

    .upload-status {
      font-size: 13px;
      color: var(--color-action-primary);
    }
  `],
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class SummaryComponent implements OnInit {
  private matchRequestVersion = 0;
  readonly i18n = I18N_ES;
  private readonly api = inject(ApiClientService);
  private readonly activePlayer = inject(ActivePlayerService);
  private readonly token = inject(TokenService);
  private observedVersion = this.activePlayer.version();
  private observedToken = this.token.currentToken();

  constructor() {
    effect(() => {
      const version = this.activePlayer.version();
      const token = this.token.currentToken();
      if (version === this.observedVersion && token === this.observedToken) return;
      this.observedVersion = version;
      this.observedToken = token;
      untracked(() => {
        this.latestReport.set(null);
        this.latestPlanItems.set([]);
        this.playerProfile.set(null);
        this.matches.set([]);
      });
    });
  }

  searchQuery = '';
  selectedRegion = 'eu';
  readonly dataError = signal<string | null>(null);
  readonly planEmptyMessage = computed(() =>
    this.latestReport()
      ? 'El último informe no contiene prioridades con evidencia suficiente para mostrar un plan.'
      : this.playerProfile()
        ? 'Aún no hay informe de coaching para este jugador. Genera uno en Informes.'
        : 'Busca un jugador para ver su plan de mejora.'
  );

  ngOnInit(): void {
    const active = this.activePlayer.player();
    if (active) {
      this.searchQuery = active.gameName + '#' + active.tagLine;
      this.selectedRegion = active.region;
      this.onSearch();
    }
  }
  readonly loading = signal(false);
  readonly syncing = signal(false);
  readonly errorMessage = signal<string | null>(null);
  readonly syncMessage = signal<string | null>(null);

  readonly playerProfile = signal<PlayerProfile | null>(null);
  readonly matches = signal<PlayerMatch[]>([]);
  readonly uploadedFileName = signal<string | null>(null);
  readonly economyMode = signal<'trend' | 'rounds'>('trend');
  readonly latestPlanItems = signal<{ title: string; description: string }[]>([]);
  readonly latestReport = signal<CoachingReportSummary | null>(null);

  matchAcs(match: PlayerMatch): number | null {
    if (match.provider === 'vision' && typeof match.provider_score === 'number' && match.provider_score >= 0) {
      return Math.round(match.provider_score);
    }
    const score = match.score;
    const roundScore = match.round_score?.match(/^(\d+)\s*-\s*(\d+)$/);
    if (typeof score !== 'number' || score < 0 || !roundScore) return null;
    const rounds = Number(roundScore[1]) + Number(roundScore[2]);
    return rounds > 0 ? Math.round(score / rounds) : null;
  }

  calculatedAcs(): number | null {
    const acsValues = this.matches()
      .map((match) => this.matchAcs(match))
      .filter((value): value is number => value !== null);
    if (acsValues.length > 0) {
      return Math.round(
        acsValues.reduce((sum, val) => sum + val, 0) / acsValues.length
      );
    }
    return null;
  }

  readonly economyTrendSummary = computed(() => {
    const report = this.latestReport();
    if (report) {
      const priority = evidencedPriorities({ payload: report.payload ?? {}, evidence: report.evidence })
        .find((item) => item.focus === 'economy');
      if (priority) return `Diagnóstico del informe: ${priority.conclusion}. Evidencia: ${priority.evidence[0]}`;
    }
    return 'Sin telemetría económica suficiente. Sincroniza partidas o genera un informe táctico para analizar la disciplina de compra.';
  });

  readonly economyRoundsSummary = computed(() => {
    const m = this.matches();
    if (m.length > 0) {
      const last = m[0];
      return `Última partida registrada en ${last.map_name} con ${last.agent_name} (${last.result}). No hay telemetría económica por ronda disponible aquí.`;
    }
    return 'No hay datos de rondas disponibles para la última partida. Juega una partida o sube un marcador para visualizar la evolución económica.';
  });

  readonly roleCoachSummary = computed(() => {
    const report = this.latestReport();
    if (report) {
      const priority = evidencedPriorities({ payload: report.payload ?? {}, evidence: report.evidence })
        .find((item) => item.focus === 'role');
      if (priority) return `Diagnóstico de rol del informe: ${priority.conclusion}. Evidencia: ${priority.evidence[0]}`;
    }
    const m = this.matches();
    if (m.length > 0) {
      const agentCounts = new Map<string, number>();
      for (const match of m) {
        if (match.agent_name) {
          agentCounts.set(match.agent_name, (agentCounts.get(match.agent_name) || 0) + 1);
        }
      }
      let topAgent = '';
      let topCount = 0;
      for (const [agent, count] of agentCounts.entries()) {
        if (count > topCount) {
          topAgent = agent;
          topCount = count;
        }
      }
      if (topAgent) {
        return `Agente más jugado recientemente: ${topAgent} (${topCount} partida${topCount > 1 ? 's' : ''}).`;
      }
    }
    return 'Sincroniza tus partidas para obtener un análisis personalizado de tu rol y utilidad en cada mapa.';
  });

  onSearch(): void {
    const id = parseRiotId(this.searchQuery);
    if (!id) {
      this.errorMessage.set(this.i18n.hero.errorEmpty);
      return;
    }
    const { gameName, tagLine } = id;
    const region = this.selectedRegion;

    // Switching player: drop everything that belonged to the previous one.
    this.activePlayer.set({ gameName, tagLine, region });
    this.observedVersion = this.activePlayer.version();
    const version = this.activePlayer.version();
    this.playerProfile.set(null);
    this.matches.set([]);
    this.latestReport.set(null);
    this.latestPlanItems.set([]);
    this.errorMessage.set(null);
    this.dataError.set(null);
    this.syncMessage.set(null);
    this.loading.set(true);

    this.api.getPlayer(gameName, tagLine, region).subscribe({
      next: (profile: PlayerProfile) => {
        if (!this.activePlayer.isCurrent(gameName, tagLine, region, version)) return;
        this.playerProfile.set(profile);
        this.loadRecentMatches(gameName, tagLine, region, version);
        this.loadCoachingReport(gameName, tagLine, region, version);
      },
      error: (err: { status?: number }) => {
        if (!this.activePlayer.isCurrent(gameName, tagLine, region, version)) return;
        this.loading.set(false);
        if (err?.status === 429) {
          this.errorMessage.set(formatRateLimitMessage(err));
          return;
        }
        if (err?.status === 503) {
          this.errorMessage.set(formatUnavailableMessage('El proveedor de perfiles'));
          return;
        }
        this.activePlayer.clear();
        this.errorMessage.set(this.i18n.status.notFound);
      },
    });
  }

  onSync(): void {
    const profile = this.playerProfile();
    if (!profile) return;

    const active = this.activePlayer.player();
    if (!active) return;
    const version = this.activePlayer.version();
    ++this.matchRequestVersion;
    this.syncing.set(true);
    this.syncMessage.set(null);
    const { gameName, tagLine, region: effectiveRegion } = active;
    this.api.syncPlayer(gameName, tagLine, effectiveRegion).subscribe({
      next: () => {
        if (!this.activePlayer.isCurrent(gameName, tagLine, effectiveRegion, version)) return;
        this.syncing.set(false);
        this.syncMessage.set('Sincronización completada exitosamente.');
        this.loadRecentMatches(gameName, tagLine, effectiveRegion, version);
      },
      error: (err: { error?: { detail?: string } }) => {
        if (!this.activePlayer.isCurrent(gameName, tagLine, effectiveRegion, version)) return;
        this.syncing.set(false);
        this.syncMessage.set(err?.error?.detail || 'Error al sincronizar partidas.');
      },
    });
  }

  private loadRecentMatches(gameName: string, tagLine: string, region: string, version: number): void {
    const requestVersion = ++this.matchRequestVersion;
    this.api.getPlayerMatches(gameName, tagLine, 5, region).subscribe({
      next: (res: { matches: PlayerMatch[]; count: number }) => {
        if (requestVersion !== this.matchRequestVersion ||
            !this.activePlayer.isCurrent(gameName, tagLine, region, version)) return;
        this.matches.set(res.matches || []);
        this.loading.set(false);
      },
      error: (err: { status?: number }) => {
        if (requestVersion !== this.matchRequestVersion ||
            !this.activePlayer.isCurrent(gameName, tagLine, region, version)) return;
        this.loading.set(false);
        if (err?.status === 429) {
          this.dataError.set(formatRateLimitMessage(err));
          return;
        }
        if (err?.status === 503) {
          this.dataError.set(
            formatUnavailableMessage('El servicio de partidas') + ' No se muestran datos de ejemplo.'
          );
          return;
        }
        this.dataError.set(
          'No se pudieron cargar las partidas recientes. No se muestran datos de ejemplo.'
        );
      },
    });
  }

  private loadCoachingReport(gameName: string, tagLine: string, region: string, version: number): void {
    const token = this.token.getToken();
    this.api.getCoachingReports(gameName, tagLine, 1, region).subscribe({
      next: (res: { reports: CoachingReportSummary[]; count: number }) => {
        if (token !== this.token.getToken() || !this.activePlayer.isCurrent(gameName, tagLine, region, version)) return;
        if (res.reports && res.reports.length > 0) {
          const report = res.reports[0];
          this.latestReport.set(report);
          const priorities = evidencedPriorities({ payload: report.payload ?? {}, evidence: report.evidence });
          this.latestPlanItems.set(priorities.map((item) => ({
            title: item.conclusion,
            description: `Evidencia: ${item.evidence.join('; ')}${item.exercise ? `. Ejercicio: ${item.exercise}` : ''}`,
          })));
        }
      },
      error: () => {
        if (token === this.token.getToken() && this.activePlayer.isCurrent(gameName, tagLine, region, version)) {
          this.dataError.set('No se pudo cargar el último informe.');
        }
      },
    });
  }

  onFileSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    if (input.files && input.files.length > 0) {
      const file = input.files[0];
      this.uploadedFileName.set(file.name);
    }
  }
}
