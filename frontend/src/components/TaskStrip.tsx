import type { Task } from '../api/types'
import type { StripEntry } from '../lib/calendarItems'

/** The most a day's strip grows to (about three rows); beyond that it scrolls
 *  inside itself. Shorter lists take only the room they need — header cells in a
 *  row share one height, so the row is as tall as the busiest day. */
export const TASK_STRIP_PX = 72

const SHORT = new Intl.DateTimeFormat(undefined, { weekday: 'short', month: 'short', day: 'numeric' })

/** "from Mon, Nov 30" for an overdue task shown on today. */
function overdueLabel(day: string): string {
  const [y, m, d] = day.split('-').map(Number)
  return `from ${SHORT.format(new Date(y, m - 1, d))}`
}

/**
 * One day's untimed tasks, at the top of its column: a checkbox to finish each in
 * place and its name to open it. Overdue tasks (on today) say which day they were
 * planned for.
 */
export function TaskStrip({
  entries,
  onToggle,
  onOpen,
}: {
  entries: StripEntry[]
  onToggle: (task: Task, point: { x: number; y: number }) => void
  onOpen: (task: Task) => void
}) {
  return (
    <div
      className="mt-1 overflow-y-auto text-left"
      style={{ maxHeight: TASK_STRIP_PX }}
      // The header cell is a sticky sibling of the grid; keep wheel scrolling here.
      onWheel={(e) => e.stopPropagation()}
    >
      {entries.map(({ task, overdueFrom, missed }) => {
        const done = task.status === 'done'
        return (
          <div key={task.id} className="flex items-start gap-1 py-[1px] text-[11px] leading-[18px]">
            <button
              type="button"
              aria-label={done ? `Mark ${task.name} not done` : `Mark ${task.name} done`}
              // In a narrow day the ○ would leave three letters for the name: it
              // goes, and the task is completed from its popover instead.
              className="shrink-0 px-0.5 text-[11px] leading-[18px] text-ink-muted hover:text-ink @max-[64px]:hidden"
              onClick={(e) => onToggle(task, { x: e.clientX, y: e.clientY })}
            >
              {done ? '✓' : '○'}
            </button>
            <button
              type="button"
              onClick={() => onOpen(task)}
              title={[task.name, overdueFrom && overdueLabel(overdueFrom), missed && `missed ${missed}`]
                .filter(Boolean)
                .join(' · ')}
              className="min-w-0 flex-1 text-left"
            >
              <span
                className={`block truncate hover:underline @max-[64px]:line-clamp-2 @max-[64px]:whitespace-normal @max-[64px]:text-[10px] @max-[64px]:leading-[13px] @max-[64px]:[overflow-wrap:anywhere] ${done ? 'text-ink-faint line-through' : 'text-ink'}`}
              >
                {task.name}
              </span>
              {/* Its own line: in a narrow column the label beside the name left
               *  room for one letter of it. */}
              {(overdueFrom !== null || !!missed) && (
                <span className="block truncate text-[9px] leading-[12px]" style={{ color: 'var(--over)' }}>
                  {[overdueFrom && overdueLabel(overdueFrom), missed && `missed ${missed}`].filter(Boolean).join(' · ')}
                </span>
              )}
            </button>
          </div>
        )
      })}
    </div>
  )
}
