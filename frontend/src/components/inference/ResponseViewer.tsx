import { FileText, Fingerprint } from 'lucide-react'
import { useState } from 'react'

import type { InferenceResponse } from '@/api/types'
import {
  Badge,
  Card,
  CopyButton,
  JsonViewer,
  SectionHeader,
  Tabs,
} from '@/components/ui/primitives'
import { formatDateTime } from '@/lib/format'

type ViewerTab = 'answer' | 'json' | 'ids'

export function ResponseViewer({ result }: { result: InferenceResponse }) {
  const [tab, setTab] = useState<ViewerTab>('answer')

  return (
    <Card className="p-4">
      <SectionHeader
        title="Response"
        description="Final answer and the raw response contract."
        actions={
          <div className="flex items-center gap-2">
            <CopyButton value={result.final_response} label="Copy answer" />
            <Tabs
              value={tab}
              onChange={setTab}
              items={[
                { id: 'answer', label: 'Answer', count: undefined },
                { id: 'json', label: 'JSON' },
                { id: 'ids', label: 'IDs' },
              ]}
            />
          </div>
        }
      />

      <div className="mt-4">
        {tab === 'answer' ? (
          <div className="rounded-lg border border-line bg-background/40 p-4">
            <div className="mb-3 flex flex-wrap gap-1.5">
              <Badge tone="accent">
                <FileText className="size-3" />
                final response
              </Badge>
              <Badge tone="neutral">{result.final_response.length} chars</Badge>
            </div>
            <div className="whitespace-pre-wrap text-sm leading-7 text-foreground">
              {result.final_response || (
                <span className="text-muted">No final response text was returned.</span>
              )}
            </div>
          </div>
        ) : null}
        {tab === 'json' ? <JsonViewer value={result} /> : null}
        {tab === 'ids' ? (
          <div className="rounded-lg border border-line bg-background/40 p-4">
            <p className="flex items-center gap-1.5 text-[10px] font-medium uppercase tracking-[0.08em] text-muted">
              <Fingerprint className="size-3" />
              Trace identity
            </p>
            <dl className="mt-3 grid gap-3 text-xs sm:grid-cols-2">
              <div>
                <dt className="text-muted">trace_id</dt>
                <dd className="mt-0.5 break-all font-mono text-[11px] text-muted-strong">
                  {result.trace_id}
                </dd>
              </div>
              <div>
                <dt className="text-muted">request_id</dt>
                <dd className="mt-0.5 break-all font-mono text-[11px] text-muted-strong">
                  {result.request_id}
                </dd>
              </div>
              <div>
                <dt className="text-muted">created_at</dt>
                <dd className="mt-0.5 font-mono text-[11px] text-muted-strong">
                  {formatDateTime(result.created_at)}
                </dd>
              </div>
              <div>
                <dt className="text-muted">baseline_source</dt>
                <dd className="mt-0.5 font-mono text-[11px] text-muted-strong">
                  {result.baseline_source}
                </dd>
              </div>
            </dl>
          </div>
        ) : null}
      </div>
    </Card>
  )
}
