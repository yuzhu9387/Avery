import { useState } from 'react'

import { errorMessage } from '../../api/client'
import { useCreateTask } from '../../hooks/useTasks'
import type { TaskGroup } from '../../lib/taskBoard/group'
import { groupPreset, manualLastId, normalizeNewTitle } from '../../lib/taskBoard/inputs'

/** The inline "New task" control at the foot of a group: a button that turns into a
 *  title input. Enter saves, Escape cancels. The task is created with the group's
 *  preset and placed after the group's last task in manual order. A blank title creates nothing. */
export function NewTaskInput({ group }: { group: TaskGroup }) {
  const [adding, setAdding] = useState(false)
  const [title, setTitle] = useState('')
  const create = useCreateTask()

  const close = () => {
    setAdding(false)
    setTitle('')
    create.reset()
  }
  const submit = () => {
    const name = normalizeNewTitle(title)
    if (name === null || create.isPending) return
    const lastId = manualLastId(group.tasks)
    create.mutate(
      { name, ...groupPreset(group.drop), ...(lastId !== null ? { after_id: lastId } : {}) },
      { onSuccess: close },
    )
  }

  if (!adding) {
    return (
      <button
        type="button"
        onClick={() => setAdding(true)}
        className="w-full px-1 py-0.5 text-left text-sm text-ink-faint hover:text-ink"
      >
        + New task
      </button>
    )
  }
  return (
    <>
      <input
        autoFocus
        value={title}
        maxLength={200}
        placeholder="Task title, Enter to save"
        aria-label={`New task in ${group.label}`}
        onChange={(e) => setTitle(e.target.value)}
        onKeyDown={(e) => {
          // Stops at the input so Escape cancels this row, not the whole overlay.
          e.stopPropagation()
          if (e.key === 'Enter' && !e.nativeEvent.isComposing) {
            e.preventDefault()
            submit()
          } else if (e.key === 'Escape') close()
        }}
        onBlur={() => {
          if (!create.isPending && normalizeNewTitle(title) === null) close()
        }}
        className="w-full rounded-[5px] border border-line-strong bg-[var(--surface-raised)] px-1.5 py-0.5 text-sm text-ink outline-none"
      />
      {create.error && (
        <p role="alert" className="mt-0.5 text-xs" style={{ color: 'var(--over)' }}>
          {errorMessage(create.error)}
        </p>
      )}
    </>
  )
}
