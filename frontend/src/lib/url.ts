import type { ComplexityTier, TraceListParams } from '@/api/types'
import { DEFAULT_PAGE_SIZE, PAGE_SIZE_OPTIONS } from './constants'

const VALID_TIERS: ComplexityTier[] = ['easy', 'moderate', 'high_risk']

export function parseTraceFilters(searchParams: URLSearchParams): TraceListParams {
  const limitValue = Number(searchParams.get('limit') ?? DEFAULT_PAGE_SIZE)
  const limit = PAGE_SIZE_OPTIONS.includes(
    limitValue as (typeof PAGE_SIZE_OPTIONS)[number],
  )
    ? limitValue
    : DEFAULT_PAGE_SIZE

  const offsetValue = Number(searchParams.get('offset') ?? 0)
  const offset = Number.isFinite(offsetValue) && offsetValue >= 0 ? offsetValue : 0

  const tierValue = searchParams.get('tier')
  const complexityTier =
    tierValue && VALID_TIERS.includes(tierValue as ComplexityTier)
      ? (tierValue as ComplexityTier)
      : null

  const escalatedValue = searchParams.get('escalated')
  const escalated =
    escalatedValue === 'true'
      ? true
      : escalatedValue === 'false'
        ? false
        : null

  return {
    limit,
    offset,
    complexity_tier: complexityTier,
    escalated,
    start: searchParams.get('start'),
    end: searchParams.get('end'),
  }
}

export function toSearchParams(filters: TraceListParams): URLSearchParams {
  const params = new URLSearchParams()
  if (filters.limit && filters.limit !== DEFAULT_PAGE_SIZE) {
    params.set('limit', String(filters.limit))
  }
  if (filters.offset && filters.offset > 0) {
    params.set('offset', String(filters.offset))
  }
  if (filters.complexity_tier) {
    params.set('tier', filters.complexity_tier)
  }
  if (filters.escalated !== null && filters.escalated !== undefined) {
    params.set('escalated', String(filters.escalated))
  }
  if (filters.start) {
    params.set('start', filters.start)
  }
  if (filters.end) {
    params.set('end', filters.end)
  }
  return params
}

export function dateTimeLocalToIso(value: string): string | null {
  if (!value) {
    return null
  }
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) {
    return null
  }
  return date.toISOString()
}

export function isoToDateTimeLocal(value: string | null | undefined): string {
  if (!value) {
    return ''
  }
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) {
    return ''
  }
  const pad = (part: number) => String(part).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`
}
