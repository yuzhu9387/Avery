import type { AveryEvent, RepeatChange, RepeatSpec, Series, SeriesScope } from './types'
import { apiGet, apiSend } from './client'

export const listEvents = (params?: { start?: string; end?: string; task_id?: number }) =>
  apiGet<AveryEvent[]>('/events', params)

export const getEvent = (id: number) => apiGet<AveryEvent>(`/events/${id}`)

/** `?scope=` for an edit or delete of a series occurrence; "this" is the default. */
export const scopeQuery = (scope?: SeriesScope) => (scope && scope !== 'this' ? `?scope=${scope}` : '')

export const createEvent = (body: Partial<AveryEvent> & { repeat?: RepeatSpec }) =>
  apiSend<AveryEvent>('POST', '/events', body)

export const updateEvent = (id: number, body: Partial<AveryEvent>, scope?: SeriesScope) =>
  apiSend<AveryEvent>('PATCH', `/events/${id}${scopeQuery(scope)}`, body)

/** Start, change (from today on) or, with null, stop the event's repeat. */
export const setEventRepeat = (id: number, repeat: RepeatSpec | null) =>
  apiSend<RepeatChange>('PUT', `/events/${id}/repeat`, { repeat })

export const getEventSeries = (id: number) => apiGet<Series<AveryEvent>>(`/events/${id}/series`)

export const moveEvent = (id: number, start_at: string) =>
  apiSend<AveryEvent>('POST', `/events/${id}/move`, { start_at })

export const deleteEvent = (id: number, scope?: SeriesScope) =>
  apiSend<void>('DELETE', `/events/${id}${scopeQuery(scope)}`)

export const completeEvent = (id: number) =>
  apiSend<AveryEvent>('POST', `/events/${id}/complete`)

export const uncompleteEvent = (id: number) =>
  apiSend<AveryEvent>('POST', `/events/${id}/uncomplete`)

