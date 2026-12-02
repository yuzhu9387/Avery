import { useLayoutEffect, useMemo, useRef, useState } from 'react'

import type { GanttViewSettings } from '../../api/types'
import { useTags } from '../../hooks/useTags'
import { ganttBar, monthHeaders, timelineColumns, timelineRange, type GanttScale } from '../../lib/taskBoard/gantt'
import { dayCenter, flattenRows, initialScrollLeft, tableNaturalWidth } from '../../lib/taskBoard/ganttLayout'
import { groupTasks } from '../../lib/taskBoard/group'
import { GanttTableBody, GanttTableHeader } from './GanttTable'
import { GanttTimelineBody, GanttTimelineHeader } from './GanttTimeline'
import type { TaskViewProps } from './types'

const STRIP_WIDTH = 32

const SCALES: { value: GanttScale; label: string }[] = [
  { value: 'days', label: 'Days' },
  { value: 'weeks', label: 'Weeks' },
  { value: 'months', label: 'Months' },
]

/** Table on the left, timeline on the right, in one scroll container so rows stay
 *  aligned. The table is sticky on the left; the page itself never scrolls sideways. */
export function GanttView({ tasks, fields, ctx, settings, onSettings }: TaskViewProps<GanttViewSettings>) {
  const tagsQuery = useTags(true)
  // Group collapse is local: the backend's strict Gantt schema has no key for it.
  const [collapsed, setCollapsed] = useState<ReadonlySet<string>>(new Set())
  const scrollRef = useRef<HTMLDivElement>(null)
  const tableRef = useRef<HTMLDivElement>(null)
  const tableHeadRef = useRef<HTMLDivElement>(null)

  const columns = useMemo(
    () =>
      settings.columns.flatMap((key) => {
        const f = fields.find((x) => x.key === key)
        return f ? [f] : []
      }),
    [settings.columns, fields],
  )
  const groups = useMemo(
    () => groupTasks(tasks, settings.group_by, { tags: tagsQuery.data ?? [], fields, ctx }),
    [tasks, settings.group_by, tagsQuery.data, fields, ctx],
  )
  const rows = useMemo(() => flattenRows(groups, collapsed), [groups, collapsed])
  const bars = useMemo(() => new Map(tasks.map((t) => [t.id, ganttBar(t, ctx)])), [tasks, ctx])
  const range = useMemo(() => timelineRange([...bars.values()], ctx.today), [bars, ctx.today])
  const timeCols = useMemo(() => timelineColumns(range, settings.scale), [range, settings.scale])
  const months = useMemo(() => monthHeaders(range), [range])

  const timelineMode = settings.timeline_mode
  const showTable = !timelineMode && !settings.table_collapsed
  const collapsedStrip = !timelineMode && settings.table_collapsed
  // At most 60% of the board, so the timeline always keeps room; extra columns scroll inside the table.
  const tableWidth = `min(${tableNaturalWidth(columns.length)}px, 60cqw)`
  const todayX = dayCenter(timeCols, ctx.today, settings.scale)

  // Bring today into view (a third in from the left) on first render and when the
  // scale changes, not on every data refresh.
  const latest = useRef({ todayX })
  useLayoutEffect(() => {
    latest.current = { todayX }
  })
  useLayoutEffect(() => {
    const el = scrollRef.current
    if (!el) return
    const tableWidth = tableRef.current?.offsetWidth ?? 0
    el.scrollLeft = initialScrollLeft(latest.current.todayX, el.clientWidth - tableWidth)
  }, [settings.scale, tagsQuery.isLoading])

  if (tagsQuery.isLoading) return <p className="text-sm text-ink-faint">Loading tasks…</p>

  const toggleGroup = (key: string) =>
    setCollapsed((prev) => {
      const next = new Set(prev)
      if (next.has(key)) next.delete(key)
      else next.add(key)
      return next
    })

  return (
    <div>
      <div className="mb-2 flex justify-end">
        <div role="group" aria-label="Timeline scale" className="flex rounded-[8px] border border-line p-0.5 text-xs">
          {SCALES.map((s) => (
            <button
              key={s.value}
              type="button"
              aria-pressed={settings.scale === s.value}
              onClick={() => onSettings({ scale: s.value })}
              className={`rounded-[6px] px-2.5 py-1 ${
                settings.scale === s.value ? 'bg-[var(--pale)] text-ink' : 'text-ink-muted hover:text-ink'
              }`}
            >
              {s.label}
            </button>
          ))}
        </div>
      </div>
      <div
        ref={scrollRef}
        className="overflow-auto rounded-[12px] border border-line bg-surface"
        style={{ maxHeight: 'calc(100vh - 14rem)', containerType: 'inline-size' }}
      >
        <div style={{ width: 'max-content', minWidth: '100%' }}>
          <div className="sticky top-0 z-30 flex bg-surface">
            {showTable && (
              <div
                ref={tableHeadRef}
                className="sticky left-0 z-20 shrink-0 overflow-hidden border-r border-line-strong bg-surface"
                style={{ width: tableWidth }}
              >
                <GanttTableHeader columns={columns} onCollapse={() => onSettings({ table_collapsed: true })} />
              </div>
            )}
            {collapsedStrip && (
              <div
                className="sticky left-0 z-20 shrink-0 border-b border-r border-line border-r-line-strong bg-surface"
                style={{ width: STRIP_WIDTH }}
              >
                <button
                  type="button"
                  aria-label="Expand table"
                  title="Expand table"
                  onClick={() => onSettings({ table_collapsed: false })}
                  className="m-1 rounded px-1.5 text-sm text-ink-muted hover:bg-[var(--pale)]/50 hover:text-ink"
                >
                  »
                </button>
              </div>
            )}
            <GanttTimelineHeader columns={timeCols} months={months} scale={settings.scale} />
          </div>
          <div className="flex">
            {showTable && (
              <div
                ref={tableRef}
                className="sticky left-0 z-20 shrink-0 overflow-x-auto border-r border-line-strong bg-surface"
                style={{ width: tableWidth }}
                onScroll={(e) => {
                  if (tableHeadRef.current) tableHeadRef.current.scrollLeft = e.currentTarget.scrollLeft
                }}
              >
                <GanttTableBody rows={rows} columns={columns} ctx={ctx} onToggleGroup={toggleGroup} />
              </div>
            )}
            {collapsedStrip && (
              <div className="sticky left-0 z-20 shrink-0 border-r border-line-strong bg-surface" style={{ width: STRIP_WIDTH }} />
            )}
            <GanttTimelineBody
              rows={rows}
              bars={bars}
              columns={timeCols}
              scale={settings.scale}
              today={ctx.today}
              color={settings.color}
              workingDaysOnly={settings.working_days_only}
              timelineMode={timelineMode}
              groupLabels={showTable ? null : { left: collapsedStrip ? STRIP_WIDTH : 0 }}
              onToggleGroup={toggleGroup}
            />
          </div>
        </div>
      </div>
    </div>
  )
}
