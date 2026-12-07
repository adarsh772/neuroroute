import { Activity, AlertTriangle, WifiOff } from 'lucide-react'

import { useHealth } from '@/hooks/useHealth'
import { cn } from '@/lib/cn'
import { Badge, StatusDot, Tooltip } from '@/components/ui/primitives'

export function HealthBadge({ compact = false }: { compact?: boolean }) {
  const health = useHealth()

  if (health.isPending) {
    return (
      <Badge tone="neutral">
        <StatusDot tone="neutral" />
        Checking API
      </Badge>
    )
  }

  if (health.isError) {
    return (
      <Tooltip content="The dashboard could not reach the NeuroRoute API. Start the backend on port 8000.">
        <Badge tone="error">
          <WifiOff className="size-3" />
          API offline
        </Badge>
      </Tooltip>
    )
  }

  const data = health.data
  const isHealthy = data.status === 'ok'
  const missing = data.provider.missing_models
  const ollamaConfigured = data.providers?.ollama?.configured ?? false
  const ollamaDetail = ollamaConfigured
    ? data.ollama.reachable
      ? `Ollama ${data.ollama.latency_ms.toFixed(1)} ms`
      : 'Ollama unreachable'
    : 'Ollama optional (disabled)'
  const modelDetail =
    missing.length > 0
      ? `Missing models: ${missing.join(', ')}`
      : `${data.provider.required_models.length} required models available`

  return (
    <Tooltip
      content={`Database ${
        data.database.reachable ? 'reachable' : 'unreachable'
      } · ${ollamaDetail} · ${modelDetail}`}
    >
      <Badge tone={isHealthy ? 'success' : 'warning'} className={cn(compact && 'px-2')}>
        {isHealthy ? (
          <Activity className="size-3" />
        ) : (
          <AlertTriangle className="size-3" />
        )}
        {isHealthy ? 'API healthy' : 'API degraded'}
      </Badge>
    </Tooltip>
  )
}
