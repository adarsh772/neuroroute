import { ArrowLeft } from 'lucide-react'
import { Link } from 'react-router-dom'

import { InferenceWorkbench } from '@/components/inference/InferenceWorkbench'
import { PageHeader } from '@/components/layout/PageHeader'

export function ComparePage() {
  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Comparison"
        title="Adaptive vs fixed-large"
        description="Run the same prompt through the router and a fixed large-model baseline. Projected mode is free; measured mode makes one real baseline call."
        actions={
          <Link
            to="/infer"
            className="inline-flex h-10 items-center gap-2 rounded-lg border border-line bg-surface-raised px-4 text-sm font-medium text-foreground transition-colors hover:border-accent/60 hover:text-accent"
          >
            <ArrowLeft className="size-4" />
            Back to playground
          </Link>
        }
      />
      <InferenceWorkbench mode="compare" />
    </div>
  )
}
