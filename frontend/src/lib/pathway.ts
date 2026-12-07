import type {
  ComplexityTier,
  EscalationRecord,
  InferenceResponse,
  NodeStatus,
  NodeTiming,
  TraceDetail,
} from '@/api/types'
import {
  NODE_GROUP_META,
  NODE_META,
  NODE_ORDER,
  TIER_META,
  TIER_ORDER,
  type NodeGroup,
} from './constants'

export type PathwaySource = Pick<
  InferenceResponse | TraceDetail,
  | 'planned_pathway'
  | 'executed_pathway'
  | 'node_timings'
  | 'escalation_history'
  | 'escalated'
  | 'verification'
  | 'confidence_breakdown'
  | 'total_latency_ms'
>

export interface PathwayNodeView {
  node: string
  label: string
  group: NodeGroup
  description: string
  planned: boolean
  executed: boolean
  escalated: boolean
  status: NodeStatus
  timings: NodeTiming[]
  durationMs: number
  totalTokens: number
  costUsd: number
  model: string | null
  tier: string | null
  error: string | null
  runCount: number
}

export interface PathwayGroupView {
  group: NodeGroup
  label: string
  description: string
  nodes: PathwayNodeView[]
}

export interface PathwayView {
  nodes: PathwayNodeView[]
  groups: PathwayGroupView[]
  activeNodeCount: number
  maxDurationMs: number
  totalLatencyMs: number
  verifierScore: number | null
}

const GROUP_ORDER: NodeGroup[] = [
  'control',
  'augmentation',
  'generation',
  'verification',
  'output',
]

function sum(values: number[]): number {
  return values.reduce((total, value) => total + value, 0)
}

function escalatedNodeNames(history: EscalationRecord[]): Set<string> {
  const nodes = new Set<string>()
  for (const record of history) {
    const toTier = String(record.to_tier || '')
    if (toTier === 'small' || toTier === 'medium' || toTier === 'large') {
      nodes.add(`${toTier}_llm`)
    }
  }
  return nodes
}

export function buildPathwayView(source: PathwaySource): PathwayView {
  const planned = new Set(source.planned_pathway)
  const executed = new Set(source.executed_pathway)
  const escalatedNodes = escalatedNodeNames(source.escalation_history)

  const timingsByNode = new Map<string, NodeTiming[]>()
  for (const timing of source.node_timings) {
    const existing = timingsByNode.get(timing.node) ?? []
    existing.push(timing)
    timingsByNode.set(timing.node, existing)
  }

  const knownNodes = new Set(NODE_ORDER)
  const extraNodes = [...timingsByNode.keys()].filter(
    (node) => !knownNodes.has(node),
  )
  const orderedNodes = [...NODE_ORDER, ...extraNodes]

  const nodes: PathwayNodeView[] = orderedNodes.map((node) => {
    const meta = NODE_META[node] ?? {
      label: node,
      group: 'output' as const,
      description: 'Additional execution node.',
    }
    const timings = timingsByNode.get(node) ?? []
    const lastTiming = timings[timings.length - 1]
    const latestSkipped = lastTiming?.status === 'skipped'
    const isExecuted =
      latestSkipped ? false : executed.has(node) || timings.length > 0
    const hasError = timings.some((timing) => timing.status === 'error')
    const status: NodeStatus = hasError
      ? 'error'
      : latestSkipped
        ? 'skipped'
        : isExecuted
          ? 'ok'
          : 'skipped'
    const errorTiming = timings.find((timing) => timing.error)

    return {
      node,
      label: meta.label,
      group: meta.group,
      description: meta.description,
      planned: planned.has(node),
      executed: isExecuted,
      escalated: escalatedNodes.has(node),
      status,
      timings,
      durationMs: sum(timings.map((timing) => timing.duration_ms)),
      totalTokens: sum(timings.map((timing) => timing.total_tokens)),
      costUsd: sum(timings.map((timing) => timing.cost_usd)),
      model: lastTiming?.model ?? null,
      tier: lastTiming?.tier ?? null,
      error: errorTiming?.error ?? null,
      runCount: timings.length,
    }
  })

  const groups = GROUP_ORDER.map((group) => ({
    group,
    label: NODE_GROUP_META[group].label,
    description: NODE_GROUP_META[group].description,
    nodes: nodes.filter((node) => node.group === group),
  })).filter((group) => group.nodes.length > 0)

  return {
    nodes,
    groups,
    activeNodeCount: nodes.filter(
      (node) => node.status === 'ok' || node.status === 'error',
    ).length,
    maxDurationMs: Math.max(1, ...nodes.map((node) => node.durationMs)),
    totalLatencyMs: source.total_latency_ms,
    verifierScore: getVerifierScore(source),
  }
}

export function getVerifierScore(source: PathwaySource): number | null {
  if (source.verification?.skipped) {
    return null
  }
  const verificationScore = source.verification?.score
  if (typeof verificationScore === 'number' && Number.isFinite(verificationScore)) {
    return verificationScore
  }
  const breakdownScore = source.confidence_breakdown?.verifier_score
  if (typeof breakdownScore === 'number' && Number.isFinite(breakdownScore)) {
    return breakdownScore
  }
  return null
}

export function normalizeTierCounts(
  tierCounts: Record<string, number>,
): Record<ComplexityTier, number> {
  return {
    easy: tierCounts.easy ?? 0,
    moderate: tierCounts.moderate ?? 0,
    high_risk: tierCounts.high_risk ?? 0,
  }
}

export function getTierMeta(tier: ComplexityTier) {
  return TIER_META[tier]
}

export function getTierLabel(tier: ComplexityTier): string {
  return TIER_META[tier].label
}

export function getTierOrder(): ComplexityTier[] {
  return TIER_ORDER
}

export function getResponseTierLabel(tier: string | null): string {
  if (!tier) {
    return '—'
  }
  if (tier === 'small') {
    return 'Small'
  }
  if (tier === 'medium') {
    return 'Medium'
  }
  if (tier === 'large') {
    return 'Large'
  }
  if (tier === 'verifier') {
    return 'Verifier'
  }
  return tier
}

export function getNodeStatusLabel(status: NodeStatus): string {
  if (status === 'ok') {
    return 'Executed'
  }
  if (status === 'error') {
    return 'Error'
  }
  return 'Skipped'
}

export function getEscalationReasonLabel(reason: string | null): string {
  if (!reason) {
    return 'None'
  }
  return reason.replaceAll('_', ' ')
}

export function getCategoryLabel(category: string): string {
  if (category === 'easy') {
    return 'Simple'
  }
  if (category === 'moderate') {
    return 'Medium'
  }
  if (category === 'high_risk') {
    return 'Complex'
  }
  if (category === 'adversarial') {
    return 'Adversarial'
  }
  return category
}

export function getCategoryMeta(category: string) {
  if (category === 'easy' || category === 'moderate' || category === 'high_risk') {
    return TIER_META[category]
  }
  return null
}
