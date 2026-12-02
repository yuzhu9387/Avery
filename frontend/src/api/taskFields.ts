import type { FieldOption, FieldType, TaskField } from './types'
import { apiGet, apiSend } from './client'

/** Option as sent: omit `id` to create a new option, keep it to retain an existing one. */
export type FieldOptionInput = Partial<FieldOption> & { name: string }

export interface TaskFieldCreateBody {
  name: string
  type: FieldType
  options?: FieldOptionInput[]
}

export interface TaskFieldUpdateBody {
  name?: string
  sort_order?: number
  hidden?: boolean
  options?: FieldOptionInput[]
}

export const listTaskFields = () => apiGet<TaskField[]>('/task-fields')

export const createTaskField = (body: TaskFieldCreateBody) =>
  apiSend<TaskField>('POST', '/task-fields', body)

export const updateTaskField = (id: number, body: TaskFieldUpdateBody) =>
  apiSend<TaskField>('PATCH', `/task-fields/${id}`, body)
