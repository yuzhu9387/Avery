import { useState } from 'react'
import type { FormEvent } from 'react'

import { errorMessage } from '../../api/client'
import type { CheckinDecision, CheckinKind, PlanCheckin, PlanDetail } from '../../api/types'
import { useAddCheckin, useDeleteCheckin, useUpdateCheckin } from '../../hooks/usePlans'
import { shortDay, weekdayShort } from '../../lib/plans'
import {
  BUTTON_PRIMARY,
  BUTTON_QUIET,
  BUTTON_STRONG,
  DECISIONS,
  HOVER_ACTION,
  INPUT,
  PANEL,
  decisionLabel,
  percent,
  wash,
} from './styles'
import { ErrorLine, Pill, SectionHeader } from './ui'

const KIND: Record<CheckinKind, { label: string; color: string; save: string }> = {
  log: { label: 'Log', color: 'var(--sage)', save: 'Save log' },
  review: { label: 'Weekly review', color: 'var(--clay)', save: 'Save review' },
}

/** What is open in the box: a new entry of a kind, or an existing entry by id. */
type Open = { mode: 'new'; kind: CheckinKind } | { mode: 'edit'; id: number } | null

type Draft = { day: string; note: string; decision: CheckinDecision | null }

/** A weekly review's frozen numbers, in one short phrase. */
function reviewNumbers(entry: PlanCheckin): string | null {
  const { done, due, adherence } = entry.snapshot
  if (due === undefined) return null
  return due > 0 && done !== undefined && adherence !== undefined
    ? `${done} of ${due} due done (${percent(adherence)})`
    : 'nothing due yet'
}

/**
 * The plan's check-ins, apart from its tasks: a log of each workout (or whatever
 * happened that day) and the weekly reviews, newest first, in one box. Saved
 * entries are compact rows; a row opens into a form to edit it, and adding an
 * entry opens the same form at the top. Shown once the plan has started, and on a
 * draft that already has entries.
 */
export function CheckinsSection({
  plan,
  today,
  onDrop,
}: {
  plan: PlanDetail
  today: string
  /** A weekly review that decides to drop the plan goes straight on to Finish. */
  onDrop: () => void
}) {
  const editable = plan.status !== 'done'
  const [open, setOpen] = useState<Open>(null)
  const add = useAddCheckin()
  const update = useUpdateCheckin()
  const remove = useDeleteCheckin()

  if (plan.status === 'draft' && plan.checkins.length === 0) return null

  const close = () => {
    setOpen(null)
    add.reset()
    update.reset()
  }
  const compose = (kind: CheckinKind) => {
    close()
    setOpen({ mode: 'new', kind })
  }
  const due = editable && plan.progress.check_in_due
  const logs = plan.checkins.filter((c) => c.kind === 'log').length
  const reviews = plan.checkins.length - logs

  return (
    <section className="mb-12" aria-label="Check-ins">
      <SectionHeader
        title="Check-ins"
        aside={plan.checkins.length > 0 ? `${logs} ${logs === 1 ? 'log' : 'logs'} · ${reviews} ${reviews === 1 ? 'review' : 'reviews'}` : undefined}
        hint="Log each workout, and look back once a week."
      >
        {editable && (
          <>
            <button type="button" onClick={() => compose('log')} className={BUTTON_STRONG}>
              Log a workout
            </button>
            <button type="button" onClick={() => compose('review')} className={due ? BUTTON_PRIMARY : BUTTON_STRONG}>
              Weekly review
            </button>
          </>
        )}
      </SectionHeader>
      <ErrorLine message={errorMessage(remove.error)} />

      {due && !(open?.mode === 'new' && open.kind === 'review') && (
        <button
          type="button"
          onClick={() => compose('review')}
          className="mb-3 block w-full rounded-[12px] px-4 py-2 text-left text-sm text-ink transition-opacity hover:opacity-80"
          style={{ background: wash('var(--clay)', 30) }}
        >
          A stretch just ended. How did it go? <span className="font-medium underline">Write the weekly review</span>
        </button>
      )}

      <div className={`${PANEL} overflow-hidden`}>
        <ul className="max-h-[28rem] divide-y divide-line overflow-y-auto">
          {open?.mode === 'new' && (
            <li>
              <EntryForm
                kind={open.kind}
                initial={{ day: today, note: '', decision: open.kind === 'review' ? 'continue' : null }}
                today={today}
                pending={add.isPending}
                error={errorMessage(add.error)}
                onCancel={close}
                onSave={(draft) =>
                  add.mutate(
                    {
                      planId: plan.id,
                      body:
                        open.kind === 'log'
                          ? { kind: 'log', note: draft.note, day: draft.day }
                          : { kind: 'review', note: draft.note, decision: draft.decision!, day: draft.day },
                    },
                    {
                      onSuccess: () => {
                        close()
                        if (open.kind === 'review' && draft.decision === 'drop') onDrop()
                      },
                    },
                  )
                }
              />
            </li>
          )}

          {plan.checkins.length === 0 && open?.mode !== 'new' && (
            <li className="px-4 py-3 text-sm text-ink-faint">
              {editable ? 'Nothing logged yet.' : 'Nothing was logged.'}
            </li>
          )}

          {plan.checkins.map((entry) =>
            open?.mode === 'edit' && open.id === entry.id ? (
              <li key={entry.id}>
                <EntryForm
                  kind={entry.kind}
                  initial={{ day: entry.day, note: entry.note, decision: entry.decision }}
                  today={today}
                  pending={update.isPending || remove.isPending}
                  error={errorMessage(update.error)}
                  onCancel={close}
                  onDelete={() => remove.mutate(entry.id, { onSuccess: close })}
                  onSave={(draft) => {
                    const body: { day?: string; note?: string; decision?: CheckinDecision } = {}
                    if (draft.day !== entry.day) body.day = draft.day
                    if (draft.note !== entry.note) body.note = draft.note
                    if (draft.decision && draft.decision !== entry.decision) body.decision = draft.decision
                    if (Object.keys(body).length === 0) close()
                    else update.mutate({ id: entry.id, body }, { onSuccess: close })
                  }}
                />
              </li>
            ) : (
              <EntryRow
                key={entry.id}
                entry={entry}
                editable={editable}
                onEdit={() => {
                  close()
                  setOpen({ mode: 'edit', id: entry.id })
                }}
                onDelete={() => remove.mutate(entry.id)}
              />
            ),
          )}
        </ul>
      </div>
    </section>
  )
}

/** A saved entry, as small as it can be: kind, day, and the note in at most two
 *  lines (a review also says its decision and numbers). Click to open it. */
function EntryRow({
  entry,
  editable,
  onEdit,
  onDelete,
}: {
  entry: PlanCheckin
  editable: boolean
  onEdit: () => void
  onDelete: () => void
}) {
  const { label, color } = KIND[entry.kind]
  const review = entry.kind === 'review'
  const numbers = review ? reviewNumbers(entry) : null
  // On a phone the kind and day share one line over a full-width note; from `sm`
  // up they are two fixed columns, so notes line up down the box.
  const body = (
    <span className="flex min-w-0 flex-1 flex-col gap-0.5 sm:flex-row sm:items-start sm:gap-3">
      <span className="flex items-center gap-2 sm:contents">
        <span className="shrink-0 sm:w-[6.25rem] sm:pt-px">
          <Pill color={color} muted={!review}>
            {label}
          </Pill>
        </span>
        <span className="shrink-0 whitespace-nowrap text-xs text-ink-muted tabular-nums sm:w-[4.25rem] sm:pt-0.5">
          {shortDay(entry.day)} <span className="text-ink-faint">{weekdayShort(entry.day)}</span>
        </span>
      </span>
      <span className="min-w-0 flex-1">
        {review && (
          <span className="block text-xs text-ink-muted">
            <span className="font-medium text-ink">{entry.decision ? decisionLabel(entry.decision) : ''}</span>
            {numbers && ` · ${numbers}`}
          </span>
        )}
        {entry.note && <span className="line-clamp-2 whitespace-pre-line text-sm text-ink">{entry.note}</span>}
      </span>
    </span>
  )

  if (!editable) return <li className="flex items-start px-4 py-2">{body}</li>

  return (
    <li className="group flex items-start gap-1 px-4 py-2 transition-colors hover:bg-[var(--pale)]/25">
      <button
        type="button"
        onClick={onEdit}
        aria-label={`Edit the ${label.toLowerCase()} of ${shortDay(entry.day)}`}
        className="flex min-w-0 flex-1 text-left"
      >
        {body}
      </button>
      <button
        type="button"
        aria-label={`Delete the ${label.toLowerCase()} of ${shortDay(entry.day)}`}
        onClick={onDelete}
        className={HOVER_ACTION}
      >
        ✕
      </button>
    </li>
  )
}

/** The one form for adding and editing an entry: it opens in place, in the box,
 *  and closes back to a compact row on Save or Cancel. */
function EntryForm({
  kind,
  initial,
  today,
  pending,
  error,
  onSave,
  onCancel,
  onDelete,
}: {
  kind: CheckinKind
  initial: Draft
  today: string
  pending: boolean
  error: string | null
  onSave: (draft: Draft) => void
  onCancel: () => void
  /** Present when editing a saved entry. */
  onDelete?: () => void
}) {
  const [day, setDay] = useState(initial.day)
  const [note, setNote] = useState(initial.note)
  const [decision, setDecision] = useState(initial.decision)
  const { label, color, save } = KIND[kind]
  const review = kind === 'review'
  // A log entry is its note; a review can do without one.
  const ready = !!day && (review ? !!decision : !!note.trim())

  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (ready) onSave({ day, note: note.trim(), decision })
  }

  return (
    <form
      onSubmit={submit}
      onKeyDown={(e) => e.key === 'Escape' && onCancel()}
      className="px-4 py-3"
      style={{ background: wash('var(--pale)', 22) }}
    >
      <ErrorLine message={error} />
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <Pill color={color} muted={!review}>
          {label}
        </Pill>
        <input
          type="date"
          value={day}
          max={review ? undefined : today}
          onChange={(e) => setDay(e.target.value)}
          aria-label="Day"
          className={`${INPUT} py-0.5 text-xs`}
        />
        {review && (
          <div role="radiogroup" aria-label="Decision" className="flex flex-wrap gap-1">
            {DECISIONS.map((d) => (
              <button
                key={d.value}
                type="button"
                role="radio"
                aria-checked={decision === d.value}
                onClick={() => setDecision(d.value)}
                className="rounded-full border px-2.5 py-0.5 text-xs transition-colors"
                style={{
                  borderColor: decision === d.value ? 'var(--ink)' : 'var(--line)',
                  color: decision === d.value ? 'var(--ink)' : 'var(--ink-muted)',
                }}
              >
                {d.label}
              </button>
            ))}
          </div>
        )}
      </div>
      <textarea
        autoFocus
        value={note}
        onChange={(e) => setNote(e.target.value)}
        rows={4}
        placeholder={review ? 'How did the week go? What got in the way?' : 'What did you do? e.g. Easy run 8 km · 52:10 · avg HR 148'}
        aria-label={review ? 'How did the week go?' : 'What did you do?'}
        className="block h-24 w-full resize-y rounded-[8px] border border-line bg-surface px-2 py-1.5 text-sm text-ink outline-none"
      />
      <div className="mt-2 flex items-center gap-2">
        {onDelete && (
          <button type="button" disabled={pending} onClick={onDelete} className={`${BUTTON_QUIET} text-[var(--over)]`}>
            Delete
          </button>
        )}
        <span className="flex-1" />
        <button type="button" onClick={onCancel} className={BUTTON_QUIET}>
          Cancel
        </button>
        <button type="submit" disabled={pending || !ready} className={BUTTON_PRIMARY}>
          {pending ? 'Saving…' : save}
        </button>
      </div>
    </form>
  )
}
