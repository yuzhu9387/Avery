import { useState } from 'react'
import type { ReactNode } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'

import { useIsNarrow } from '../hooks/useIsNarrow'

const NAV_BUTTON =
  'rounded-[8px] px-3 py-1.5 text-sm text-ink-muted transition-colors hover:bg-[var(--pale)]/50 hover:text-ink'

const VIEWS = [
  { to: '/', label: 'Week' },
  { to: '/month', label: 'Month' },
  { to: '/schedule', label: 'Schedule' },
] as const

/** The calendar's own header: `‹ Today ›` plus the current range/title on the left,
 *  a Week/Month/Schedule switcher on the right. Lives inside the calendar column (WeekPage,
 *  MonthPage), not the shared app header — it no longer needs to travel through
 *  HeaderSlot since each page renders it directly above its own grid.
 *
 *  On a phone it is the only bar on screen (the app header hides): `☰ Dec 2026 ▾`
 *  on the left — ☰ opens the drawer, the title drops down `picker` (a mini month) —
 *  and `‹ Today ›` on the right. The view switch moves into the drawer. */
export function CalendarToolbar({
  title,
  onPrev,
  onNext,
  onToday,
  onOpenMenu,
  picker,
}: {
  title: string
  onPrev: () => void
  onNext: () => void
  onToday: () => void
  /** Phone only: opens the drawer. */
  onOpenMenu?: () => void
  /** Phone only: what the title drops down; given a `close` to call after a pick. */
  picker?: (close: () => void) => ReactNode
}) {
  const location = useLocation()
  const navigate = useNavigate()
  const narrow = useIsNarrow()
  const [pickerOpen, setPickerOpen] = useState(false)
  // Any path other than `/`, `/month` and `/schedule` never renders this toolbar, but
  // the fallback keeps the segmented control from claiming a view that isn't active.
  const active = VIEWS.find((v) => v.to === location.pathname)?.to ?? '/'

  if (narrow) {
    return (
      <div className="shrink-0 border-b border-line bg-surface">
        <div className="flex items-center gap-1 px-2 py-1.5">
          <button
            type="button"
            aria-label="Open menu"
            className="flex size-10 shrink-0 items-center justify-center rounded-full text-xl text-ink-muted"
            onClick={onOpenMenu}
          >
            ☰
          </button>
          <button
            type="button"
            aria-expanded={pickerOpen}
            className="flex min-w-0 items-center gap-1 rounded-[8px] px-1 py-1 text-lg font-bold text-ink"
            onClick={() => setPickerOpen((v) => !v)}
          >
            <span className="truncate">{title}</span>
            <span
              aria-hidden
              className="shrink-0 text-xs text-ink-muted transition-transform"
              style={{ transform: pickerOpen ? 'rotate(180deg)' : undefined }}
            >
              ▼
            </span>
          </button>
          <div className="ml-auto flex shrink-0 items-center">
            <button type="button" aria-label="Previous" className="px-2.5 py-1.5 text-lg text-ink-muted" onClick={onPrev}>
              ‹
            </button>
            <button
              type="button"
              className="rounded-full border border-line px-3 py-1 text-sm font-bold"
              onClick={onToday}
            >
              Today
            </button>
            <button type="button" aria-label="Next" className="px-2.5 py-1.5 text-lg text-ink-muted" onClick={onNext}>
              ›
            </button>
          </div>
        </div>
        {pickerOpen && picker && (
          <div className="border-t border-line px-4 py-3">{picker(() => setPickerOpen(false))}</div>
        )}
      </div>
    )
  }

  return (
    <div className="flex shrink-0 items-center justify-between gap-3 border-b border-line bg-surface px-4 py-2">
      <div className="flex items-center gap-2">
        <button type="button" aria-label="Previous" className={NAV_BUTTON} onClick={onPrev}>
          ‹
        </button>
        <button
          type="button"
          className="rounded-full border border-line px-3 py-1 text-sm font-bold transition-colors hover:bg-[var(--pale)]/50"
          onClick={onToday}
        >
          Today
        </button>
        <button type="button" aria-label="Next" className={NAV_BUTTON} onClick={onNext}>
          ›
        </button>
        <span className="text-sm font-semibold text-ink">{title}</span>
      </div>

      <div className="flex shrink-0 gap-0.5 rounded-full p-0.5" style={{ background: 'var(--pale)' }}>
        {VIEWS.map((view) => {
          const isActive = view.to === active
          return (
            <button
              key={view.to}
              type="button"
              aria-current={isActive ? 'page' : undefined}
              className="rounded-full px-3 py-1 text-sm font-bold transition-colors"
              style={
                isActive
                  ? { background: 'var(--surface-raised)', color: 'var(--ink)' }
                  : { color: 'var(--ink-muted)' }
              }
              onClick={() => navigate(view.to)}
            >
              {view.label}
            </button>
          )
        })}
      </div>
    </div>
  )
}
