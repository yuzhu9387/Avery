import type { CustomFieldValue, Task, TaskPatch } from '../../api/types'
import type { BoardField } from '../../lib/taskBoard/fields'

/** The PATCH body that sets `field` to `value` (null clears it), or null when the
 *  field is not one the List view writes. */
export function fieldPatch(field: BoardField, value: CustomFieldValue | null): TaskPatch | null {
  switch (field.key) {
    case 'due':
      return { due_date: value as string | null }
    case 'priority':
      return { priority: value as Task['priority'] }
    case 'estimate':
      return { est_minutes: value as number | null }
    default:
      return field.custom ? { custom_fields: { [String(field.custom.id)]: value } } : null
  }
}

/** The task's current stored value for an editable field. */
export function fieldValue(task: Task, field: BoardField): CustomFieldValue | null {
  switch (field.key) {
    case 'due':
      return task.due_date
    case 'priority':
      return task.priority
    case 'estimate':
      return task.est_minutes
    default:
      return field.custom ? (task.custom_fields[String(field.custom.id)] ?? null) : null
  }
}
