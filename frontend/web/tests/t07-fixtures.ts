import { Page, Route } from '@playwright/test';

export const SYNTHETIC_USER = {
  id: 'user-t07-synthetic',
  email: 't07.synthetic@example.test',
  is_active: true,
  is_admin: false,
  riot_id: 'SyntheticAce#T07',
};

export const SYNTHETIC_PLAYER = {
  gameName: 'SyntheticAce',
  tagLine: 'T07',
  region: 'eu',
};

export const SYNTHETIC_MATCHES = [
  {
    match_id: 't07-match-1',
    map_name: 'Ascent',
    mode: 'Competitive',
    agent_name: 'Sova',
    result: 'Victory',
    score: 268,
    kills: 18,
    deaths: 12,
    assists: 7,
    round_score: '13-9',
    timestamp: 1_765_100_000_000,
  },
  {
    match_id: 't07-match-2',
    map_name: 'Haven',
    mode: 'Competitive',
    agent_name: 'Jett',
    result: 'Defeat',
    score: 214,
    kills: 13,
    deaths: 18,
    assists: 4,
    round_score: '9-13',
    timestamp: 1_765_000_000_000,
  },
  {
    match_id: 't07-match-3',
    map_name: 'Bind',
    mode: 'Competitive',
    agent_name: 'Omen',
    result: 'Defeat',
    score: 195,
    kills: 12,
    deaths: 18,
    assists: 8,
    round_score: '8-13',
    timestamp: 1_764_900_000_000,
  },
];

export const SYNTHETIC_REPORT_ID = 'report-t07-synthetic-1';

export function buildSyntheticReport(reportId = SYNTHETIC_REPORT_ID) {
  return {
    id: reportId,
    player_id: 'player-t07-synthetic',
    schema_version: 2,
    provider: 'orchestrator',
    created_at: '2026-12-09T10:30:00Z',
    evidence: [
      {
        kind: 'calculated_metric',
        metric: 'kd_ratio',
        scope: 'player_sample',
        numerator: 43,
        denominator: 48,
        value: 0.9,
        provenance: [
          {
            match_id: 't07-match-1',
            agent_name: 'Sova',
            role: 'Initiator',
            map_name: 'Ascent',
            mode: 'Competitive',
            provider: 'synthetic',
            timestamp: 1_765_100_000_000,
          },
          {
            match_id: 't07-match-2',
            agent_name: 'Jett',
            role: 'Duelist',
            map_name: 'Haven',
            mode: 'Competitive',
            provider: 'synthetic',
            timestamp: 1_765_000_000_000,
          },
          {
            match_id: 't07-match-3',
            agent_name: 'Omen',
            role: 'Controller',
            map_name: 'Bind',
            mode: 'Competitive',
            provider: 'synthetic',
            timestamp: 1_764_900_000_000,
          },
        ],
      },
    ],
    payload: {
      schema_version: 2,
      region: 'eu',
      sample_matches: 3,
      sample_metadata: {
        retrieved_matches: 3,
        eligible_matches: 3,
        analyzed_matches: 3,
        excluded_matches: 0,
      },
      executive_summary: 'Balance de duelos por debajo del umbral 0,90 en la muestra sintética.',
      grounded_priorities: [
        {
          id: 'combat.low_kd',
          area: 'combat',
          scope: 'player_sample',
          conclusion: 'El K/D agregado de 43/48 (0,8958; mostrado 0,90) activa revisión de duelos iniciales.',
          recommendation: 'Prioriza enfrentamientos con ventaja de utilidad y cobertura de compañero.',
          exercise: '10 minutos de micro-ajustes de mirilla y 1 ronda de deathmatch enfocada en reposicionamiento.',
          limitations: ['Muestra sintética de 3 partidas sin telemetría de economía por ronda.'],
          evidence: [
            {
              kind: 'calculated_metric',
              metric: 'kd_ratio',
              scope: 'player_sample',
              numerator: 43,
              denominator: 48,
              value: 0.9,
              provenance: [
                {
                  match_id: 't07-match-1',
                  agent_name: 'Sova',
                  role: 'Initiator',
                  map_name: 'Ascent',
                  mode: 'Competitive',
                  provider: 'synthetic',
                  timestamp: 1_765_100_000_000,
                },
              ],
            },
          ],
        },
      ],
    },
  };
}

export const SYNTHETIC_PROGRESSION = {
  game_name: SYNTHETIC_PLAYER.gameName,
  tag_line: SYNTHETIC_PLAYER.tagLine,
  total_matches_analyzed: 3,
  total_reports_generated: 1,
  kd_metric: {
    name: 'K/D Ratio',
    current: 0.9,
    historical_avg: 0.9,
    trend: 'stable',
    change_pct: 0.0,
    data_points: [{ timestamp: 1_765_100_000_000, value: 0.9 }],
  },
  headshot_metric: {
    name: 'Headshot %',
    current: null,
    historical_avg: null,
    trend: 'insufficient_data',
    change_pct: null,
    data_points: [],
  },
  win_rate_metric: {
    name: 'Win Rate %',
    current: 33.3,
    historical_avg: 33.3,
    trend: 'stable',
    change_pct: 0.0,
    data_points: [{ timestamp: 1_765_100_000_000, value: 33.3 }],
  },
  resolved_focus_areas: [],
  active_focus_areas: ['combat.low_kd'],
  agent_trends: { Sova: { matches_played: 1, win_pct: 100.0, avg_kd: 1.5 } },
  trajectory_narrative: 'Muestra sintética inicial sin ventana comparable previa.',
};

/** Create an unsigned synthetic JWT string decodable by TokenService. */
export function makeSyntheticJwt(expEpochSeconds: number): string {
  const b64url = (obj: object): string =>
    Buffer.from(JSON.stringify(obj), 'utf-8')
      .toString('base64')
      .replace(/=/g, '')
      .replace(/\+/g, '-')
      .replace(/\//g, '_');
  return `${b64url({ alg: 'HS256', typ: 'JWT' })}.${b64url({ sub: SYNTHETIC_USER.id, is_admin: false, exp: expEpochSeconds })}.synthetic-sig`;
}

export async function jsonRoute(route: Route, status: number, body: unknown): Promise<void> {
  await route.fulfill({
    status,
    contentType: 'application/json',
    body: JSON.stringify(body),
  });
}

/** Fail any non-local request so tests never contact external providers. */
export async function installLocalOnlyGuard(page: Page, externalRequests: string[]): Promise<void> {
  await page.route('**/*', async (route) => {
    const url = new URL(route.request().url());
    const allowedHosts = new Set(['127.0.0.1', 'localhost']);
    if (!allowedHosts.has(url.hostname)) {
      externalRequests.push(route.request().url());
      await route.abort('blockedbyclient');
      return;
    }
    await route.fallback();
  });
}

export async function seedSyntheticSession(
  page: Page,
  options: { expOffsetSeconds?: number; withActivePlayer?: boolean } = {}
): Promise<void> {
  const exp = Math.floor(Date.now() / 1000) + (options.expOffsetSeconds ?? 3600);
  const token = makeSyntheticJwt(exp);
  await page.addInitScript(
    ({ authToken, activePlayer }) => {
      sessionStorage.setItem('val_coach_auth_token', authToken);
      if (activePlayer) {
        sessionStorage.setItem('val_coach_active_player', JSON.stringify(activePlayer));
      } else {
        sessionStorage.removeItem('val_coach_active_player');
      }
    },
    {
      authToken: token,
      activePlayer: options.withActivePlayer ? SYNTHETIC_PLAYER : null,
    }
  );
}
