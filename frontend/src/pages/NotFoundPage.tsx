import { ArrowLeft, Compass } from 'lucide-react'
import { Link } from 'react-router-dom'

import { EmptyState } from '@/components/ui/primitives'

export function NotFoundPage() {
  return (
    <div className="flex min-h-[60vh] items-center justify-center">
      <EmptyState
        icon={<Compass className="size-4" />}
        title="Page not found"
        description="The dashboard route you requested does not exist."
        action={
          <Link
            to="/infer"
            className="inline-flex h-9 items-center gap-2 rounded-lg border border-line bg-surface-raised px-3 text-xs font-medium text-foreground transition-colors hover:border-accent/60 hover:text-accent"
          >
            <ArrowLeft className="size-3.5" />
            Back to playground
          </Link>
        }
      />
    </div>
  )
}
