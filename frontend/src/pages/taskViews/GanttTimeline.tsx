import type { CSSProperties } from 'react'
import { Link } from 'react-router-dom'

import { barDays, clipBar, durationLabel, ganttWindow, groupSpan, type GanttBar, type GanttScale, type MonthHeader, type TimelineColumn } from '../../lib/taskBoard/gantt'
import {
  COLUMN_WIDTH,
  HEADER_ROW_HEIGHT,
  ROW_HEIGHT,
  barLabels,
  barRect,
  daySpan,
  dayCenter,
  titleSide,
  type GanttRow,
} from '../../lib/taskBoard/ganttLayout'
import { taskColor } from '../../lib/taskBoard/palette'

const BAR_HEIGHT = 20
const SUMMARY_HEIGHT = 6
const FADE_PX = 14

/** A bar clipped by the timeline window: the clipped end is squared off and fades out. */
function continuesStyle(bar: { before: boolean; after: boolean } | null): CSSProperties {
  if (!bar || (!bar.before && !bar.after)) return {}
  const left = bar.before ? `transparent, #000 ${FADE_PX}px` : '#000, #000'
  const right = bar.after ? `#000 calc(100% - ${FADE_PX}px), transparent` : '#000, #000'
  const mask = `linear-gradient(to right, ${left}, ${right})`
  return {
    borderTopLeftRadius: bar.before ? 0 : undefined,
    borderBottomLeftRadius: bar.before ? 0 : undefined,
    borderTopRightRadius: bar.after ? 0 : undefined,
    borderBottomRightRadius: bar.after ? 0 : undefined,
    maskImage: mask,
    WebkitMaskImage: mask,
  }
}

/** The timeline's month and unit header rows; the view makes them sticky. */
export function GanttTimelineHeader({
  columns,
  months,
  scale,
}: {
  columns: TimelineColumn[]
  months: MonthHeader[]
  scale: GanttScale
}) {
  const colW = COLUMN_WIDTH[scale]
  return (
      <div className="shrink-0 border-b border-line bg-surface" style={{ width: columns.length * colW, height: HEADER_ROW_HEIGHT * 2 }}>
        <div className="relative border-b border-line" style={{ height: HEADER_ROW_HEIGHT }}>
          {months.map((m) => {
            const a = daySpan(columns, m.start, scale)
            const b = daySpan(columns, m.end, scale)
            return (
              <div
                key={m.key}
                className="absolute top-0 flex h-full items-center truncate border-r border-line px-2 text-xs font-medium text-ink-muted"
                style={{ left: a.x, width: b.x + b.w - a.x }}
              >
                {m.label}
              </div>
            )
          })}
        </div>
        <div className="flex" style={{ height: HEADER_ROW_HEIGHT }}>
          {columns.map((c) => (
            <div
              key={c.key}
              className={`flex shrink-0 items-center justify-center border-r border-line text-xs ${
                c.weekend ? 'bg-[var(--bg)] text-ink-faint' : 'text-ink-muted'
              }`}
              style={{ width: colW }}
            >
              {c.label}
            </div>
          ))}
        </div>
      </div>

  )
}

/** The timeline body: shaded weekends, a today line, and one fixed-height row per table
 *  row. Bars are display-only. */
export function GanttTimelineBody({
  rows,
  bars,
  columns,
  scale,
  today,
  color,
  workingDaysOnly,
  timelineMode,
  groupLabels,
  onToggleGroup,
}: {
  rows: GanttRow[]
  bars: Map<number, GanttBar | null>
  columns: TimelineColumn[]
  scale: GanttScale
  today: string
  color: number
  workingDaysOnly: boolean
  timelineMode: boolean
  /** With the table hidden, group headers carry their own label; `left` clears anything sticky beside it. */
  groupLabels: { left: number } | null
  onToggleGroup: (key: string) => void
}) {
  const colW = COLUMN_WIDTH[scale]
  const total = columns.length * colW
  const fill = taskColor(color)
  const todayX = dayCenter(columns, today, scale)
  const window = ganttWindow(today)

  return (
    <div className="relative shrink-0" style={{ width: total }}>
      <div
        className="relative"
        style={{
          height: rows.length * ROW_HEIGHT,
          backgroundImage: 'linear-gradient(to right, var(--line) 1px, transparent 1px)',
          backgroundSize: `${colW}px 100%`,
        }}
      >
        {scale === 'days' &&
          columns.map((c, i) =>
            c.weekend ? (
              <div key={c.key} className="absolute top-0 h-full bg-[var(--bg)]/70" style={{ left: i * colW, width: colW }} aria-hidden />
            ) : null,
          )}
        {rows.map((row) => {
          if (row.kind === 'group') {
            const span = groupSpan(row.group.tasks.map((t) => bars.get(t.id) ?? null).map((b) => (b ? clipBar(b, window) : null)))
            const rect = span ? barRect(columns, span, scale) : null
            const barTop = groupLabels ? ROW_HEIGHT - SUMMARY_HEIGHT - 3 : (ROW_HEIGHT - SUMMARY_HEIGHT) / 2
            return (
              <div
                key={`g:${row.group.key}`}
                className={`relative border-b border-line bg-[var(--bg)]/80 ${row.group.muted ? 'opacity-60' : ''}`}
                style={{ height: ROW_HEIGHT }}
              >
                {groupLabels && (
                  <button
                    type="button"
                    aria-expanded={!row.collapsed}
                    onClick={() => onToggleGroup(row.group.key)}
                    className="sticky z-[1] flex h-[22px] w-fit items-center gap-2 bg-[var(--bg)] px-2 text-left text-sm font-medium text-ink"
                    style={{ left: groupLabels.left, top: 0 }}
                  >
                    <span className="w-3 text-xs text-ink-faint" aria-hidden>
                      {row.collapsed ? '▸' : '▾'}
                    </span>
                    {row.group.colorVar && (
                      <span className="size-2 shrink-0 rounded-full" style={{ background: row.group.colorVar }} aria-hidden />
                    )}
                    <span style={row.group.overdue ? { color: 'var(--over)' } : undefined}>{row.group.label}</span>
                    <span className="text-xs font-normal text-ink-faint">{row.group.tasks.length}</span>
                  </button>
                )}
                {rect && (
                  <div
                    className="absolute rounded-full opacity-70"
                    style={{ left: rect.left, width: rect.width, height: SUMMARY_HEIGHT, top: barTop, background: fill }}
                    aria-hidden
                  />
                )}
              </div>
            )
          }
          const { task } = row
          const bar = bars.get(task.id) ?? null
          const done = task.status === 'done'
          const clipped = bar ? clipBar(bar, window) : null
          const rect = clipped ? barRect(columns, clipped, scale) : null
          const label = bar && rect ? barLabels(task.name, durationLabel(barDays(bar, workingDaysOnly)), rect.width, timelineMode) : null
          const side = rect ? titleSide(rect.left + rect.width, total, label?.outside ?? '') : 'right'
          return (
            <div
              key={`t:${task.id}`}
              className={`relative border-b border-line ${row.group.muted ? 'opacity-60' : ''}`}
              style={{ height: ROW_HEIGHT }}
            >
              <Link
                to={`/tasks/${task.id}`}
                draggable={false}
                aria-label={task.name}
                tabIndex={timelineMode ? 0 : -1}
                className="absolute inset-0 block cursor-pointer hover:bg-[var(--pale)]/20"
              >
                {rect && label && (
                  <>
                    <span
                      className={`absolute flex items-center overflow-hidden whitespace-nowrap rounded-[6px] px-2 text-[11px] font-medium text-ink ${done ? 'opacity-45' : ''}`}
                      style={{
                        left: rect.left,
                        width: rect.width,
                        height: BAR_HEIGHT,
                        top: (ROW_HEIGHT - BAR_HEIGHT) / 2,
                        background: fill,
                        ...continuesStyle(clipped),
                      }}
                      title={clipped?.before || clipped?.after ? 'Extends beyond the timeline' : undefined}
                    >
                      {label.inside}
                    </span>
                    {label.outside !== '' && (
                      <span
                        className={`absolute truncate whitespace-nowrap text-xs ${done ? 'text-ink-faint line-through' : 'text-ink-muted'}`}
                        style={{
                          top: (ROW_HEIGHT - 16) / 2,
                          lineHeight: '16px',
                          maxWidth: 240,
                          ...(side === 'right'
                            ? { left: rect.left + rect.width + 6 }
                            : { right: total - rect.left + 6, textAlign: 'right' as const }),
                        }}
                      >
                        {label.outside}
                      </span>
                    )}
                  </>
                )}
              </Link>
            </div>
          )
        })}
        <div
          className="pointer-events-none absolute top-0 h-full w-px"
          style={{ left: todayX, background: 'var(--over)' }}
          aria-hidden
        >
          <span className="absolute -left-[3px] -top-[3px] size-[7px] rounded-full" style={{ background: 'var(--over)' }} />
        </div>
      </div>
    </div>
  )
}
