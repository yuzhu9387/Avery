import { describe, expect, it } from 'vitest'

import type { AppNotification, Reminder } from '../api/types'
import {
  REMINDER_PRESETS,
  badgeLabel,
  formatWhen,
  notificationHref,
  notificationRelative,
  offsetLabel,
  presetsAvailable,
  relativeLabel,
  reminderLabel,
  unreadCount,
} from './reminders'

const reminder = (over: Partial<Reminder> = {}): Reminder => ({
  id: 1,
  task_id: null,
  event_id: 9,
  remind_at: '2026-12-03T09:45:00',
  offset_minutes: 15,
  channel: 'inapp',
  sent_at: null,
  read_at: null,
  dismissed_at: null,
  ...over,
})

const notification = (over: Partial<AppNotification> = {}, target: Partial<AppNotification['target']> = {}): AppNotification => ({
  id: 1,
  remind_at: '2026-12-03T09:45:00',
  sent_at: '2026-12-03T09:45:00',
  read_at: null,
  offset_minutes: 15,
  ...over,
  target: { kind: 'event', id: 9, title: 'Standup', start_at: '2026-12-03T10:00:00', timed: true, done: false, ...target },
})

const at = (s: string) => new Date(s)

describe('presets', () => {
  it('are at start, 5, 15, 30 minutes, 1 hour and 1 day before', () => {
    expect(REMINDER_PRESETS.map((p) => p.offset)).toEqual([0, 5, 15, 30, 60, 1440])
    expect(REMINDER_PRESETS.map((p) => p.label)).toEqual([
      'At start',
      '5 min before',
      '15 min before',
      '30 min before',
      '1 hour before',
      '1 day before',
    ])
  })

  it('leave out offsets a reminder already uses', () => {
    const used = [reminder({ offset_minutes: 15 }), reminder({ offset_minutes: null })]
    expect(presetsAvailable(used).map((p) => p.offset)).toEqual([0, 5, 30, 60, 1440])
  })
})

describe('offsetLabel', () => {
  it('names presets and other offsets in the largest whole unit', () => {
    expect(offsetLabel(0)).toBe('At start')
    expect(offsetLabel(15)).toBe('15 min before')
    expect(offsetLabel(90)).toBe('90 min before')
    expect(offsetLabel(120)).toBe('2 hours before')
    expect(offsetLabel(1440)).toBe('1 day before')
    expect(offsetLabel(2880)).toBe('2 days before')
    expect(offsetLabel(1500)).toBe('25 hours before')
  })
})

describe('reminderLabel', () => {
  it('uses the offset for a relative reminder and the time for a fixed one', () => {
    expect(reminderLabel(reminder())).toBe('15 min before')
    expect(reminderLabel(reminder({ offset_minutes: null, remind_at: '2026-12-03T08:05:00' }))).toBe('Thu Dec 3, 08:05')
  })
})

describe('formatWhen', () => {
  it('shows the day, and the time only when timed', () => {
    expect(formatWhen('2026-12-03T10:00:00', true)).toBe('Thu Dec 3, 10:00')
    expect(formatWhen('2026-12-03T09:00:00', false)).toBe('Thu Dec 3')
    expect(formatWhen(null, true)).toBe('')
  })
})

describe('relativeLabel', () => {
  const now = at('2026-12-03T09:45:00')
  it('says now within a minute either side', () => {
    expect(relativeLabel(at('2026-12-03T09:45:30'), now)).toBe('now')
    expect(relativeLabel(at('2026-12-03T09:44:31'), now)).toBe('now')
  })
  it('counts minutes, then hours, then days, both ways', () => {
    expect(relativeLabel(at('2026-12-03T10:00:00'), now)).toBe('in 15 min')
    expect(relativeLabel(at('2026-12-03T09:30:00'), now)).toBe('15 min ago')
    expect(relativeLabel(at('2026-12-03T07:15:00'), now)).toBe('2h ago')
    expect(relativeLabel(at('2026-12-03T12:00:00'), now)).toBe('in 2h')
    expect(relativeLabel(at('2026-12-06T10:00:00'), now)).toBe('in 3d')
    expect(relativeLabel(at('2026-11-30T09:00:00'), now)).toBe('3d ago')
  })
  it('speaks in days for an untimed target', () => {
    expect(relativeLabel(at('2026-12-03T09:00:00'), now, false)).toBe('today')
    expect(relativeLabel(at('2026-12-04T09:00:00'), now, false)).toBe('tomorrow')
    expect(relativeLabel(at('2026-12-02T09:00:00'), now, false)).toBe('yesterday')
    expect(relativeLabel(at('2026-12-07T09:00:00'), now, false)).toBe('in 4d')
    expect(relativeLabel(at('2026-11-29T09:00:00'), now, false)).toBe('4d ago')
  })
})

describe('notifications', () => {
  const now = at('2026-12-03T09:45:00')
  it('measure from the target start, or the delivery when there is none', () => {
    expect(notificationRelative(notification(), now)).toBe('in 15 min')
    expect(notificationRelative(notification({ sent_at: '2026-12-03T07:45:00' }, { start_at: null }), now)).toBe('2h ago')
    expect(notificationRelative(notification({}, { kind: 'task', start_at: '2026-12-03T09:00:00', timed: false }), now)).toBe('today')
  })
  it('link to the event or task page', () => {
    expect(notificationHref(notification())).toBe('/events/9')
    expect(notificationHref(notification({}, { kind: 'task', id: 4 }))).toBe('/tasks/4')
  })
  it('count unread and cap the badge', () => {
    expect(unreadCount([notification(), notification({ read_at: '2026-12-03T09:50:00' })])).toBe(1)
    expect(badgeLabel(0)).toBe('')
    expect(badgeLabel(3)).toBe('3')
    expect(badgeLabel(12)).toBe('9+')
  })
})
