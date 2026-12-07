import { CalendarRange, RotateCcw } from 'lucide-react'
import { useEffect, useState } from 'react'

import { Button, Card, Input } from '@/components/ui/primitives'
import { dateTimeLocalToIso, isoToDateTimeLocal } from '@/lib/url'

export function DateRangeFilter({
  start,
  end,
  onApply,
  onClear,
}: {
  start: string | null
  end: string | null
  onApply: (start: string | null, end: string | null) => void
  onClear: () => void
}) {
  const [startLocal, setStartLocal] = useState(isoToDateTimeLocal(start))
  const [endLocal, setEndLocal] = useState(isoToDateTimeLocal(end))

  useEffect(() => {
    setStartLocal(isoToDateTimeLocal(start))
    setEndLocal(isoToDateTimeLocal(end))
  }, [start, end])

  function applyPreset(hours: number | null) {
    if (hours === null) {
      setStartLocal('')
      setEndLocal('')
      onClear()
      return
    }
    const endDate = new Date()
    const startDate = new Date(endDate.getTime() - hours * 60 * 60 * 1000)
    const nextStart = isoToDateTimeLocal(startDate.toISOString())
    const nextEnd = isoToDateTimeLocal(endDate.toISOString())
    setStartLocal(nextStart)
    setEndLocal(nextEnd)
    onApply(dateTimeLocalToIso(nextStart), dateTimeLocalToIso(nextEnd))
  }

  return (
    <Card className="p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <CalendarRange className="size-4 text-muted" />
          <p className="text-sm font-medium text-foreground">Time window</p>
        </div>
        <div className="flex flex-wrap gap-1.5">
          <Button size="sm" variant="ghost" onClick={() => applyPreset(24)}>
            Last 24h
          </Button>
          <Button size="sm" variant="ghost" onClick={() => applyPreset(24 * 7)}>
            Last 7d
          </Button>
          <Button size="sm" variant="ghost" onClick={() => applyPreset(null)}>
            All time
          </Button>
        </div>
      </div>

      <div className="mt-3 grid gap-3 sm:grid-cols-[1fr_1fr_auto] sm:items-end">
        <div className="flex flex-col gap-1.5">
          <label
            htmlFor="start"
            className="block text-[11px] font-medium uppercase tracking-[0.08em] text-muted"
          >
            Start
          </label>
          <Input
            id="start"
            type="datetime-local"
            value={startLocal}
            onChange={(event) => setStartLocal(event.target.value)}
          />
        </div>
        <div className="flex flex-col gap-1.5">
          <label
            htmlFor="end"
            className="block text-[11px] font-medium uppercase tracking-[0.08em] text-muted"
          >
            End
          </label>
          <Input
            id="end"
            type="datetime-local"
            value={endLocal}
            onChange={(event) => setEndLocal(event.target.value)}
          />
        </div>
        <div className="flex gap-2">
          <Button
            variant="primary"
            onClick={() =>
              onApply(dateTimeLocalToIso(startLocal), dateTimeLocalToIso(endLocal))
            }
          >
            Apply
          </Button>
          <Button
            variant="ghost"
            onClick={() => {
              setStartLocal('')
              setEndLocal('')
              onClear()
            }}
            leftIcon={<RotateCcw className="size-3.5" />}
          >
            Reset
          </Button>
        </div>
      </div>
    </Card>
  )
}
