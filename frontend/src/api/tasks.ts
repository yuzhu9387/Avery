import type { RepeatChange, RepeatSpec, Series, SeriesScope, Task, TaskPatch, TaskStats } from './types'
import { apiGet, apiSend } from './client'
import { scopeQuery } from './events'

export const listTasks = (params?: Record<string, unknown>) => apiGet<Task[]>('/tasks', params)

export const getTask = (id: number) => apiGet<Task>(`/tasks/${id}`)

export const createTask = (body: Partial<Task> & { after_id?: number; repeat?: RepeatSpec }) =>
  apiSend<Task>('POST', '/tasks', body)

export const updateTask = (id: number, body: TaskPatch, scope?: SeriesScope) =>
  apiSend<Task>('PATCH', `/tasks/${id}${scopeQuery(scope)}`, body)

/** Start, change (from today on) or, with null, stop the task's repeat. */
export const setTaskRepeat = (id: number, repeat: RepeatSpec | null) =>
  apiSend<RepeatChange>('PUT', `/tasks/${id}/repeat`, { repeat })

export const getTaskSeries = (id: number) => apiGet<Series<Task>>(`/tasks/${id}/series`)

/** Move unfinished tasks to another day, keeping each one's planned time. */
export const rePlanTasks = (task_ids: number[], to_date: string) =>
  apiSend<Task[]>('POST', '/tasks/re-plan', { task_ids, to_date })

export const archiveTask = (id: number, scope?: SeriesScope) =>
  apiSend<Task>('DELETE', `/tasks/${id}${scopeQuery(scope)}`)

export const getTaskStats = (id: number, today?: string) =>
  apiGet<TaskStats>(`/tasks/${id}/stats`, today ? { today } : undefined)

export const moveTask = (id: number, body: { after_id?: number; before_id?: number }) =>
  apiSend<Task>('POST', `/tasks/${id}/move`, body)
