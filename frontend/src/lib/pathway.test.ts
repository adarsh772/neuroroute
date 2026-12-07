import { describe, expect, it } from 'vitest'

import type { ConfidenceBreakdown, NodeTiming } from '@/api/types'
import { buildPathwayView, normalizeTierCounts } from './pathway'

const confidence: ConfidenceBreakdown = {
  score: 0.9,
  threshold: 0.8,
  passed: true,
  verifier_score: 0.92,
  structural_score: 1,
  hedging_penalty: 0,
  grounding_bonus: 0,
  signal_penalty: 0,
  verifier_failed: false,
  degraded: false,
  checks: { non_empty: true },
  hedging_flags: [],
  reasons: [],
  caps_applied: [],
}

const timing: NodeTiming = {
  node: 'small_llm',
  status: 'ok',
  started_at: '2026-01-01T00:00:00.000Z',
  duration_ms: 120,
  model: 'ollama/qwen2.5:1.5b',
  tier: 'small',
  prompt_tokens: 10,
  completion_tokens: 20,
  total_tokens: 30,
  cost_usd: 0.0001,
  error: null,
  metadata: {},
}

describe('pathway helpers', () => {
  it('builds grouped pathway state from a trace-like source', () => {
    const view = buildPathwayView({
      planned_pathway: ['estimator', 'small_llm', 'confidence'],
      executed_pathway: ['estimator', 'small_llm', 'confidence'],
      node_timings: [timing],
      escalation_history: [],
      escalated: false,
      verification: null,
      confidence_breakdown: confidence,
      total_latency_ms: 150,
    })

    const small = view.nodes.find((node) => node.node === 'small_llm')
    expect(small?.executed).toBe(true)
    expect(small?.durationMs).toBe(120)
    expect(small?.status).toBe('ok')
    expect(view.verifierScore).toBe(0.92)
    expect(view.activeNodeCount).toBe(3)
    expect(view.groups.length).toBeGreaterThan(0)
  })

  it('normalizes tier counts', () => {
    expect(normalizeTierCounts({ easy: 2, high_risk: 1 })).toEqual({
      easy: 2,
      moderate: 0,
      high_risk: 1,
    })
  })
})
