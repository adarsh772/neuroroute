import { ArrowUpRight, RefreshCw } from 'lucide-react'
import { useMemo } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'

import { Badge, Button, Pagination } from '@/components/ui/primitives'
import { PageHeader } from '@/components/layout/PageHeader'
import { TraceDetailDrawer } from '@/components/traces/TraceDetailDrawer'
import { TraceFilters } from '@/components/traces/TraceFilters'
import { TraceTable } from '@/components/traces/TraceTable'
import { useTraces } from '@/hooks/useTraces'
import { parseTraceFilters, toSearchParams } from '@/lib/url'
import type { TraceListParams } from '@/api/types'

export function TracesPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const navigate = useNavigate()
  const { traceId } = useParams<{ traceId?: string }>()
  const searchKey = searchParams.toString()
  const filters = useMemo(
    () => parseTraceFilters(new URLSearchParams(searchKey)),
    [searchKey],
  )
  const traces = useTraces(filters)

  function updateFilters(next: TraceListParams) {
    setSearchParams(toSearchParams(next), { replace: true })
  }

  function openTrace(id: string) {
    navigate({
      pathname: `/traces/${id}`,
      search: searchKey ? `?${searchKey}` : '',
    })
  }

  function closeTrace() {
    navigate(
      {
        pathname: '/traces',
        search: searchKey ? `?${searchKey}` : '',
      },
      { replace: true },
    )
  }

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Observability"
        title="Trace explorer"
        description="Filter persisted executions, inspect node-level timing, and drill into confidence and escalation decisions."
        actions={
          <>
            <Button
              size="sm"
              variant="secondary"
              onClick={() => void traces.refetch()}
              loading={traces.isFetching}
              leftIcon={<RefreshCw className="size-3.5" />}
            >
              Refresh
            </Button>
            <Link
              to="/infer"
              className="inline-flex h-8 items-center gap-1.5 rounded-md border border-line bg-surface-raised px-3 text-xs font-medium text-foreground transition-colors hover:border-accent/60 hover:text-accent"
            >
              New run
              <ArrowUpRight className="size-3.5" />
            </Link>
          </>
        }
      />

      <TraceFilters
        filters={filters}
        onChange={updateFilters}
        onReset={() => setSearchParams(new URLSearchParams(), { replace: true })}
      />

      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Badge tone="neutral">
            {traces.data?.total.toLocaleString() ?? '—'} traces
          </Badge>
          {traces.isFetching ? (
            <span className="font-mono text-[10px] text-muted">refreshing…</span>
          ) : null}
        </div>
      </div>

      <TraceTable
        data={traces.data}
        loading={traces.isFetching}
        error={traces.error}
        onSelect={openTrace}
        onRetry={() => void traces.refetch()}
      />

      {traces.data && traces.data.total > 0 ? (
        <Pagination
          page={Math.floor((filters.offset ?? 0) / (filters.limit ?? 20))}
          pageSize={filters.limit ?? 20}
          total={traces.data.total}
          onPageChange={(page) =>
            updateFilters({
              ...filters,
              offset: page * (filters.limit ?? 20),
            })
          }
        />
      ) : null}

      <TraceDetailDrawer
        traceId={traceId}
        open={Boolean(traceId)}
        onClose={closeTrace}
      />
    </div>
  )
}
