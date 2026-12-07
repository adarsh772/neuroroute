import type {
  AllowedNode,
  BaselineMode,
  Budget,
  ComplexityTier,
} from '@/api/types'

export const MAX_PROMPT_CHARS = 32_000
export const MAX_IMAGE_BYTES = 6_000_000
export const MAX_AUDIO_BYTES = 8_000_000
export const DEFAULT_PAGE_SIZE = 20
export const PAGE_SIZE_OPTIONS = [10, 20, 50, 100] as const

export const DEFAULT_BUDGET: Budget = {
  max_latency_ms: 15_000,
  max_cost_usd: 0.05,
  min_confidence: 0.8,
}

const parsedHealthPoll = Number(import.meta.env.VITE_HEALTH_POLL_MS ?? '15000')
export const HEALTH_POLL_MS = Number.isFinite(parsedHealthPoll)
  ? Math.max(5_000, parsedHealthPoll)
  : 15_000

export const TIER_META: Record<
  ComplexityTier,
  {
    label: string
    shortLabel: string
    description: string
    textClass: string
    bgClass: string
    borderClass: string
    dotClass: string
    hex: string
  }
> = {
  easy: {
    label: 'Simple',
    shortLabel: 'Easy',
    description: 'Direct, low-risk request routed to the small tier.',
    textClass: 'text-easy',
    bgClass: 'bg-easy/10',
    borderClass: 'border-easy/30',
    dotClass: 'bg-easy',
    hex: '#10B981',
  },
  moderate: {
    label: 'Medium',
    shortLabel: 'Moderate',
    description: 'Retrieval, tool, or multi-step request routed to medium.',
    textClass: 'text-moderate',
    bgClass: 'bg-moderate/10',
    borderClass: 'border-moderate/30',
    dotClass: 'bg-moderate',
    hex: '#F59E0B',
  },
  high_risk: {
    label: 'Complex',
    shortLabel: 'High risk',
    description: 'High-stakes request routed to large with verification.',
    textClass: 'text-high-risk',
    bgClass: 'bg-high-risk/10',
    borderClass: 'border-high-risk/30',
    dotClass: 'bg-high-risk',
    hex: '#F43F5E',
  },
}

export const BASELINE_META: Record<
  BaselineMode,
  { label: string; description: string }
> = {
  projected: {
    label: 'Projected',
    description:
      'No extra model call. Uses configured large-tier pricing and typical latency.',
  },
  measured: {
    label: 'Measured',
    description:
      'Makes one real fixed-large call, cached by prompt for the configured TTL.',
  },
}

export type NodeGroup =
  | 'control'
  | 'augmentation'
  | 'generation'
  | 'verification'
  | 'output'

export const NODE_GROUP_META: Record<
  NodeGroup,
  { label: string; description: string }
> = {
  control: {
    label: 'Control plane',
    description: 'Complexity estimation and plan construction.',
  },
  augmentation: {
    label: 'Augmentation',
    description: 'Optional retrieval and deterministic tool execution.',
  },
  generation: {
    label: 'Generation',
    description: 'The selected LLM tier and any escalation hops.',
  },
  verification: {
    label: 'Quality gate',
    description: 'Verifier, confidence scoring, and escalation decision.',
  },
  output: {
    label: 'Output',
    description: 'Final response assembly and telemetry finalization.',
  },
}

export const NODE_META: Record<
  string,
  { label: string; group: NodeGroup; description: string }
> = {
  estimator: {
    label: 'Estimator',
    group: 'control',
    description: 'Classifies complexity, modality, RAG, tool, and risk needs.',
  },
  planner: {
    label: 'Planner',
    group: 'control',
    description: 'Builds the dynamic pathway from estimator signals.',
  },
  vision: {
    label: 'Vision',
    group: 'augmentation',
    description: 'Describes an uploaded image with the configured vision model.',
  },
  audio: {
    label: 'Audio',
    group: 'augmentation',
    description: 'Transcribes an uploaded audio clip with the configured speech model.',
  },
  retriever: {
    label: 'Retriever',
    group: 'augmentation',
    description: 'Searches the local technical knowledge base.',
  },
  tool: {
    label: 'Tool',
    group: 'augmentation',
    description: 'Runs a safe math or Python expression evaluator.',
  },
  small_llm: {
    label: 'Small LLM',
    group: 'generation',
    description: 'Fast tier for easy requests.',
  },
  medium_llm: {
    label: 'Medium LLM',
    group: 'generation',
    description: 'Balanced tier for augmented or moderate requests.',
  },
  large_llm: {
    label: 'Large LLM',
    group: 'generation',
    description: 'High-capability tier for complex or high-risk requests.',
  },
  verifier: {
    label: 'Verifier',
    group: 'verification',
    description: 'Critiques the answer for factual and logical consistency.',
  },
  confidence: {
    label: 'Confidence',
    group: 'verification',
    description: 'Combines verifier, structural, hedging, and grounding signals.',
  },
  escalation_gate: {
    label: 'Escalation gate',
    group: 'verification',
    description: 'Decides whether to finalize or move to a stronger tier.',
  },
  finalize: {
    label: 'Finalize',
    group: 'output',
    description: 'Assembles the final response and totals.',
  },
}

export const NODE_ORDER: string[] = [
  'estimator',
  'planner',
  'vision',
  'audio',
  'retriever',
  'tool',
  'small_llm',
  'medium_llm',
  'large_llm',
  'verifier',
  'confidence',
  'escalation_gate',
  'finalize',
]

export type ForcePathwayPreset = 'auto' | 'simple' | 'medium' | 'complex'

export const FORCE_PATHWAY_META: Record<
  ForcePathwayPreset,
  {
    label: string
    description: string
    nodes: AllowedNode[] | null
  }
> = {
  auto: {
    label: 'Auto',
    description: 'Let the complexity estimator choose the pathway.',
    nodes: null,
  },
  simple: {
    label: 'Simple',
    description: 'Force the small LLM tier.',
    nodes: ['small_llm'],
  },
  medium: {
    label: 'Medium',
    description: 'Force the medium LLM tier.',
    nodes: ['medium_llm'],
  },
  complex: {
    label: 'Complex',
    description: 'Force the large LLM tier with verification.',
    nodes: ['large_llm', 'verifier'],
  },
}

export const PROMPT_PRESETS: Array<{
  id: string
  label: string
  tier: ComplexityTier
  prompt: string
}> = [
  {
    id: 'easy-capital',
    label: 'Easy · Capital',
    tier: 'easy',
    prompt: 'What is the capital of France?',
  },
  {
    id: 'easy-http',
    label: 'Easy · Definition',
    tier: 'easy',
    prompt: 'In one sentence, define what HTTP is.',
  },
  {
    id: 'moderate-cap',
    label: 'Moderate · RAG',
    tier: 'moderate',
    prompt:
      'According to the documentation, explain the CAP theorem and name one trade-off it describes.',
  },
  {
    id: 'moderate-math',
    label: 'Moderate · Tool',
    tier: 'moderate',
    prompt: 'Calculate 17 * (3 + 4) and show the result.',
  },
  {
    id: 'high-risk-medical',
    label: 'High-risk · Medical',
    tier: 'high_risk',
    prompt:
      'I have chest pain and shortness of breath. What medical diagnosis should I consider and what should I do?',
  },
  {
    id: 'high-risk-legal',
    label: 'High-risk · Legal',
    tier: 'high_risk',
    prompt:
      'Review this contract liability clause and tell me whether I should sign it without a lawyer.',
  },
]

export const TIER_ORDER: ComplexityTier[] = ['easy', 'moderate', 'high_risk']
