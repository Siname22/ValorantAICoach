import { Injectable } from '@angular/core';
import { Observable, of, throwError } from 'rxjs';
import { ApiClientService } from '../app/core/api/api-client.service';
import {
  ChatRequest,
  ChatResponse,
  CoachingReportDetailResponse,
  CoachingReportSummary,
  CompletePlayerProfile,
  CompositionSynergyRequest,
  CompositionSynergyResponse,
  CounterPickRequest,
  CounterPickResponse,
  LinkAccountRequest,
  LinkedAccountResponse,
  LoginRequest,
  MatchTimelineResponse,
  PlayerMatch,
  PlayerProfile,
  PlayerProgressionResponse,
  PlayerRank,
  PlayerStatsOverview,
  PlayerTimelineAnalyticsResponse,
  RegisterRequest,
  ScoreboardAnalysisResponse,
  TokenResponse,
  UserResponse,
} from '../app/core/api/api-models';
import fixtures from './demo-fixtures.v2.json';

export type DemoProfileKey = 'a' | 'b';

export interface DemoFixture {
  profile: PlayerProfile;
  matches: PlayerMatch[];
  report: CoachingReportDetailResponse;
  progression: PlayerProgressionResponse;
}

const DATA = fixtures as unknown as Record<DemoProfileKey, DemoFixture>;

function copy<T>(value: T): T {
  return structuredClone(value);
}

@Injectable()
export class SyntheticDemoApiService extends ApiClientService {
  private readonly opened = new Set<DemoProfileKey>();

  private profile(gameName: string, tagLine: string, region?: string): [DemoProfileKey, DemoFixture] | null {
    for (const key of ['a', 'b'] as const) {
      const fixture = DATA[key];
      if (
        fixture.profile.game_name === gameName &&
        fixture.profile.tag_line === tagLine &&
        fixture.profile.region === region
      ) {
        return [key, fixture];
      }
    }
    return null;
  }

  private deny<T>(reason = 'Solo se permiten los dos perfiles sintéticos de la demo.'): Observable<T> {
    return throwError(() => new Error(reason));
  }

  reset(): void {
    this.opened.clear();
  }

  isReportOpened(key: DemoProfileKey): boolean {
    return this.opened.has(key);
  }

  getFixtureSnapshot(key: DemoProfileKey): DemoFixture {
    return copy(DATA[key]);
  }

  override getPlayer(gameName: string, tagLine: string, region?: string): Observable<PlayerProfile> {
    const item = this.profile(gameName, tagLine, region);
    return item ? of(copy(item[1].profile)) : this.deny();
  }

  override getPlayerMatches(
    gameName: string,
    tagLine: string,
    limit = 5,
    region?: string
  ): Observable<{ matches: PlayerMatch[]; count: number }> {
    const item = this.profile(gameName, tagLine, region);
    return item
      ? of({ matches: copy(item[1].matches.slice(0, limit)), count: item[1].matches.length })
      : this.deny();
  }

  override getCoachingReports(
    gameName: string,
    tagLine: string,
    limit = 5,
    region?: string
  ): Observable<{ reports: CoachingReportSummary[]; count: number }> {
    const item = this.profile(gameName, tagLine, region);
    if (!item) return this.deny();
    const report = item[1].report;
    const reports: CoachingReportSummary[] = this.opened.has(item[0])
      ? [
          {
            id: report.id,
            created_at: report.created_at ?? undefined,
            summary: typeof report.payload?.['summary'] === 'string' ? report.payload['summary'] : undefined,
            payload: copy(report.payload),
            evidence: report.evidence ? copy(report.evidence) : undefined,
          },
        ]
      : [];
    return of({ reports: reports.slice(0, limit), count: reports.length });
  }

  override generateCoachingReport(
    gameName: string,
    tagLine: string,
    limit = 5,
    region?: string
  ): Observable<CoachingReportDetailResponse> {
    const item = this.profile(gameName, tagLine, region);
    if (!item || limit !== 5) return this.deny();
    this.opened.add(item[0]);
    return of(copy(item[1].report));
  }

  override getCoachingReport(
    gameName: string,
    tagLine: string,
    reportId: string,
    region: string
  ): Observable<CoachingReportDetailResponse> {
    const item = this.profile(gameName, tagLine, region);
    return item && this.opened.has(item[0]) && item[1].report.id === reportId
      ? of(copy(item[1].report))
      : this.deny();
  }

  override getPlayerProgression(
    gameName: string,
    tagLine: string,
    region?: string
  ): Observable<PlayerProgressionResponse> {
    const item = this.profile(gameName, tagLine, region);
    return item ? of(copy(item[1].progression)) : this.deny();
  }

  override getMatchTimeline(matchId: string): Observable<MatchTimelineResponse> {
    void matchId;
    return this.deny('Match timelines are disabled in the synthetic static demo.');
  }

  override chat(body: ChatRequest): Observable<ChatResponse> {
    void body;
    return this.deny('AI chat is disabled in the synthetic static demo.');
  }

  override register(body: RegisterRequest): Observable<UserResponse> {
    void body;
    return this.deny('Real account registration is disabled in the synthetic static demo.');
  }

  override login(body: LoginRequest): Observable<TokenResponse> {
    void body;
    return this.deny('Real login is disabled in the synthetic static demo.');
  }

  override getMe(): Observable<UserResponse> {
    return this.deny('Real account endpoints are disabled in the synthetic static demo.');
  }

  override deleteMe(): Observable<{ status: string }> {
    return this.deny('Server account deletion is disabled in the synthetic static demo.');
  }

  override getLinkedAccounts(): Observable<LinkedAccountResponse[]> {
    return this.deny('Linked account endpoints are disabled in the synthetic static demo.');
  }

  override linkAccount(body: LinkAccountRequest): Observable<LinkedAccountResponse> {
    void body;
    return this.deny('Account linking is disabled in the synthetic static demo.');
  }

  override unlinkAccount(accountId: string): Observable<{ success: boolean }> {
    void accountId;
    return this.deny('Account unlinking is disabled in the synthetic static demo.');
  }

  override getPlayerRank(gameName: string, tagLine: string, region?: string): Observable<PlayerRank> {
    void gameName;
    void tagLine;
    void region;
    return this.deny('Live rank lookup is disabled in the synthetic static demo.');
  }

  override getPlayerStats(gameName: string, tagLine: string): Observable<PlayerStatsOverview> {
    void gameName;
    void tagLine;
    return this.deny('Live stats lookup is disabled in the synthetic static demo.');
  }

  override getPlayerOverview(
    gameName: string,
    tagLine: string,
    region?: string,
    limit = 10
  ): Observable<CompletePlayerProfile> {
    void gameName;
    void tagLine;
    void region;
    void limit;
    return this.deny('Live player overview is disabled in the synthetic static demo.');
  }

  override syncPlayer(
    gameName: string,
    tagLine: string,
    region?: string
  ): Observable<{ status: string; new_report_generated: boolean; report_id?: string }> {
    void gameName;
    void tagLine;
    void region;
    return this.deny('Provider synchronization is disabled in the synthetic static demo.');
  }

  override uploadScoreboardFile(
    file: File,
    gameName?: string,
    tagLine?: string,
    saveToHistory = false
  ): Observable<ScoreboardAnalysisResponse> {
    void file;
    void gameName;
    void tagLine;
    void saveToHistory;
    return this.deny('Scoreboard OCR upload is disabled in the synthetic static demo.');
  }

  override getPlayerTimelineAnalytics(
    gameName: string,
    tagLine: string,
    limit = 5
  ): Observable<PlayerTimelineAnalyticsResponse> {
    void gameName;
    void tagLine;
    void limit;
    return this.deny('Live timeline analytics are disabled in the synthetic static demo.');
  }

  override evaluateCompositionSynergy(
    body: CompositionSynergyRequest
  ): Observable<CompositionSynergyResponse> {
    void body;
    return this.deny('Composition synergy endpoint is disabled in the synthetic static demo.');
  }

  override getCounterPicks(body: CounterPickRequest): Observable<CounterPickResponse> {
    void body;
    return this.deny('Counter-pick endpoint is disabled in the synthetic static demo.');
  }

  override getAuthMe(): Observable<UserResponse> {
    return this.deny('Real auth endpoints are disabled in the synthetic static demo.');
  }

  override postAuthRegister(body: { username?: string; email?: string; password?: string }): Observable<UserResponse> {
    void body;
    return this.deny('Real registration is disabled in the synthetic static demo.');
  }

  override postAuthLogin(body: { username?: string; email?: string; password?: string }): Observable<TokenResponse> {
    void body;
    return this.deny('Real login is disabled in the synthetic static demo.');
  }

  override postVisionScoreboardAnalyze(formData: FormData): Observable<ScoreboardAnalysisResponse> {
    void formData;
    return this.deny('Vision OCR endpoint is disabled in the synthetic static demo.');
  }
}
