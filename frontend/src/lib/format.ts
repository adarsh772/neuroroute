const usdFormatter = new Intl.NumberFormat('en-US', {
  style: 'currency',
  currency: 'USD',
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
})

const compactNumberFormatter = new Intl.NumberFormat('en-US', {
  notation: 'compact',
  maximumFractionDigits: 1,
})

const integerFormatter = new Intl.NumberFormat('en-US', {
  maximumFractionDigits: 0,
})

const dateTimeFormatter = new Intl.DateTimeFormat('en-US', {
  month: 'short',
  day: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
  second: '2-digit',
})

const dateFormatter = new Intl.DateTimeFormat('en-US', {
  month: 'short',
  day: 'numeric',
  year: 'numeric',
})

export function formatUsd(value: number): string {
  if (!Number.isFinite(value)) {
    return '—'
  }
  const absolute = Math.abs(value)
  if (absolute === 0) {
    return '$0.0000'
  }
  if (absolute >= 1) {
    return usdFormatter.format(value)
  }
  const sign = value < 0 ? '-' : ''
  if (absolute >= 0.01) {
    return `${sign}$${absolute.toFixed(4)}`
  }
  if (absolute >= 0.000001) {
    return `${sign}$${absolute.toFixed(6)}`
  }
  return value < 0 ? '> -$0.000001' : '< $0.000001'
}

export function formatMs(value: number): string {
  if (!Number.isFinite(value)) {
    return '—'
  }
  if (Math.abs(value) >= 1_000) {
    return `${(value / 1_000).toFixed(2)} s`
  }
  return `${value.toFixed(value >= 100 ? 0 : 1)} ms`
}

export function formatPercent(value: number, digits = 1): string {
  if (!Number.isFinite(value)) {
    return '—'
  }
  return `${value.toFixed(digits)}%`
}

export function formatRatePercent(value: number, digits = 1): string {
  if (!Number.isFinite(value)) {
    return '—'
  }
  return `${(value * 100).toFixed(digits)}%`
}

export function formatTokens(value: number): string {
  if (!Number.isFinite(value)) {
    return '—'
  }
  return integerFormatter.format(value)
}

export function formatCompactNumber(value: number): string {
  if (!Number.isFinite(value)) {
    return '—'
  }
  return compactNumberFormatter.format(value)
}

export function formatDateTime(value: string | null | undefined): string {
  if (!value) {
    return '—'
  }
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) {
    return value
  }
  return dateTimeFormatter.format(date)
}

export function formatDate(value: string | null | undefined): string {
  if (!value) {
    return '—'
  }
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) {
    return value
  }
  return dateFormatter.format(date)
}

export function formatDurationSeconds(value: number): string {
  if (!Number.isFinite(value) || value < 0) {
    return '0s'
  }
  const minutes = Math.floor(value / 60)
  const seconds = Math.floor(value % 60)
  if (minutes > 0) {
    return `${minutes}m ${seconds.toString().padStart(2, '0')}s`
  }
  return `${seconds}s`
}

export function truncate(value: string, maxLength = 120): string {
  if (value.length <= maxLength) {
    return value
  }
  return `${value.slice(0, Math.max(0, maxLength - 1)).trimEnd()}…`
}

export function truncateWords(value: string, maxLength = 220): string {
  const cleaned = value.replace(/\s+/g, ' ').trim()
  if (cleaned.length <= maxLength) {
    return cleaned
  }
  const slice = cleaned.slice(0, maxLength)
  const boundary = slice.lastIndexOf(' ')
  const cut = boundary >= Math.floor(maxLength * 0.6) ? slice.slice(0, boundary) : slice
  return `${cut.trimEnd().replace(/[ ,.;:!?-]+$/, '')}...`
}

export function formatScore(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return '—'
  }
  return value.toFixed(2)
}
