import { Injectable, computed, inject, signal } from '@angular/core';
import { firstValueFrom } from 'rxjs';
import {
  CoachingReportDetailResponse,
  PlayerMatch,
  PlayerProfile,
  PlayerProgressionResponse,
} from '../app/core/api/api-models';
import { ApiClientService } from '../app/core/api/api-client.service';
import { DEMO_RESET } from './demo-mode.token';
import { DemoProfileKey, DemoFixture, SyntheticDemoApiService } from './synthetic-demo-api.service';

export interface DemoProfileMeta {
  key: DemoProfileKey;
  gameName: string;
  tagLine: string;
  region: 'eu' | 'na';
  regionLabel: string;
}

export const DEMO_PROFILES: Record<DemoProfileKey, DemoProfileMeta> = {
  a: {
    key: 'a',
    gameName: 'DemoAgent',
    tagLine: 'DEMO1',
    region: 'eu',
    regionLabel: 'EU',
  },
  b: {
    key: 'b',
    gameName: 'DemoRookie',
    tagLine: 'DEMO2',
    region: 'na',
    regionLabel: 'NA',
  },
};

@Injectable({ providedIn: 'root' })
export class DemoStateService {
  private readonly api = inject(ApiClientService);
  private readonly demoReset = inject(DEMO_RESET);

  readonly activeKey = signal<DemoProfileKey>('a');
  readonly activeMeta = computed(() => DEMO_PROFILES[this.activeKey()]);

  readonly profile = signal<PlayerProfile | null>(null);
  readonly matches = signal<PlayerMatch[]>([]);
  readonly activeReport = signal<CoachingReportDetailResponse | null>(null);
  readonly reopenedReport = signal<CoachingReportDetailResponse | null>(null);
  readonly progression = signal<PlayerProgressionResponse | null>(null);
  readonly resetCount = signal(0);
  readonly lastActionStatus = signal<'idle' | 'loaded' | 'reopened' | 'reset'>('idle');

  private requestSeq = 0;

  constructor() {
    void this.loadProfileData('a');
  }

  getSnapshot(key: DemoProfileKey): DemoFixture {
    return (this.api as SyntheticDemoApiService).getFixtureSnapshot(key);
  }

  async selectProfile(key: DemoProfileKey): Promise<void> {
    this.activeKey.set(key);
    this.activeReport.set(null);
    this.reopenedReport.set(null);
    this.lastActionStatus.set('idle');
    await this.loadProfileData(key);
  }

  async loadPrecomputedReport(): Promise<void> {
    const meta = this.activeMeta();
    const seq = ++this.requestSeq;
    const report = await firstValueFrom(
      this.api.generateCoachingReport(meta.gameName, meta.tagLine, 5, meta.region)
    );
    if (seq !== this.requestSeq) return;
    this.activeReport.set(report);
    this.reopenedReport.set(null);
    this.lastActionStatus.set('loaded');
  }

  async reopenActiveReport(): Promise<void> {
    const meta = this.activeMeta();
    const current = this.activeReport();
    if (!current) return;
    const seq = ++this.requestSeq;
    const reopened = await firstValueFrom(
      this.api.getCoachingReport(meta.gameName, meta.tagLine, current.id, meta.region)
    );
    if (seq !== this.requestSeq) return;
    this.reopenedReport.set(reopened);
    this.lastActionStatus.set('reopened');
  }

  async resetDemo(): Promise<void> {
    this.demoReset();
    this.activeReport.set(null);
    this.reopenedReport.set(null);
    this.resetCount.update((count) => count + 1);
    await this.selectProfile('a');
    this.lastActionStatus.set('reset');
  }

  private async loadProfileData(key: DemoProfileKey): Promise<void> {
    const meta = DEMO_PROFILES[key];
    const seq = ++this.requestSeq;
    const [profile, matchResult, progression] = await Promise.all([
      firstValueFrom(this.api.getPlayer(meta.gameName, meta.tagLine, meta.region)),
      firstValueFrom(this.api.getPlayerMatches(meta.gameName, meta.tagLine, 5, meta.region)),
      firstValueFrom(this.api.getPlayerProgression(meta.gameName, meta.tagLine, meta.region)),
    ]);
    if (seq !== this.requestSeq) return;
    this.profile.set(profile);
    this.matches.set(matchResult.matches);
    this.progression.set(progression);
  }
}
