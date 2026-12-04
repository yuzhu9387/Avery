import { useCallback, useMemo, useState } from 'react'
import type { MouseEvent } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link, useLocation, useNavigate, useOutletContext, useSearchParams } from 'react-router-dom'

import type { HeaderSlot } from '../App'
import { listEvents } from '../api/events'
import { qk } from '../api/keys'
import { CalendarSidebar } from '../components/CalendarSidebar'
import { CalendarToolbar } from '../components/CalendarToolbar'
import { Confetti, type Burst } from '../components/Confetti'
import { MiniMonth } from '../components/MiniMonth'
import { MobileDrawer, type CalendarView } from '../components/MobileDrawer'
import { useIntegrations } from '../hooks/useAuth'
import { storeCalendarSpan } from '../hooks/useCalendarSpan'
import { useExternalSync } from '../hooks/useExternalSync'
import { useHideRoutine } from '../hooks/useHideRoutine'
import { useIsNarrow } from '../hooks/useIsNarrow'
import { useTagMap, useTags } from '../hooks/useTags'
import { useTagVisibility } from '../hooks/useTagVisibility'
import { useTasks, useUpdateTask } from '../hooks/useTasks'
import { useWeek, useWeekRatios, weekRange } from '../hooks/useWeek'
import { dayLink } from '../lib/calendarRange'
import { addDays, formatDate, formatTimeRange, mondayOf, parseLocal } from '../lib/datetime'
import { SCHEDULE_DAYS, scheduleDays, scheduleRange, type ScheduleEntry } from '../lib/schedule'
import { isEventVisible } from '../lib/tagVisibility'

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']
const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']

const asDate = (day: string) => parseLocal(`${day}T00:00:00`)
const shortDate = (d: Date) => `${MONTHS[d.getMonth()].slice(0, 3)} ${d.getDate()}`

/** "Dec 2 – Dec 29, 2026"; on a phone, where the bar is tight, "Dec 2 – Dec 29". */
function rangeTitle(first: string, last: string, short: boolean): string {
  const a = asDate(first)
  const b = asDate(last)
  if (short) return `${shortDate(a)} – ${shortDate(b)}`
  return a.getFullYear() === b.getFullYear()
    ? `${shortDate(a)} – ${shortDate(b)}, ${b.getFullYear()}`
    : `${shortDate(a)}, ${a.getFullYear()} – ${shortDate(b)}, ${b.getFullYear()}`
}

/**
 * The calendar as a list, like Google Calendar's Schedule view: from today on, day
 * by day, every event and task with something on it. An event opens its own page;
 * a task is ticked done right here. Four weeks at a time — ‹ › page by four weeks
 * and "Show more" adds four more below. Routine blocks are left out (see below).
 */
export default function SchedulePage() {
  const { railOpen } = useOutletContext<HeaderSlot>()
  const navigate = useNavigate()
  const isNarrow = useIsNarrow()
  const [drawerOpen, setDrawerOpen] = useState(false)
  const closeDrawer = useCallback(() => setDrawerOpen(false), [])
  const pickView = (view: CalendarView) => {
    if (view === 'schedule') return
    if (view === 'month') {
      navigate('/month')
      return
    }
    storeCalendarSpan(view)
    navigate('/')
  }

  const today = formatDate(new Date())
  const location = useLocation()
  const [params] = useSearchParams()
  // `?from=` opens the list on a given day — how the mini month comes back here
  // from a page opened over the schedule.
  const from = params.get('from')
  const [start, setStart] = useState(() => (from && /^\d{4}-\d{2}-\d{2}$/.test(from) ? from : today))
  const [count, setCount] = useState(SCHEDULE_DAYS)
  const days = useMemo(() => scheduleRange(start, count), [start, count])
  const rangeStart = `${days[0]}T00:00:00`
  const rangeEnd = `${formatDate(addDays(asDate(days[days.length - 1]), 1))}T00:00:00`
  const page = (n: number) => {
    setStart(formatDate(addDays(asDate(start), n * SCHEDULE_DAYS)))
    setCount(SCHEDULE_DAYS)
  }
  const jumpTo = (day: Date) => {
    setStart(formatDate(day))
    setCount(SCHEDULE_DAYS)
  }

  // The rail describes the actual current week, as it does beside the month view.
  const [thisWeekMonday] = useState(() => mondayOf(new Date()))
  const week = useWeek(thisWeekMonday)
  const ratios = useWeekRatios(thisWeekMonday, week.isSuccess)
  const period = weekRange(thisWeekMonday)
  const tags = useTags()
  const tagMap = useTagMap()
  const selectableTags = useMemo(() => (tags.data ?? []).filter((t) => !t.archived), [tags.data])
  const selectableTagIds = useMemo(
    () => (tags.isSuccess ? selectableTags.map((t) => t.id) : undefined),
    [tags.isSuccess, selectableTags],
  )
  const { hidden, toggle } = useTagVisibility(selectableTagIds)
  const { hideRoutine, toggle: toggleHideRoutine } = useHideRoutine()

  const integrations = useIntegrations()
  const externalCalendars = (['google', 'lark'] as const)
    .filter((provider) => integrations.data?.[provider].calendar?.connected)
    .map((provider) => ({ provider, email: integrations.data?.[provider].calendar?.account_email ?? '' }))
  const [hiddenSources, setHiddenSources] = useState<string[]>([])
  useExternalSync('google', rangeStart, rangeEnd, !!integrations.data?.google.calendar?.connected)
  useExternalSync('lark', rangeStart, rangeEnd, !!integrations.data?.lark.calendar?.connected)

  const eventsQuery = useQuery({
    queryKey: qk.events({ start: rangeStart, end: rangeEnd }),
    queryFn: () => listEvents({ start: rangeStart, end: rangeEnd }),
    // Paging keeps the last list on screen (under a loading bar) until the next lands.
    placeholderData: (previous) => previous,
  })
  const tasksQuery = useTasks()
  const updateTask = useUpdateTask()
  const [burst, setBurst] = useState<Burst | null>(null)
  const clearBurst = useCallback(() => setBurst(null), [])

  const visibleEvents = useMemo(
    () =>
      (eventsQuery.data ?? []).filter((e) => {
        const external = e.source === 'google' || e.source === 'lark'
        if (external && hiddenSources.includes(e.source)) return false
        // Untagged mirrors bypass the tag filter, as on the week and month views.
        if ((!external || e.tag_ids.length > 0) && !isEventVisible(e.tag_ids, hidden)) return false
        // Routine blocks are the week's background, not things on the agenda — and
        // they exist only for weeks already opened, so listing them would show them
        // for this week and not the next.
        return e.source !== 'routine'
      }),
    [eventsQuery.data, hidden, hiddenSources],
  )
  const list = useMemo(
    () => scheduleDays({ days, events: visibleEvents, tasks: tasksQuery.data ?? [], today }),
    [days, visibleEvents, tasksQuery.data, today],
  )

  const toggleTask = (entry: ScheduleEntry, e: MouseEvent) => {
    const done = entry.item.completed_at !== null
    updateTask.mutate({ id: entry.item.taskId!, body: { status: done ? 'todo' : 'done' } })
    if (!done) setBurst({ id: Date.now(), x: e.clientX, y: e.clientY })
  }

  const sidebar = (variant: 'rail' | 'drawer') => (
    <CalendarSidebar
      variant={variant}
      selectedWeekStart={mondayOf(asDate(start))}
      // On the schedule itself a day just moves the list. With a page open over it
      // (Tasks, a plan, …) the pick also closes that page, as it does over the week
      // and month — otherwise the list moved unseen behind the page.
      onPickDay={(day) =>
        variant !== 'rail'
          ? navigate(dayLink(day))
          : location.pathname === '/schedule'
            ? jumpTo(day)
            : navigate(`/schedule?${new URLSearchParams({ from: formatDate(day) })}`)
      }
      ratios={ratios}
      view="schedule"
      periodLabel="This week"
      periodStart={period.start}
      periodEnd={period.end}
      tags={selectableTags}
      hidden={hidden}
      onToggle={toggle}
      hideRoutine={hideRoutine}
      onToggleHideRoutine={toggleHideRoutine}
      externalCalendars={externalCalendars}
      hiddenSources={hiddenSources}
      onToggleSource={(provider) =>
        setHiddenSources((prev) => (prev.includes(provider) ? prev.filter((p) => p !== provider) : [...prev, provider]))
      }
    />
  )

  const loading = eventsQuery.isLoading || tasksQuery.isLoading
  let lastMonth = ''

  return (
    <div className="flex h-full min-h-0">
      {!isNarrow && railOpen && sidebar('rail')}
      {isNarrow && (
        <MobileDrawer open={drawerOpen} onClose={closeDrawer} active="schedule" onPickView={pickView}>
          {sidebar('drawer')}
        </MobileDrawer>
      )}

      <div className="flex min-h-0 min-w-0 flex-1 flex-col">
        <CalendarToolbar
          title={rangeTitle(days[0], days[days.length - 1], isNarrow)}
          onPrev={() => page(-1)}
          onNext={() => page(1)}
          onToday={() => jumpTo(new Date())}
          onOpenMenu={() => setDrawerOpen(true)}
          picker={(close) => (
            <MiniMonth
              selectedWeekStart={mondayOf(asDate(start))}
              initialMonth={asDate(start)}
              onPick={(day) => {
                jumpTo(day)
                close()
              }}
            />
          )}
        />

        <div className="relative min-h-0 flex-1 overflow-y-auto">
          {eventsQuery.isPlaceholderData && (
            <div role="status" aria-label="Loading" className="loading-bar pointer-events-none sticky inset-x-0 top-0 z-10 h-0.5" />
          )}
          <div className="mx-auto max-w-3xl px-3 pb-10 sm:px-6">
            {loading && <p className="py-4 text-sm text-ink-faint">Loading schedule…</p>}
            {eventsQuery.isError && <p className="py-4 text-sm text-ink-faint">Couldn't load your schedule.</p>}
            {(updateTask.isError) && (
              <p className="py-2 text-xs text-ink-faint">Couldn't update that task. It may have been changed elsewhere.</p>
            )}

            {!loading &&
              list.map(({ day, entries }) => {
                const date = asDate(day)
                const monthLabel = `${MONTHS[date.getMonth()]} ${date.getFullYear()}`
                const header = monthLabel !== lastMonth ? monthLabel : null
                lastMonth = monthLabel
                const isToday = day === today
                return (
                  <div key={day}>
                    {header && <h2 className="pb-1 pt-5 text-sm font-bold text-ink">{header}</h2>}
                    <section
                      aria-label={day}
                      className="flex gap-3 border-b border-line py-2.5 sm:gap-5"
                    >
                      <div className="w-11 shrink-0 pt-0.5 text-center sm:w-14">
                        <div
                          className="text-[11px] uppercase tracking-wide"
                          style={{ color: isToday ? 'var(--rose-deep)' : 'var(--ink-faint)', fontWeight: isToday ? 700 : 400 }}
                        >
                          {WEEKDAYS[date.getDay()]}
                        </div>
                        <div
                          className="mx-auto flex size-8 items-center justify-center rounded-full text-lg"
                          style={
                            isToday
                              ? { background: 'var(--rose-deep)', color: 'var(--surface-raised)', fontWeight: 700 }
                              : { color: 'var(--ink)' }
                          }
                        >
                          {date.getDate()}
                        </div>
                      </div>
                      <ul className="flex min-w-0 flex-1 flex-col gap-0.5 pt-0.5">
                        {entries.length === 0 && <li className="px-2 py-1.5 text-sm text-ink-faint">Nothing planned</li>}
                        {entries.map((entry) => (
                          <ScheduleRow
                            key={entry.item.id}
                            entry={entry}
                            color={tagMap.get(entry.item.tag_ids[0])?.color}
                            onToggle={(e) => toggleTask(entry, e)}
                            pending={updateTask.isPending}
                          />
                        ))}
                      </ul>
                    </section>
                  </div>
                )
              })}

            {!loading && list.every((d) => d.entries.length === 0) && (
              <p className="py-4 text-sm text-ink-faint">Nothing scheduled in these four weeks.</p>
            )}

            {!loading && (
              <div className="flex justify-center pt-5">
                <button
                  type="button"
                  className="rounded-full border border-line px-4 py-1.5 text-sm text-ink-muted transition-colors hover:bg-[var(--pale)]/50 hover:text-ink"
                  onClick={() => setCount((c) => c + SCHEDULE_DAYS)}
                >
                  Show more
                </button>
              </div>
            )}
          </div>
        </div>
      </div>

      <Confetti burst={burst} onDone={clearBurst} />
    </div>
  )
}

function ScheduleRow({
  entry,
  color,
  onToggle,
  pending,
}: {
  entry: ScheduleEntry
  color: string | undefined
  onToggle: (e: MouseEvent) => void
  pending: boolean
}) {
  const { item, overdueFrom } = entry
  const done = item.completed_at !== null
  const time = item.all_day ? 'All day' : formatTimeRange(item.start_at, item.end_at)
  const swatch = color ?? 'var(--line-strong)'
  const body = (
    <div className="min-w-0 flex-1 sm:flex sm:items-baseline sm:gap-3">
      <span className="block text-xs text-ink-muted tabular-nums sm:w-24 sm:shrink-0">{time}</span>
      <span className="flex min-w-0 items-baseline gap-2">
        <span className={`truncate text-sm ${done ? 'text-ink-faint line-through' : 'text-ink'}`}>{item.title}</span>
        {overdueFrom && (
          <span className="shrink-0 text-[11px]" style={{ color: 'var(--over)' }}>
            from {shortDate(asDate(overdueFrom))}
          </span>
        )}
      </span>
    </div>
  )

  if (item.kind === 'event') {
    return (
      <li>
        <Link
          to={`/events/${item.id}?view=schedule`}
          className="flex items-start gap-3 rounded-[8px] px-2 py-1.5 transition-colors hover:bg-[var(--pale)]/40"
        >
          <span aria-hidden className="mt-0.5 flex size-4 shrink-0 items-center justify-center">
            <span className="size-2.5 rounded-full" style={{ background: swatch }} />
          </span>
          {body}
        </Link>
      </li>
    )
  }

  return (
    <li className="flex items-start gap-3 rounded-[8px] px-2 py-1.5 transition-colors hover:bg-[var(--pale)]/40">
      <button
        type="button"
        role="checkbox"
        aria-checked={done}
        aria-label={`${done ? 'Mark not done' : 'Mark done'}: ${item.title}`}
        disabled={pending}
        onClick={onToggle}
        className="mt-0.5 flex size-4 shrink-0 items-center justify-center rounded-full border-2 text-[10px] leading-none"
        style={{ borderColor: swatch, background: done ? swatch : 'transparent', color: 'var(--surface-raised)' }}
      >
        {done ? '✓' : ''}
      </button>
      <Link to={`/tasks/${item.taskId}?view=schedule`} className="min-w-0 flex-1 hover:underline">
        {body}
      </Link>
    </li>
  )
}
