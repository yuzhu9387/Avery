import type { PlanItem } from '../../api/types'
import { formatTimeRange } from '../../lib/datetime'
import type { RowAction } from '../../lib/plans'
import { shortDay } from '../../lib/plans'
import { LabelChip } from './ui'

const ACTION_LINK =
  'rounded-full px-2 py-0.5 text-xs text-ink-muted transition-colors hover:bg-[var(--pale)]/50 hover:text-ink'

/** One planned session or rest day. Which controls it shows comes only from
 *  `rowActions`, so a row never offers a checkbox with no to-do behind it. */
export function ItemRow({
  item,
  actions,
  pending,
  labelColor,
  onAction,
}: {
  item: PlanItem
  actions: RowAction[]
  pending: boolean
  /** This label's colour within the plan, from `labelPalette`. */
  labelColor?: string
  onAction: (action: RowAction) => void
}) {
  const has = (a: RowAction) => actions.includes(a)
  const done = item.state === 'done'
  const skipped = item.state === 'skipped'
  const moved = item.effective_day !== item.day
  const time =
    item.effective_start && item.effective_end
      ? formatTimeRange(item.effective_start, item.effective_end)
      : null

  if (item.kind === 'rest') {
    return (
      <div className="flex items-center gap-2 py-1">
        <span
          className="rounded-full px-2 py-px text-[11px] font-medium text-ink-muted"
          style={{ background: 'color-mix(in srgb, var(--pale) 70%, transparent)' }}
        >
          {item.label || 'Rest'}
        </span>
        {item.title && <span className="text-sm text-ink-muted">{item.title}</span>}
        <span className="flex-1" />
        {has('edit') && (
          <button type="button" onClick={() => onAction('edit')} className={ACTION_LINK}>
            Edit
          </button>
        )}
      </div>
    )
  }

  return (
    <div className="flex items-start gap-3 py-1.5">
      {has('toggle') ? (
        <input
          type="checkbox"
          checked={done}
          disabled={pending}
          onChange={() => onAction('toggle')}
          aria-label={done ? `Mark ${item.title} not done` : `Mark ${item.title} done`}
          className="mt-1"
        />
      ) : (
        <span aria-hidden className="mt-1 inline-block w-[13px]" />
      )}
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <LabelChip label={item.label} color={labelColor} />
          {has('edit') ? (
            <button
              type="button"
              onClick={() => onAction('edit')}
              className={`text-left text-sm font-medium hover:underline ${skipped ? 'text-ink-faint line-through' : 'text-ink'}`}
            >
              {item.title}
            </button>
          ) : (
            <span className={`text-sm font-medium ${skipped ? 'text-ink-faint line-through' : 'text-ink'}`}>
              {item.title}
            </span>
          )}
        </div>
        {item.detail && <p className="text-xs text-ink-muted">{item.detail}</p>}
        {item.result && (
          <p className="text-xs text-ink">
            <span className="text-ink-faint">Result: </span>
            {item.result}
          </p>
        )}
        {moved && <p className="text-[11px] text-ink-faint">Moved from {shortDay(item.day)}</p>}
      </div>

      <div className="flex shrink-0 flex-wrap items-center justify-end gap-1">
        {item.state === 'missed' && (
          <span className="text-xs font-medium" style={{ color: 'var(--over)' }}>
            Missed
          </span>
        )}
        {skipped && <span className="text-xs text-ink-faint">Skipped</span>}
        {done && <span className="text-xs" style={{ color: 'var(--pass)' }}>Done</span>}
        {time && !skipped && item.state !== 'missed' && <span className="text-xs text-ink-faint">{time}</span>}
        {has('schedule') && (
          <button type="button" disabled={pending} onClick={() => onAction('schedule')} className={ACTION_LINK}>
            Put on calendar
          </button>
        )}
        {has('reschedule') && (
          <button type="button" disabled={pending} onClick={() => onAction('reschedule')} className={ACTION_LINK}>
            Reschedule
          </button>
        )}
        {has('result') && (
          <button type="button" disabled={pending} onClick={() => onAction('result')} className={ACTION_LINK}>
            Result
          </button>
        )}
        {has('skip') && (
          <button type="button" disabled={pending} onClick={() => onAction('skip')} className={ACTION_LINK}>
            Skip
          </button>
        )}
        {has('unskip') && (
          <button type="button" disabled={pending} onClick={() => onAction('unskip')} className={ACTION_LINK}>
            Unskip
          </button>
        )}
        {/* Rows with an edit form delete from inside it; a skipped row has none. */}
        {has('delete') && !has('edit') && !has('reschedule') && (
          <button type="button" disabled={pending} onClick={() => onAction('delete')} className={ACTION_LINK}>
            Delete
          </button>
        )}
      </div>
    </div>
  )
}
