import type { TaskViewSettingsDoc } from './types'
import { apiGet, apiSend } from './client'

export const getViewSettings = () => apiGet<TaskViewSettingsDoc>('/task-view-settings')

export const putViewSettings = (doc: TaskViewSettingsDoc) =>
  apiSend<TaskViewSettingsDoc>('PUT', '/task-view-settings', doc)
