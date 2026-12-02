import type { Reminder, ReminderCreate, ReminderUpdate } from './types'
import { apiGet, apiSend } from './client'

export const listReminders = (params?: { task_id?: number; event_id?: number; pending_only?: boolean }) =>
  apiGet<Reminder[]>('/reminders', params)

export const createReminder = (body: ReminderCreate) => apiSend<Reminder>('POST', '/reminders', body)

export const updateReminder = (id: number, body: ReminderUpdate) =>
  apiSend<Reminder>('PATCH', `/reminders/${id}`, body)

export const deleteReminder = (id: number) => apiSend<void>('DELETE', `/reminders/${id}`)

/** Add or remove "N minutes before" across a series (this occurrence and the ones
 *  after it, or all of them); occurrences generated later get it too. */
export const changeSeriesReminder = (
  kind: 'event' | 'task',
  id: number,
  body: { offset_minutes: number; action: 'add' | 'remove'; scope: 'following' | 'all' },
) => apiSend<{ rule_id: number; reminder_offsets: number[] }>('POST', `/${kind}s/${id}/series-reminders`, body)
