import { ArrowUpRight, ChevronRight, CircleSlash2 } from 'lucide-react'
import { useState } from 'react'

import { Badge, Card, JsonViewer, SectionHeader } from '@/components/ui/primitives'
import { cn } from '@/lib/cn'
import { formatMs, formatScore, formatTokens, formatUsd } from '@/lib/format'
import {
  buildPathwayView,
  getNodeStatusLabel,
  type PathwayNodeView,
  type PathwaySource,
} from '@/lib/pathway'

export function PathwayGraph({ source }: { source: PathwaySource }) {
  const view = buildPathwayView(source)
  const [selectedNode, setSelectedNode] = useState<string | null>(null)

  return (
    <Card className="p-4">
      <SectionHeader
        title="Dynamic pathway"
        description="Active, skipped, and escalated nodes from the persisted execution trace."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone="accent">
              {view.activeNodeCount} active · {source.node_timings.length} records
            </Badge>
            <Badge tone="neutral">{formatMs(view.totalLatencyMs)} total</Badge>
            <Badge tone={view.verifierScore === null ? 'neutral' : 'success'}>
              verifier {formatScore(view.verifierScore)}
            </Badge>
          </div>
        }
      />

      <div className="mt-4 space-y-2">
        {view.groups.map((group, index) => (
          <div key={group.group} className="flex flex-col gap-2 sm:flex-row sm:items-start">
            <div className="w-32 shrink-0 pt-1">
              <p className="text-[11px] font-medium uppercase tracking-[0.08em] text-muted">
                {group.label}
              </p>
              <p className="mt-0.5 hidden text-[10px] leading-4 text-muted/70 sm:block">
                {group.description}
              </p>
            </div>
            <div className="flex min-w-0 flex-1 flex-wrap items-stretch gap-2">
              {group.nodes.map((node, nodeIndex) => (
                <div key={node.node} className="flex items-center gap-2">
                  <PathwayNodeCard
                    node={node}
                    selected={selectedNode === node.node}
                    onSelect={() =>
                      setSelectedNode((current) =>
                        current === node.node ? null : node.node,
                      )
                    }
                  />
                  {nodeIndex < group.nodes.length - 1 ? (
                    <ChevronRight className="size-3.5 shrink-0 text-muted/50" />
                  ) : null}
                </div>
              ))}
              {index < view.groups.length - 1 ? (
                <ChevronRight className="mt-5 hidden size-3.5 shrink-0 text-muted/30 lg:block" />
              ) : null}
            </div>
          </div>
        ))}
      </div>

      {selectedNode ? (
        <SelectedNodeDetails
          node={view.nodes.find((node) => node.node === selectedNode)}
        />
      ) : null}
    </Card>
  )
}

function PathwayNodeCard({
  node,
  selected,
  onSelect,
}: {
  node: PathwayNodeView
  selected: boolean
  onSelect: () => void
}) {
  return (
    <button
      type="button"
      onClick={onSelect}
      aria-pressed={selected}
      title={node.description}
      className={cn(
        'w-full min-w-36 max-w-56 rounded-lg border p-2.5 text-left transition-colors',
        node.executed
          ? 'border-line bg-surface-raised hover:border-accent/40'
          : 'border-dashed border-line/70 bg-background/30 text-muted opacity-70 hover:opacity-100',
        node.status === 'error' && 'border-high-risk/40 bg-high-risk/5',
        selected && 'border-accent/60 ring-1 ring-accent/20',
      )}
    >
      <div className="flex items-start justify-between gap-2">
        <span className="flex min-w-0 items-center gap-1.5">
          <span
            className={cn(
              'size-1.5 shrink-0 rounded-full',
              node.status === 'error'
                ? 'bg-high-risk'
                : node.executed
                  ? 'bg-accent'
                  : 'bg-muted/50',
            )}
          />
          <span className="truncate text-xs font-medium text-foreground">
            {node.label}
          </span>
          {node.escalated ? (
            <ArrowUpRight className="size-3 shrink-0 text-moderate" />
          ) : null}
        </span>
        {node.timings.length > 0 ? (
          <Badge
            tone={
              node.status === 'error'
                ? 'error'
                : node.status === 'skipped'
                  ? 'neutral'
                  : 'success'
            }
          >
            {getNodeStatusLabel(node.status)}
          </Badge>
        ) : (
          <CircleSlash2 className="size-3 text-muted/50" />
        )}
      </div>
      <div className="mt-1.5 flex items-center gap-2 font-mono text-[10px] text-muted">
        <span>{node.executed ? formatMs(node.durationMs) : 'skipped'}</span>
        {node.runCount > 1 ? <span>×{node.runCount}</span> : null}
        {node.totalTokens > 0 ? <span>{formatTokens(node.totalTokens)} tok</span> : null}
      </div>
      {node.model ? (
        <p className="mt-1 truncate font-mono text-[10px] text-muted/80">{node.model}</p>
      ) : null}
    </button>
  )
}

function SelectedNodeDetails({ node }: { node: PathwayNodeView | undefined }) {
  if (!node) {
    return null
  }
  return (
    <div className="mt-4 rounded-lg border border-line bg-background/40 p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <p className="text-sm font-medium text-foreground">{node.label}</p>
          <p className="mt-0.5 text-xs text-muted">{node.description}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Badge tone="neutral">{formatMs(node.durationMs)}</Badge>
          <Badge tone="neutral">{formatTokens(node.totalTokens)} tokens</Badge>
          <Badge tone="neutral">{formatUsd(node.costUsd)}</Badge>
        </div>
      </div>
      {node.error ? (
        <p className="mt-2 rounded-md border border-high-risk/30 bg-high-risk/5 p-2 text-xs text-high-risk">
          {node.error}
        </p>
      ) : null}
      {node.timings.length > 0 ? (
        <div className="mt-3 space-y-2">
          {node.timings.map((timing, index) => (
            <div key={`${timing.node}-${index}`} className="rounded-md border border-line/70 p-2">
              <div className="flex flex-wrap items-center gap-2 text-[10px] text-muted">
                <span className="font-mono">{timing.started_at}</span>
                <span>{formatMs(timing.duration_ms)}</span>
                <span>{timing.status}</span>
              </div>
              {Object.keys(timing.metadata).length > 0 ? (
                <JsonViewer value={timing.metadata} className="mt-2" />
              ) : null}
            </div>
          ))}
        </div>
      ) : null}
    </div>
  )
}
