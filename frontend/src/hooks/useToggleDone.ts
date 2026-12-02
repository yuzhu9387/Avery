import type { Task } from '../api/types'
import { errorMessage } from '../api/client'
import { useUpdateTask } from './useTasks'

/** The completion circle's behaviour: todo/doing become done, done goes back to todo. */
export function useToggleDone(task: Task) {
  const update = useUpdateTask()
  const done = task.status === 'done'
  return {
    done,
    pending: update.isPending,
    error: update.error ? errorMessage(update.error) : null,
    toggle: () => update.mutate({ id: task.id, body: { status: done ? 'todo' : 'done' } }),
  }
}
