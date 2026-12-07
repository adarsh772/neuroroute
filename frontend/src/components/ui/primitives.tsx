import {
  AlertTriangle,
  Check,
  ChevronLeft,
  ChevronRight,
  Copy,
  Inbox,
  Loader2,
  RefreshCw,
} from 'lucide-react'
import {
  useId,
  useState,
  type ButtonHTMLAttributes,
  type InputHTMLAttributes,
  type ReactNode,
  type SelectHTMLAttributes,
  type TextareaHTMLAttributes,
} from 'react'

import { getErrorMessage, getValidationDetails, isApiError } from '@/api/errors'
import { cn } from '@/lib/cn'

type ButtonVariant = 'primary' | 'secondary' | 'ghost' | 'danger' | 'outline'
type ButtonSize = 'sm' | 'md' | 'lg'

const buttonVariants: Record<ButtonVariant, string> = {
  primary:
    'bg-accent text-white hover:bg-accent-strong border border-accent/40 shadow-[0_0_0_1px_rgba(59,130,246,0.08)]',
  secondary:
    'bg-surface-raised text-foreground border border-line hover:border-muted/50 hover:bg-line/40',
  ghost:
    'bg-transparent text-muted-strong border border-transparent hover:bg-line/50 hover:text-foreground',
  danger:
    'bg-high-risk/10 text-high-risk border border-high-risk/30 hover:bg-high-risk/20',
  outline:
    'bg-transparent text-foreground border border-line hover:border-accent/60 hover:text-accent',
}

const buttonSizes: Record<ButtonSize, string> = {
  sm: 'h-8 px-3 text-xs gap-1.5 rounded-md',
  md: 'h-10 px-4 text-sm gap-2 rounded-lg',
  lg: 'h-11 px-5 text-sm gap-2 rounded-lg',
}

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant
  size?: ButtonSize
  loading?: boolean
  leftIcon?: ReactNode
  rightIcon?: ReactNode
}

export function Button({
  className,
  variant = 'secondary',
  size = 'md',
  loading = false,
  leftIcon,
  rightIcon,
  children,
  disabled,
  type = 'button',
  ...props
}: ButtonProps) {
  return (
    <button
      type={type}
      className={cn(
        'inline-flex items-center justify-center font-medium transition-colors',
        'disabled:pointer-events-none disabled:opacity-50',
        buttonVariants[variant],
        buttonSizes[size],
        className,
      )}
      disabled={disabled || loading}
      {...props}
    >
      {loading ? <Loader2 className="size-4 animate-spin" /> : leftIcon}
      {children}
      {rightIcon}
    </button>
  )
}

export function Card({
  className,
  children,
}: {
  className?: string
  children: ReactNode
}) {
  return (
    <div
      className={cn(
        'rounded-xl border border-line bg-surface shadow-[0_1px_0_rgba(255,255,255,0.02)_inset]',
        className,
      )}
    >
      {children}
    </div>
  )
}

export function SectionHeader({
  title,
  description,
  actions,
  className,
}: {
  title: ReactNode
  description?: ReactNode
  actions?: ReactNode
  className?: string
}) {
  return (
    <div className={cn('flex flex-wrap items-start justify-between gap-4', className)}>
      <div className="min-w-0">
        <h2 className="text-sm font-semibold tracking-tight text-foreground">
          {title}
        </h2>
        {description ? (
          <p className="mt-1 max-w-3xl text-xs leading-5 text-muted">
            {description}
          </p>
        ) : null}
      </div>
      {actions ? <div className="flex shrink-0 items-center gap-2">{actions}</div> : null}
    </div>
  )
}

type BadgeTone =
  | 'neutral'
  | 'accent'
  | 'easy'
  | 'moderate'
  | 'highRisk'
  | 'success'
  | 'warning'
  | 'error'

const badgeTones: Record<BadgeTone, string> = {
  neutral: 'border-line bg-line/30 text-muted-strong',
  accent: 'border-accent/30 bg-accent/10 text-accent',
  easy: 'border-easy/30 bg-easy/10 text-easy',
  moderate: 'border-moderate/30 bg-moderate/10 text-moderate',
  highRisk: 'border-high-risk/30 bg-high-risk/10 text-high-risk',
  success: 'border-easy/30 bg-easy/10 text-easy',
  warning: 'border-moderate/30 bg-moderate/10 text-moderate',
  error: 'border-high-risk/30 bg-high-risk/10 text-high-risk',
}

export function Badge({
  tone = 'neutral',
  className,
  children,
}: {
  tone?: BadgeTone
  className?: string
  children: ReactNode
}) {
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium leading-4',
        badgeTones[tone],
        className,
      )}
    >
      {children}
    </span>
  )
}

export function StatusDot({
  tone = 'neutral',
  className,
}: {
  tone?: 'ok' | 'warn' | 'error' | 'neutral'
  className?: string
}) {
  const toneClass = {
    ok: 'bg-easy',
    warn: 'bg-moderate',
    error: 'bg-high-risk',
    neutral: 'bg-muted',
  }[tone]
  return (
    <span
      aria-hidden="true"
      className={cn('inline-block size-1.5 rounded-full', toneClass, className)}
    />
  )
}

function FieldFrame({
  id,
  label,
  hint,
  error,
  children,
}: {
  id: string
  label?: ReactNode
  hint?: ReactNode
  error?: ReactNode
  children: ReactNode
}) {
  return (
    <div className="space-y-1.5">
      {label ? (
        <label
          htmlFor={id}
          className="block text-[11px] font-medium uppercase tracking-[0.08em] text-muted"
        >
          {label}
        </label>
      ) : null}
      {children}
      {error ? (
        <p className="text-xs text-high-risk">{error}</p>
      ) : hint ? (
        <p className="text-xs leading-5 text-muted">{hint}</p>
      ) : null}
    </div>
  )
}

const fieldBase =
  'w-full rounded-lg border border-line bg-background/60 px-3 text-sm text-foreground placeholder:text-muted/60 transition-colors hover:border-line focus:border-accent/60 focus:outline-none focus:ring-2 focus:ring-accent/20 disabled:cursor-not-allowed disabled:opacity-50'

export interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  label?: ReactNode
  hint?: ReactNode
  error?: ReactNode
}

export function Input({
  className,
  label,
  hint,
  error,
  id,
  ...props
}: InputProps) {
  const generatedId = useId()
  const inputId = id ?? generatedId
  return (
    <FieldFrame id={inputId} label={label} hint={hint} error={error}>
      <input
        id={inputId}
        className={cn(fieldBase, 'h-10', className)}
        {...props}
      />
    </FieldFrame>
  )
}

export interface TextareaProps
  extends TextareaHTMLAttributes<HTMLTextAreaElement> {
  label?: ReactNode
  hint?: ReactNode
  error?: ReactNode
}

export function Textarea({
  className,
  label,
  hint,
  error,
  id,
  ...props
}: TextareaProps) {
  const generatedId = useId()
  const textareaId = id ?? generatedId
  return (
    <FieldFrame id={textareaId} label={label} hint={hint} error={error}>
      <textarea
        id={textareaId}
        className={cn(fieldBase, 'min-h-32 py-3 leading-6', className)}
        {...props}
      />
    </FieldFrame>
  )
}

export interface SelectProps extends SelectHTMLAttributes<HTMLSelectElement> {
  label?: ReactNode
  hint?: ReactNode
  error?: ReactNode
}

export function Select({
  className,
  label,
  hint,
  error,
  id,
  children,
  ...props
}: SelectProps) {
  const generatedId = useId()
  const selectId = id ?? generatedId
  return (
    <FieldFrame id={selectId} label={label} hint={hint} error={error}>
      <select
        id={selectId}
        className={cn(fieldBase, 'h-10 cursor-pointer pr-8', className)}
        {...props}
      >
        {children}
      </select>
    </FieldFrame>
  )
}

export function Slider({
  label,
  value,
  min,
  max,
  step,
  onChange,
  displayValue,
  hint,
}: {
  label: ReactNode
  value: number
  min: number
  max: number
  step: number
  onChange: (value: number) => void
  displayValue: string
  hint?: ReactNode
}) {
  const id = useId()
  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between gap-3">
        <label
          htmlFor={id}
          className="text-[11px] font-medium uppercase tracking-[0.08em] text-muted"
        >
          {label}
        </label>
        <span className="font-mono text-xs text-muted-strong">{displayValue}</span>
      </div>
      <input
        id={id}
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(event) => onChange(Number(event.target.value))}
        className="h-1.5 w-full cursor-pointer appearance-none rounded-full bg-line accent-accent"
      />
      {hint ? <p className="text-xs text-muted">{hint}</p> : null}
    </div>
  )
}

export function Switch({
  checked,
  onChange,
  label,
  description,
  disabled = false,
}: {
  checked: boolean
  onChange: (checked: boolean) => void
  label: ReactNode
  description?: ReactNode
  disabled?: boolean
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      disabled={disabled}
      onClick={() => onChange(!checked)}
      className={cn(
        'flex w-full items-start justify-between gap-4 rounded-lg border border-line bg-background/40 px-3 py-2.5 text-left transition-colors hover:border-muted/40 disabled:cursor-not-allowed disabled:opacity-50',
      )}
    >
      <span className="min-w-0">
        <span className="block text-sm font-medium text-foreground">{label}</span>
        {description ? (
          <span className="mt-0.5 block text-xs leading-5 text-muted">
            {description}
          </span>
        ) : null}
      </span>
      <span
        aria-hidden="true"
        className={cn(
          'relative mt-0.5 inline-flex h-5 w-9 shrink-0 rounded-full border transition-colors',
          checked
            ? 'border-accent/50 bg-accent'
            : 'border-line bg-line/60',
        )}
      >
        <span
          className={cn(
            'absolute top-0.5 size-3.5 rounded-full bg-white transition-transform',
            checked ? 'translate-x-[18px]' : 'translate-x-0.5',
          )}
        />
      </span>
    </button>
  )
}

export function Tabs<T extends string>({
  items,
  value,
  onChange,
  className,
}: {
  items: Array<{ id: T; label: ReactNode; count?: number }>
  value: T
  onChange: (value: T) => void
  className?: string
}) {
  return (
    <div
      role="tablist"
      className={cn(
        'inline-flex items-center gap-1 rounded-lg border border-line bg-background/50 p-1',
        className,
      )}
    >
      {items.map((item) => (
        <button
          key={item.id}
          type="button"
          role="tab"
          aria-selected={value === item.id}
          onClick={() => onChange(item.id)}
          className={cn(
            'inline-flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors',
            value === item.id
              ? 'bg-surface-raised text-foreground shadow-sm'
              : 'text-muted hover:text-foreground',
          )}
        >
          {item.label}
          {typeof item.count === 'number' ? (
            <span className="font-mono text-[10px] text-muted">{item.count}</span>
          ) : null}
        </button>
      ))}
    </div>
  )
}

export function Skeleton({ className }: { className?: string }) {
  return (
    <div
      className={cn(
        'animate-pulse rounded-md bg-line/50',
        className,
      )}
    />
  )
}

export function Spinner({ className }: { className?: string }) {
  return <Loader2 className={cn('size-4 animate-spin text-accent', className)} />
}

export function EmptyState({
  title,
  description,
  action,
  icon,
  className,
}: {
  title: ReactNode
  description?: ReactNode
  action?: ReactNode
  icon?: ReactNode
  className?: string
}) {
  return (
    <div
      className={cn(
        'flex flex-col items-center justify-center rounded-xl border border-dashed border-line bg-surface/40 px-6 py-12 text-center',
        className,
      )}
    >
      <div className="mb-3 flex size-10 items-center justify-center rounded-full border border-line bg-background text-muted">
        {icon ?? <Inbox className="size-4" />}
      </div>
      <h3 className="text-sm font-medium text-foreground">{title}</h3>
      {description ? (
        <p className="mt-1 max-w-md text-xs leading-5 text-muted">{description}</p>
      ) : null}
      {action ? <div className="mt-4">{action}</div> : null}
    </div>
  )
}

export function ErrorState({
  error,
  title = 'Request failed',
  onRetry,
  compact = false,
}: {
  error: unknown
  title?: string
  onRetry?: () => void
  compact?: boolean
}) {
  const apiError = isApiError(error) ? error : null
  const validationDetails = getValidationDetails(error)
  return (
    <div
      role="alert"
      className={cn(
        'rounded-xl border border-high-risk/30 bg-high-risk/5 text-sm',
        compact ? 'p-3' : 'p-4',
      )}
    >
      <div className="flex items-start gap-2.5">
        <AlertTriangle className="mt-0.5 size-4 shrink-0 text-high-risk" />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <p className="font-medium text-foreground">{title}</p>
            {apiError ? (
              <Badge tone="error">{apiError.code}</Badge>
            ) : null}
          </div>
          <p className="mt-1 text-xs leading-5 text-muted-strong">
            {getErrorMessage(error)}
          </p>
          {apiError?.requestId ? (
            <p className="mt-1 font-mono text-[10px] text-muted">
              request {apiError.requestId}
            </p>
          ) : null}
          {apiError?.retryAfterS !== null && apiError?.retryAfterS !== undefined ? (
            <p className="mt-1 text-xs text-moderate">
              Retry in about {Math.ceil(apiError.retryAfterS)}s.
            </p>
          ) : null}
          {validationDetails.length > 0 ? (
            <ul className="mt-2 space-y-1 text-xs text-muted-strong">
              {validationDetails.map((detail, index) => {
                const item = detail as {
                  loc?: unknown
                  msg?: unknown
                  type?: unknown
                }
                return (
                  <li key={`${String(item.loc)}-${index}`} className="font-mono text-[11px]">
                    {Array.isArray(item.loc) ? item.loc.join('.') : 'body'}:{' '}
                    {String(item.msg ?? item.type ?? 'invalid value')}
                  </li>
                )
              })}
            </ul>
          ) : null}
          {apiError?.details !== null &&
          apiError?.details !== undefined &&
          validationDetails.length === 0 ? (
            <details className="mt-2">
              <summary className="cursor-pointer text-xs text-muted hover:text-foreground">
                Error details
              </summary>
              <pre className="mt-2 max-h-48 overflow-auto rounded-md border border-line bg-background p-2 font-mono text-[10px] leading-5 text-muted-strong">
                {JSON.stringify(apiError.details, null, 2)}
              </pre>
            </details>
          ) : null}
          {onRetry ? (
            <Button
              size="sm"
              variant="secondary"
              className="mt-3"
              leftIcon={<RefreshCw className="size-3.5" />}
              onClick={onRetry}
            >
              Retry
            </Button>
          ) : null}
        </div>
      </div>
    </div>
  )
}

export function ProgressBar({
  value,
  tone = 'accent',
  className,
}: {
  value: number
  tone?: 'accent' | 'easy' | 'moderate' | 'highRisk'
  className?: string
}) {
  const toneClass = {
    accent: 'bg-accent',
    easy: 'bg-easy',
    moderate: 'bg-moderate',
    highRisk: 'bg-high-risk',
  }[tone]
  const clamped = Math.max(0, Math.min(100, value))
  return (
    <div
      className={cn('h-1.5 w-full overflow-hidden rounded-full bg-line/70', className)}
      role="progressbar"
      aria-valuenow={clamped}
      aria-valuemin={0}
      aria-valuemax={100}
    >
      <div
        className={cn('h-full rounded-full transition-[width] duration-300', toneClass)}
        style={{ width: `${clamped}%` }}
      />
    </div>
  )
}

export function MetricCard({
  label,
  value,
  hint,
  icon,
  tone = 'neutral',
  className,
}: {
  label: ReactNode
  value: ReactNode
  hint?: ReactNode
  icon?: ReactNode
  tone?: 'neutral' | 'accent' | 'easy' | 'moderate' | 'highRisk'
  className?: string
}) {
  const iconTone = {
    neutral: 'border-line bg-line/30 text-muted-strong',
    accent: 'border-accent/30 bg-accent/10 text-accent',
    easy: 'border-easy/30 bg-easy/10 text-easy',
    moderate: 'border-moderate/30 bg-moderate/10 text-moderate',
    highRisk: 'border-high-risk/30 bg-high-risk/10 text-high-risk',
  }[tone]
  return (
    <Card className={cn('p-4', className)}>
      <div className="flex items-start justify-between gap-3">
        <p className="text-[11px] font-medium uppercase tracking-[0.08em] text-muted">
          {label}
        </p>
        {icon ? (
          <span
            className={cn(
              'flex size-8 items-center justify-center rounded-lg border',
              iconTone,
            )}
          >
            {icon}
          </span>
        ) : null}
      </div>
      <div className="mt-3 font-mono text-2xl font-semibold tracking-tight text-foreground">
        {value}
      </div>
      {hint ? <p className="mt-1 text-xs leading-5 text-muted">{hint}</p> : null}
    </Card>
  )
}

export function Pagination({
  page,
  pageSize,
  total,
  onPageChange,
}: {
  page: number
  pageSize: number
  total: number
  onPageChange: (page: number) => void
}) {
  const totalPages = Math.max(1, Math.ceil(total / pageSize))
  const first = total === 0 ? 0 : page * pageSize + 1
  const last = Math.min(total, (page + 1) * pageSize)
  return (
    <div className="flex flex-wrap items-center justify-between gap-3">
      <p className="font-mono text-xs text-muted">
        {first}–{last} of {total}
      </p>
      <div className="flex items-center gap-2">
        <Button
          size="sm"
          variant="secondary"
          disabled={page <= 0}
          onClick={() => onPageChange(page - 1)}
          leftIcon={<ChevronLeft className="size-3.5" />}
        >
          Previous
        </Button>
        <span className="min-w-16 text-center font-mono text-xs text-muted">
          {page + 1} / {totalPages}
        </span>
        <Button
          size="sm"
          variant="secondary"
          disabled={page + 1 >= totalPages}
          onClick={() => onPageChange(page + 1)}
          rightIcon={<ChevronRight className="size-3.5" />}
        >
          Next
        </Button>
      </div>
    </div>
  )
}

export function Tooltip({
  content,
  children,
}: {
  content: ReactNode
  children: ReactNode
}) {
  return (
    <span className="group relative inline-flex">
      {children}
      <span
        role="tooltip"
        className="pointer-events-none absolute bottom-full left-1/2 z-30 mb-2 hidden w-max max-w-64 -translate-x-1/2 rounded-md border border-line bg-surface-raised px-2 py-1.5 text-[11px] leading-4 text-muted-strong shadow-xl group-hover:block"
      >
        {content}
      </span>
    </span>
  )
}

export function CopyButton({
  value,
  label = 'Copy',
  className,
}: {
  value: string
  label?: string
  className?: string
}) {
  const [copied, setCopied] = useState(false)
  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(value)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1_500)
    } catch {
      setCopied(false)
    }
  }
  return (
    <Button
      type="button"
      size="sm"
      variant="ghost"
      className={className}
      onClick={handleCopy}
      leftIcon={
        copied ? <Check className="size-3.5 text-easy" /> : <Copy className="size-3.5" />
      }
    >
      {copied ? 'Copied' : label}
    </Button>
  )
}

export function JsonViewer({
  value,
  className,
}: {
  value: unknown
  className?: string
}) {
  const text = JSON.stringify(value, null, 2)
  return (
    <div className={cn('relative overflow-hidden rounded-lg border border-line bg-background', className)}>
      <div className="flex items-center justify-between border-b border-line px-3 py-1.5">
        <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-muted">
          JSON
        </span>
        <CopyButton value={text} label="Copy JSON" />
      </div>
      <pre className="max-h-96 overflow-auto p-3 font-mono text-[11px] leading-5 text-muted-strong">
        {text}
      </pre>
    </div>
  )
}
