import { useMemo, useState } from 'react'

import { errorMessage } from '../../api/client'
import type { ListViewSettings } from '../../api/types'
import { CategoryEditor } from '../../components/CategoryEditor'
import { useCreateCategory } from '../../hooks/useCreateCategory'
import { useBoardDrag } from '../../hooks/useBoardDrag'
import { useMoveTask, useUpdateTask } from '../../hooks/useTasks'
import { useTags } from '../../hooks/useTags'
import { dropAllowed, planDrop } from '../../lib/taskBoard/drag'
import { groupTasks } from '../../lib/taskBoard/group'
import { ListGroup } from './ListGroup'
import type { TaskViewProps } from './types'

const TITLE_WIDTH = 320
const COLUMN_WIDTH = 160
const EDITOR_WIDTH = 288

/** Grouped rows with a header row of column labels. Wide column sets scroll inside
 *  the view; the page itself never scrolls sideways. */
export function ListView({ tasks, fields, ctx, settings, onSettings }: TaskViewProps<ListViewSettings>) {
  const tagsQuery = useTags(true)
  const [groupOpen, setGroupOpen] = useState(false)
  const [anchor, setAnchor] = useState<{ left: number; top: number } | null>(null)
  const createCategory = useCreateCategory(() => setGroupOpen(false))

  const columns = useMemo(
    () =>
      settings.columns.flatMap((key) => {
        const f = fields.find((x) => x.key === key)
        return f ? [f] : []
      }),
    [settings.columns, fields],
  )
  // Archived tags are passed too, so a task in an archived category lands in its
  // trailing muted group instead of disappearing.
  const groups = useMemo(
    () => groupTasks(tasks, settings.group_by, { tags: tagsQuery.data ?? [], fields, ctx }),
    [tasks, settings.group_by, tagsQuery.data, fields, ctx],
  )

  const update = useUpdateTask()
  const move = useMoveTask()
  const [dropError, setDropError] = useState<{ taskId: number; message: string } | null>(null)
  const targetOf = (key: string) => {
    const g = groups.find((x) => x.key === key)
    return g && { key: g.key, drop: g.drop, taskIds: g.tasks.map((t) => t.id) }
  }
  const { drag, dragProps } = useBoardDrag({
    canDrop: (fromKey, toKey) => {
      const to = targetOf(toKey)
      return !!to && dropAllowed({ fromKey, to, sort: settings.sort, groupBy: settings.group_by, fields })
    },
    onDrop: async ({ taskId, fromGroup, toGroup, index }) => {
      const task = tasks.find((t) => t.id === taskId)
      const to = targetOf(toGroup)
      if (!task || !to) return
      const plan = planDrop({ task, fromKey: fromGroup, to, index, sort: settings.sort, groupBy: settings.group_by, fields })
      if (!plan) return
      setDropError(null)
      try {
        // The PATCH goes first; if it fails the move is never sent.
        if (plan.patch) await update.mutateAsync({ id: taskId, body: plan.patch })
        if (plan.move) await move.mutateAsync({ id: taskId, body: plan.move })
      } catch (e) {
        setDropError({ taskId, message: errorMessage(e) ?? 'Could not move the task' })
      }
    },
  })

  if (tagsQuery.isLoading) return <p className="text-sm text-ink-faint">Loading tasks…</p>

  const template = `${TITLE_WIDTH}px repeat(${columns.length}, ${COLUMN_WIDTH}px)`
  const collapsedKeys = new Set(settings.collapsed_groups)
  const toggle = (key: string) =>
    onSettings({
      collapsed_groups: collapsedKeys.has(key)
        ? settings.collapsed_groups.filter((k) => k !== key)
        : [...settings.collapsed_groups, key],
    })

  return (
    <div className="overflow-x-auto rounded-[12px] border border-line bg-surface">
      <div role="table" style={{ width: 'max-content', minWidth: '100%' }}>
        <div
          role="row"
          className="grid border-b border-line text-xs font-medium uppercase tracking-wide text-ink-faint"
          style={{ gridTemplateColumns: template }}
        >
          <div className="sticky left-0 z-10 bg-surface px-2 py-1.5">Task title</div>
          {columns.map((f) => (
            <div key={f.key} className="truncate px-2 py-1.5">
              {f.label}
            </div>
          ))}
        </div>

        {groups.map((group) => (
          <ListGroup
            key={group.key}
            group={group}
            columns={columns}
            ctx={ctx}
            template={template}
            collapsed={collapsedKeys.has(group.key)}
            onToggle={() => toggle(group.key)}
            drag={drag}
            dragProps={dragProps}
            dropError={dropError}
          />
        ))}

        <button
          type="button"
          onClick={(e) => {
            const r = e.currentTarget.getBoundingClientRect()
            setAnchor({ left: Math.max(8, Math.min(r.left + 8, window.innerWidth - EDITOR_WIDTH - 16)), top: r.top - 8 })
            createCategory.reset()
            setGroupOpen(true)
          }}
          className="sticky left-0 block w-fit bg-surface px-3 py-2 text-left text-sm text-ink-faint hover:text-ink"
        >
          + New group
        </button>
      </div>

      {groupOpen && (
        <CategoryEditor
          anchor={anchor}
          isPending={createCategory.isPending}
          error={errorMessage(createCategory.error)}
          onClose={() => setGroupOpen(false)}
          onSave={(draft) => createCategory.mutate(draft)}
        />
      )}
    </div>
  )
}
