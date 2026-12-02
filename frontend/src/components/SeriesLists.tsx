import { Link } from 'react-router-dom'

import type { SeriesEntry } from '../lib/repeatDraft'

const LABEL = new Intl.DateTimeFormat(undefined, { weekday: 'short', month: 'short', day: 'numeric' })

function dayLabel(day: string): string {
  const [y, m, d] = day.split('-').map(Number)
  return LABEL.format(new Date(y, m - 1, d))
}

/**
 * Upcoming / Past: the other occurrences of a repeating item's series. Each opens
 * the week at that occurrence and has a tick to finish (or reopen) it from here.
 * Past ones say done or missed, so the streak reads at a glance.
 */
export function SeriesLists({
  upcoming,
  past,
  onToggle,
  busy = false,
  missedLabel = 'missed',
}: {
  upcoming: SeriesEntry[]
  past: SeriesEntry[]
  onToggle: (entry: SeriesEntry) => void
  busy?: boolean
  /** How a past, unfinished occurrence reads; null shows nothing (an event left
   *  unticked was not necessarily missed). */
  missedLabel?: string | null
}) {
  return (
    <div className="mt-4 grid grid-cols-2 gap-6">
      <SeriesList title="Upcoming" entries={upcoming} onToggle={onToggle} busy={busy} state={false} missedLabel={null} />
      <SeriesList title="Past" entries={past} onToggle={onToggle} busy={busy} state missedLabel={missedLabel} />
    </div>
  )
}

function SeriesList({
  title,
  entries,
  onToggle,
  busy,
  state,
  missedLabel,
}: {
  title: string
  entries: SeriesEntry[]
  onToggle: (entry: SeriesEntry) => void
  busy: boolean
  state: boolean
  missedLabel: string | null
}) {
  return (
    <div>
      <h2 className="mb-2 text-xs font-medium uppercase tracking-wide text-ink-faint">{title}</h2>
      {entries.length === 0 ? (
        <p className="text-sm text-ink-faint">None.</p>
      ) : (
        <ul className="flex flex-col gap-1.5">
          {entries.map((entry) => {
            const stateLabel = !state ? null : entry.done ? 'done' : missedLabel
            return (
              <li key={entry.id} className="flex items-center gap-1.5 text-sm">
                <button
                  type="button"
                  disabled={busy}
                  aria-label={`Mark ${dayLabel(entry.day)} ${entry.done ? 'not done' : 'done'}`}
                  onClick={() => onToggle(entry)}
                  className="shrink-0 text-ink-muted hover:text-ink disabled:opacity-50"
                >
                  {entry.done ? '✓' : '○'}
                </button>
                <Link
                  to={entry.href}
                  className={`min-w-0 truncate hover:underline ${entry.done ? 'text-ink-faint line-through' : 'text-ink'}`}
                >
                  {dayLabel(entry.day)}
                  {entry.time && ` · ${entry.time}`}
                </Link>
                {stateLabel && (
                  <span
                    className="ml-auto shrink-0 text-[11px]"
                    style={{ color: entry.done ? 'var(--ink-faint)' : 'var(--over)' }}
                  >
                    {stateLabel}
                  </span>
                )}
              </li>
            )
          })}
        </ul>
      )}
    </div>
  )
}
