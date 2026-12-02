import { useState } from 'react'

import { errorMessage } from '../api/client'
import type { SortSpec, Task } from '../api/types'
import { dropAllowed, planDrop } from '../lib/taskBoard/drag'
import type { BoardField } from '../lib/taskBoard/fields'
import type { TaskGroup } from '../lib/taskBoard/group'
import { useBoardDrag } from './useBoardDrag'
import { useMoveTask, useUpdateTask } from './useTasks'

/** Drag-and-drop between and within a board's groups, shared by List and Kanban:
 *  the drag layer, the allowed-drop rules, and the PATCH-then-move on drop. A failed
 *  drop is kept in `dropError` for the view to show under the task it concerns. */
export function useGroupDrop({
  groups,
  tasks,
  settings,
  fields,
}: {
  groups: TaskGroup[]
  tasks: Task[]
  settings: { sort: SortSpec; group_by: string }
  fields: BoardField[]
}) {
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
  return { drag, dragProps, dropError }
}
