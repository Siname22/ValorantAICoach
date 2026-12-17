/**
 * AUTO-GENERATED FILE FROM openapi.json. DO NOT EDIT DIRECTLY.
 */

export interface AgentCounterRecommendation {
  agent_name: string;
  role: string;
  recommendation_score: number;
  counter_targets?: string[];
  counter_rationale?: string[];
  map_synergy_rationale: string;
  mastery_context?: string | null;
}

export interface AgentPerformanceSummary {
  matches_played: number;
  win_pct: number;
  avg_kd: number | null;
}

export interface Body_upload_scoreboard_file_vision_scoreboard_upload_post {
  file: string;
  game_name?: string | null;
  tag_line?: string | null;
  save_to_history?: boolean;
}

export interface CachePruneResponse {
  pruned_count: number;
}

export interface ChatMessage {
  role: 'user' | 'assistant';
  content: string;
}

export interface ChatPlayer {
  game_name: string;
  tag_line: string;
  region: 'eu' | 'na' | 'ap' | 'kr' | 'br' | 'latam';
}

export interface ChatRequest {
  message: string;
  history?: ChatMessage[];
  player?: { game_name: string; tag_line: string; region: string } | null;
}

export interface ChatResponse {
  reply: string;
  model: string;
  fallback_used: boolean;
}

export interface CoachingReportResponse {
  id: string;
  player_id?: string | null;
  schema_version?: number;
  provider?: string;
  payload: Record<string, unknown>;
  evidence?: Record<string, unknown>[];
  created_at?: string | null;
}

export interface CoachingReportsListResponse {
  reports: CoachingReportResponse[];
  count: number;
}

export interface CompletePlayerProfile {
  identity: PlayerIdentity;
  rank?: PlayerRank | null;
  stats?: PlayerStatsOverview | null;
  recent_matches?: PlayerMatch[] | null;
  unavailable_sections?: string[];
}

export interface CompositionSynergyRequest {
  map_name: string;
  allied_agents: string[];
  enemy_agents?: string[];
}

export interface CompositionSynergyResponse {
  map_name: string;
  synergy_score: number;
  tier: 'S' | 'A' | 'B' | 'C' | 'D';
  role_distribution: Record<string, number>;
  utility_coverage: UtilityCoverage;
  strengths?: string[];
  weaknesses?: string[];
  tactical_advice?: string[];
}

export interface CounterPickRequest {
  map_name: string;
  allied_agents?: string[];
  enemy_agents: string[];
}

export interface CounterPickResponse {
  map_name: string;
  recommendations: AgentCounterRecommendation[];
  enemy_threat_assessment?: string[];
}

export interface FocusEvaluation {
  id: string;
  status:
    | 'active'
    | 'evaluated'
    | 'not_evaluable'
    | 'outside_ranking'
    | 'historical_unverifiable'
    | 'resolved';
  conclusion: string;
}

export interface HTTPValidationError {
  detail?: ValidationError[];
}

export interface HealthResponse {
  status: string;
  version: string;
  providers?: Record<string, string> | null;
}

export interface KillEvent {
  kill_index: number;
  round_time_millis: number;
  game_time_millis?: number | null;
  killer_puuid?: string | null;
  killer_name: string;
  killer_team: string;
  victim_puuid?: string | null;
  victim_name: string;
  victim_team: string;
  assistants?: string[];
  weapon?: string | null;
  is_headshot?: boolean;
  is_trade_kill?: boolean;
  traded_killer_name?: string | null;
  trade_window_millis?: number | null;
}

export interface LinkPlayerAccountRequest {
  game_name: string;
  tag_line: string;
  region?: 'eu' | 'na' | 'ap' | 'kr' | 'br' | 'latam' | null;
  is_primary?: boolean;
}

export interface LinkedPlayerAccountResponse {
  id: string;
  user_id: string;
  game_name: string;
  tag_line: string;
  puuid?: string | null;
  region?: string | null;
  is_primary: boolean;
  linked_at: string;
  last_synced_at?: string | null;
}

export interface MatchTimelineResponse {
  match_id: string;
  map_name: string;
  game_mode?: string;
  friendly_team?: string | null;
  rounds?: RoundTimeline[];
  summary: TimelineTacticalSummary;
}

export interface MetricDataPoint {
  timestamp: number | string;
  value: number | null;
}

export interface PlayerIdentity {
  puuid?: string | null;
  game_name: string;
  tag_line: string;
  region?: string | null;
  account_level?: number | null;
  avatar_url?: string | null;
  source?: 'tracker' | 'henrik' | 'riot' | null;
}

export interface PlayerMatch {
  match_id: string;
  map_name: string;
  mode: string;
  timestamp: number | string;
  result: string;
  kills: number;
  deaths: number;
  assists: number;
  score?: number | null;
  round_score?: string | null;
  agent_name: string;
  provider?: 'tracker' | 'henrik' | 'riot' | 'vision' | null;
  provider_score?: number | null;
  headshots?: number;
  created_at?: string;
}

export interface PlayerMatchResponse {
  match_id: string;
  map_name: string;
  mode: string;
  timestamp: number | string;
  result: string;
  kills: number;
  deaths: number;
  assists: number;
  score?: number | null;
  round_score?: string | null;
  agent_name: string;
  provider?: 'tracker' | 'henrik' | 'riot' | 'vision' | null;
  provider_score?: number | null;
}

export interface PlayerMatchesResponse {
  matches: PlayerMatchResponse[];
  count: number;
}

export interface PlayerProfileResponse {
  puuid?: string | null;
  game_name: string;
  tag_line: string;
  region?: string | null;
  account_level?: number | null;
  avatar_url?: string | null;
  source?: 'tracker' | 'henrik' | 'riot' | null;
  rank_name?: string | null;
  rank_tier?: string | null;
  rank_icon_url?: string | null;
}

export interface PlayerProgressionMetric {
  name: string;
  current: number | null;
  historical_avg: number | null;
  trend: 'improving' | 'declining' | 'stable' | 'insufficient_data';
  change_pct: number | null;
  data_points?: MetricDataPoint[];
}

export interface PlayerProgressionResponse {
  game_name: string;
  tag_line: string;
  total_matches_analyzed: number;
  total_reports_generated: number;
  kd_metric: PlayerProgressionMetric;
  headshot_metric?: PlayerProgressionMetric | null;
  win_rate_metric: PlayerProgressionMetric;
  resolved_focus_areas?: string[];
  active_focus_areas?: string[];
  focus_evaluations?: FocusEvaluation[];
  agent_trends?: Record<string, AgentPerformanceSummary>;
  trajectory_narrative: string;
  overall_trend?: string;
}

export interface PlayerRank {
  tier_name: string;
  rank_name?: string | null;
  rank_icon_url?: string | null;
  points?: number | null;
  source?: 'tracker' | 'henrik' | null;
}

export interface PlayerRankResponse {
  tier_name: string;
  rank_name?: string | null;
  rank_icon_url?: string | null;
  points?: number | null;
  source?: 'tracker' | 'henrik' | null;
}

export interface PlayerRoundEconomy {
  puuid?: string | null;
  player_name?: string | null;
  loadout_value?: number;
  weapon?: string | null;
  armor?: string | null;
  remaining_credits?: number;
  category?: 'eco' | 'semi-eco' | 'semi-buy' | 'full-buy' | 'bonus';
}

export interface PlayerStatsOverview {
  kills: number;
  deaths: number;
  assists: number;
  kd_ratio: number;
  win_pct: number;
  headshot_pct: number;
  matches_played?: number | null;
  damage_per_round?: number | null;
  source?: string;
}

export interface PlayerSyncResponse {
  synced: boolean;
  game_name: string;
  tag_line: string;
  new_report_generated: boolean;
  report_id?: string | null;
  matches_synced: number;
  synced_at: string;
}

export interface PlayerTimelineAnalyticsResponse {
  game_name: string;
  tag_line: string;
  matches_analyzed: number;
  total_rounds_analyzed: number;
  overall_attack_win_rate?: number;
  overall_defense_win_rate?: number;
  overall_trade_efficiency?: number;
  overall_clutch_win_rate?: number;
  clutches_won_breakdown?: Record<string, number>;
  anti_eco_losses_total?: number;
  retake_success_rate?: number;
  identified_tactical_leaks?: string[];
}

export interface ReadinessResponse {
  status: string;
  database: string;
  providers_configured: number;
}

export interface RiotSyncResult {
  contract_version?: number;
  provider?: string;
  status: string;
  matches?: PlayerMatch[];
  downloaded?: number;
  reused?: number;
  incomplete?: number;
  last_synced_at?: string | null;
}

export interface RoundTimeline {
  round_num: number;
  winning_team: string;
  winning_side: 'attack' | 'defense' | 'unknown';
  win_type: 'Eliminated' | 'Bomb defused' | 'Bomb detonated' | 'Time out' | 'Surrender' | 'Unknown';
  friendly_won?: boolean | null;
  ceremony?: string | null;
  is_clutch?: boolean;
  clutch_player?: string | null;
  clutch_opponents?: number;
  clutch_won?: boolean;
  is_thrifty?: boolean;
  is_anti_eco_loss?: boolean;
  first_blood?: KillEvent | null;
  first_death?: KillEvent | null;
  spike_plant?: SpikeEvent | null;
  spike_defuse?: SpikeEvent | null;
  retake_situation?: boolean;
  retake_successful?: boolean;
  kills?: KillEvent[];
  player_economies?: Record<string, PlayerRoundEconomy>;
  team_loadouts?: Record<string, number>;
  friendly_score_after?: number;
  enemy_score_after?: number;
  round_number?: number;
  result?: 'Won' | 'Lost' | string;
  loadout_value?: number;
  spent_credits?: number;
}

export interface ScoreboardAnalysisResponse {
  match_id: string;
  map_name: string;
  game_mode?: string;
  result: 'Victory' | 'Defeat' | 'Draw' | 'Unknown';
  rounds_won: number;
  rounds_lost: number;
  target_player_stats?: ScoreboardPlayerRow | null;
  scoreboard_rows?: ScoreboardPlayerRow[];
  confidence_score?: number | null;
  extractor_engine: string;
  tactical_takeaways?: string[];
  persisted_as_match?: boolean;
  persistence_note?: string | null;
}

export interface ScoreboardIngestRequest {
  image_base64: string;
  game_name?: string | null;
  tag_line?: string | null;
  save_to_history?: boolean;
}

export interface ScoreboardPlayerRow {
  player_name: string;
  tag_line?: string | null;
  agent: string;
  team?: 'friendly' | 'enemy' | 'blue' | 'red' | 'unknown';
  score?: number | null;
  kills: number;
  deaths: number;
  assists: number;
  damage_per_round?: number | null;
  first_bloods?: number | null;
  plants?: number | null;
  defuses?: number | null;
}

export interface SpikeEvent {
  event_type: 'plant' | 'defuse';
  round_time_millis: number;
  site?: string | null;
  player_puuid?: string | null;
  player_name?: string | null;
  player_team?: string | null;
  success?: boolean;
}

export interface TimelineTacticalSummary {
  total_rounds: number;
  attack_rounds_won?: number;
  attack_rounds_total?: number;
  attack_win_rate?: number;
  defense_rounds_won?: number;
  defense_rounds_total?: number;
  defense_win_rate?: number;
  first_bloods_count?: number;
  first_deaths_count?: number;
  first_blood_conversion_rate?: number;
  trade_kills_count?: number;
  trade_efficiency_rate?: number;
  clutch_attempts?: number;
  clutch_wins?: number;
  clutch_win_rate?: number;
  anti_eco_losses?: number;
  thrifty_wins?: number;
  retake_attempts?: number;
  retake_successes?: number;
  retake_success_rate?: number;
  tactical_takeaways?: string[];
}

export interface TokenResponse {
  access_token: string;
  token_type?: string;
}

export interface UserLoginRequest {
  email: string;
  password: string;
}

export interface UserRegisterRequest {
  email: string;
  password: string;
}

export interface UserResponse {
  id: string;
  email: string;
  is_active: boolean;
  is_admin?: boolean;
  created_at: string;
  username?: string;
  riot_id?: string;
}

export interface UtilityCoverage {
  smokes: boolean;
  flashes: boolean;
  recon_info: boolean;
  sentinel_anchor: boolean;
  entry_duelist: boolean;
}

export interface ValidationError {
  loc: string | number[];
  msg: string;
  type: string;
  input?: unknown;
  ctx?: Record<string, unknown>;
}

// --- Compatibility aliases / extensions for UI code ---
export interface CoachingReportSummary {
  id: string;
  created_at?: string;
  summary?: string;
  strengths?: string;
  weaknesses?: string;
  payload?: Record<string, unknown>;
  evidence?: Record<string, unknown>[];
  player_id?: string;
}

export type PlayerProfile = PlayerProfileResponse;
export type VisionAnalysisResponse = ScoreboardAnalysisResponse;
export type RegisterRequest = UserRegisterRequest;
export type LoginRequest = UserLoginRequest;
export type LinkedAccountResponse = LinkedPlayerAccountResponse;
export type LinkAccountRequest = LinkPlayerAccountRequest;
export type CoachingReportDetailResponse = CoachingReportResponse & {
  status?: string;
  report?: CoachingReportResponse;
};
