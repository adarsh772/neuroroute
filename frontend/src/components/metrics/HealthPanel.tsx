import { Activity, Database, RefreshCw, Server, Wifi, WifiOff } from 'lucide-react'
import type { ReactNode } from 'react'

import { useHealth } from '@/hooks/useHealth'
import { Badge, Button, Card, ErrorState, SectionHeader, Skeleton, StatusDot } from '@/components/ui/primitives'
import { formatDateTime, formatMs } from '@/lib/format'

function pluralize(count: number, singular: string, plural = `${singular}s`): string {
  return `${count} ${count === 1 ? singular : plural}`
}

export function HealthPanel() {
  const health = useHealth()
  const models = Array.from(
    new Set([
      ...(health.data?.provider.required_models ?? []),
      ...(health.data?.ollama.models ?? []),
    ]),
  )

  return (
    <Card className="p-4">
      <SectionHeader
        title="System health"
        description="Live database and provider dependency checks. Health is polled every 15 seconds."
        actions={
          <Button
            size="sm"
            variant="secondary"
            onClick={() => void health.refetch()}
            loading={health.isFetching}
            leftIcon={<RefreshCw className="size-3.5" />}
          >
            Refresh
          </Button>
        }
      />

      {health.isPending ? (
        <div className="mt-4 grid gap-2 sm:grid-cols-3">
          <Skeleton className="h-24" />
          <Skeleton className="h-24" />
          <Skeleton className="h-24" />
        </div>
      ) : health.isError ? (
        <div className="mt-4">
          <ErrorState
            compact
            title="Health check failed"
            error={health.error}
            onRetry={() => void health.refetch()}
          />
        </div>
      ) : (
        <div className="mt-4 space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone={health.data.status === 'ok' ? 'success' : 'warning'}>
              <StatusDot tone={health.data.status === 'ok' ? 'ok' : 'warn'} />
              {health.data.status}
            </Badge>
            <span className="font-mono text-[10px] text-muted">
              version {health.data.version} · uptime {formatMs(health.data.uptime_s * 1000)}
            </span>
            <span className="font-mono text-[10px] text-muted">
              checked {formatDateTime(new Date().toISOString())}
            </span>
          </div>

          <div className="grid gap-2 sm:grid-cols-3">
            <DependencyCard
              icon={<Database className="size-4" />}
              label="Database"
              status={health.data.database.status}
              healthy={health.data.database.reachable}
              detail={health.data.database.reachable ? 'Reachable' : 'Unreachable'}
            />
            <DependencyCard
              icon={<Server className="size-4" />}
              label="Ollama"
              status={health.data.ollama.status}
              healthy={
                health.data.ollama.reachable ||
                health.data.ollama.status === 'unconfigured'
              }
              detail={
                health.data.ollama.reachable
                  ? `${formatMs(health.data.ollama.latency_ms)} · ${pluralize(
                      health.data.ollama.models.length,
                      'model',
                    )}`
                  : health.data.ollama.status === 'unconfigured'
                    ? 'Optional local provider disabled'
                    : health.data.ollama.error ?? 'Unreachable'
              }
            />
            <DependencyCard
              icon={<Activity className="size-4" />}
              label="Provider models"
              status={health.data.provider.status}
              healthy={health.data.provider.status === 'ok'}
              detail={
                health.data.provider.missing_models.length === 0
                  ? `${pluralize(
                      health.data.provider.required_models.length,
                      'required model',
                    )} available`
                  : `Missing: ${health.data.provider.missing_models.join(', ')}`
              }
            />
          </div>

          <div className="rounded-lg border border-line bg-background/40 p-3">
            <p className="text-[10px] font-medium uppercase tracking-[0.08em] text-muted">
              Models
            </p>
            <div className="mt-1.5 flex flex-wrap gap-1.5">
              {models.length > 0 ? (
                models.map((model) => (
                  <Badge key={model} tone="neutral">
                    {model}
                  </Badge>
                ))
              ) : (
                <span className="text-xs text-muted">No models reported.</span>
              )}
            </div>
          </div>

          {Object.keys(health.data.providers ?? {}).length > 0 ? (
            <div className="space-y-2">
              <p className="text-[10px] font-medium uppercase tracking-[0.08em] text-muted">
                Hosted providers
              </p>
              <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
                {Object.entries(health.data.providers ?? {}).map(([name, provider]) => (
                  <DependencyCard
                    key={name}
                    icon={<Server className="size-4" />}
                    label={name}
                    status={provider.status}
                    healthy={
                      provider.configured && provider.status !== 'unreachable'
                    }
                    detail={
                      provider.configured
                        ? provider.missing_models.length === 0
                          ? `${pluralize(provider.models.length, 'model')} available${
                              provider.latency_ms > 0
                                ? ` · ${formatMs(provider.latency_ms)}`
                                : ''
                            }`
                          : `Missing: ${provider.missing_models.join(', ')}`
                        : provider.error ?? 'No API key configured'
                    }
                  />
                ))}
              </div>
            </div>
          ) : null}
        </div>
      )}
    </Card>
  )
}

function DependencyCard({
  icon,
  label,
  status,
  healthy,
  detail,
}: {
  icon: ReactNode
  label: string
  status: string
  healthy: boolean
  detail: string
}) {
  return (
    <div className="rounded-lg border border-line bg-background/40 p-3">
      <div className="flex items-center justify-between gap-2">
        <span className="flex items-center gap-2 text-xs font-medium text-foreground">
          <span className="text-muted">{icon}</span>
          {label}
        </span>
        {healthy ? (
          <Wifi className="size-3.5 text-easy" />
        ) : (
          <WifiOff className="size-3.5 text-high-risk" />
        )}
      </div>
      <p className="mt-2 font-mono text-[10px] uppercase tracking-[0.08em] text-muted">
        {status}
      </p>
      <p className="mt-1 break-words text-xs leading-5 text-muted-strong">{detail}</p>
    </div>
  )
}
