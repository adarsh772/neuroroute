import { Menu, X } from 'lucide-react'
import { useState } from 'react'
import { NavLink, useLocation } from 'react-router-dom'

import { cn } from '@/lib/cn'
import { HealthBadge } from './HealthBadge'
import { NAV_ITEMS } from './Sidebar'

function currentLabel(pathname: string): string {
  const item = NAV_ITEMS.find((entry) => pathname.startsWith(entry.to))
  if (item) {
    return item.label
  }
  return 'NeuroRoute'
}

export function Topbar() {
  const location = useLocation()
  const [mobileOpen, setMobileOpen] = useState(false)

  return (
    <header className="sticky top-0 z-30 border-b border-line bg-background/85 backdrop-blur">
      <div className="flex h-16 items-center justify-between gap-4 px-4 lg:px-8">
        <div className="flex min-w-0 items-center gap-3">
          <button
            type="button"
            className="flex size-9 items-center justify-center rounded-lg border border-line text-muted lg:hidden"
            onClick={() => setMobileOpen((open) => !open)}
            aria-label="Toggle navigation"
            aria-expanded={mobileOpen}
          >
            {mobileOpen ? <X className="size-4" /> : <Menu className="size-4" />}
          </button>
          <div className="min-w-0">
            <p className="text-sm font-semibold tracking-tight text-foreground">
              {currentLabel(location.pathname)}
            </p>
            <p className="hidden text-[11px] text-muted sm:block">
              Adaptive inference routing and execution observability
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <HealthBadge />
        </div>
      </div>

      {mobileOpen ? (
        <nav className="grid grid-cols-2 gap-1 border-t border-line p-3 sm:grid-cols-3 lg:hidden">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon
            return (
              <NavLink
                key={item.to}
                to={item.to}
                onClick={() => setMobileOpen(false)}
                className={({ isActive }) =>
                  cn(
                    'flex items-center gap-2 rounded-md border px-2.5 py-2 text-xs',
                    isActive
                      ? 'border-accent/30 bg-accent/10 text-foreground'
                      : 'border-line text-muted',
                  )
                }
              >
                <Icon className="size-3.5" />
                {item.label}
              </NavLink>
            )
          })}
        </nav>
      ) : null}
    </header>
  )
}
