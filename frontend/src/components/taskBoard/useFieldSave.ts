import { errorMessage } from '../../api/client'
import type { CustomFieldValue, Task, TaskPatch } from '../../api/types'
import { useUpdateTask } from '../../hooks/useTasks'
import type { BoardField } from '../../lib/taskBoard/fields'
import { fieldPatch } from './fieldPatch'

export interface FieldEditorProps {
  task: Task
  field: BoardField
  /** Called with the accepted patch once the server has taken it. */
  onChange?: (patch: TaskPatch) => void
  /** Called when editing ends: after a save, a no-op commit, or Escape. */
  onClose?: () => void
  /** Viewport point the select panels hang from. */
  anchor?: { left: number; top: number } | null
}

/** Save state shared by every editor: writes through `useUpdateTask`; a server
 *  rejection stays on screen as `error` instead of being swallowed. */
export function useFieldSave({ task, field, onChange, onClose }: FieldEditorProps) {
  const update = useUpdateTask()
  const save = (value: CustomFieldValue | null, close = true, onFail?: () => void) => {
    const body = fieldPatch(field, value)
    if (!body) return
    update.mutate(
      { id: task.id, body },
      {
        onSuccess: () => {
          onChange?.(body)
          if (close) onClose?.()
        },
        onError: onFail,
      },
    )
  }
  return { save, pending: update.isPending, error: update.error ? errorMessage(update.error) : null }
}
