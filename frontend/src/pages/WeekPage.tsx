import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useLocation, useNavigate, useOutletContext, useSearchParams } from 'react-router-dom'

import type { HeaderSlot } from '../App'
import { errorMessage } from '../api/client'
import { invalidateCalendar } from '../api/invalidate'
import { materializeWeek } from '../api/routines'
import type { CalendarItem } from '../lib/calendarItems'
import { eventItem, gridTasks, stripTasksByDay, taskItem } from '../lib/calendarItems'
import type { Task } from '../api/types'
import { useCreateTask, useUpdateTask } from '../hooks/useTasks'
import type { QuickCreateDraft } from '../components/QuickCreatePopover'
import { CalendarSidebar } from '../components/CalendarSidebar'
import { CalendarToolbar } from '../components/CalendarToolbar'
import { Confetti, type Burst } from '../components/Confetti'
import { QuickCreatePopover } from '../components/QuickCreatePopover'
import { WeekGrid, type SlotClick } from '../components/WeekGrid'
import { CardPopover } from '../components/CardPopover'
import { CreateFab } from '../components/CreateFab'
import { MiniMonth } from '../components/MiniMonth'
import { MobileDrawer, type CalendarView } from '../components/MobileDrawer'
import { useCalendarSpan } from '../hooks/useCalendarSpan'
import { useDays } from '../hooks/useDays'
import { useEventDrag } from '../hooks/useEventDrag'
import { useEventMutations } from '../hooks/useEventMutations'
import { useGridZoom } from '../hooks/useGridZoom'
import { useHideRoutine } from '../hooks/useHideRoutine'
import { useIsNarrow } from '../hooks/useIsNarrow'
import { useTagMap, useTags } from '../hooks/useTags'
import { useTagVisibility } from '../hooks/useTagVisibility'
import { useExternalSync } from '../hooks/useExternalSync'
import { useIntegrations } from '../hooks/useAuth'
import { useWeekRatios, weekRange } from '../hooks/useWeek'
import {
  dayLink,
  defaultCreateSlot,
  rangeTitle,
  startShowing,
  stepStart,
  syncWindow,
  todayStart,
  visibleDays,
  visibleStart,
  type Span,
} from '../lib/calendarRange'
import { addDays, formatDate, mondayOf, parseLocal } from '../lib/datetime'
import { minutesToPx } from '../lib/geometry'
import { isEventVisible } from '../lib/tagVisibility'

const MONTH_NAMES = [
  'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec',
]
/** The phone's hour-label column: "10 AM" fits; 56px would cost a column a fifth. */
const PHONE_GUTTER_PX = 44

function rangeLabel(monday: Date): string {
  const end = addDays(monday, 6)
  const start = `${MONTH_NAMES[monday.getMonth()]} ${monday.getDate()}`
  const finish = `${MONTH_NAMES[end.getMonth()]} ${end.getDate()}, ${end.getFullYear()}`
  return `${start} – ${finish}`
}

export default function WeekPage() {
  const navigate = useNavigate()
  const location = useLocation()
  const { railOpen } = useOutletContext<HeaderSlot>()
  // The week on screen lives in `?week=YYYY-MM-DD` rather than local state, so it
  // survives opening Tasks/Routine/Rules and coming back, and so the month view's
  // mini-calendar can link straight to a chosen week instead of dumping the user on
  // whatever week this page happened to be showing.
  const [params, setParams] = useSearchParams()
  const weekParam = params.get('week')
  // The first day of the 1- and 3-day views (the week view keeps `?week`).
  const dateParam = params.get('date')
  // `?focus=<eventId>` (from a task's Upcoming list): scroll to that event and
  // flash it once, instead of opening on 7am.
  const focusParam = params.get('focus')

  // A phone shows 1, 3 or 7 days in a full-width grid with the rail in a drawer; a
  // wide screen is always the week, laid out exactly as before.
  const isNarrow = useIsNarrow()
  const [span, setSpan] = useCalendarSpan(isNarrow)
  const todayKey = formatDate(new Date())
  const start = useMemo(
    () => visibleStart(span, { date: dateParam, week: weekParam, today: new Date() }),
    // `todayKey`: a tab left open past midnight re-resolves "today".
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [span, dateParam, weekParam, todayKey],
  )
  const days = useMemo(() => visibleDays(start, span), [start, span])
  const monday = useMemo(() => mondayOf(start), [start])

  // `replace`, not `push`: stepping through weeks with the arrows should not fill the
  // back stack with a dozen entries. Arriving here *from* the month view is a real
  // navigation and pushes, so Back still returns to the month. `week` is always
  // written (the rail, panels and old links read it); `date` only for 1/3 days.
  const setStart = useCallback(
    (next: Date, forSpan: Span = span) => {
      setParams(
        (prev) => {
          prev.set('week', formatDate(mondayOf(next)))
          if (forSpan === 7) prev.delete('date')
          else prev.set('date', formatDate(next))
          return prev
        },
        { replace: true },
      )
    },
    [setParams, span],
  )
  const day = formatDate(monday)

  const week = useDays(start, span)
  // Gated on `week` resolving first — see the comment on `useWeekRatios` for why
  // firing this in parallel can cache a false "0 minutes" snapshot.
  const ratios = useWeekRatios(monday, week.isSuccess)
  const tagMap = useTagMap()
  const tags = useTags()
  const selectableTags = useMemo(() => (tags.data ?? []).filter((t) => !t.archived), [tags.data])
  // `undefined` (not `[]`) while the tags query hasn't settled — see the comment on
  // useTagVisibility for why that distinction matters: a genuinely-empty tag list and
  // a not-yet-loaded one must never be treated the same way.
  const selectableTagIds = useMemo(
    () => (tags.isSuccess ? selectableTags.map((t) => t.id) : undefined),
    [tags.isSuccess, selectableTags],
  )
  const { hidden, toggle } = useTagVisibility(selectableTagIds)

  // The connected external calendar, drawn over the week but never counted: the
  // rail's numbers come straight through: external events are MIRRORED into the
  // events table (see services/external_sync.py), so the week read below already
  // contains them — categorised, overlap-laid-out, and counted once tagged. This
  // hook only refreshes the mirrors for the visible window.
  const integrations = useIntegrations()
  const googleConnected = !!integrations.data?.google.calendar?.connected
  const larkConnected = !!integrations.data?.lark.calendar?.connected
  // One rail row per connected calendar, each toggling its own provider.
  const externalCalendars = (['google', 'lark'] as const)
    .map((provider) => ({
      provider,
      email: integrations.data?.[provider].calendar?.account_email ?? '',
      connected: !!integrations.data?.[provider].calendar?.connected,
    }))
    .filter((c) => c.connected)

  const [hiddenSources, setHiddenSources] = useState<string[]>([])
  // The external-calendar refresh covers whole weeks (see syncWindow), so a 1- or
  // 3-day view stepping through one week syncs once, not on every ‹ ›.
  const range = syncWindow(start, span)
  useExternalSync('google', range.start, range.end, googleConnected)
  useExternalSync('lark', range.start, range.end, larkConnected)
  const { hideRoutine, toggle: toggleHideRoutine } = useHideRoutine()
  const { create, complete, uncomplete } = useEventMutations()
  const [slot, setSlot] = useState<SlotClick | null>(null)
  // A finger's tap on empty time only proposes: "+ New" sits there until tapped.
  const [placeholder, setPlaceholder] = useState<SlotClick | null>(null)
  const [drawerOpen, setDrawerOpen] = useState(false)
  const closeDrawer = useCallback(() => setDrawerOpen(false), [])

  // A callback ref (via state) rather than a plain useRef: the grid only mounts once
  // `week.data` exists (see the conditional render below), so on a cold load a plain
  // ref's object identity never changes and an effect keyed on it would attach to
  // nothing and never retry. Keying zoom and the mount-scroll effect on this state
  // value instead makes them re-run whenever the actual DOM node appears, changes,
  // or disappears.
  const [gridEl, setGridEl] = useState<HTMLDivElement | null>(null)
  const scrolledOnce = useRef(false)
  const { pxPerHour, columnPx } = useGridZoom(gridEl)
  const { draft, beginMove, onPointerDownResize } = useEventDrag(pxPerHour)
  const [burst, setBurst] = useState<Burst | null>(null)
  const clearBurst = useCallback(() => setBurst(null), [])

  const updateTask = useUpdateTask()
  const createTask = useCreateTask()

  // A single click opens the card's popover beside it (the gesture hook has already
  // waited out the double-click window). The same card again closes it; another
  // card swaps it.
  const [popoverId, setPopoverId] = useState<number | null>(null)
  const closePopover = useCallback(() => setPopoverId(null), [])
  const onOpen = useCallback((item: CalendarItem) => {
    setPlaceholder(null)
    setPopoverId((current) => (current === item.id ? null : item.id))
  }, [])
  // Every way to quick-create that is not the mouse's (placeholder, long press, "+").
  const openCreate = useCallback((at: SlotClick) => {
    setPlaceholder(null)
    setPopoverId(null)
    setSlot(at)
  }, [])
  const proposeAt = useCallback((at: SlotClick) => {
    setPopoverId(null)
    setPlaceholder(at)
  }, [])
  const startMove = useCallback<typeof beginMove>(
    (item, origin) => {
      setPopoverId(null)
      beginMove(item, origin)
    },
    [beginMove],
  )
  const startResize = useCallback<typeof onPointerDownResize>(
    (item) => (e, edge) => {
      setPopoverId(null)
      onPointerDownResize(item)(e, edge)
    },
    [onPointerDownResize],
  )

  // A task's done state is its status; an event's is its own completion.
  const toggleTask = useCallback(
    (task: Task, point: { x: number; y: number }) => {
      const done = task.status === 'done'
      updateTask.mutate({ id: task.id, body: { status: done ? 'todo' : 'done' } })
      if (!done) setBurst({ id: Date.now(), x: point.x, y: point.y })
    },
    [updateTask],
  )

  const onToggleComplete = useCallback(
    (event: CalendarItem, point: { x: number; y: number }) => {
      if (event.kind === 'task' && event.taskId !== null) {
        const task = week.data?.tasks.find((t) => t.id === event.taskId)
        if (task) toggleTask(task, point)
        return
      }
      if (event.completed_at) {
        uncomplete.mutate(event.id)
        return
      }
      complete.mutate(event.id)
      // Only on completion. Reopening a card is a correction, not an achievement.
      setBurst({ id: Date.now(), x: point.x, y: point.y })
    },
    [complete, uncomplete, toggleTask, week.data],
  )

  const saveQuickCreate = (draft: QuickCreateDraft) => {
    const done = { onSuccess: () => setSlot(null) }
    if (draft.kind === 'task') {
      const minutes = Math.round(
        (parseLocal(draft.end_at).getTime() - parseLocal(draft.start_at).getTime()) / 60000,
      )
      createTask.mutate(
        {
          name: draft.title,
          tag_ids: draft.tag_ids,
          planned_date: draft.start_at.slice(0, 10),
          planned_time: draft.untimed ? null : draft.start_at.slice(11, 19),
          est_minutes: draft.untimed ? null : minutes,
        },
        done,
      )
      return
    }
    create.mutate(
      { title: draft.title, start_at: draft.start_at, end_at: draft.end_at, tag_ids: draft.tag_ids },
      done,
    )
  }

  // Open on waking hours. Without this the full-day grid opens on six empty rows.
  useEffect(() => {
    if (scrolledOnce.current || !gridEl || focusParam) return
    scrolledOnce.current = true
    gridEl.scrollTop = minutesToPx(7 * 60, pxPerHour)
    // pxPerHour is intentionally excluded: this effect must run once per grid mount
    // (guarded by scrolledOnce above) and must not re-fire when zoom changes it.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [gridEl])

  const tasks = useMemo(() => week.data?.tasks ?? [], [week.data])
  const events = useMemo(
    () => [
      ...(week.data?.events ?? []).map(eventItem),
      ...gridTasks(tasks, todayKey).flatMap((t) => taskItem(t) ?? []),
    ],
    [week.data, tasks, todayKey],
  )

  useEffect(() => {
    if (!focusParam || !gridEl || !week.isSuccess) return
    // Focus links name only the week. On 1 or 3 days the event can be loaded yet
    // off screen (a Friday, seen from Monday): move to its day first; this effect
    // runs again once the grid shows it.
    const target = events.find((e) => String(e.id) === focusParam)
    if (target && span !== 7) {
      const next = startShowing(parseLocal(target.start_at), start, span)
      if (next) {
        setStart(next)
        return
      }
    }
    const el = gridEl.querySelector<HTMLElement>(`[data-event-id="${CSS.escape(focusParam)}"]`)
    scrolledOnce.current = true
    if (el) {
      // An hour of context above the event, below the sticky day header (which
      // sits inside the scroller and would otherwise cover it).
      const header = gridEl.querySelector<HTMLElement>('.sticky.top-0')
      const offset = el.getBoundingClientRect().top - gridEl.getBoundingClientRect().top
      gridEl.scrollTop = Math.max(0, gridEl.scrollTop + offset - (header?.offsetHeight ?? 0) - pxPerHour)
      el.animate(
        [
          { outline: '2px solid var(--rose-deep)', outlineOffset: '2px' },
          { outline: '2px solid transparent', outlineOffset: '2px' },
        ],
        { duration: 1200, iterations: 2 },
      )
    } else {
      // Gone (deleted, or hidden by a filter): fall back to the usual opening.
      gridEl.scrollTop = minutesToPx(7 * 60, pxPerHour)
    }
    // Consumed: a reload or a week change must not jump back to it.
    setParams(
      (prev) => {
        prev.delete('focus')
        return prev
      },
      { replace: true },
    )
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [focusParam, gridEl, week.isSuccess, formatDate(start)])

  const queryClient = useQueryClient()
  const materialize = useMutation({
    mutationFn: () => materializeWeek(day),
    // Materialization creates both events and tasks; see invalidateCalendar for why
    // we invalidate every key an event can be seen through.
    onSuccess: () => invalidateCalendar(queryClient),
  })

  const strip = useMemo(
    () => stripTasksByDay(tasks, days.map(formatDate), todayKey),
    [tasks, days, todayKey],
  )
  const visibleEvents = useMemo(
    () =>
      events.filter((e) => {
        const external = e.source === 'google' || e.source === 'lark'
        if (external && hiddenSources.includes(e.source)) return false
        // Untagged mirrors stay visible even when tags are used to hide things:
        // the tag filter is about Avery's taxonomy, and a mirror with no tag yet
        // has not joined it — hiding it would make freshly synced events vanish.
        if (!external && !isEventVisible(e.tag_ids, hidden)) return false
        if (external && e.tag_ids.length > 0 && !isEventVisible(e.tag_ids, hidden)) return false
        if (hideRoutine && e.source === 'routine') return false
        return true
      }),
    [events, hidden, hideRoutine, hiddenSources],
  )
  // Read from the live list by id, so Mark done re-renders the popover with the new
  // state; a card that has gone (deleted, filtered out) closes it.
  const popoverItem = popoverId === null ? null : visibleEvents.find((e) => e.id === popoverId) ?? null
  useEffect(() => {
    if (popoverId !== null && week.isSuccess && !popoverItem) setPopoverId(null)
  }, [popoverId, popoverItem, week.isSuccess])
  const isPastWeek = monday.getTime() < mondayOf(new Date()).getTime()
  // The "Generate from routine" offer speaks for a whole week, so it only appears
  // on the week view.
  const isEmptyPastWeek =
    span === 7 && isPastWeek && week.isSuccess && (week.data?.events.length ?? 0) === 0

  // Picking a day in the mini calendar always LANDS on the calendar. When a panel
  // (Tasks/Routine/Rules/Account) is open, this page is only the backdrop — silently
  // switching days behind the panel looks like the click did nothing, so navigate to
  // the day itself instead.
  const pickDay = (picked: Date) =>
    location.pathname === '/'
      ? setStart(span === 7 ? mondayOf(picked) : picked)
      : navigate(dayLink(picked))

  // The drawer's view switch. A new span keeps the user on the same stretch of days:
  // the week of what they were looking at, or — going down to 1 or 3 days — today if
  // it is in that week, else its Monday.
  const pickView = (view: CalendarView) => {
    if (view === 'month' || view === 'schedule') {
      navigate(`/${view}`)
      return
    }
    setSpan(view)
    setStart(
      view === 7 ? monday : visibleStart(view, { date: null, week: formatDate(monday), today: new Date() }),
      view,
    )
  }

  const sidebar = (variant: 'rail' | 'drawer') => (
    <CalendarSidebar
      variant={variant}
      selectedWeekStart={monday}
      selectedDate={span === 7 ? undefined : start}
      onPickDay={pickDay}
      ratios={ratios}
      view="week"
      periodLabel="This week"
      periodStart={weekRange(monday).start}
      periodEnd={weekRange(monday).end}
      tags={selectableTags}
      externalCalendars={externalCalendars}
      hiddenSources={hiddenSources}
      onToggleSource={(provider) =>
        setHiddenSources((prev) =>
          prev.includes(provider) ? prev.filter((p) => p !== provider) : [...prev, provider],
        )
      }
      hidden={hidden}
      onToggle={toggle}
      hideRoutine={hideRoutine}
      onToggleHideRoutine={toggleHideRoutine}
    />
  )

  return (
    <div className="flex h-full min-h-0">
      {!isNarrow && railOpen && sidebar('rail')}
      {isNarrow && (
        <MobileDrawer open={drawerOpen} onClose={closeDrawer} active={span} onPickView={pickView}>
          {sidebar('drawer')}
        </MobileDrawer>
      )}

      <div className="flex min-h-0 min-w-0 flex-1 flex-col">
        <CalendarToolbar
          title={isNarrow ? rangeTitle(start, span) : rangeLabel(monday)}
          onPrev={() => setStart(stepStart(start, span, -1))}
          onNext={() => setStart(stepStart(start, span, 1))}
          onToday={() => setStart(todayStart(span, new Date()))}
          onOpenMenu={() => setDrawerOpen(true)}
          picker={(close) => (
            <MiniMonth
              selectedWeekStart={monday}
              initialMonth={days[days.length - 1]}
              onPick={(picked) => {
                setStart(span === 7 ? mondayOf(picked) : picked)
                close()
              }}
            />
          )}
        />

        {isEmptyPastWeek && (
          <div className="flex items-center justify-between border-b border-line bg-surface px-4 py-2">
            <span className="text-sm text-ink-muted">This week has no events.</span>
            <button
              type="button"
              className="rounded-[8px] bg-[var(--pale)] px-3 py-1 text-xs font-medium text-ink transition-opacity hover:opacity-80 disabled:opacity-50"
              disabled={materialize.isPending}
              onClick={() => materialize.mutate()}
            >
              {materialize.isPending ? 'Generating…' : 'Generate from routine'}
            </button>
          </div>
        )}

        {(complete.isError || uncomplete.isError || updateTask.isError) && (
          <div className="border-b border-line px-4 py-2 text-xs" style={{ color: 'var(--over)' }}>
            Couldn't update that card. It's still as it was.
          </div>
        )}

        <div className="relative min-h-0 flex-1">
          {/* The grid keeps the last range on screen while a newly reached one loads
              (useDays), so say that it is loading rather than let it read as empty. */}
          {!week.isError && week.data && !week.isSuccess && (
            <div role="status" aria-label="Loading" className="loading-bar pointer-events-none absolute inset-x-0 top-0 z-[45] h-0.5" />
          )}
          {week.isLoading && <p className="p-4 text-sm text-ink-faint">Loading week…</p>}
          {week.isError && <p className="p-4 text-sm text-ink-faint">Couldn't load this week.</p>}
          {/* Drawn from the previous range's data while a new one loads, so the grid
              (and its scroll position) survives stepping into an uncached week. */}
          {!week.isError && week.data && (
            <WeekGrid
              weekStart={start}
              dayCount={span}
              gutterPx={isNarrow ? PHONE_GUTTER_PX : undefined}
              events={visibleEvents}
              tagMap={tagMap}
              onOpen={onOpen}
              onToggleComplete={onToggleComplete}
              onDragStart={startMove}
              onEventPointerDownResize={startResize}
              onEmptyClick={setSlot}
              onSlotPlaceholder={proposeAt}
              onSlotLongPress={openCreate}
              placeholder={placeholder}
              onPlaceholderTap={() => placeholder && openCreate(placeholder)}
              draft={draft}
              scrollRef={setGridEl}
              pxPerHour={pxPerHour}
              // On a phone the columns share the screen; zoom changes hour height only.
              columnPx={isNarrow ? 0 : columnPx}
              strip={strip}
              onStripToggle={toggleTask}
              onStripOpen={(task) => navigate(`/tasks/${task.id}`)}
            />
          )}
        </div>
      </div>
      {isNarrow && !slot && !popoverItem && !drawerOpen && (
        <CreateFab
          onClick={() => {
            const at = defaultCreateSlot(days, new Date())
            openCreate({ day: at.day, minutes: at.minutes, x: 0, y: 0 })
          }}
        />
      )}
      {slot && (
        <QuickCreatePopover
          slot={slot}
          tags={tags.data ?? []}
          isPending={create.isPending || createTask.isPending}
          error={errorMessage(create.error ?? createTask.error)}
          onClose={() => {
            setSlot(null)
            create.reset()
            createTask.reset()
          }}
          onSave={saveQuickCreate}
        />
      )}
      {popoverItem && <CardPopover item={popoverItem} onClose={closePopover} />}
      <Confetti burst={burst} onDone={clearBurst} />
    </div>
  )
}
