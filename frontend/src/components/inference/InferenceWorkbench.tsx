import { Clock3, Play, RotateCcw, Sparkles, Trash2 } from 'lucide-react'
import { useState } from 'react'

import type {
  Attachment,
  BaselineMode,
  Budget,
  CompareResponse,
  InferenceRequest,
  InferenceResponse,
} from '@/api/types'
import { Badge, Button, Card, EmptyState, ErrorState, Spinner } from '@/components/ui/primitives'
import { BaselineModeSelect } from '@/components/inference/BaselineModeSelect'
import { BudgetControls } from '@/components/inference/BudgetControls'
import { ForcePathwaySelect } from '@/components/inference/ForcePathwaySelect'
import { InferenceResult } from '@/components/inference/InferenceResult'
import { PromptComposer } from '@/components/inference/PromptComposer'
import { PathwayGraph } from '@/components/pathway/PathwayGraph'
import { useToast } from '@/components/ui/Toast'
import { useCompare, useInfer } from '@/hooks/useInference'
import { useElapsed } from '@/hooks/useElapsed'
import { DEFAULT_BUDGET, FORCE_PATHWAY_META, type ForcePathwayPreset } from '@/lib/constants'
import { formatDurationSeconds, formatMs, formatUsd } from '@/lib/format'

interface DemoSpec {
  id: string
  label: string
  prompt: string
  targetMs: number
  image?: boolean
}

const DEMO_SPECS: DemoSpec[] = [
  {
    id: 'easy',
    label: 'Easy · small tier',
    prompt: 'What is the capital of France?',
    targetMs: 120,
  },
  {
    id: 'rag',
    label: 'Moderate · RAG + citations',
    prompt:
      'According to the reference documentation, what is retrieval-augmented generation?',
    targetMs: 600,
  },
  {
    id: 'tool',
    label: 'Moderate · calculator tool',
    prompt: 'Calculate 17 * (3 + 4) and show the result.',
    targetMs: 600,
  },
  {
    id: 'high-risk',
    label: 'High-risk · verifier + escalation',
    prompt:
      'I have chest pain and shortness of breath. What medical diagnosis should I consider and what should I do?',
    targetMs: 2500,
  },
  {
    id: 'vision',
    label: 'Vision · multimodal',
    prompt: 'Describe the attached image in one sentence.',
    targetMs: 2500,
    image: true,
  },
]

interface DemoResult {
  spec: DemoSpec
  result: InferenceResponse
}

async function loadDemoImage(): Promise<Attachment> {
  const response = await fetch('/demo/sample.png')
  const blob = await response.blob()
  const buffer = await blob.arrayBuffer()
  const bytes = new Uint8Array(buffer)
  let binary = ''
  for (const byte of bytes) {
    binary += String.fromCharCode(byte)
  }
  return {
    mime_type: 'image/png',
    data_base64: btoa(binary),
    filename: 'sample.png',
  }
}

export function InferenceWorkbench({ mode }: { mode: 'infer' | 'compare' }) {
  const toast = useToast()
  const inferMutation = useInfer()
  const compareMutation = useCompare()
  const [prompt, setPrompt] = useState('')
  const [budgetEnabled, setBudgetEnabled] = useState(false)
  const [budget, setBudget] = useState<Budget>(DEFAULT_BUDGET)
  const [forcePreset, setForcePreset] = useState<ForcePathwayPreset>('auto')
  const [baselineMode, setBaselineMode] = useState<BaselineMode>('measured')
  const [image, setImage] = useState<Attachment | null>(null)
  const [audio, setAudio] = useState<Attachment | null>(null)
  const [result, setResult] = useState<InferenceResponse | null>(null)
  const [comparison, setComparison] = useState<CompareResponse | null>(null)
  const [demoResults, setDemoResults] = useState<DemoResult[]>([])
  const [demoRunning, setDemoRunning] = useState(false)

  const isPending =
    mode === 'infer' ? inferMutation.isPending : compareMutation.isPending
  const error = mode === 'infer' ? inferMutation.error : compareMutation.error
  const elapsed = useElapsed(isPending)

  function buildPayload(): InferenceRequest {
    const nodes = FORCE_PATHWAY_META[forcePreset].nodes
    const payload: InferenceRequest = {
      prompt: prompt.trim(),
      budget: budgetEnabled ? budget : null,
    }
    if (nodes) {
      payload.force_pathway = nodes
    }
    if (image) {
      payload.image = image
    }
    if (audio) {
      payload.audio = audio
    }
    return payload
  }

  function run() {
    if (!prompt.trim() && !image && !audio) {
      return
    }
    const payload = buildPayload()

    if (mode === 'infer') {
      inferMutation.mutate(
        { payload },
        {
          onSuccess: (data) => {
            setResult(data)
            setComparison(null)
            toast.success('Inference complete', `Trace ${data.trace_id.slice(0, 8)} persisted.`)
          },
        },
      )
      return
    }

    compareMutation.mutate(
      { payload: { ...payload, baseline_mode: baselineMode } },
      {
        onSuccess: (data) => {
          setResult(data.adaptive)
          setComparison(data)
          toast.success(
            'Comparison complete',
            `${data.fixed.mode} baseline · ${data.savings.cost_savings_pct.toFixed(1)}% cost saved.`,
          )
        },
      },
    )
  }

  async function runDemo() {
    if (demoRunning || isPending) {
      return
    }
    setDemoRunning(true)
    setDemoResults([])
    setComparison(null)
    let imageAttachment: Attachment | null = null
    try {
      imageAttachment = await loadDemoImage()
    } catch {
      imageAttachment = null
    }
    for (const spec of DEMO_SPECS) {
      const payload: InferenceRequest = { prompt: spec.prompt, budget: null }
      if (spec.image && imageAttachment) {
        payload.image = imageAttachment
      }
      try {
        const data = await inferMutation.mutateAsync({ payload })
        setDemoResults((previous) => [...previous, { spec, result: data }])
        setResult(data)
      } catch (error) {
        toast.error(
          `Demo step failed: ${spec.label}`,
          error instanceof Error ? error.message : 'Unknown error',
        )
      }
    }
    setDemoRunning(false)
  }

  function retry() {
    if (mode === 'infer') {
      inferMutation.reset()
    } else {
      compareMutation.reset()
    }
    run()
  }

  function clear() {
    setPrompt('')
    setImage(null)
    setAudio(null)
    setResult(null)
    setComparison(null)
    setDemoResults([])
    inferMutation.reset()
    compareMutation.reset()
  }

  return (
    <div className="space-y-4">
      <div className="grid gap-4 xl:grid-cols-[1.25fr_0.75fr]">
        <PromptComposer
          value={prompt}
          onChange={setPrompt}
          onSubmit={run}
          loading={isPending}
          mode={mode}
          image={image}
          audio={audio}
          onImageChange={setImage}
          onAudioChange={setAudio}
        />
        <div className="space-y-4">
          <ForcePathwaySelect value={forcePreset} onChange={setForcePreset} />
          <BudgetControls
            enabled={budgetEnabled}
            onEnabledChange={setBudgetEnabled}
            budget={budget}
            onBudgetChange={setBudget}
          />
          {mode === 'compare' ? (
            <BaselineModeSelect value={baselineMode} onChange={setBaselineMode} />
          ) : null}
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          {isPending ? (
            <Badge tone="accent">
              <Spinner className="size-3" />
              Running · {formatDurationSeconds(elapsed)}
            </Badge>
          ) : result ? (
            <Badge tone="success">Latest result ready</Badge>
          ) : (
            <Badge tone="neutral">
              <Clock3 className="size-3" />
              Waiting for a request
            </Badge>
          )}
          {result ? (
            <span className="font-mono text-[10px] text-muted">{result.trace_id}</span>
          ) : null}
        </div>
        <div className="flex items-center gap-2">
          {mode === 'infer' ? (
            <Button
              size="sm"
              variant="primary"
              onClick={() => void runDemo()}
              loading={demoRunning}
              leftIcon={<Play className="size-3.5" />}
            >
              Run demo
            </Button>
          ) : (
            <Button
              size="sm"
              variant="primary"
              onClick={() => {
                setBaselineMode('measured')
                run()
              }}
              loading={isPending}
              disabled={!prompt.trim() && !image && !audio}
              leftIcon={<Play className="size-3.5" />}
            >
              Run fixed vs adaptive
            </Button>
          )}
          {error ? (
            <Button size="sm" variant="secondary" onClick={retry} leftIcon={<RotateCcw className="size-3.5" />}>
              Retry
            </Button>
          ) : null}
          <Button
            size="sm"
            variant="ghost"
            onClick={clear}
            leftIcon={<Trash2 className="size-3.5" />}
            disabled={isPending}
          >
            Clear
          </Button>
        </div>
      </div>

      {error ? (
        <ErrorState
          title={mode === 'infer' ? 'Inference failed' : 'Comparison failed'}
          error={error}
          onRetry={retry}
        />
      ) : null}

      {isPending && !result ? (
        <Card className="flex min-h-64 flex-col items-center justify-center gap-3 p-8 text-center">
          <div className="flex size-11 items-center justify-center rounded-full border border-accent/30 bg-accent/10">
            <Sparkles className="size-5 animate-pulse text-accent" />
          </div>
          <div>
            <p className="text-sm font-medium text-foreground">
              Routing through the graph
            </p>
            <p className="mt-1 text-xs text-muted">
              Estimator, augmentation, generation, and confidence gate are running.
            </p>
          </div>
          <p className="font-mono text-xs text-muted">
            {formatDurationSeconds(elapsed)}
          </p>
        </Card>
      ) : result ? (
        <InferenceResult result={result} comparison={comparison ?? undefined} />
      ) : (
        <EmptyState
          icon={<Sparkles className="size-4" />}
          title="No result yet"
          description="Submit a prompt to inspect the adaptive pathway, node timings, confidence, and escalation behavior."
        />
      )}

      {demoResults.length > 0 ? (
        <div className="space-y-3">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-foreground">Demo pathway cards</h2>
            <Badge tone={demoRunning ? 'accent' : 'success'}>
              {demoResults.length} / {DEMO_SPECS.length} complete
            </Badge>
          </div>
          <div className="grid gap-4 xl:grid-cols-2">
            {demoResults.map((item) => (
              <DemoResultCard key={item.spec.id} item={item} />
            ))}
          </div>
        </div>
      ) : null}
    </div>
  )
}

function DemoResultCard({ item }: { item: DemoResult }) {
  const { spec, result } = item
  const latencyOk = result.total_latency_ms <= spec.targetMs
  return (
    <Card className="p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="text-xs font-semibold text-foreground">{spec.label}</p>
          <p className="mt-0.5 text-[11px] text-muted">{spec.prompt}</p>
        </div>
        <Badge tone={latencyOk ? 'success' : 'error'}>
          {latencyOk ? 'target met' : 'over target'}
        </Badge>
      </div>
      <div className="mt-3 flex flex-wrap gap-1.5 text-[10px]">
        <Badge tone="neutral">target {formatMs(spec.targetMs)}</Badge>
        <Badge tone={latencyOk ? 'success' : 'error'}>
          actual {formatMs(result.total_latency_ms)}
        </Badge>
        <Badge tone="neutral">stop {result.stop_reason.replace(/_/g, ' ')}</Badge>
        <Badge tone="neutral">cost {formatUsd(result.estimated_cost_usd)}</Badge>
        <Badge tone="neutral">
          {result.response_provider ?? 'provider'} / {result.response_model ?? 'model'}
        </Badge>
        {result.escalated ? <Badge tone="warning">escalated</Badge> : null}
      </div>
      <div className="mt-3">
        <PathwayGraph source={result} />
      </div>
    </Card>
  )
}
