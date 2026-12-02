import type { TaskStatus } from '../api/types'
import { statusSegments } from '../lib/statusBar'

/** How far along the bar is coloured, by where the task is. */
const FILL: Record<TaskStatus, string> = {
  todo: 'color-mix(in srgb, var(--ink-faint) 30%, var(--surface))',
  doing: 'color-mix(in srgb, var(--teal) 45%, var(--surface))',
  done: 'color-mix(in srgb, var(--sage) 60%, var(--surface))',
  archived: 'var(--surface)',
}

/**
 * Todo · Doing · Done as one clickable progress bar: every step up to the current
 * one is filled, and clicking a segment moves the task there.
 */
export function StatusBar({
  status,
  disabled,
  onChange,
}: {
  status: TaskStatus
  disabled?: boolean
  onChange: (next: 'todo' | 'doing' | 'done') => void
}) {
  return (
    <div
      role="radiogroup"
      aria-label="Status"
      className="flex w-full max-w-xs overflow-hidden rounded-full border border-line text-xs"
    >
      {statusSegments(status).map((seg, i) => (
        <button
          key={seg.key}
          type="button"
          role="radio"
          aria-checked={seg.current}
          disabled={disabled}
          onClick={() => !seg.current && onChange(seg.key)}
          className={`flex-1 px-3 py-1 transition-colors disabled:opacity-60 ${i > 0 ? 'border-l border-line' : ''} ${
            seg.current ? 'font-bold text-ink' : 'text-ink-muted hover:text-ink'
          }`}
          style={{ background: seg.filled ? FILL[status] : 'var(--surface)' }}
        >
          {seg.label}
        </button>
      ))}
    </div>
  )
}
