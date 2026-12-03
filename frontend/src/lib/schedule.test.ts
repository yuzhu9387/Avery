import { describe, expect, it } from 'vitest'

import type { AveryEvent, Task } from '../api/types'
import { scheduleDays, scheduleRange } from './schedule'

const task = (over: Partial<Task> = {}): Task => ({
  id: 7,
  name: 'Fill form',
  tag_ids: [2],
  notes: '',
  status: 'todo',
  due_date: null,
  est_minutes: null,
  priority: 'normal',
  planned_date: null,
  planned_time: null,
  created_at: '2026-11-01T00:00:00',
  completed_at: null,
  updated_at: '2026-11-01T00:00:00',
  sort_order: 0,
  custom_fields: {},
  ...over,
})

const event = (over: Partial<AveryEvent> = {}): AveryEvent => ({
  id: 7,
  title: 'Meeting',
  start_at: '2026-12-02T09:00:00',
  end_at: '2026-12-02T10:00:00',
  tag_ids: [],
  source: 'manual',
  routine_block_id: null,
  external_id: null,
  all_day: false,
  notes: '',
  completed_at: null,
  ...over,
})

const TODAY = '2026-12-02'
const DAYS = scheduleRange(TODAY, 7)

describe('scheduleRange', () => {
  it('lists the days from the start, across a month end', () => {
    expect(scheduleRange('2026-11-29', 4)).toEqual(['2026-11-29', '2026-11-30', '2026-12-01', '2026-12-02'])
  })
})

describe('scheduleDays', () => {
  it('lists only days with something on them, plus today', () => {
    const out = scheduleDays({
      days: DAYS,
      events: [event({ id: 1, start_at: '2026-12-05T08:00:00', end_at: '2026-12-05T09:00:00' })],
      tasks: [],
      today: TODAY,
    })
    expect(out.map((d) => d.day)).toEqual(['2026-12-02', '2026-12-05'])
    expect(out[0].entries).toEqual([])
  })

  it('puts an event already running when the window opens on its first day', () => {
    const out = scheduleDays({
      days: DAYS,
      events: [event({ id: 1, start_at: '2026-12-01T23:00:00', end_at: '2026-12-02T01:00:00' })],
      tasks: [],
      today: TODAY,
    })
    expect(out[0].entries.map((e) => e.item.id)).toEqual([1])
  })

  it('drops events starting after the window', () => {
    const out = scheduleDays({
      days: DAYS,
      events: [event({ id: 1, start_at: '2026-12-20T09:00:00', end_at: '2026-12-20T10:00:00' })],
      tasks: [],
      today: TODAY,
    })
    expect(out.flatMap((d) => d.entries)).toEqual([])
  })

  it('orders a day: all-day first, then by time, events before tasks at the same time', () => {
    const out = scheduleDays({
      days: DAYS,
      events: [
        event({ id: 1, title: 'Late', start_at: '2026-12-03T15:00:00', end_at: '2026-12-03T16:00:00' }),
        event({ id: 2, title: 'Early', start_at: '2026-12-03T09:00:00', end_at: '2026-12-03T10:00:00' }),
      ],
      tasks: [
        task({ id: 3, name: 'Untimed', planned_date: '2026-12-03' }),
        task({ id: 4, name: 'Timed', planned_date: '2026-12-03', planned_time: '09:00:00' }),
      ],
      today: TODAY,
    })
    const day = out.find((d) => d.day === '2026-12-03')!
    expect(day.entries.map((e) => e.item.title)).toEqual(['Untimed', 'Early', 'Timed', 'Late'])
    expect(day.entries.map((e) => e.item.kind)).toEqual(['task', 'event', 'task', 'event'])
  })

  it('shows an overdue task on today, saying which day it was planned for', () => {
    const out = scheduleDays({
      days: DAYS,
      events: [],
      tasks: [task({ id: 5, name: 'Overdue', planned_date: '2026-11-28' })],
      today: TODAY,
    })
    expect(out).toHaveLength(1)
    expect(out[0].day).toBe(TODAY)
    expect(out[0].entries[0]).toMatchObject({ overdueFrom: '2026-11-28', item: { taskId: 5 } })
  })

  it('leaves out unscheduled and archived tasks', () => {
    const out = scheduleDays({
      days: DAYS,
      events: [],
      tasks: [
        task({ id: 5, name: 'No day' }),
        task({ id: 6, name: 'Archived', planned_date: '2026-12-03', status: 'archived' }),
      ],
      today: TODAY,
    })
    expect(out.flatMap((d) => d.entries)).toEqual([])
  })
})
