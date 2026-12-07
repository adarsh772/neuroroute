import { FileAudio, FileImage, GitCompare, Play, Sparkles, X } from 'lucide-react'
import { useRef, useState } from 'react'

import type { Attachment } from '@/api/types'
import { Badge, Button, Card, Textarea } from '@/components/ui/primitives'
import {
  MAX_AUDIO_BYTES,
  MAX_IMAGE_BYTES,
  MAX_PROMPT_CHARS,
  PROMPT_PRESETS,
  TIER_META,
} from '@/lib/constants'
import { cn } from '@/lib/cn'

export function PromptComposer({
  value,
  onChange,
  onSubmit,
  loading,
  mode,
  image,
  audio,
  onImageChange,
  onAudioChange,
}: {
  value: string
  onChange: (value: string) => void
  onSubmit: () => void
  loading: boolean
  mode: 'infer' | 'compare'
  image: Attachment | null
  audio: Attachment | null
  onImageChange: (attachment: Attachment | null) => void
  onAudioChange: (attachment: Attachment | null) => void
}) {
  const imageInput = useRef<HTMLInputElement>(null)
  const audioInput = useRef<HTMLInputElement>(null)
  const [attachmentError, setAttachmentError] = useState<string | null>(null)
  const overLimit = value.length > MAX_PROMPT_CHARS
  const hasContent = value.trim().length > 0 || Boolean(image) || Boolean(audio)
  const canSubmit = hasContent && !overLimit && !loading

  async function pickFile(kind: 'image' | 'audio', file: File | undefined) {
    if (!file) {
      return
    }
    const limit = kind === 'image' ? MAX_IMAGE_BYTES : MAX_AUDIO_BYTES
    if (file.size > limit) {
      setAttachmentError(
        `${kind === 'image' ? 'Image' : 'Audio'} is ${(file.size / 1_000_000).toFixed(
          1,
        )} MB; the limit is ${(limit / 1_000_000).toFixed(1)} MB.`,
      )
      return
    }
    setAttachmentError(null)
    try {
      const attachment = await readAttachment(file)
      if (kind === 'image') {
        onImageChange(attachment)
      } else {
        onAudioChange(attachment)
      }
    } catch {
      setAttachmentError('Could not read that file. Try a different format.')
    }
  }

  return (
    <Card className="p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="flex items-center gap-2 text-sm font-semibold text-foreground">
            <Sparkles className="size-4 text-accent" />
            Prompt
          </p>
          <p className="mt-1 text-xs text-muted">
            Send a request through the adaptive router or compare it with a fixed-large pipeline.
            Attach an image or audio clip for multimodal routing.
          </p>
        </div>
        <Badge tone={overLimit ? 'error' : 'neutral'}>
          {value.length.toLocaleString()} / {MAX_PROMPT_CHARS.toLocaleString()}
        </Badge>
      </div>

      <div className="mt-3 flex flex-wrap gap-1.5">
        {PROMPT_PRESETS.map((preset) => {
          const meta = TIER_META[preset.tier]
          return (
            <button
              key={preset.id}
              type="button"
              onClick={() => onChange(preset.prompt)}
              className={cn(
                'rounded-full border px-2.5 py-1 text-[11px] transition-colors',
                meta.borderClass,
                meta.bgClass,
                meta.textClass,
                'hover:brightness-125',
              )}
            >
              {preset.label}
            </button>
          )
        })}
      </div>

      <div className="mt-3">
        <Textarea
          value={value}
          onChange={(event) => onChange(event.target.value)}
          placeholder="Ask a question, paste a document query, or try a high-risk scenario..."
          className="min-h-40 resize-y font-mono text-[13px]"
          aria-label="Prompt"
        />
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-2">
        <input
          ref={imageInput}
          type="file"
          accept="image/*"
          className="hidden"
          onChange={(event) => {
            void pickFile('image', event.target.files?.[0])
            event.target.value = ''
          }}
        />
        <input
          ref={audioInput}
          type="file"
          accept="audio/*"
          className="hidden"
          onChange={(event) => {
            void pickFile('audio', event.target.files?.[0])
            event.target.value = ''
          }}
        />
        <Button
          size="sm"
          variant="outline"
          onClick={() => imageInput.current?.click()}
          leftIcon={<FileImage className="size-3.5" />}
        >
          Image
        </Button>
        <Button
          size="sm"
          variant="outline"
          onClick={() => audioInput.current?.click()}
          leftIcon={<FileAudio className="size-3.5" />}
        >
          Audio
        </Button>
        <AttachmentChip
          label="image"
          attachment={image}
          onClear={() => onImageChange(null)}
        />
        <AttachmentChip
          label="audio"
          attachment={audio}
          onClear={() => onAudioChange(null)}
        />
      </div>
      {attachmentError ? (
        <p className="mt-2 text-[11px] text-high-risk">{attachmentError}</p>
      ) : null}

      <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
        <p className="text-[11px] text-muted">
          {overLimit
            ? `Prompt is ${value.length - MAX_PROMPT_CHARS} characters over the limit.`
            : 'Telemetry and full trace persistence happen automatically.'}
        </p>
        <Button
          variant="primary"
          loading={loading}
          disabled={!canSubmit}
          onClick={onSubmit}
          leftIcon={mode === 'compare' ? <GitCompare className="size-4" /> : <Play className="size-4" />}
        >
          {mode === 'compare' ? 'Compare vs fixed-large' : 'Run adaptive inference'}
        </Button>
      </div>
    </Card>
  )
}

function AttachmentChip({
  label,
  attachment,
  onClear,
}: {
  label: string
  attachment: Attachment | null
  onClear: () => void
}) {
  if (!attachment) {
    return null
  }
  return (
    <span className="inline-flex items-center gap-2 rounded-full border border-accent/30 bg-accent/10 px-2.5 py-1 text-[11px] text-accent">
      {label}: {attachment.filename ?? attachment.mime_type}
      <button
        type="button"
        onClick={onClear}
        aria-label={`Remove ${label}`}
        className="rounded-full p-0.5 hover:bg-accent/20"
      >
        <X className="size-3" />
      </button>
    </span>
  )
}

function readAttachment(file: File): Promise<Attachment> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onerror = () => reject(new Error('read failed'))
    reader.onload = () => {
      const result = typeof reader.result === 'string' ? reader.result : ''
      const comma = result.indexOf(',')
      if (comma === -1) {
        reject(new Error('invalid data URL'))
        return
      }
      resolve({
        mime_type: file.type || 'application/octet-stream',
        data_base64: result.slice(comma + 1),
        filename: file.name,
      })
    }
    reader.readAsDataURL(file)
  })
}
