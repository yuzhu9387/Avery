import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'

import { errorMessage } from '../api/client'
import { deleteEvent, getEvent, getEventSeries, setEventRepeat, updateEvent } from '../api/events'
import { invalidateCalendar } from '../api/invalidate'
import { qk } from '../api/keys'
import type { RepeatSpec, SeriesScope } from '../api/types'
import { RepeatEditor, repeatEditorKey } from '../components/RepeatEditor'
import { SeriesLists } from '../components/SeriesLists'
import { useSeriesScope } from '../components/SeriesScopeDialog'
import { RemindersRow } from '../components/RemindersRow'
import { TagChip } from '../components/TagChip'
import { useEventMutations } from '../hooks/useEventMutations'
import { useTags } from '../hooks/useTags'
import { useTasks } from '../hooks/useTasks'
import { sourceLabel } from '../lib/cardPopover'
import { parseLocal, resolveDayTimeRange } from '../lib/datetime'
import { canRepeatEvent, eventSeriesEntry, specFromRule } from '../lib/repeatDraft'

const pad = (n: number) => String(n).padStart(2, '0')
const toTimeInput = (minutes: number) => `${pad(Math.floor(minutes / 60) % 24)}:${pad(minutes % 60)}`
const fromTimeInput = (value: string) => {
  const [h, m] = value.split(':').map(Number)
  return h * 60 + m
}

export default function EventDetailPage() {
  const { eventId } = useParams()
  const id = Number(eventId)
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const tagsQuery = useTags()
  const { complete, uncomplete } = useEventMutations()

  // Local drafts of the start/end minutes-since-midnight shown in the time inputs,
  // plus the task name, tag picker, and notes drafts below. `syncedId` tracks which
  // event's data these drafts were last derived from, so switching to a different
  // event (id changes) re-derives them, while the user's own in-progress edits on
  // the current event are left alone.
  const [syncedId, setSyncedId] = useState<number | null>(null)
  const [startMinutes, setStartMinutes] = useState(0)
  const [endMinutes, setEndMinutes] = useState(0)
  // `null` means "no draft yet — read live from the loaded data", the same
  // null-means-unset convention TaskDetailPage's name/notes drafts use, so a draft
  // started before the task/event finished loading is never silently overwritten
  // by data that arrives afterward.
  const [nameDraft, setNameDraft] = useState<string | null>(null)
  const [notesDraft, setNotesDraft] = useState<string | null>(null)
  const [tagIdsDraft, setTagIdsDraft] = useState<number[] | null>(null)

  const event = useQuery({ queryKey: qk.event(id), queryFn: () => getEvent(id) })
  const repeatable = !!event.data && canRepeatEvent(event.data)
  const inSeries = event.data?.repeat_rule_id != null
  // The series' rule (for the Repeat row) and its other occurrences (Upcoming / Past).
  const series = useQuery({
    queryKey: qk.eventSeries(id),
    queryFn: () => getEventSeries(id),
    enabled: repeatable,
  })
  // Edits and the delete of a series occurrence ask how far they reach.
  const { ask, dialog } = useSeriesScope(inSeries, 'event')
  // The to-dos this time could have been spent on. Peers: linking only records it.
  const tasksQuery = useTasks({ include_archived: false, collapse_series: true })

  const saveLink = useMutation({
    mutationFn: ({ body, scope }: { body: { task_id: number | null }; scope: SeriesScope }) => updateEvent(id, body, scope),
    onSuccess: () => invalidateCalendar(queryClient),
  })

  const remove = useMutation({
    mutationFn: (scope: SeriesScope) => deleteEvent(id, scope),
    onSuccess: () => {
      invalidateCalendar(queryClient)
      navigate('/')
    },
  })

  // `updateEvent` isn't wrapped by `useEventMutations`, so this page wires its own
  // invalidation through the same shared helper every other write uses.
  const saveTimes = useMutation({
    mutationFn: ({ body, scope }: { body: { start_at: string; end_at: string }; scope: SeriesScope }) => updateEvent(id, body, scope),
    onSuccess: () => invalidateCalendar(queryClient),
  })

  const saveName = useMutation({
    mutationFn: ({ body, scope }: { body: { title: string }; scope: SeriesScope }) => updateEvent(id, body, scope),
    onSuccess: () => invalidateCalendar(queryClient),
  })

  const saveTags = useMutation({
    mutationFn: ({ body, scope }: { body: { tag_ids: number[] }; scope: SeriesScope }) => updateEvent(id, body, scope),
    onSuccess: () => invalidateCalendar(queryClient),
  })

  const saveNotes = useMutation({
    mutationFn: ({ body, scope }: { body: { notes: string }; scope: SeriesScope }) => updateEvent(id, body, scope),
    onSuccess: () => invalidateCalendar(queryClient),
  })

  // Start, change (whole series) or stop the repeat. A change can remove the very
  // occurrence on screen; the server then names the nearest one to show instead.
  const setRepeat = useMutation({
    mutationFn: (spec: RepeatSpec | null) => setEventRepeat(id, spec),
    onSuccess: (result) => {
      invalidateCalendar(queryClient)
      if (result.item_id !== id) navigate(result.item_id ? `/events/${result.item_id}` : '/')
    },
  })

  if (event.isLoading) return <p className="p-6 text-sm text-ink-faint">Loading…</p>
  if (event.isError || !event.data)
    return <p className="p-6 text-sm text-ink-faint">Couldn't load that event.</p>

  const data = event.data
  const isDone = data.completed_at !== null
  const day = parseLocal(data.start_at)
  // A routine occurrence is the weekly allocation the routine block generated, not
  // an appointment of its own — editing it here would only ever touch this one
  // occurrence, silently drifting from the block that is supposed to be the single
  // source of truth. Every field below is rendered read-only for it; the actual
  // edit path is the "Edit routine block" link, which changes every occurrence at
  // once. `routine_block_id` is always set alongside this (see
  // `services/routines.py`'s `materialize_week`), so the two checks agree.
  const isRoutine = data.source === 'routine'
  const canRemind = data.source === 'manual' || data.source === 'agent'

  // "Adjusting state during rendering" (a React-documented pattern): when the
  // loaded event changes, re-derive the time drafts from its data before this
  // render commits, so there is no frame where the inputs briefly show stale
  // minutes. Name/notes/tag drafts are reset to `null` instead of pre-filled —
  // they read live from `data` at render time (see below).
  // A save of this same event doesn't retrigger this — `data.id` is unchanged, so
  // the drafts (already holding what was just saved) are left as the source of truth.
  if (data.id !== syncedId) {
    setSyncedId(data.id)
    const start = parseLocal(data.start_at)
    const end = parseLocal(data.end_at)
    setStartMinutes(start.getHours() * 60 + start.getMinutes())
    setEndMinutes(end.getHours() * 60 + end.getMinutes())
    setNameDraft(null)
    setNotesDraft(null)
    setTagIdsDraft(null)
  }

  const displayName = nameDraft ?? data.title
  const displayNotes = notesDraft ?? data.notes
  const displayTagIds = tagIdsDraft ?? data.tag_ids

  // A mutation's `error`/`isError` survives until that same mutation is re-invoked —
  // TanStack Query has no idea the other one has since run. Without resetting both
  // before firing either, a failed "Mark done" followed by a failed "Mark not done"
  // would leave the banner showing the older of the two errors (`??` below picks
  // whichever `.error` is non-null, not whichever is most recent). Resetting both
  // here makes "at most one of the two carries an error" actually true, and also
  // clears a stale banner the instant the user retries rather than leaving it up
  // while the new request is in flight.
  const toggleDone = () => {
    if (isRoutine) return
    complete.reset()
    uncomplete.reset()
    if (isDone) uncomplete.mutate(id)
    else complete.mutate(id)
  }

  const commitName = () => {
    // Belt-and-suspenders: the input itself is `readOnly` for a routine event, so
    // this should never see changed text, but a mutation guard costs nothing.
    if (isRoutine) return
    const trimmed = displayName.trim()
    if (trimmed && trimmed !== data.title)
      ask({ run: (scope) => saveName.mutate({ body: { title: trimmed }, scope }), cancel: () => setNameDraft(null) })
  }

  const commitNotes = () => {
    if (isRoutine) return
    if (displayNotes !== data.notes)
      ask({ run: (scope) => saveNotes.mutate({ body: { notes: displayNotes }, scope }), cancel: () => setNotesDraft(null) })
  }

  const toggleTag = (tagId: number) => {
    if (isRoutine) return
    const next = displayTagIds.includes(tagId)
      ? displayTagIds.filter((t) => t !== tagId)
      : [...displayTagIds, tagId]
    // Saved on every toggle. The draft keeps the chip lit while the request is in
    // flight and is dropped once the server copy agrees; a failed save also drops
    // it, so the chips fall back to what is actually stored.
    setTagIdsDraft(next)
    ask({
      run: (scope) =>
        saveTags.mutate(
          { body: { tag_ids: next }, scope },
          { onSettled: () => setTagIdsDraft((cur) => (cur === next ? null : cur)) },
        ),
      cancel: () => setTagIdsDraft(null),
    })
  }

  const commitTimes = () => {
    if (isRoutine) return
    const start = parseLocal(data.start_at)
    const end = parseLocal(data.end_at)
    const savedStart = start.getHours() * 60 + start.getMinutes()
    const savedEnd = end.getHours() * 60 + end.getMinutes()
    if (startMinutes === savedStart && endMinutes === savedEnd) return
    const body = resolveDayTimeRange(day, startMinutes, endMinutes)
    ask({
      run: (scope) => saveTimes.mutate({ body, scope }),
      cancel: () => {
        setStartMinutes(savedStart)
        setEndMinutes(savedEnd)
      },
    })
  }

  return (
    <div className="mx-auto max-w-lg p-6">
      <Link to="/" className="text-xs text-ink-muted">
        ‹ Back to the week
      </Link>

      <input
        value={displayName}
        onChange={(e) => setNameDraft(e.target.value)}
        onBlur={commitName}
        onKeyDown={(e) => {
          // An IME commits its composition with Enter, and the browser still
          // reports that keydown with isComposing set — without this guard,
          // accepting IME-composed characters would also submit the name mid-word.
          if (e.key === 'Enter' && !e.nativeEvent.isComposing) {
            e.preventDefault()
            commitName()
            e.currentTarget.blur()
          }
        }}
        readOnly={isRoutine}
        aria-readonly={isRoutine}
        aria-label="Event title"
        style={isDone ? { textDecoration: 'line-through' } : undefined}
        className={`mt-3 w-full border-none bg-transparent text-xl outline-none focus:ring-0${isRoutine ? ' cursor-default' : ''}`}
      />
      {saveName.isError && (
        <p className="mt-1 text-xs" style={{ color: 'var(--over)' }}>
          {errorMessage(saveName.error)}
        </p>
      )}

      {/* Done state in the same place as the task page's status bar. A routine
       *  occurrence doesn't own its completion, so it gets the explanation instead. */}
      {!isRoutine && (
        <div className="mt-2 flex w-full max-w-[12rem] overflow-hidden rounded-full border border-line text-xs">
          {([false, true] as const).map((done, i) => (
            <button
              key={String(done)}
              type="button"
              aria-pressed={isDone === done}
              onClick={() => isDone !== done && toggleDone()}
              className={`flex-1 px-3 py-1 transition-colors ${i > 0 ? 'border-l border-line' : ''} ${
                isDone === done ? 'font-bold text-ink' : 'text-ink-muted hover:text-ink'
              }`}
              style={{
                background:
                  isDone && done
                    ? 'color-mix(in srgb, var(--sage) 60%, var(--surface))'
                    : !isDone && !done
                      ? 'color-mix(in srgb, var(--ink-faint) 30%, var(--surface))'
                      : 'var(--surface)',
              }}
            >
              {done ? 'Done' : 'Not done'}
            </button>
          ))}
        </div>
      )}

      {/* The one-line "why", per the requirement that a routine occurrence must
       *  explain itself rather than just silently ignoring edits — every disabled
       *  control below is inert, not broken, and this is the sentence that says so. */}
      {isRoutine && (
        <p className="mt-1 text-xs" style={{ color: 'var(--ink-muted)' }}>
          Generated from your Routine — edit the block itself to change every occurrence.
        </p>
      )}

      <dl className="mt-4 grid grid-cols-[7rem_1fr] gap-y-2 text-sm">
        <dt className="text-ink-faint">When</dt>
        <dd className="flex flex-nowrap items-center gap-2 whitespace-nowrap">
          <span>{day.toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric', year: 'numeric' })}</span>
          {/* Times save themselves when the field loses focus — no Save button. Saving
           *  on every keystroke would PATCH half-typed times ("01:0") mid-edit. */}
          <input
            type="time"
            step={60}
            value={toTimeInput(startMinutes)}
            aria-label="Start time"
            className="rounded-[8px] px-2 py-1 disabled:opacity-60"
            style={{ background: 'var(--surface)' }}
            disabled={isRoutine}
            onChange={(e) => {
              if (!e.target.value) return
              // Keep the duration, as other calendars do: moving 1–2pm to start at 3
              // gives 3–4pm, not a 3pm-to-2am overnight event.
              const next = fromTimeInput(e.target.value)
              const duration = (endMinutes - startMinutes + 1440) % 1440 || 1440
              setStartMinutes(next)
              setEndMinutes((next + duration) % 1440)
            }}
            onBlur={commitTimes}
          />
          <span className="text-ink-faint">–</span>
          <input
            type="time"
            step={60}
            value={toTimeInput(endMinutes)}
            aria-label="End time"
            className="rounded-[8px] px-2 py-1 disabled:opacity-60"
            style={{ background: 'var(--surface)' }}
            disabled={isRoutine}
            onChange={(e) => e.target.value && setEndMinutes(fromTimeInput(e.target.value))}
            onBlur={commitTimes}
          />
          {saveTimes.isPending && <span className="text-xs text-ink-faint">Saving…</span>}
        </dd>
        {/* Only events the user made repeat: the routine and synced calendars own
         *  their own schedules. */}
        {repeatable && (
          <>
            <dt className="text-ink-faint">Repeat</dt>
            <dd>
              {series.isLoading ? (
                <span className="text-ink-faint">…</span>
              ) : (
                <RepeatEditor
                  key={repeatEditorKey(specFromRule(series.data?.rule))}
                  saved={specFromRule(series.data?.rule)}
                  day={data.repeat_index_date ?? data.start_at.slice(0, 10)}
                  pending={setRepeat.isPending}
                  error={setRepeat.isError ? errorMessage(setRepeat.error) : null}
                  onSave={(spec) => setRepeat.mutate(spec)}
                />
              )}
            </dd>
          </>
        )}
        {/* Routine occurrences are regenerated from their block, and Google/Lark
         *  events have their provider's own reminders: neither can carry one. */}
        {canRemind && <RemindersRow target={{ event_id: data.id }} inSeries={data.repeat_rule_id !== null} />}
        <dt className="text-ink-faint">Categories</dt>
        <dd>
          <div className="flex flex-wrap items-center gap-1.5">
            {(tagsQuery.data ?? []).map((tag) => {
              const active = displayTagIds.includes(tag.id)
              return (
                <button
                  key={tag.id}
                  type="button"
                  onClick={() => toggleTag(tag.id)}
                  disabled={isRoutine}
                  className="rounded-full transition-opacity disabled:cursor-default"
                  style={{ opacity: active ? 1 : 0.4 }}
                >
                  <TagChip tag={tag} size="xs" />
                </button>
              )
            })}
            {tagsQuery.isSuccess && (tagsQuery.data ?? []).length === 0 && (
              <span className="text-xs text-ink-faint">No tags yet.</span>
            )}
          </div>
          {saveTags.isError && (
            <p className="mt-1 text-xs" style={{ color: 'var(--over)' }}>
              {errorMessage(saveTags.error)}
            </p>
          )}
        </dd>
        <dt className="text-ink-faint">Notes</dt>
        <dd>
          <textarea
            value={displayNotes}
            onChange={(e) => setNotesDraft(e.target.value)}
            onBlur={commitNotes}
            rows={3}
            readOnly={isRoutine}
            aria-readonly={isRoutine}
            aria-label="Notes"
            placeholder={isRoutine ? '' : 'Add notes…'}
            className={`w-full rounded-[8px] border border-line px-2.5 py-1.5 text-sm outline-none placeholder:text-ink-faint focus:border-ink-muted${isRoutine ? ' cursor-default opacity-60' : ''}`}
            style={{ background: 'var(--surface)' }}
          />
          {saveNotes.isError && (
            <p className="mt-1 text-xs" style={{ color: 'var(--over)' }}>
              {errorMessage(saveNotes.error)}
            </p>
          )}
        </dd>
      </dl>

      {saveTimes.isError && (
        <p className="mt-2 text-xs" style={{ color: 'var(--over)' }}>
          {errorMessage(saveTimes.error)}
        </p>
      )}

      {/* Same shape as the task page: the rows both kinds have above, the ones only
       *  an event has in their own section, the destructive action alone at the end. */}
      <section className="mt-6 border-t border-line pt-4">
        <h2 className="mb-3 text-xs font-medium uppercase tracking-wide text-ink-faint">Event details</h2>
        <dl className="grid grid-cols-[7rem_1fr] gap-y-2 text-sm">
        <dt className="text-ink-faint">Time spent on</dt>
        <dd>
          <select
            aria-label="Time spent on"
            value={data.task_id ?? ''}
            disabled={saveLink.isPending}
            onChange={(e) => {
              const body = { task_id: e.target.value === '' ? null : Number(e.target.value) }
              ask({ run: (scope) => saveLink.mutate({ body, scope }) })
            }}
            className="max-w-full rounded-[8px] px-2 py-1 text-sm"
            style={{ background: 'var(--surface)' }}
          >
            <option value="">None</option>
            {(tasksQuery.data ?? [])
              .filter((t) => t.status !== 'done' || t.id === data.task_id)
              .map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name}
                </option>
              ))}
          </select>
          {data.task_id !== null && (
            <Link to={`/tasks/${data.task_id}`} className="ml-2 text-xs text-ink-muted hover:text-ink">
              Open the task ›
            </Link>
          )}
          {saveLink.isError && (
            <p className="mt-1 text-xs" style={{ color: 'var(--over)' }}>
              {errorMessage(saveLink.error)}
            </p>
          )}
        </dd>
          <dt className="text-ink-faint">Source</dt>
          <dd className="text-ink-muted">{sourceLabel(data.source)}</dd>
          {/* A routine occurrence's schedule belongs to its block, edited on the
           *  Routine page; `?block=` lands on that block. */}
          {data.routine_block_id !== null && (
            <>
              <dt className="text-ink-faint">Routine</dt>
              <dd>
                <Link to={`/routine?block=${data.routine_block_id}`} className="text-ink hover:underline">
                  Edit routine block ›
                </Link>
              </dd>
            </>
          )}
        </dl>
        {series.data?.rule && (
          <SeriesLists
            upcoming={series.data.upcoming.map(eventSeriesEntry)}
            past={series.data.past.map(eventSeriesEntry)}
            missedLabel={null}
            busy={complete.isPending || uncomplete.isPending}
            onToggle={(entry) => (entry.done ? uncomplete.mutate(entry.id) : complete.mutate(entry.id))}
          />
        )}
      </section>

      <div className="mt-6">
        <button
          type="button"
          className="rounded-[8px] px-3 py-1.5 text-sm transition-colors hover:bg-[var(--blush)]/40"
          style={{ color: 'var(--over)' }}
          disabled={remove.isPending}
          onClick={() =>
            ask({ run: (scope) => remove.mutate(scope), title: 'Delete repeating event', confirmLabel: 'Delete' })
          }
        >
          {remove.isPending ? 'Deleting…' : 'Delete'}
        </button>
      </div>

      {(complete.isError || uncomplete.isError) && (
        <p className="mt-2 text-xs" style={{ color: 'var(--over)' }}>
          {errorMessage(complete.error ?? uncomplete.error)}
        </p>
      )}

      {remove.isError && (
        <p className="mt-2 text-xs" style={{ color: 'var(--over)' }}>
          {errorMessage(remove.error)}
        </p>
      )}

      {dialog}
    </div>
  )
}
