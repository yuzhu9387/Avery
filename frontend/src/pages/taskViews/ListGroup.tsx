import { useState } from 'react'

import { errorMessage } from '../../api/client'
import { useCreateTask } from '../../hooks/useTasks'
import type { BoardContext } from '../../lib/taskBoard/derive'
import type { BoardField } from '../../lib/taskBoard/fields'
import type { TaskGroup } from '../../lib/taskBoard/group'
import { groupPreset, normalizeNewTitle } from '../../lib/taskBoard/inputs'
import { ListRow } from './ListRow'

/** The inline "New task" row at the foot of a group: title only, Enter saves, Escape
 *  cancels. The task is created with the group's preset and placed after the group's
 *  last task. A blank title creates nothing. */
function NewTaskRow({ group, template }: { group: TaskGroup; template: string }) {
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
    const last = group.tasks[group.tasks.length - 1]
    create.mutate(
      { name, ...groupPreset(group.drop), ...(last ? { after_id: last.id } : {}) },
      { onSuccess: close },
    )
  }

  return (
    <div role="row" className="grid border-b border-line" style={{ gridTemplateColumns: template }}>
      <div className="sticky left-0 z-10 bg-surface px-2 py-1">
        {adding ? (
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
        ) : (
          <button
            type="button"
            onClick={() => setAdding(true)}
            className="w-full px-1 py-0.5 text-left text-sm text-ink-faint hover:text-ink"
          >
            + New task
          </button>
        )}
      </div>
    </div>
  )
}

/** A collapsible group: header (dot, label, count), its rows, then the New task row. */
export function ListGroup({
  group,
  columns,
  ctx,
  template,
  collapsed,
  onToggle,
}: {
  group: TaskGroup
  columns: BoardField[]
  ctx: BoardContext
  template: string
  collapsed: boolean
  onToggle: () => void
}) {
  return (
    <section aria-label={group.label} className={group.muted ? 'opacity-60' : undefined}>
      <div className="border-b border-line bg-[var(--bg)]">
        <button
          type="button"
          aria-expanded={!collapsed}
          onClick={onToggle}
          className="sticky left-0 z-10 flex w-fit items-center gap-2 bg-[var(--bg)] px-2 py-1.5 text-left text-sm font-medium text-ink"
        >
          <span className="w-3 text-xs text-ink-faint" aria-hidden>
            {collapsed ? '▸' : '▾'}
          </span>
          {group.colorVar && (
            <span className="size-2 shrink-0 rounded-full" style={{ background: group.colorVar }} aria-hidden />
          )}
          <span style={group.overdue ? { color: 'var(--over)' } : undefined}>{group.label}</span>
          <span className="text-xs font-normal text-ink-faint">{group.tasks.length}</span>
        </button>
      </div>
      {!collapsed && (
        <>
          {group.tasks.map((task) => (
            <ListRow key={task.id} task={task} columns={columns} ctx={ctx} template={template} />
          ))}
          {!group.muted && <NewTaskRow group={group} template={template} />}
        </>
      )}
    </section>
  )
}
