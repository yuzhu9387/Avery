import { describe, expect, it } from 'vitest'

import type { AveryEvent } from '../api/types'
import type { CalendarItem } from './calendarItems'
import { popoverRows, sourceLabel, whenLine } from './cardPopover'

const item = (over: Partial<CalendarItem> = {}): CalendarItem => ({
  id: 1,
  task_id: null,
  title: 'Team sync',
  start_at: '2026-12-01T13:00:00',
  end_at: '2026-12-01T14:00:00',
  tag_ids: [],
  source: 'manual',
  routine_block_id: null,
  external_id: null,
  all_day: false,
  notes: '',
  completed_at: null,
  kind: 'event',
  taskId: null,
  ...over,
})

describe('whenLine', () => {
  it('timed: shares the meridiem when both ends do', () => {
    expect(whenLine(item())).toBe('Tue, Dec 1, 1:00 – 2:00 PM')
    expect(whenLine(item({ start_at: '2026-12-01T11:30:00', end_at: '2026-12-01T12:15:00' }))).toBe(
      'Tue, Dec 1, 11:30 AM – 12:15 PM',
    )
  })

  it('crossing midnight shows both dates', () => {
    expect(whenLine(item({ start_at: '2026-12-01T23:00:00', end_at: '2026-12-02T01:00:00' }))).toBe(
      'Tue, Dec 1, 11:00 PM – Wed, Dec 2, 1:00 AM',
    )
  })

  it('all-day event and untimed task', () => {
    expect(whenLine(item({ all_day: true, start_at: '2026-12-01T00:00:00', end_at: '2026-12-02T00:00:00' }))).toBe(
      'Tue, Dec 1 · All day',
    )
    expect(
      whenLine(item({ kind: 'task', taskId: 4, all_day: true, start_at: '2026-12-01T00:00:00', end_at: '2026-12-01T00:00:00' })),
    ).toBe('Tue, Dec 1 · No time')
  })
})

describe('sourceLabel', () => {
  it('covers every source', () => {
    const all: AveryEvent['source'][] = ['manual', 'routine', 'agent', 'google', 'lark']
    expect(all.map(sourceLabel)).toEqual(['Manual', 'Routine', 'Agent', 'Google Calendar', 'Lark Calendar'])
  })
})

describe('popoverRows', () => {
  it('hides empty rows', () => {
    expect(popoverRows(item())).toEqual(['source'])
    expect(popoverRows(item({ tag_ids: [2], notes: 'agenda', task_id: 9 }))).toEqual([
      'categories', 'source', 'notes', 'task',
    ])
  })

  it('a task item shows no source and no task row', () => {
    expect(popoverRows(item({ kind: 'task', taskId: 9, task_id: 9, tag_ids: [2], notes: 'x' }))).toEqual([
      'categories', 'notes',
    ])
  })
})
