export type ComplexityTier = 'easy' | 'moderate' | 'high_risk'

export type NodeStatus = 'ok' | 'error' | 'skipped'

export type BaselineMode = 'projected' | 'measured'

export type VerificationVerdict = 'pass' | 'fail' | 'uncertain'

export type AllowedNode =
  | 'estimator'
  | 'vision'
  | 'audio'
  | 'retriever'
  | 'tool'
  | 'small_llm'
  | 'medium_llm'
  | 'large_llm'
  | 'verifier'
  | 'confidence'

export type ApiQuery = Record<
  string,
  string | number | boolean | null | undefined
>

export interface Budget {
  max_latency_ms: number
  max_cost_usd: number
  min_confidence: number
}

export interface Attachment {
  mime_type: string
  data_base64: string
  filename?: string | null
}

export interface NodeTiming {
  node: string
  status: NodeStatus
  started_at: string
  duration_ms: number
  model: string | null
  tier: string | null
  prompt_tokens: number
  completion_tokens: number
  total_tokens: number
  cost_usd: number
  error: string | null
  metadata: Record<string, unknown>
}

export interface EscalationRecord {
  from_tier: string
  to_tier: string
  reason: string
  confidence_score: number | null
  escalation_index: number
  tokens_at_hop: number
  cost_usd_at_hop: number
  created_at: string
}

export interface ConfidenceBreakdown {
  score: number
  threshold: number
  passed: boolean
  verifier_score: number | null
  structural_score: number
  hedging_penalty: number
  grounding_bonus: number
  signal_penalty: number
  verifier_failed: boolean
  degraded: boolean
  checks: Record<string, boolean>
  hedging_flags: string[]
  reasons: string[]
  caps_applied: string[]
  [key: string]: unknown
}

export interface Verification {
  score: number
  verdict: VerificationVerdict
  issues: string[]
  critique: string
  model?: string
  prompt_tokens?: number
  completion_tokens?: number
  total_tokens?: number
  cost_usd?: number
  latency_ms?: number
  parsed?: boolean
  skipped?: boolean
  error?: string | null
  [key: string]: unknown
}

export interface Citation {
  index?: number
  source?: string
  source_id?: string
  title?: string
  snippet?: string
  score?: number
  url?: string | null
  [key: string]: unknown
}

export interface SelfConsistency {
  samples?: number
  agreements?: number
  agreement?: number
  score?: number
  [key: string]: unknown
}

export interface InferenceRequest {
  prompt: string
  budget?: Budget | null
  force_pathway?: AllowedNode[] | null
  image?: Attachment | null
  audio?: Attachment | null
}

export interface InferenceResponse {
  trace_id: string
  request_id: string
  created_at: string
  final_response: string
  complexity_tier: ComplexityTier
  complexity_score: number
  planned_pathway: string[]
  executed_pathway: string[]
  used_rag: boolean
  used_tools: boolean
  used_verifier: boolean
  used_vision: boolean
  used_audio: boolean
  escalated: boolean
  escalation_count: number
  escalation_reason: string | null
  escalation_history: EscalationRecord[]
  confidence_score: number
  confidence_passed: boolean
  confidence_breakdown: ConfidenceBreakdown
  verification: Verification | null
  degraded: boolean
  degradation_reasons: string[]
  response_tier: string | null
  response_provider: string | null
  response_model: string | null
  observed_tier: string | null
  router_source: string | null
  plan_source: string
  stop_reason: string
  cache_hit: boolean
  citations: Citation[]
  self_consistency: SelfConsistency
  speculative_extra_cost_usd: number
  total_latency_ms: number
  total_tokens: number
  estimated_cost_usd: number
  baseline_cost_usd: number
  baseline_latency_ms: number
  baseline_source: string
  cost_savings_usd: number
  cost_savings_pct: number
  latency_savings_ms: number
  latency_savings_pct: number
  node_timings: NodeTiming[]
}

export interface BaselineResponse {
  mode: BaselineMode
  model: string
  tier: string
  label: string
  latency_ms: number
  cost_usd: number
  prompt_tokens: number
  completion_tokens: number
  total_tokens: number
  final_response: string | null
  cached: boolean
}

export interface Savings {
  cost_savings_usd: number
  cost_savings_pct: number
  latency_savings_ms: number
  latency_savings_pct: number
}

export interface CompareRequest extends InferenceRequest {
  baseline_mode: BaselineMode
}

export interface CompareResponse {
  adaptive: InferenceResponse
  fixed: BaselineResponse
  savings: Savings
}

export interface InferenceTraceRecord {
  id: string
  created_at: string
  request_id: string | null
  prompt: string
  complexity_tier: ComplexityTier
  complexity_score: number
  planned_pathway: string[]
  executed_pathway: string[]
  used_rag: boolean
  used_tools: boolean
  used_verifier: boolean
  used_vision: boolean
  used_audio: boolean
  escalated: boolean
  escalation_count: number
  escalation_reason: string | null
  escalation_history: EscalationRecord[]
  confidence_score: number
  confidence_passed: boolean
  confidence_breakdown: ConfidenceBreakdown
  verification: Verification | null
  degraded: boolean
  degradation_reasons: string[]
  response_tier: string | null
  response_provider: string | null
  response_model: string | null
  observed_tier: string | null
  router_source: string | null
  plan_source: string
  stop_reason: string
  cache_hit: boolean
  citations: Citation[]
  self_consistency: SelfConsistency
  speculative_extra_cost_usd: number
  total_latency_ms: number
  total_tokens: number
  estimated_cost_usd: number
  baseline_cost_usd: number
  baseline_latency_ms: number
  baseline_source: string
  node_timings: NodeTiming[]
  final_response: string
}

export interface TraceDetail extends InferenceTraceRecord {
  trace_id: string
}

export interface TraceSummary {
  trace_id: string
  created_at: string
  prompt: string
  complexity_tier: ComplexityTier
  complexity_score: number
  planned_pathway: string[]
  executed_pathway: string[]
  used_rag: boolean
  used_tools: boolean
  used_verifier: boolean
  escalated: boolean
  escalation_count: number
  escalation_reason: string | null
  confidence_score: number
  confidence_passed: boolean
  degraded: boolean
  degradation_reasons: string[]
  response_tier: string | null
  router_source: string | null
  observed_tier: string | null
  stop_reason: string
  cache_hit: boolean
  total_latency_ms: number
  total_tokens: number
  estimated_cost_usd: number
  baseline_cost_usd: number
  baseline_latency_ms: number
}

export interface TraceListParams {
  limit?: number
  offset?: number
  complexity_tier?: ComplexityTier | null
  escalated?: boolean | null
  start?: string | null
  end?: string | null
}

export interface TraceListResponse {
  items: TraceSummary[]
  total: number
  limit: number
  offset: number
}

export interface MetricsResponse {
  total_requests: number
  total_adaptive_cost_usd: number
  total_baseline_cost_usd: number
  cost_savings_usd: number
  cost_savings_pct: number
  avg_adaptive_latency_ms: number
  avg_baseline_latency_ms: number
  latency_savings_ms: number
  latency_savings_pct: number
  avg_confidence: number
  escalation_rate: number
  degraded_rate: number
  total_tokens: number
  tier_counts: Record<string, number>
  cache_hits: number
  cache_hit_rate: number
  fallback_events: number
  stop_reason_counts: Record<string, number>
  window_start: string | null
  window_end: string | null
  generated_at: string
}

export interface MetricsParams {
  start?: string | null
  end?: string | null
}

export interface CalibrationBin {
  lower?: number
  upper?: number
  confidence?: number
  avg_confidence?: number
  accuracy?: number
  count?: number
  [key: string]: unknown
}

export interface CalibrationResponse {
  total_requests: number
  bins: number
  ece: number
  curve: CalibrationBin[]
  generated_at: string
}

export interface CalibrationParams {
  start?: string | null
  end?: string | null
  bins?: number
}

export interface BenchmarkRunRequest {
  run_name: string
  baseline_mode?: BaselineMode | null
  prompt_ids?: string[] | null
  persist_traces?: boolean
  include_ablations?: boolean | null
  include_adversarial?: boolean
}

export interface BenchmarkPromptResult {
  prompt_id: string
  category: string
  split: string
  prompt: string
  expected_tier: string | null
  observed_tier: string | null
  router_correct: boolean
  requires_tool: boolean
  requires_rag: boolean
  used_tool: boolean
  used_rag: boolean
  adaptive_cost_usd: number
  baseline_cost_usd: number
  adaptive_latency_ms: number
  baseline_latency_ms: number
  confidence_score: number
  confidence_passed: boolean
  degraded: boolean
  escalated: boolean
  stop_reason: string
  cache_hit: boolean
  keyword_accuracy: number
  judge_accuracy: number
  combined_accuracy: number
  judge_available: boolean
  correct: boolean
  trace_id: string | null
  response_model?: string | null
  response_tier?: string | null
}

export interface BenchmarkArmPoint {
  accuracy_pct?: number
  avg_cost_usd?: number
  [key: string]: unknown
}

export interface LatestBenchmarkResults {
  available: boolean
  path: string | null
  environment?: Record<string, unknown>
  benchmark?: {
    adaptive_accuracy_pct?: number
    fixed_large_accuracy_pct?: number
    fixed_small_accuracy_pct?: number
    adaptive_total_cost_usd?: number
    fixed_total_cost_usd?: number
    dataset_size?: number
    baseline_mode?: string
    ablations?: Record<string, BenchmarkArmPoint>
    [key: string]: unknown
  } | null
}

export interface BenchmarkSummary {
  baseline_mode?: BaselineMode
  accuracy_retention_proxy?: string
  prompt_ids?: string[]
  passed_count?: number
  dataset_size?: number
  generated_at?: string
  [key: string]: unknown
}

export interface BenchmarkRunResponse {
  run_id: string
  run_name: string
  created_at: string
  dataset_size: number
  baseline_mode: BaselineMode
  measured: boolean
  fixed_avg_latency_ms: number
  adaptive_avg_latency_ms: number
  fixed_p50_latency_ms: number
  fixed_p95_latency_ms: number
  adaptive_p50_latency_ms: number
  adaptive_p95_latency_ms: number
  fixed_total_cost_usd: number
  adaptive_total_cost_usd: number
  cost_savings_usd: number
  cost_savings_pct: number
  latency_savings_ms: number
  latency_savings_pct: number
  accuracy_retention_pct: number
  adaptive_accuracy_pct: number
  fixed_large_accuracy_pct: number
  fixed_small_accuracy_pct: number
  router_accuracy_pct: number
  escalation_rate: number
  cache_hit_rate: number
  fallback_events: number
  judge_available?: boolean
  tier_distribution: Record<string, number>
  calibration: Record<string, unknown>
  ablations: Record<string, unknown>
  results: BenchmarkPromptResult[]
  summary: BenchmarkSummary
}

export interface HealthDatabase {
  status: string
  reachable: boolean
  [key: string]: unknown
}

export interface HealthOllama {
  status: string
  reachable: boolean
  latency_ms: number
  models: string[]
  error: string | null
  [key: string]: unknown
}

export interface HealthProvider {
  status: string
  required_models: string[]
  missing_models: string[]
  [key: string]: unknown
}

export interface ProviderStatus {
  name: string
  configured: boolean
  status: string
  models: string[]
  missing_models: string[]
  latency_ms: number
  error: string | null
}

export interface HealthResponse {
  status: 'ok' | 'degraded'
  database: HealthDatabase
  ollama: HealthOllama
  provider: HealthProvider
  providers: Record<string, ProviderStatus>
  version: string
  uptime_s: number
}

export interface ArmStats {
  alpha: number
  beta: number
  n: number
  successes: number
  failures: number
  avg_cost_usd: number
  avg_latency_ms: number
  mean: number
}

export interface PolicyBucket {
  target_tier: string
  needs_rag: boolean
  needs_tool: boolean
  needs_verifier: boolean
  min_confidence: number
  samples: number
  pass_rate: number
  static_tier?: string | null
  bandit_choice?: string | null
  arms?: Record<string, ArmStats>
}

export interface PolicyContext {
  complexity_tier: string
  needs_rag: boolean
  needs_tool: boolean
  modality: string
  target_tier: string
  static_tier: string
  samples: number
  pass_rate: number
  explored: boolean
  arms: Record<string, ArmStats>
}

export interface PolicyPayload {
  version?: number
  active?: boolean
  created_at?: string
  buckets?: Record<string, PolicyBucket>
  contexts?: Record<string, PolicyContext>
  bandit?: boolean
  parent_version?: number | null
  metrics?: Record<string, unknown>
}

export interface PolicyResponse {
  version: number
  active: boolean
  created_at: string | null
  policy: PolicyPayload
  metrics: Record<string, unknown>
}

export interface RetrainRequest {
  min_samples?: number | null
  activate?: boolean
}

export interface RetrainResponse {
  trained: boolean
  version: number
  samples_used: number
  message: string
  policy: PolicyPayload
  metrics: Record<string, unknown>
}

export interface RollbackRequest {
  version: number
}

export interface OptimizerCurveRound {
  round: number
  requests: number
  avg_cost_usd: number
  accuracy_pct: number
  fixed_large_accuracy_pct: number
  escalation_rate: number
  cheapest_sufficient_rate: number
  router_accuracy_pct: number
  measured: boolean
  baseline_mode: string
}

export interface OptimizerCurveResponse {
  available: boolean
  path: string | null
  command: string
  rounds: OptimizerCurveRound[]
  before: Partial<OptimizerCurveRound>
  after: Partial<OptimizerCurveRound>
  generated_at: string | null
}

export interface ErrorDetail {
  code: string
  message: string
  details: unknown
  request_id: string | null
}

export interface ErrorEnvelope {
  error: ErrorDetail
}
