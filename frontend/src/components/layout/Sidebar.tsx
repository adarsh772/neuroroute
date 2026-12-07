import {
  Activity,
  BarChart3,
  BrainCircuit,
  FlaskConical,
  GitBranch,
  Gauge,
  TerminalSquare,
} from 'lucide-react'
import { NavLink } from 'react-router-dom'

import { API_BASE_URL } from '@/api'
import { BENCHMARK_SUITE_SIZE } from '@/lib/benchmarkPrompts'
import { cn } from '@/lib/cn'

export const NAV_ITEMS = [
  {
    to: '/infer',
    label: 'Playground',
    description: 'Live inference',
    icon: TerminalSquare,
  },
  {
    to: '/compare',
    label: 'Compare',
    description: 'Fixed vs adaptive',
    icon: GitBranch,
  },
  {
    to: '/metrics',
    label: 'Overview',
    description: 'KPIs & savings',
    icon: BarChart3,
  },
  {
    to: '/traces',
    label: 'Traces',
    description: 'Execution history',
    icon: Activity,
  },
  {
    to: '/benchmark',
    label: 'Benchmark',
    description: `${BENCHMARK_SUITE_SIZE}-prompt suite`,
    icon: FlaskConical,
  },
  {
    to: '/optimizer',
    label: 'Optimizer',
    description: 'Learned policy',
    icon: BrainCircuit,
  },
  {
    to: '/health',
    label: 'Health',
    description: 'Dependencies',
    icon: Gauge,
  },
] as const

export function Sidebar() {
  return (
    <aside className="fixed inset-y-0 left-0 z-40 hidden w-60 flex-col border-r border-line bg-surface/80 backdrop-blur lg:flex">
      <div className="flex h-16 items-center gap-3 border-b border-line px-5">
        <div className="flex size-8 items-center justify-center rounded-lg border border-accent/30 bg-accent/10 text-accent">
          <GitBranch className="size-4" />
        </div>
        <div>
          <p className="text-sm font-semibold tracking-tight text-foreground">
            NeuroRoute
          </p>
          <p className="font-mono text-[10px] uppercase tracking-[0.12em] text-muted">
            Developer console
          </p>
        </div>
      </div>

      <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon
          return (
            <NavLink
              key={item.to}
              to={item.to}
              className={({ isActive }) =>
                cn(
                  'group flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm transition-colors',
                  isActive
                    ? 'bg-accent/10 text-foreground ring-1 ring-inset ring-accent/20'
                    : 'text-muted hover:bg-line/40 hover:text-foreground',
                )
              }
            >
              {({ isActive }) => (
                <>
                  <Icon
                    className={cn(
                      'size-4 shrink-0',
                      isActive ? 'text-accent' : 'text-muted group-hover:text-foreground',
                    )}
                  />
                  <span className="min-w-0">
                    <span className="block truncate font-medium">{item.label}</span>
                    <span className="block truncate text-[10px] text-muted">
                      {item.description}
                    </span>
                  </span>
                </>
              )}
            </NavLink>
          )
        })}
      </nav>

      <div className="border-t border-line p-4">
        <div className="rounded-lg border border-line bg-background/50 p-3">
          <p className="text-[10px] font-medium uppercase tracking-[0.1em] text-muted">
            API endpoint
          </p>
          <p className="mt-1 break-all font-mono text-[10px] leading-5 text-muted-strong">
            {API_BASE_URL}
          </p>
        </div>
        <p className="mt-3 font-mono text-[10px] text-muted">
          v0.1.0 · Phase 5
        </p>
      </div>
    </aside>
  )
}
