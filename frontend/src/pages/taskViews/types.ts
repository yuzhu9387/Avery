import type { Task } from '../../api/types'
import type { BoardContext } from '../../lib/taskBoard/derive'
import type { BoardField } from '../../lib/taskBoard/fields'

/** Props every board view receives from the page shell. `S` is that view's settings. */
export interface TaskViewProps<S = unknown> {
  tasks: Task[]
  fields: BoardField[]
  ctx: BoardContext
  settings: S
  onSettings: (patch: Partial<S>) => void
}
