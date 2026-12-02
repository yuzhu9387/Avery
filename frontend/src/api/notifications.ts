import type { AppNotification } from './types'
import { apiGet, apiSend } from './client'

/** Delivered reminders, newest first. Reading or dismissing one is a reminder PATCH. */
export const listNotifications = () => apiGet<AppNotification[]>('/notifications')

export const markAllNotificationsRead = () =>
  apiSend<{ updated: number }>('POST', '/notifications/read-all')
