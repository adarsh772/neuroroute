import { ExternalLink, ShieldQuestion } from 'lucide-react'
import { Link } from 'react-router-dom'

import type { BenchmarkRunResponse } from '@/api/types'
import { Badge, Card, SectionHeader } from '@/components/ui/primitives'
import { formatMs, formatPercent, formatScore, formatUsd, truncate } from '@/lib/format'
import { getCategoryLabel, getCategoryMeta } from '@/lib/pathway'

export function BenchmarkResultsTable({
  result,
  tracesPersisted,
}: {
  result: BenchmarkRunResponse
  tracesPersisted: boolean
}) {
  return (
    <Card className="overflow-hidden">
      <div className="p-4 pb-0">
        <SectionHeader
          title="Prompt results"
          description="Per-prompt adaptive cost, latency, confidence, and escalation flags."
          actions={<Badge tone="neutral">{result.results.length} prompts</Badge>}
        />
      </div>
      <div className="mt-3 overflow-x-auto">
        <table className="w-full min-w-[960px] border-collapse text-left">
          <thead>
            <tr className="border-y border-line bg-background/40 text-[10px] uppercase tracking-[0.08em] text-muted">
              <th className="px-3 py-2.5 font-medium">Prompt</th>
              <th className="px-3 py-2.5 font-medium">Category</th>
              <th className="px-3 py-2.5 font-medium">Adaptive</th>
              <th className="px-3 py-2.5 font-medium">Fixed</th>
              <th className="px-3 py-2.5 font-medium">Latency</th>
              <th className="px-3 py-2.5 font-medium">Confidence</th>
              <th className="px-3 py-2.5 font-medium">Accuracy</th>
<th className="px-3 py-2.5 font-medium">Stop</th>
<th className="px-3 py-2.5 font-medium">Flags</th>
              <th className="px-3 py-2.5 font-medium">Trace</th>
            </tr>
          </thead>
          <tbody>
            {result.results.map((item) => {
              const category = getCategoryMeta(item.category)
              return (
                <tr key={item.prompt_id} className="border-b border-line/60 text-xs last:border-0">
                  <td className="max-w-72 px-3 py-3">
                    <p className="font-mono text-[10px] text-muted-strong">{item.prompt_id}</p>
                    <p className="mt-0.5 truncate text-muted">{truncate(item.prompt, 88)}</p>
                  </td>
                  <td className="px-3 py-3">
                    <Badge
                      tone={
                        item.category === 'easy'
                          ? 'easy'
                          : item.category === 'moderate'
                            ? 'moderate'
                            : item.category === 'adversarial'
                              ? 'warning'
                              : 'highRisk'
                      }
                    >
                      {getCategoryLabel(item.category)}
                    </Badge>
                    {category || item.category === 'adversarial' ? null : (
                      <span className="ml-1 text-muted">{item.category}</span>
                    )}
                  </td>
                  <td className="px-3 py-3 font-mono text-[11px] text-muted-strong">
                    {formatUsd(item.adaptive_cost_usd)}
                  </td>
                  <td className="px-3 py-3 font-mono text-[11px] text-muted-strong">
                    {formatUsd(item.baseline_cost_usd)}
                  </td>
                  <td className="px-3 py-3 font-mono text-[11px] text-muted-strong">
                    <p>{formatMs(item.adaptive_latency_ms)}</p>
                    <p className="text-[10px] text-muted">
                      base {formatMs(item.baseline_latency_ms)}
                    </p>
                  </td>
                  <td className="px-3 py-3">
                    <span className="font-mono text-[11px] text-muted-strong">
                      {formatScore(item.confidence_score)}
                    </span>
                    <div className="mt-1">
                      <Badge tone={item.confidence_passed ? 'success' : 'error'}>
                        {item.confidence_passed ? 'pass' : 'fail'}
                      </Badge>
                    </div>
                  </td>
                  <td className="px-3 py-3 font-mono text-[11px] text-muted-strong">
                    {formatPercent(item.combined_accuracy * 100)}
                  </td>
                  <td className="px-3 py-3 font-mono text-[11px] text-muted">
                    {item.stop_reason.replace(/_/g, ' ')}
                  </td>
                  <td className="px-3 py-3">
                    <div className="flex flex-wrap gap-1">
                      {item.escalated ? <Badge tone="warning">escalated</Badge> : null}
                      {item.degraded ? <Badge tone="error">degraded</Badge> : null}
                      {item.cache_hit ? <Badge tone="success">cached</Badge> : null}
                      {!item.escalated && !item.degraded ? (
                        <Badge tone="neutral">clean</Badge>
                      ) : null}
                    </div>
                  </td>
                  <td className="px-3 py-3">
                    {item.trace_id && tracesPersisted ? (
                      <Link
                        to={`/traces/${item.trace_id}`}
                        className="inline-flex items-center gap-1 text-[11px] text-accent hover:underline"
                      >
                        open <ExternalLink className="size-3" />
                      </Link>
                    ) : (
                      <span className="inline-flex items-center gap-1 text-[10px] text-muted">
                        <ShieldQuestion className="size-3" />
                        not persisted
                      </span>
                    )}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </Card>
  )
}
