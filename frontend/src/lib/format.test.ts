import { describe, expect, it } from 'vitest'

import {
  formatMs,
  formatPercent,
  formatRatePercent,
  formatScore,
  formatTokens,
  formatUsd,
  truncateWords,
} from './format'

describe('format helpers', () => {
  it('formats USD across magnitudes', () => {
    expect(formatUsd(0)).toBe('$0.0000')
    expect(formatUsd(0.000123)).toBe('$0.000123')
    expect(formatUsd(0.00003)).toBe('$0.000030')
    expect(formatUsd(0.0000002)).toBe('< $0.000001')
    expect(formatUsd(0.0123)).toBe('$0.0123')
    expect(formatUsd(-0.00003)).toBe('-$0.000030')
    expect(formatUsd(1.5)).toBe('$1.50')
  })

  it('formats milliseconds and seconds', () => {
    expect(formatMs(120)).toBe('120 ms')
    expect(formatMs(2500)).toBe('2.50 s')
  })

  it('formats percentages and rates', () => {
    expect(formatPercent(12.345)).toBe('12.3%')
    expect(formatRatePercent(0.5)).toBe('50.0%')
  })

  it('formats tokens and scores', () => {
    expect(formatTokens(1234)).toBe('1,234')
    expect(formatScore(0.876)).toBe('0.88')
    expect(formatScore(null)).toBe('—')
  })

  it('truncates snippets on word boundaries', () => {
    const snippet = truncateWords('one two three four five six', 15)
    expect(snippet.endsWith('...')).toBe(true)
    expect(snippet).not.toContain('fiv...')
  })
})
