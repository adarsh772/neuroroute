import { Gauge, RefreshCw } from 'lucide-react'

import type { CalibrationParams } from '@/api/types'
import { CalibrationChart } from '@/components/charts/CalibrationChart'
import {
  Badge,
  Button,
  Card,
  ErrorState,
  SectionHeader,
  Skeleton,
} from '@/components/ui/primitives'
import { useCalibration } from '@/hooks/useCalibration'
import { formatPercent, formatScore } from '@/lib/format'

export function CalibrationPanel({ params }: { params: CalibrationParams }) {
  const calibration = useCalibration(params)
  const ece = calibration.data?.ece ?? 0
  const tone = ece <= 0.1 ? 'success' : ece <= 0.2 ? 'warning' : 'error'

  return (
    <Card className="p-4">
      <SectionHeader
        title="Confidence calibration"
        description="Reliability diagram of gate confidence against pass rate. Lower ECE is better."
        actions={
          <div className="flex items-center gap-2">
            <Badge tone={tone}>
              <Gauge className="size-3" />
              ECE {formatScore(ece)}
            </Badge>
            <Button
              size="sm"
              variant="ghost"
              onClick={() => void calibration.refetch()}
              loading={calibration.isFetching}
              leftIcon={<RefreshCw className="size-3.5" />}
            >
              Refresh
            </Button>
          </div>
        }
      />

      <div className="mt-3 grid gap-4 lg:grid-cols-[1.2fr_0.8fr] lg:items-center">
        {calibration.isPending ? (
          <Skeleton className="h-60" />
        ) : calibration.isError ? (
          <ErrorState
            compact
            title="Could not load calibration"
            error={calibration.error}
            onRetry={() => void calibration.refetch()}
          />
        ) : (
          <CalibrationChart curve={calibration.data?.curve ?? []} />
        )}
        <div className="space-y-2 text-xs text-muted">
          <Row label="Samples" value={(calibration.data?.total_requests ?? 0).toLocaleString()} />
          <Row label="Bins" value={String(calibration.data?.bins ?? 10)} />
          <Row label="Expected calibration error" value={formatScore(ece)} />
          <Row
            label="Pass rate in window"
            value={formatPercent(
              (calibration.data?.curve ?? []).reduce(
                (sum, bin) => sum + (bin.accuracy ?? 0) * (bin.count ?? 0),
                0,
              ) * 100,
            )}
          />
          <p className="pt-2 leading-5">
            Calibration uses the confidence gate outcome as the correctness proxy. A
            reliability curve above the diagonal means the router is under-confident;
            below it means it is over-confident.
          </p>
        </div>
      </div>
    </Card>
  )
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between gap-3 rounded-lg border border-line bg-background/40 px-3 py-2">
      <span>{label}</span>
      <span className="font-mono text-foreground">{value}</span>
    </div>
  )
}
