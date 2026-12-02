import type { Task, TaskPatch, TaskStats } from './types'
import { apiGet, apiSend } from './client'

export const listTasks = (params?: Record<string, unknown>) => apiGet<Task[]>('/tasks', params)

export const getTask = (id: number) => apiGet<Task>(`/tasks/${id}`)

export const createTask = (body: Partial<Task> & { after_id?: number }) => apiSend<Task>('POST', '/tasks', body)

export const updateTask = (id: number, body: TaskPatch) =>
  apiSend<Task>('PATCH', `/tasks/${id}`, body)

export const archiveTask = (id: number) => apiSend<Task>('DELETE', `/tasks/${id}`)

export const getTaskStats = (id: number, today?: string) =>
  apiGet<TaskStats>(`/tasks/${id}/stats`, today ? { today } : undefined)

export const moveTask = (id: number, body: { after_id?: number; before_id?: number }) =>
  apiSend<Task>('POST', `/tasks/${id}/move`, body)
