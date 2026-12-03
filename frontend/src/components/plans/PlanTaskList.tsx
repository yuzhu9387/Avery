import { useState } from 'react'
import type { FormEvent } from 'react'

import { errorMessage } from '../../api/client'
import type { PlanPatch, TaskPatch } from '../../api/plans'
import type { PlanDetail, PlanPhase, PlanTask } from '../../api/types'
import { useAddPlanTasks, useDeletePlanTask, useUpdatePlanTask } from '../../hooks/usePlans'
import { useUpdateTask } from '../../hooks/useTasks'
import { addDays, formatDate, parseLocal } from '../../lib/datetime'
import { formatSlot, groupTasks, nextDay, nextFreeDay, shortDay, slotDraft, slotPatch, weekdayShort } from '../../lib/plans'
import type { TaskGroup } from '../../lib/plans'
import { InlineText } from '../InlineText'
import { InlineDate } from './inline'
import { BUTTON_PRIMARY, HOVER_ACTION, INPUT, SECTION_HEADING, wash } from './styles'
import { ErrorLine, Pill } from './ui'

/** Day column | content. Every row on the list uses it, so dates line up. */
const DAY_ROW = 'grid grid-cols-[3rem_minmax(0,1fr)] gap-x-3 sm:grid-cols-[3.5rem_minmax(0,1fr)] sm:gap-x-4'
/** Check | title and details | time | actions — times and actions line up in columns.
 *  On a phone the time and actions drop to a line under the title. */
const TASK_ROW =
  'grid grid-cols-[1.25rem_minmax(0,1fr)] items-start gap-x-2 sm:grid-cols-[1.25rem_minmax(0,1fr)_6.5rem_5rem]'

function plusDays(day: string, n: number): string {
  return formatDate(addDays(parseLocal(`${day}T00:00:00`), n))
}

/** The plan's tasks — real tasks, on the calendar on their days — grouped by
 *  phase and day, all edited in place. A phase comes first: tasks are added
 *  inside one. */
export function PlanTaskList({
  plan,
  today,
  onPatchPlan,
}: {
  plan: PlanDetail
  today: string
  /** Saves a patch computed from the latest plan, which may be newer than `plan`:
   *  phases are saved as a whole list. */
  onPatchPlan: (make: (latest: PlanDetail) => PlanPatch) => void
}) {
  const open = plan.status !== 'done'
  const addTasks = useAddPlanTasks()
  const updateTask = useUpdatePlanTask()
  const removeTask = useDeletePlanTask()
  const setStatus = useUpdateTask()

  const groups = groupTasks(plan.tasks, plan.phases)
  const noPhases = plan.phases.length === 0
  const pending = updateTask.isPending || removeTask.isPending || setStatus.isPending
  const error = errorMessage(addTasks.error ?? updateTask.error ?? removeTask.error ?? setStatus.error)

  // Completing a task is its own status, here as on the calendar.
  const toggle = (task: PlanTask) =>
    setStatus.mutate({ id: task.id, body: { status: task.state === 'done' ? 'todo' : 'done' } })
  const patchTask = (task: PlanTask, body: TaskPatch) => updateTask.mutate({ id: task.id, body })

  const editPhases = (edit: (latest: PlanPhase[]) => PlanPhase[]) =>
    onPatchPlan((latest) => ({ phases: edit(latest.phases) }))

  const addPhase = () =>
    editPhases((phases) => {
      const last = [...phases].sort((a, b) => (a.end_date < b.end_date ? 1 : -1))[0]
      const start = last ? nextDay(last.end_date) : (plan.start_date ?? today)
      return [
        ...phases,
        { id: '', name: `Phase ${phases.length + 1}`, theme: '', start_date: start, end_date: plusDays(start, 6) },
      ]
    })

  return (
    <section className="mb-10" aria-label="Tasks">
      <div className="mb-1 flex items-baseline justify-between">
        <h2 className={SECTION_HEADING}>Tasks</h2>
        <span className="text-xs text-ink-faint tabular-nums">
          {plan.progress.total} {plan.progress.total === 1 ? 'task' : 'tasks'}
        </span>
      </div>
      <ErrorLine message={error} />

      {noPhases && open && (
        <div className="mb-6 rounded-[12px] border border-dashed border-line p-5 text-sm">
          <p className="font-medium text-ink">Add a phase to start — e.g. Base, Build, Taper</p>
          <p className="mt-1 text-ink-muted">
            A phase is a stretch of days. Add its tasks inside it; each one goes on your calendar on its day.
          </p>
          <button type="button" onClick={addPhase} className={`${BUTTON_PRIMARY} mt-3`}>
            + Add phase
          </button>
        </div>
      )}
      {!open && groups.length === 0 && <p className="text-sm text-ink-faint">No tasks.</p>}

      <div className="flex flex-col gap-8">
        {groups.map((group) => (
          <div key={group.key}>
            {(!noPhases || group.key === 'undated') && (
              <PhaseHeader
                group={group}
                editable={open}
                onChange={(id, change) => editPhases((phases) => phases.map((p) => (p.id === id ? { ...p, ...change } : p)))}
                onDelete={(id) => editPhases((phases) => phases.filter((p) => p.id !== id))}
              />
            )}
            {group.days.map((day) => (
              <div key={day.day ?? 'undated'} className={`${DAY_ROW} border-b border-line/70 py-2`}>
                <div className={`pt-1 text-xs leading-tight ${day.day === today ? 'font-bold text-ink' : 'text-ink-muted'}`}>
                  {day.day ? (
                    <>
                      {shortDay(day.day)}
                      <br />
                      <span className="font-normal text-ink-faint">{weekdayShort(day.day)}</span>
                    </>
                  ) : (
                    '—'
                  )}
                </div>
                <div className="flex min-w-0 flex-col gap-1">
                  {day.tasks.map((task) => (
                    <TaskRow
                      key={task.id}
                      task={task}
                      open={open}
                      pending={pending}
                      onToggle={() => toggle(task)}
                      onPatch={(body) => patchTask(task, body)}
                      onRemove={() => removeTask.mutate(task.id)}
                    />
                  ))}
                </div>
              </div>
            ))}
            {open && group.phase && (
              <AddRow
                phase={group.phase}
                defaultDay={nextFreeDay(group.phase, plan.tasks, today)}
                pending={addTasks.isPending}
                onAdd={(title, day) => addTasks.mutate({ planId: plan.id, body: { title, day } })}
              />
            )}
          </div>
        ))}
      </div>

      {open && !noPhases && (
        <button
          type="button"
          onClick={addPhase}
          className="mt-4 rounded-[6px] px-1 text-xs text-ink-muted hover:text-ink"
        >
          + Add phase
        </button>
      )}
    </section>
  )
}

function PhaseHeader({
  group,
  editable,
  onChange,
  onDelete,
}: {
  group: TaskGroup
  editable: boolean
  /** Only the fields edited, applied to the latest copy of this phase. */
  onChange: (id: string, change: Partial<PlanPhase>) => void
  onDelete: (id: string) => void
}) {
  const phase = group.phase
  return (
    <div className="group mb-1 flex flex-wrap items-center gap-x-2 gap-y-1 border-b border-line pb-1.5">
      {phase ? (
        <>
          <div className="w-full sm:w-40 sm:shrink-0">
            {editable ? (
              <InlineText
                value={phase.name}
                onCommit={(name) => onChange(phase.id, { name })}
                ariaLabel="Phase name"
                className="-mx-1 font-display text-lg text-ink"
              />
            ) : (
              <span className="block truncate font-display text-lg text-ink">{phase.name}</span>
            )}
          </div>
          <InlineDate
            value={phase.start_date}
            max={phase.end_date}
            onCommit={(start) => start && onChange(phase.id, { start_date: start })}
            ariaLabel={`${phase.name} starts`}
            disabled={!editable}
          />
          <span aria-hidden className="text-xs text-ink-faint">
            –
          </span>
          <InlineDate
            value={phase.end_date}
            min={phase.start_date}
            onCommit={(end) => end && onChange(phase.id, { end_date: end })}
            ariaLabel={`${phase.name} ends`}
            disabled={!editable}
          />
          <div className="min-w-[8rem] flex-1">
            {editable ? (
              <InlineText
                value={phase.theme}
                onCommit={(theme) => onChange(phase.id, { theme })}
                ariaLabel={`${phase.name} theme`}
                placeholder="Add a theme"
                allowEmpty
                className="text-xs text-ink-muted"
              />
            ) : (
              <span className="block truncate px-1 text-xs text-ink-muted">{phase.theme}</span>
            )}
          </div>
        </>
      ) : (
        <span className="flex-1 font-display text-lg text-ink">
          {group.key === 'undated' ? 'No date' : 'Other dates'}
        </span>
      )}
      <span className="w-12 text-right text-xs text-ink-faint tabular-nums">
        {group.done}/{group.total}
      </span>
      {phase && editable && (
        <button
          type="button"
          aria-label={`Delete phase ${phase.name}`}
          title="Delete phase (its tasks stay)"
          onClick={() => onDelete(phase.id)}
          className={HOVER_ACTION}
        >
          ✕
        </button>
      )}
    </div>
  )
}

function TaskRow({
  task,
  open,
  pending,
  onToggle,
  onPatch,
  onRemove,
}: {
  task: PlanTask
  open: boolean
  pending: boolean
  onToggle: () => void
  onPatch: (body: TaskPatch) => void
  onRemove: () => void
}) {
  const [editingSlot, setEditingSlot] = useState(false)
  const done = task.state === 'done'
  const skipped = task.state === 'skipped'
  const slot = formatSlot(task)
  const editable = open && !done

  return (
    <div className="group">
      <div className={`${TASK_ROW} py-0.5`}>
        <input
          type="checkbox"
          checked={done}
          disabled={!open || skipped || pending}
          onChange={onToggle}
          aria-label={`${done ? 'Mark not done' : 'Mark done'}: ${task.title}`}
          className="mt-1.5 size-4 accent-[var(--pass)]"
        />
        <div className="min-w-0">
          <div className="flex min-w-0 items-center gap-1.5">
            <div className="min-w-0 flex-1">
              {open ? (
                <InlineText
                  value={task.title}
                  onCommit={(title) => onPatch({ title })}
                  ariaLabel="Task title"
                  className={`text-sm font-medium ${skipped ? 'text-ink-faint line-through' : 'text-ink'}`}
                />
              ) : (
                <p className="truncate px-1 text-sm font-medium text-ink">{task.title}</p>
              )}
            </div>
            {task.state === 'missed' && <Pill color="var(--over)">Missed</Pill>}
            {skipped && (
              <Pill color="var(--pale)" muted>
                Skipped
              </Pill>
            )}
          </div>
          {open ? (
            <InlineText
              value={task.notes}
              onCommit={(notes) => onPatch({ notes })}
              ariaLabel={`Details of ${task.title}`}
              placeholder="Add details"
              allowEmpty
              className="text-xs text-ink-muted placeholder:text-transparent group-hover:placeholder:text-ink-faint"
            />
          ) : (
            task.notes && <p className="truncate px-1 text-xs text-ink-muted">{task.notes}</p>
          )}
        </div>
        <div className="col-start-2 flex items-center justify-between gap-2 sm:contents">
          <button
            type="button"
            disabled={!editable}
            onClick={() => setEditingSlot((v) => !v)}
            aria-label={`Day and time of ${task.title}`}
            title={task.day ? undefined : 'No day, so not on your calendar'}
            className="mt-0.5 rounded-[6px] px-1 py-0.5 text-right text-xs tabular-nums text-ink transition-colors enabled:hover:bg-[var(--pale)]/60"
          >
            {slot || (editable ? <span className="text-ink-faint">{task.day ? 'Set time' : 'Set day'}</span> : '')}
          </button>
          <div className="mt-0.5 flex items-center justify-end gap-0.5">
            {editable && (
              <button
                type="button"
                disabled={pending}
                onClick={() => onPatch({ skipped: !skipped })}
                className={HOVER_ACTION}
              >
                {skipped ? 'Unskip' : 'Skip'}
              </button>
            )}
            {open && (
              <button
                type="button"
                disabled={pending}
                onClick={onRemove}
                aria-label={`Remove ${task.title} from the plan`}
                title="Remove from the plan"
                className={HOVER_ACTION}
              >
                ✕
              </button>
            )}
          </div>
        </div>
      </div>
      {editingSlot && (
        <SlotEditor
          task={task}
          onSave={(body) => {
            onPatch(body)
            setEditingSlot(false)
          }}
          onCancel={() => setEditingSlot(false)}
        />
      )}
    </div>
  )
}

/** Day, time and length together. The day is the task's When and its Due, so
 *  changing it moves the task on the calendar; emptying it takes it off. */
function SlotEditor({
  task,
  onSave,
  onCancel,
}: {
  task: PlanTask
  onSave: (body: TaskPatch) => void
  onCancel: () => void
}) {
  const initial = slotDraft(task)
  const [day, setDay] = useState(initial.day)
  const [time, setTime] = useState(initial.time)
  const [minutes, setMinutes] = useState(initial.minutes)

  const submit = (e: FormEvent) => {
    e.preventDefault()
    const body = slotPatch(task, { day, time, minutes })
    if (Object.keys(body).length === 0) onCancel()
    else onSave(body)
  }

  return (
    <form
      onSubmit={submit}
      onKeyDown={(e) => e.key === 'Escape' && onCancel()}
      className="mb-1 ml-[1.75rem] mt-1 flex flex-wrap items-center gap-2 rounded-[10px] px-2 py-1.5"
      style={{ background: wash('var(--pale)', 40) }}
    >
      <input type="date" value={day} onChange={(e) => setDay(e.target.value)} aria-label="Day" className={`${INPUT} py-1 text-xs`} />
      <input
        type="time"
        value={day ? time : ''}
        disabled={!day}
        onChange={(e) => setTime(e.target.value)}
        aria-label="Time"
        title={day ? undefined : 'Pick a day first'}
        className={`${INPUT} py-1 text-xs disabled:opacity-50`}
      />
      <label className="flex items-center gap-1 text-xs text-ink-muted">
        <input
          type="number"
          min={1}
          max={1440}
          value={minutes}
          onChange={(e) => setMinutes(e.target.value)}
          aria-label="Minutes"
          className={`${INPUT} w-16 py-1 text-xs`}
        />
        min
      </label>
      <span className="flex-1" />
      <button type="button" onClick={onCancel} className="rounded-[6px] px-2 py-1 text-xs text-ink-muted hover:text-ink">
        Cancel
      </button>
      <button type="submit" className="rounded-[6px] bg-[var(--pale)] px-2 py-1 text-xs font-medium text-ink">
        Save
      </button>
    </form>
  )
}

/** Adds a task to one phase, on a day inside it: by default the next free one. */
function AddRow({
  phase,
  defaultDay,
  pending,
  onAdd,
}: {
  phase: PlanPhase
  defaultDay: string
  pending: boolean
  onAdd: (title: string, day: string) => void
}) {
  const [text, setText] = useState('')
  // Null until a day is picked: the row then follows the next free day as tasks
  // are added.
  const [picked, setPicked] = useState<string | null>(null)
  const day = picked ?? defaultDay
  const inPhase = day >= phase.start_date && day <= phase.end_date

  const submit = (e: FormEvent) => {
    e.preventDefault()
    const value = text.trim()
    if (!value || !inPhase) return
    onAdd(value, day)
    setText('')
    setPicked(null)
  }

  return (
    <form onSubmit={submit} className={`${DAY_ROW} py-2`}>
      <span aria-hidden className="pt-1.5 text-center text-sm text-ink-faint">
        +
      </span>
      <div className="flex flex-wrap items-center gap-2">
        <input
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="Add a task, e.g. Easy run 8 km"
          aria-label={`New task in ${phase.name}`}
          className={`${INPUT} min-w-[12rem] flex-1 py-1`}
        />
        <input
          type="date"
          value={day}
          min={phase.start_date}
          max={phase.end_date}
          onChange={(e) => setPicked(e.target.value || null)}
          aria-label={`Day of the new task in ${phase.name}`}
          className={`${INPUT} py-1 text-xs`}
        />
        <button
          type="submit"
          disabled={pending || !text.trim() || !inPhase}
          className="rounded-[8px] bg-[var(--pale)] px-3 py-1 text-xs font-medium text-ink disabled:opacity-50"
        >
          Add
        </button>
      </div>
    </form>
  )
}
