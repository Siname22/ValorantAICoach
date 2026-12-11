import { ChangeDetectionStrategy, Component, effect, inject, signal, untracked } from '@angular/core';
import { CommonModule } from '@angular/common';
import { RouterLink } from '@angular/router';
import { BentoCardComponent } from '../../shared/ui/bento-card/bento-card.component';
import { I18N_ES } from '../../core/i18n/es';
import { ApiClientService } from '../../core/api/api-client.service';
import { formatRateLimitMessage } from '../../core/api/api-error.util';
import { ActivePlayerService } from '../../core/player/active-player.service';
import { TokenService } from '../../core/auth/token.service';
import { timeout } from 'rxjs';
import { ReportDetailComponent } from './report-detail.component';
import {
  CoachingReportDetailResponse,
  CoachingReportSummary,
  PlayerProgressionResponse,
} from '../../core/api/api-models';

/** Normalizes a stored report (flat fields or orchestrator payload) into a list item. */
type ReportLike = Pick<CoachingReportSummary, 'id' | 'summary' | 'strengths' | 'weaknesses' | 'payload'>
  & { created_at?: string | null };

export function toReportSummary(rep: ReportLike): CoachingReportSummary {
  const payload = rep.payload || {};
  const join = (v: unknown): string => (Array.isArray(v) ? v.filter((item): item is string => typeof item === 'string').join('. ') : typeof v === 'string' ? v : '');
  const summary = [rep.summary, payload['executive_summary'], payload['summary']]
    .find((value): value is string => typeof value === 'string' && !!value.trim());
  return {
    id: rep.id,
    created_at: rep.created_at ?? undefined,
    summary: summary || 'Informe sin resumen disponible',
    strengths: rep.strengths || join(payload['key_strengths'] ?? payload['strengths']),
    weaknesses: rep.weaknesses || join(payload['critical_flaws'] ?? payload['weaknesses']),
  };
}

@Component({
  selector: 'app-reports',
  standalone: true,
  imports: [CommonModule, RouterLink, BentoCardComponent, ReportDetailComponent],
  template: `
    <div class="reports-page">
      <app-bento-card span="full" customId="reports-heading">
        <div class="reports-header">
          <div>
            <h1 id="reports-heading" class="page-title">{{ i18n.nav.reports }}</h1>
            <p class="page-subtitle">
              Informe de partidas competitivas con métricas verificables y límites explícitos.
            </p>
            @if (player(); as p) {
              <p class="active-player" data-testid="active-player">
                Jugador: <strong>{{ p.gameName }}#{{ p.tagLine }}</strong> · Región {{ p.region | uppercase }}
              </p>
            }
          </div>

          <div class="generate-control">
            <button
              type="button"
              class="btn-primary"
              (click)="onGenerateReport()"
              [disabled]="generating() || !player()"
            >
              {{ generating() ? 'Generando informe...' : '⚡ Generar Nuevo Informe' }}
            </button>
          </div>
        </div>

        @if (statusMessage()) {
          <p class="status-msg" role="status" aria-live="polite">
            {{ statusMessage() }}
          </p>
        }
      </app-bento-card>

      <app-bento-card span="full" title="Conclusiones y plan" subtitle="Contenido del informe guardado">
        @if (loadingDetail()) {
          <p role="status" data-testid="detail-loading">Cargando informe...</p>
        } @else if (detailError()) {
          <div role="alert" data-testid="detail-error">
            <p>{{ detailError() }}</p>
            <button type="button" class="btn-primary" (click)="retryDetail()">Reintentar</button>
          </div>
        } @else if (selectedReport()) {
          <app-report-detail [report]="selectedReport()!" />
        } @else {
          <p data-testid="detail-empty">Selecciona un informe del historial o genera uno nuevo.</p>
        }
      </app-bento-card>

      <!-- Progression Overview -->
      @if (progression()) {
        <app-bento-card span="full" title="Progresión Táctica Histórica" subtitle="Evolución en el tiempo">
          <div class="progression-container">
            <p><strong>Jugador:</strong> {{ progression()?.game_name }}#{{ progression()?.tag_line }}</p>
            <p><strong>Tendencia global:</strong> {{ progression()?.trajectory_narrative || progression()?.overall_trend || 'Sin datos de tendencia suficientes.' }}</p>
          </div>
        </app-bento-card>
      }

      <!-- Reports History -->
      <app-bento-card span="full" title="Historial de Informes Generados" subtitle="Consultas anteriores">
        @if (!player()) {
          <p class="empty-reports" role="status" data-testid="no-player">
            Aún no has seleccionado un jugador.
            <a routerLink="/resumen">Busca un Riot ID en Resumen</a> para ver sus informes.
          </p>
        } @else if (loadingHistory()) {
          <p class="empty-reports" role="status" data-testid="loading">Cargando historial de informes...</p>
        } @else if (historyError()) {
          <div class="empty-reports" role="alert" data-testid="history-error">
            <p>{{ historyError() }}</p>
            <button type="button" class="btn-primary" (click)="loadHistory()">Reintentar</button>
          </div>
        } @else {
        <ul class="reports-list" role="list">
          @for (r of reports(); track r.id) {
            <li class="report-item">
              <div class="report-info">
                <span class="report-date">{{ r.created_at | date:'dd/MM/yyyy HH:mm' }}</span>
                <h2 class="report-summary-title">Informe guardado</h2>
                <button type="button" class="btn-primary" (click)="openReport(r.id)">Abrir informe</button>
              </div>
            </li>
          } @empty {
            <li class="empty-reports" data-testid="empty-history">
              No hay informes guardados para este jugador y región. Los informes antiguos sin región no aparecen aquí.
            </li>
          }
        </ul>
        }
      </app-bento-card>
    </div>
  `,
  styles: [`
    .reports-page {
      display: flex;
      flex-direction: column;
      gap: var(--main-gap);
    }
    .active-player { font-size: 14px; margin-top: 4px; }
    .reports-header {
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 16px;
    }
    .page-title {
      font-size: var(--font-size-h1);
      margin-bottom: 8px;
    }
    .page-subtitle {
      color: var(--color-text-secondary);
      font-size: 14px;
    }
    .status-msg {
      margin-top: 12px;
      color: var(--color-primary);
      font-size: 14px;
      font-weight: 500;
    }
    .agents-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
      gap: var(--main-gap);
    }
    .agent-desc {
      font-size: 14px;
      color: var(--color-text-secondary);
      line-height: 1.5;
      margin-bottom: 16px;
    }
    .agent-stat {
      display: flex;
      flex-direction: column;
      gap: 4px;
      border-top: 1px solid var(--color-border);
      padding-top: 12px;
    }
    .stat-num {
      font-family: var(--font-heading);
      font-size: 28px;
      font-weight: 700;
      color: var(--color-primary);
    }
    .stat-label {
      font-size: 12px;
      color: var(--color-text-secondary);
    }
    .progression-container {
      display: flex;
      flex-direction: column;
      gap: 8px;
      font-size: 15px;
    }
    .reports-list {
      list-style: none;
      padding: 0;
      margin: 0;
      display: flex;
      flex-direction: column;
      gap: 16px;
    }
    .report-item {
      background-color: var(--color-bg-page);
      border: 1px solid var(--color-border);
      border-radius: var(--radius-sm);
      padding: 18px 20px;
    }
    .report-info {
      display: flex;
      flex-direction: column;
      gap: 8px;
    }
    .report-date {
      font-size: 12px;
      color: var(--color-text-secondary);
    }
    .report-summary-title {
      font-size: 16px;
      font-weight: 600;
      color: var(--color-text);
      margin: 0;
    }
    .report-points {
      display: flex;
      flex-direction: column;
      gap: 6px;
      margin-top: 6px;
      font-size: 13px;
    }
    .tag-strength {
      color: var(--color-win);
    }
    .tag-weakness {
      color: var(--color-loss);
    }
    .empty-reports {
      color: var(--color-text-secondary);
      padding: 24px 0;
      text-align: center;
      font-size: 14px;
    }
  `],
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ReportsComponent {
  private readonly api = inject(ApiClientService);
  private readonly activePlayer = inject(ActivePlayerService);
  private readonly token = inject(TokenService);
  private historyRequestVersion = 0;
  private progressionRequestVersion = 0;
  private detailRequestVersion = 0;
  readonly i18n = I18N_ES;

  readonly player = this.activePlayer.player;
  readonly generating = signal(false);
  readonly statusMessage = signal('');
  readonly reports = signal<CoachingReportSummary[]>([]);
  readonly loadingHistory = signal(false);
  readonly historyError = signal<string | null>(null);
  readonly progression = signal<PlayerProgressionResponse | null>(null);
  readonly selectedReport = signal<CoachingReportDetailResponse | null>(null);
  readonly selectedReportId = signal<string | null>(null);
  readonly loadingDetail = signal(false);
  readonly detailError = signal<string | null>(null);

  constructor() {
    effect(() => {
      this.activePlayer.version();
      this.token.currentToken();
      untracked(() => this.loadHistory());
    });
  }

  loadHistory(): void {
    const requestVersion = ++this.historyRequestVersion;
    const p = this.activePlayer.player();
    const version = this.activePlayer.version();
    const token = this.token.getToken();
    this.reports.set([]);
    this.progression.set(null);
    this.historyError.set(null);
    this.statusMessage.set('');
    this.generating.set(false);
    ++this.detailRequestVersion;
    this.selectedReport.set(null);
    this.selectedReportId.set(null);
    this.detailError.set(null);
    this.loadingDetail.set(false);
    this.loadingHistory.set(false);
    if (!p) return;

    this.loadingHistory.set(true);
    this.api.getCoachingReports(p.gameName, p.tagLine, 20, p.region).subscribe({
      next: (res: { reports: CoachingReportSummary[]; count: number }) => {
        if (requestVersion !== this.historyRequestVersion || token !== this.token.getToken() ||
            !this.activePlayer.isCurrent(p.gameName, p.tagLine, p.region, version)) return;
        this.reports.set((res.reports || []).map(toReportSummary));
        this.loadingHistory.set(false);
        this.loadProgression(version);
        if (this.reports().length) this.openReport(this.reports()[0].id);
      },
      error: (err: { status?: number }) => {
        if (requestVersion !== this.historyRequestVersion || token !== this.token.getToken() ||
            !this.activePlayer.isCurrent(p.gameName, p.tagLine, p.region, version)) return;
        this.loadingHistory.set(false);
        if (err?.status === 429) {
          this.historyError.set(
            formatRateLimitMessage(err, 'Espera unos segundos antes de recargar el historial.')
          );
          return;
        }
        if (err?.status === 503) {
          this.historyError.set(
            'El servicio de informes no está disponible temporalmente (503). No se muestran informes de ejemplo.'
          );
          return;
        }
        this.historyError.set(
          'No se pudo cargar el historial de informes de ' +
            p.gameName + '#' + p.tagLine + '. No se muestran informes de ejemplo.'
        );
      },
    });
  }

  openReport(reportId: string): void {
    const p = this.activePlayer.player();
    if (!p) return;
    const requestVersion = ++this.detailRequestVersion;
    const version = this.activePlayer.version();
    const token = this.token.getToken();
    this.selectedReportId.set(reportId);
    this.selectedReport.set(null);
    this.detailError.set(null);
    this.loadingDetail.set(true);
    this.api.getCoachingReport(p.gameName, p.tagLine, reportId, p.region).pipe(timeout(15_000)).subscribe({
      next: (report) => {
        if (requestVersion !== this.detailRequestVersion || token !== this.token.getToken() ||
            !this.activePlayer.isCurrent(p.gameName, p.tagLine, p.region, version)) return;
        this.loadingDetail.set(false);
        this.selectedReport.set(report?.id === reportId ? report : null);
        if (!this.selectedReport()) this.detailError.set('El servidor no devolvió el informe solicitado.');
      },
      error: () => {
        if (requestVersion !== this.detailRequestVersion || token !== this.token.getToken() ||
            !this.activePlayer.isCurrent(p.gameName, p.tagLine, p.region, version)) return;
        this.loadingDetail.set(false);
        this.detailError.set('No se pudo recuperar el informe para este jugador y región.');
      },
    });
  }

  retryDetail(): void {
    const id = this.selectedReportId();
    if (id) this.openReport(id);
  }

  loadProgression(version = this.activePlayer.version()): void {
    const requestVersion = ++this.progressionRequestVersion;
    const p = this.activePlayer.player();
    if (!p) return;
    const token = this.token.getToken();
    this.api.getPlayerProgression(p.gameName, p.tagLine, p.region).subscribe({
      next: (prog: PlayerProgressionResponse) => {
        if (requestVersion === this.progressionRequestVersion && token === this.token.getToken() &&
            this.activePlayer.isCurrent(p.gameName, p.tagLine, p.region, version)) this.progression.set(prog);
      },
      error: () => {
        // Progression is optional; absence is shown as "no data".
      },
    });
  }

  onGenerateReport(): void {
    const p = this.activePlayer.player();
    if (!p) return;
    const version = this.activePlayer.version();
    const token = this.token.getToken();
    const selectionAtStart = this.detailRequestVersion;
    this.generating.set(true);
    this.statusMessage.set('Iniciando orquestación de agentes especializados...');

    this.api.generateCoachingReport(p.gameName, p.tagLine, 5, p.region).subscribe({
      next: (detail: CoachingReportDetailResponse) => {
        if (token !== this.token.getToken() || !this.activePlayer.isCurrent(p.gameName, p.tagLine, p.region, version)) return;
        this.generating.set(false);
        if (detail && detail.id && detail.payload) {
          const autoSelect = selectionAtStart === this.detailRequestVersion;
          const selectedVersion = autoSelect ? ++this.detailRequestVersion : null;
          if (autoSelect) {
            this.selectedReportId.set(detail.id);
            this.selectedReport.set(detail);
            this.detailError.set(null);
            this.loadingDetail.set(true);
          }
          const readbackFailed = () => {
            if (token !== this.token.getToken() || !this.activePlayer.isCurrent(p.gameName, p.tagLine, p.region, version)) return;
            if (autoSelect && selectedVersion === this.detailRequestVersion) {
              this.selectedReport.set(detail);
              this.loadingDetail.set(false);
            }
            this.statusMessage.set('Informe generado, pero no se pudo confirmar que esté guardado.');
          };
          this.api.getCoachingReport(p.gameName, p.tagLine, detail.id, p.region)
            .pipe(timeout(15_000)).subscribe({
              next: (saved) => {
                if (token !== this.token.getToken() || !this.activePlayer.isCurrent(p.gameName, p.tagLine, p.region, version)) return;
                if (saved?.id !== detail.id) { readbackFailed(); return; }
                ++this.historyRequestVersion;
                const item = toReportSummary(saved);
                this.reports.update((list) => [item, ...list.filter((r) => r.id !== item.id)]);
                if (autoSelect && selectedVersion === this.detailRequestVersion) {
                  this.selectedReport.set(saved);
                  this.loadingDetail.set(false);
                }
                this.statusMessage.set('¡Informe de coaching generado con éxito!');
                this.loadProgression(version);
              },
              error: readbackFailed,
            });
        } else {
          this.statusMessage.set('El servidor no devolvió un informe. No hay datos suficientes todavía.');
        }
      },
      error: (err: { status?: number; error?: { detail?: string } }) => {
        if (token !== this.token.getToken() || !this.activePlayer.isCurrent(p.gameName, p.tagLine, p.region, version)) return;
        this.generating.set(false);
        if (err?.status === 429) {
          this.statusMessage.set(
            formatRateLimitMessage(err, 'Espera unos segundos antes de generar otro informe.')
          );
          return;
        }
        if (err?.status === 503) {
          this.statusMessage.set(
            err?.error?.detail ||
              'Servicio temporalmente no disponible (503). Inténtalo más tarde.'
          );
          return;
        }
        this.statusMessage.set(
          err?.error?.detail || 'Error al conectar con los agentes de coaching.'
        );
      },
    });
  }
}
