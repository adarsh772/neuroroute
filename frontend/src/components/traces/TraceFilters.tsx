import { Filter, RotateCcw } from 'lucide-react'
import { useEffect, useState } from 'react'

import type { ComplexityTier, TraceListParams } from '@/api/types'
import { Button, Card, Input, Select } from '@/components/ui/primitives'
import { PAGE_SIZE_OPTIONS, TIER_META, TIER_ORDER } from '@/lib/constants'
import { dateTimeLocalToIso, isoToDateTimeLocal } from '@/lib/url'

export function TraceFilters({
  filters,
  onChange,
  onReset,
}: {
  filters: TraceListParams
  onChange: (filters: TraceListParams) => void
  onReset: () => void
}) {
  const [tier, setTier] = useState<ComplexityTier | ''>(
    filters.complexity_tier ?? '',
  )
  const [escalated, setEscalated] = useState(
    filters.escalated === null || filters.escalated === undefined
      ? ''
      : String(filters.escalated),
  )
  const [limit, setLimit] = useState(String(filters.limit ?? 20))
  const [start, setStart] = useState(isoToDateTimeLocal(filters.start))
  const [end, setEnd] = useState(isoToDateTimeLocal(filters.end))

  useEffect(() => {
    setTier(filters.complexity_tier ?? '')
    setEscalated(
      filters.escalated === null || filters.escalated === undefined
        ? ''
        : String(filters.escalated),
    )
    setLimit(String(filters.limit ?? 20))
    setStart(isoToDateTimeLocal(filters.start))
    setEnd(isoToDateTimeLocal(filters.end))
  }, [filters])

  function apply() {
    onChange({
      ...filters,
      limit: Number(limit),
      offset: 0,
      complexity_tier: tier || null,
      escalated: escalated === '' ? null : escalated === 'true',
      start: dateTimeLocalToIso(start),
      end: dateTimeLocalToIso(end),
    })
  }

  return (
    <Card className="p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Filter className="size-4 text-muted" />
          <p className="text-sm font-medium text-foreground">Filters</p>
        </div>
        <Button
          size="sm"
          variant="ghost"
          onClick={onReset}
          leftIcon={<RotateCcw className="size-3.5" />}
        >
          Reset
        </Button>
      </div>

      <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5 xl:items-end">
        <div className="min-w-0">
          <Select
            label="Tier"
            value={tier}
            onChange={(event) => setTier(event.target.value as ComplexityTier | '')}
          >
            <option value="">All tiers</option>
            {TIER_ORDER.map((value) => (
              <option key={value} value={value}>
                {TIER_META[value].label}
              </option>
            ))}
          </Select>
        </div>
        <div className="min-w-0">
          <Select
            label="Escalated"
            value={escalated}
            onChange={(event) => setEscalated(event.target.value)}
          >
            <option value="">Any</option>
            <option value="true">Escalated only</option>
            <option value="false">Not escalated</option>
          </Select>
        </div>
        <div className="min-w-0">
          <Select
            label="Page size"
            value={limit}
            onChange={(event) => setLimit(event.target.value)}
          >
            {PAGE_SIZE_OPTIONS.map((value) => (
              <option key={value} value={value}>
                {value} rows
              </option>
            ))}
          </Select>
        </div>
        <div className="flex min-w-0 flex-col gap-1.5">
          <label
            htmlFor="trace-start"
            className="block text-[11px] font-medium uppercase tracking-[0.08em] text-muted"
          >
            Start
          </label>
          <Input
            id="trace-start"
            type="datetime-local"
            className="min-w-0 [color-scheme:dark]"
            value={start}
            onChange={(event) => setStart(event.target.value)}
          />
        </div>
        <div className="flex min-w-0 flex-col gap-1.5">
          <label
            htmlFor="trace-end"
            className="block text-[11px] font-medium uppercase tracking-[0.08em] text-muted"
          >
            End
          </label>
          <Input
            id="trace-end"
            type="datetime-local"
            className="min-w-0 [color-scheme:dark]"
            value={end}
            onChange={(event) => setEnd(event.target.value)}
          />
        </div>
      </div>
      <div className="mt-3 flex justify-end">
        <Button variant="primary" size="sm" onClick={apply}>
          Apply filters
        </Button>
      </div>
    </Card>
  )
}
