import type { TaskField } from '../../api/types'

export type FieldKey =
  | 'start'
  | 'due'
  | 'category'
  | 'priority'
  | 'estimate'
  | 'created'
  | 'completed'
  | 'modified'
  | 'id'
  | `cf:${number}`

export type FieldKind =
  | 'date'
  | 'category'
  | 'priority'
  | 'number'
  | 'text'
  | 'single_select'
  | 'multi_select'
  | 'checkbox'
  | 'id'

export interface BoardField {
  key: FieldKey
  label: string
  kind: FieldKind
  editable: boolean
  sortable: boolean
  groupable: boolean
  custom?: TaskField
}

function make(
  key: FieldKey,
  label: string,
  kind: FieldKind,
  editable: boolean,
  custom?: TaskField,
): BoardField {
  return {
    key,
    label,
    kind,
    editable,
    sortable: kind !== 'category' && kind !== 'multi_select' && kind !== 'id',
    groupable:
      key === 'category' || key === 'start' || key === 'due' || key === 'priority' || kind === 'single_select',
    ...(custom ? { custom } : {}),
  }
}

const BUILT_INS: BoardField[] = [
  // Key kept as 'start' so saved view settings keep working; it is the task's own
  // planned day and time now.
  make('start', 'Planned', 'date', false),
  make('due', 'Due date', 'date', true),
  make('category', 'Category', 'category', false),
  make('priority', 'Priority', 'priority', true),
  make('estimate', 'Estimate', 'number', true),
  make('created', 'Created at', 'date', false),
  make('completed', 'Completed at', 'date', false),
  make('modified', 'Last modified at', 'date', false),
  make('id', 'Task ID', 'id', false),
]

/** Built-ins in fixed order, then the non-hidden custom fields by `sort_order`. */
export function boardFields(custom: TaskField[]): BoardField[] {
  const extra = custom
    .filter((f) => !f.hidden)
    .sort((a, b) => a.sort_order - b.sort_order)
    .map((f) => make(`cf:${f.id}`, f.name, f.type, true, f))
  return [...BUILT_INS.map((f) => ({ ...f })), ...extra]
}
