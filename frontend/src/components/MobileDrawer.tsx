import { useEffect } from 'react'
import type { ReactNode } from 'react'

import type { Span } from '../lib/calendarRange'
import { listenEscape } from '../lib/escapeClose'
import { IconView3Days, IconViewDay, IconViewMonth, IconViewSchedule, IconViewWeek } from './icons'

/** What the phone shows: a time grid of 1, 3 or 7 days, the month, or the schedule list. */
export type CalendarView = Span | 'month' | 'schedule'

const VIEWS: { value: CalendarView; label: string; Icon: typeof IconViewDay }[] = [
  { value: 1, label: 'Day', Icon: IconViewDay },
  { value: 3, label: '3 Days', Icon: IconView3Days },
  { value: 7, label: 'Week', Icon: IconViewWeek },
  { value: 'month', label: 'Month', Icon: IconViewMonth },
  { value: 'schedule', label: 'Schedule', Icon: IconViewSchedule },
]

/**
 * The phone's left-hand drawer, opened from ☰: the view switch on top, then the
 * desktop rail's content (`children`, a CalendarSidebar in its drawer variant).
 * Closes on the backdrop, Escape, picking a view, or following any link inside —
 * every link here opens a panel or another page, and the drawer must not be left
 * covering it.
 */
export function MobileDrawer({
  open,
  onClose,
  active,
  onPickView,
  children,
}: {
  open: boolean
  onClose: () => void
  active: CalendarView
  onPickView: (view: CalendarView) => void
  children: ReactNode
}) {
  useEffect(() => {
    if (!open) return
    return listenEscape(document, onClose)
  }, [open, onClose])

  if (!open) return null

  return (
    <div className="fixed inset-0 z-[70]">
      <div className="absolute inset-0 bg-black/30" onClick={onClose} aria-hidden />
      <div
        role="dialog"
        aria-label="Calendar menu"
        className="absolute inset-y-0 left-0 flex w-[85%] max-w-[320px] flex-col bg-surface shadow-xl"
        onClick={(e) => {
          if ((e.target as HTMLElement).closest('a')) onClose()
        }}
      >
        <div className="flex shrink-0 items-center gap-2 border-b border-line px-4 py-3">
          <img src="/avery-logo.png" alt="" width={28} height={28} />
          <span className="text-lg font-bold tracking-tight">Avery</span>
        </div>

        <div className="grid shrink-0 grid-cols-5 gap-1 border-b border-line p-2">
          {VIEWS.map(({ value, label, Icon }) => {
            const isActive = value === active
            return (
              <button
                key={label}
                type="button"
                aria-pressed={isActive}
                className="flex flex-col items-center gap-1 rounded-[10px] py-2 text-xs font-medium transition-colors"
                style={
                  isActive
                    ? { background: 'var(--pale)', color: 'var(--ink)' }
                    : { color: 'var(--ink-muted)' }
                }
                onClick={() => {
                  onPickView(value)
                  onClose()
                }}
              >
                <Icon width={22} height={22} />
                {label}
              </button>
            )
          })}
        </div>

        <div className="flex min-h-0 flex-1 flex-col">{children}</div>
      </div>
    </div>
  )
}
