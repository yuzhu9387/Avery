import type { Task } from '../../api/types'
import type { BoardContext } from '../../lib/taskBoard/derive'
import type { BoardField } from '../../lib/taskBoard/fields'

/** Props every board view receives from the page shell. `S` is that view's settings. */
export interface TaskViewProps<S = unknown> {
  tasks: Task[]
  fields: BoardField[]
  ctx: BoardContext
  settings: S
  /** At least one filter condition is applied (not counting the status menu). */
  filtering: boolean
  onSettings: (patch: Partial<S>) => void
}
