import { HealthPanel } from '@/components/metrics/HealthPanel'
import { PageHeader } from '@/components/layout/PageHeader'
import { Card, ErrorState, JsonViewer, SectionHeader, Skeleton } from '@/components/ui/primitives'
import { useHealth } from '@/hooks/useHealth'

export function HealthPage() {
  const health = useHealth()

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Dependencies"
        title="System health"
        description="Database, Ollama, and required model availability. Health endpoints return 200 even when degraded, so the status field is authoritative."
      />

      <HealthPanel />

      <Card className="p-4">
        <SectionHeader
          title="Raw health contract"
          description="The complete /api/v1/health response envelope."
        />
        <div className="mt-3">
          {health.isPending ? (
            <Skeleton className="h-64" />
          ) : health.isError ? (
            <ErrorState
              title="Could not load health"
              error={health.error}
              onRetry={() => void health.refetch()}
            />
          ) : health.data ? (
            <JsonViewer value={health.data} />
          ) : null}
        </div>
      </Card>
    </div>
  )
}
