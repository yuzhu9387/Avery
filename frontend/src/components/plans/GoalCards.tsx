import { useState } from 'react'

import type { GoalInput } from '../../api/plans'
import type { GoalLevel, PlanGoal } from '../../api/types'
import { levelLabel, moveItem } from '../../lib/plans'
import { IconGrip } from '../icons'
import { InlineTextarea } from './inline'
import { HOVER_ACTION, LEVEL_COLOR, PANEL, SECTION_HEADING, wash } from './styles'

const LEVELS: GoalLevel[] = [1, 2, 3]
const CARD = `${PANEL} group relative flex min-h-[7.5rem] flex-col p-4`

/** The plan's goals, one card each, tagged level 1, 2 or 3. Cards are reordered
 *  by dragging their handle — pointer events, like the task board, so it works
 *  with touch as well as a mouse; every change saves the whole list. */
export function GoalCards({
  goals,
  editable,
  onSave,
}: {
  goals: PlanGoal[]
  editable: boolean
  /** Saves an edit applied to the latest list, which may be newer than `goals`. */
  onSave: (edit: (latest: PlanGoal[]) => GoalInput[]) => void
}) {
  const [adding, setAdding] = useState(false)
  const [newLevel, setNewLevel] = useState<GoalLevel>(1)
  const [dragging, setDragging] = useState<number | null>(null)
  const [over, setOver] = useState<number | null>(null)

  const strip = ({ id, text, level }: GoalInput): GoalInput => ({ id, text, level })
  const update = (id: string, patch: Partial<PlanGoal>) =>
    onSave((latest) => latest.map((g) => (g.id === id ? { ...g, ...patch } : g)).map(strip))
  const remove = (id: string) => onSave((latest) => latest.filter((g) => g.id !== id).map(strip))
  const add = (text: string, level: GoalLevel) => onSave((latest) => [...latest.map(strip), { text, level }])
  const reorder = (fromId: string, toId: string) =>
    onSave((latest) => {
      const from = latest.findIndex((g) => g.id === fromId)
      const to = latest.findIndex((g) => g.id === toId)
      return (from < 0 || to < 0 ? latest : moveItem(latest, from, to)).map(strip)
    })

  /** The card under the pointer, found by its `data-goal-index`. */
  const cardAt = (x: number, y: number): number | null => {
    const el = document.elementFromPoint(x, y)?.closest<HTMLElement>('[data-goal-index]')
    return el ? Number(el.dataset.goalIndex) : null
  }
  const endDrag = (commit: boolean) => {
    if (commit && dragging !== null && over !== null && over !== dragging) reorder(goals[dragging].id, goals[over].id)
    setDragging(null)
    setOver(null)
  }

  if (!editable && goals.length === 0) return null

  const startAdding = () => {
    setNewLevel(goals.length === 0 ? 1 : 2)
    setAdding(true)
  }

  return (
    <section aria-label="Goals" className="mb-8">
      <div className="mb-2 flex items-center justify-between">
        <h2 className={`${SECTION_HEADING} mb-0`}>Goals</h2>
        {editable && goals.length > 0 && !adding && (
          <button type="button" onClick={startAdding} className="rounded-[6px] px-1 text-xs text-ink-muted hover:text-ink">
            + Add goal
          </button>
        )}
      </div>
      <ol className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {goals.map((goal, i) => (
          <li
            key={goal.id}
            data-goal-index={i}
            className={`${CARD} ${dragging === i ? 'opacity-40' : ''}`}
            style={{
              boxShadow: `inset 0 3px 0 0 ${LEVEL_COLOR[goal.level]}${
                over === i && dragging !== null && dragging !== i ? ', 0 0 0 2px var(--ink-faint)' : ''
              }`,
            }}
          >
            <div className="mb-2 flex items-center gap-1">
              <LevelChip
                level={goal.level}
                editable={editable}
                onChange={(level) => update(goal.id, { level })}
              />
              <span className="flex-1" />
              {editable && (
                <>
                  <span
                    role="button"
                    tabIndex={-1}
                    aria-label={`Drag to reorder "${goal.text}"`}
                    title="Drag to reorder"
                    onPointerDown={(e) => {
                      e.preventDefault()
                      e.currentTarget.setPointerCapture(e.pointerId)
                      setDragging(i)
                      setOver(i)
                    }}
                    onPointerMove={(e) => {
                      if (dragging === null) return
                      const target = cardAt(e.clientX, e.clientY)
                      if (target !== null && target !== over) setOver(target)
                    }}
                    onPointerUp={() => endDrag(true)}
                    onPointerCancel={() => endDrag(false)}
                    className={`${HOVER_ACTION} cursor-grab touch-none active:cursor-grabbing ${
                      dragging === i ? 'opacity-100' : ''
                    }`}
                  >
                    <IconGrip />
                  </span>
                  <button
                    type="button"
                    aria-label={`Delete goal "${goal.text}"`}
                    onClick={() => remove(goal.id)}
                    className={HOVER_ACTION}
                  >
                    ✕
                  </button>
                </>
              )}
            </div>
            <InlineTextarea
              value={goal.text}
              onCommit={(text) => update(goal.id, { text })}
              ariaLabel={`Goal ${i + 1}`}
              rows={3}
              allowEmpty={false}
              disabled={!editable}
              className="-mx-1.5 font-display text-lg leading-snug text-ink"
            />
          </li>
        ))}

        {editable &&
          (adding ? (
            <li className={CARD} style={{ boxShadow: `inset 0 3px 0 0 ${LEVEL_COLOR[newLevel]}` }}>
              <div className="mb-2">
                <LevelChip level={newLevel} editable onChange={setNewLevel} />
              </div>
              <InlineTextarea
                value=""
                autoFocus
                onCommit={(text) => {
                  add(text, newLevel)
                  setAdding(false)
                }}
                onCancel={() => setAdding(false)}
                ariaLabel="New goal"
                placeholder="What do you want to achieve?"
                rows={3}
                allowEmpty={false}
                className="-mx-1.5 font-display text-lg leading-snug text-ink"
              />
            </li>
          ) : (
            goals.length === 0 && (
              <li className="sm:col-span-2 lg:col-span-3">
                <button
                  type="button"
                  onClick={startAdding}
                  className="flex min-h-[7.5rem] w-full flex-col items-center justify-center gap-1 rounded-[14px] border border-dashed border-line text-sm text-ink-muted transition-colors hover:bg-[var(--pale)]/40 hover:text-ink"
                >
                  <span>+ Add your first goal</span>
                  <span className="text-xs text-ink-faint">Tag each goal level 1, 2 or 3; drag cards to reorder them</span>
                </button>
              </li>
            )
          ))}
      </ol>
    </section>
  )
}

function LevelChip({
  level,
  editable,
  onChange,
}: {
  level: GoalLevel
  editable: boolean
  onChange: (level: GoalLevel) => void
}) {
  const chip = (
    <span
      className="inline-flex items-center rounded-full px-2 py-px text-[11px] font-semibold tracking-wide text-ink"
      style={{ background: wash(LEVEL_COLOR[level], 35) }}
    >
      {levelLabel(level)}
    </span>
  )
  if (!editable) return chip
  return (
    <span className="relative inline-flex">
      {chip}
      <select
        aria-label="Goal level"
        value={level}
        onChange={(e) => onChange(Number(e.target.value) as GoalLevel)}
        className="absolute inset-0 cursor-pointer opacity-0"
      >
        {LEVELS.map((l) => (
          <option key={l} value={l}>
            Level {l}
          </option>
        ))}
      </select>
    </span>
  )
}
