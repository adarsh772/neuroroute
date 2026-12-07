import { useTrace } from '@/hooks/useTrace'
import { ErrorState, Skeleton } from '@/components/ui/primitives'
import { Drawer } from '@/components/ui/Drawer'
import { TraceDetailPanel } from './TraceDetailPanel'

export function TraceDetailDrawer({
  traceId,
  open,
  onClose,
}: {
  traceId: string | undefined
  open: boolean
  onClose: () => void
}) {
  const trace = useTrace(traceId)

  return (
    <Drawer
      open={open}
      onClose={onClose}
      title={trace.data ? `Trace ${trace.data.trace_id.slice(0, 8)}` : 'Trace detail'}
      description={
        trace.data
          ? `${trace.data.complexity_tier} · ${trace.data.executed_pathway.length} executed nodes`
          : 'Loading the full persisted execution trace.'
      }
    >
      {trace.isPending ? (
        <div className="space-y-3">
          <Skeleton className="h-8 w-56" />
          <Skeleton className="h-32" />
          <Skeleton className="h-64" />
        </div>
      ) : trace.isError ? (
        <ErrorState
          title="Could not load trace"
          error={trace.error}
          onRetry={() => void trace.refetch()}
        />
      ) : trace.data ? (
        <TraceDetailPanel trace={trace.data} />
      ) : null}
    </Drawer>
  )
}
