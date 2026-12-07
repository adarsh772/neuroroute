import { ArrowRight } from 'lucide-react'
import { Link } from 'react-router-dom'

import { InferenceWorkbench } from '@/components/inference/InferenceWorkbench'
import { PageHeader } from '@/components/layout/PageHeader'

export function PlaygroundPage() {
  return (
    <div className="scroll-mt-24 space-y-6">
      <PageHeader
        eyebrow="Playground"
        title="Adaptive inference"
        description="Send a request through the complexity estimator, dynamic pathway, and confidence gate. Every completed run is persisted as a trace."
        actions={
          <Link
            to="/compare"
            className="inline-flex h-10 items-center gap-2 rounded-lg border border-line bg-surface-raised px-4 text-sm font-medium text-foreground transition-colors hover:border-accent/60 hover:text-accent"
          >
            Compare vs fixed-large
            <ArrowRight className="size-4" />
          </Link>
        }
      />
      <InferenceWorkbench mode="infer" />
    </div>
  )
}
