import { CheckSquare, Square } from 'lucide-react'

import { Badge, Button, Card, SectionHeader } from '@/components/ui/primitives'
import {
  BENCHMARK_PROMPTS,
  BENCHMARK_SUITE_SIZE,
  type BenchmarkCategory,
} from '@/lib/benchmarkPrompts'
import { TIER_META } from '@/lib/constants'
import { cn } from '@/lib/cn'
import { truncate } from '@/lib/format'

const CATEGORY_ORDER: BenchmarkCategory[] = [
  'easy',
  'moderate',
  'high_risk',
  'adversarial',
]

const CATEGORY_META: Record<
  BenchmarkCategory,
  { label: string; shortLabel: string; dotClass: string }
> = {
  easy: {
    label: TIER_META.easy.label,
    shortLabel: TIER_META.easy.shortLabel,
    dotClass: TIER_META.easy.dotClass,
  },
  moderate: {
    label: TIER_META.moderate.label,
    shortLabel: TIER_META.moderate.shortLabel,
    dotClass: TIER_META.moderate.dotClass,
  },
  high_risk: {
    label: TIER_META.high_risk.label,
    shortLabel: TIER_META.high_risk.shortLabel,
    dotClass: TIER_META.high_risk.dotClass,
  },
  adversarial: {
    label: 'Adversarial',
    shortLabel: 'Adversarial',
    dotClass: 'bg-muted',
  },
}

export function BenchmarkPromptSelector({
  selectedIds,
  onChange,
  disabled = false,
}: {
  selectedIds: string[]
  onChange: (ids: string[]) => void
  disabled?: boolean
}) {
  const selected = new Set(selectedIds)
  const allIds = BENCHMARK_PROMPTS.map((prompt) => prompt.id)

  function toggle(id: string) {
    if (selected.has(id)) {
      onChange(selectedIds.filter((value) => value !== id))
    } else {
      onChange([...selectedIds, id])
    }
  }

  function selectCategory(category: BenchmarkCategory) {
    const ids = BENCHMARK_PROMPTS.filter((prompt) => prompt.category === category).map(
      (prompt) => prompt.id,
    )
    const hasAll = ids.every((id) => selected.has(id))
    if (hasAll) {
      onChange(selectedIds.filter((id) => !ids.includes(id)))
    } else {
      onChange([...new Set([...selectedIds, ...ids])])
    }
  }

  return (
    <Card className="p-4">
      <SectionHeader
        title="Prompt subset"
        description={`The default suite is ${BENCHMARK_SUITE_SIZE} prompts across easy, moderate, high-risk, and adversarial categories.`}
        actions={<Badge tone="accent">{selectedIds.length} selected</Badge>}
      />

      <div className="mt-3 flex flex-wrap gap-1.5">
        <Button
          size="sm"
          variant="secondary"
          disabled={disabled}
          onClick={() => onChange(allIds)}
        >
          All {BENCHMARK_SUITE_SIZE}
        </Button>
        {CATEGORY_ORDER.map((tier) => (
          <Button
            key={tier}
            size="sm"
            variant="ghost"
            disabled={disabled}
            onClick={() => selectCategory(tier)}
          >
            {CATEGORY_META[tier].shortLabel}
          </Button>
        ))}
        <Button
          size="sm"
          variant="ghost"
          disabled={disabled}
          onClick={() => onChange([])}
        >
          Clear
        </Button>
      </div>

      <div className="mt-3 space-y-4">
        {CATEGORY_ORDER.map((tier) => {
          const prompts = BENCHMARK_PROMPTS.filter(
            (prompt) => prompt.category === tier,
          )
          return (
            <div key={tier}>
              <div className="flex items-center gap-2">
                <span className={cn('size-1.5 rounded-full', CATEGORY_META[tier].dotClass)} />
                <p className="text-[10px] font-medium uppercase tracking-[0.08em] text-muted">
                  {CATEGORY_META[tier].label} · {prompts.length}
                </p>
              </div>
              <div className="mt-1.5 space-y-1">
                {prompts.map((prompt) => {
                  const checked = selected.has(prompt.id)
                  return (
                    <button
                      key={prompt.id}
                      type="button"
                      disabled={disabled}
                      onClick={() => toggle(prompt.id)}
                      className={cn(
                        'flex w-full items-start gap-2 rounded-md border px-2.5 py-2 text-left transition-colors disabled:cursor-not-allowed disabled:opacity-50',
                        checked
                          ? 'border-accent/30 bg-accent/5'
                          : 'border-line bg-background/30 hover:border-muted/40',
                      )}
                    >
                      {checked ? (
                        <CheckSquare className="mt-0.5 size-3.5 shrink-0 text-accent" />
                      ) : (
                        <Square className="mt-0.5 size-3.5 shrink-0 text-muted" />
                      )}
                      <span className="min-w-0">
                        <span className="block font-mono text-[10px] text-muted-strong">
                          {prompt.id}
                        </span>
                        <span className="mt-0.5 block text-[11px] leading-5 text-muted">
                          {truncate(prompt.prompt, 112)}
                        </span>
                      </span>
                    </button>
                  )
                })}
              </div>
            </div>
          )
        })}
      </div>
    </Card>
  )
}
