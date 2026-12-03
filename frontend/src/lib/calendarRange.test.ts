import { describe, expect, it } from 'vitest'

import type { AveryEvent, Task } from '../api/types'
import {
  dayLink,
  defaultCreateSlot,
  mergeWeekPayloads,
  parseSpan,
  rangeTitle,
  startShowing,
  stepStart,
  syncWindow,
  todayStart,
  visibleDays,
  visibleStart,
  weeksCovering,
} from './calendarRange'
import { formatDate } from './datetime'

const d = (iso: string) => {
  const [y, m, day] = iso.split('-').map(Number)
  return new Date(y, m - 1, day)
}
const keys = (dates: Date[]) => dates.map(formatDate)
// Wednesday.
const today = new Date(2026, 11, 2, 14, 10)

describe('parseSpan', () => {
  it('accepts the three grid spans only', () => {
    expect(parseSpan('1')).toBe(1)
    expect(parseSpan('3')).toBe(3)
    expect(parseSpan('7')).toBe(7)
    expect(parseSpan('2')).toBeNull()
    expect(parseSpan('month')).toBeNull()
    expect(parseSpan(null)).toBeNull()
  })
})

describe('visibleStart', () => {
  it('week view snaps to Monday, preferring ?week', () => {
    expect(formatDate(visibleStart(7, { date: null, week: null, today }))).toBe('2026-11-30')
    expect(formatDate(visibleStart(7, { date: '2026-12-10', week: null, today }))).toBe('2026-12-07')
    expect(formatDate(visibleStart(7, { date: '2026-12-10', week: '2026-11-23', today }))).toBe(
      '2026-11-23',
    )
  })

  it('3-day view starts on ?date when there is one', () => {
    expect(formatDate(visibleStart(3, { date: '2026-12-10', week: '2026-11-23', today }))).toBe(
      '2026-12-10',
    )
  })

  it('3-day view from a bare ?week starts today when today is in that week', () => {
    expect(formatDate(visibleStart(3, { date: null, week: '2026-11-30', today }))).toBe('2026-12-02')
  })

  it('3-day view from a bare ?week of another week starts on its Monday', () => {
    expect(formatDate(visibleStart(3, { date: null, week: '2026-11-23', today }))).toBe('2026-11-23')
  })

  it('day and 3-day views default to today, at midnight', () => {
    const start = visibleStart(1, { date: null, week: null, today })
    expect(formatDate(start)).toBe('2026-12-02')
    expect(start.getHours()).toBe(0)
  })

  it('ignores unparseable params instead of producing an Invalid Date', () => {
    expect(formatDate(visibleStart(3, { date: 'garbage', week: 'nope', today }))).toBe('2026-12-02')
    expect(formatDate(visibleStart(7, { date: null, week: 'garbage', today }))).toBe('2026-11-30')
  })
})

describe('visibleDays / stepStart / todayStart', () => {
  it('lists span consecutive days', () => {
    expect(keys(visibleDays(d('2026-11-29'), 3))).toEqual(['2026-11-29', '2026-11-30', '2026-12-01'])
    expect(visibleDays(d('2026-11-30'), 7)).toHaveLength(7)
    expect(keys(visibleDays(d('2026-12-02'), 1))).toEqual(['2026-12-02'])
  })

  it('steps by the span; the week view steps whole weeks', () => {
    expect(formatDate(stepStart(d('2026-11-28'), 3, 1))).toBe('2026-12-01')
    expect(formatDate(stepStart(d('2026-11-28'), 3, -1))).toBe('2026-11-25')
    expect(formatDate(stepStart(d('2026-12-02'), 1, 1))).toBe('2026-12-03')
    expect(formatDate(stepStart(d('2026-12-02'), 7, 1))).toBe('2026-12-07')
  })

  it('Today starts the 3-day view on today and the week view on this Monday', () => {
    expect(formatDate(todayStart(3, today))).toBe('2026-12-02')
    expect(formatDate(todayStart(7, today))).toBe('2026-11-30')
  })
})

describe('weeksCovering', () => {
  it('names every week a range touches, once, in order', () => {
    expect(keys(weeksCovering(d('2026-11-28'), 3))).toEqual(['2026-11-23', '2026-11-30'])
    expect(keys(weeksCovering(d('2026-12-01'), 3))).toEqual(['2026-11-30'])
    expect(keys(weeksCovering(d('2026-11-30'), 7))).toEqual(['2026-11-30'])
  })
})

describe('startShowing', () => {
  it('keeps the start when the day is already on screen', () => {
    expect(startShowing(d('2026-12-03'), d('2026-12-02'), 3)).toBeNull()
    expect(startShowing(d('2026-12-06'), d('2026-11-30'), 7)).toBeNull()
  })

  it('moves a day or 3-day view to start on that day', () => {
    expect(formatDate(startShowing(d('2026-12-04'), d('2026-11-30'), 3)!)).toBe('2026-12-04')
    expect(formatDate(startShowing(d('2026-12-04'), d('2026-12-02'), 1)!)).toBe('2026-12-04')
  })

  it('moves the week view to that day’s Monday', () => {
    expect(formatDate(startShowing(d('2026-12-10'), d('2026-11-30'), 7)!)).toBe('2026-12-07')
  })
})

describe('rangeTitle', () => {
  it('names one month', () => {
    expect(rangeTitle(d('2026-12-02'), 3)).toBe('Dec 2026')
    expect(rangeTitle(d('2026-12-02'), 1)).toBe('Dec 2026')
  })

  it('names both months when the range crosses one', () => {
    expect(rangeTitle(d('2026-11-29'), 3)).toBe('Nov – Dec 2026')
    expect(rangeTitle(d('2026-11-30'), 7)).toBe('Nov – Dec 2026')
  })

  it('names both years when the range crosses New Year', () => {
    expect(rangeTitle(d('2026-12-31'), 3)).toBe('Dec 2026 – Jan 2027')
  })
})

describe('defaultCreateSlot', () => {
  const days = visibleDays(d('2026-12-02'), 3)

  it('today on screen: the next whole hour', () => {
    const slot = defaultCreateSlot(days, new Date(2026, 11, 2, 14, 10))
    expect(formatDate(slot.day)).toBe('2026-12-02')
    expect(slot.minutes).toBe(15 * 60)
  })

  it('never later than 23:00', () => {
    expect(defaultCreateSlot(days, new Date(2026, 11, 2, 22, 40)).minutes).toBe(23 * 60)
    expect(defaultCreateSlot(days, new Date(2026, 11, 2, 23, 30)).minutes).toBe(23 * 60)
  })

  it('today not on screen: 9:00 on the first day', () => {
    const slot = defaultCreateSlot(visibleDays(d('2026-12-07'), 3), new Date(2026, 11, 2, 14, 10))
    expect(formatDate(slot.day)).toBe('2026-12-07')
    expect(slot.minutes).toBe(9 * 60)
  })
})

describe('dayLink', () => {
  it('names the week and the day', () => {
    expect(dayLink(d('2026-12-04'))).toBe('/?week=2026-11-30&date=2026-12-04')
  })
})

describe('mergeWeekPayloads', () => {
  const ev = (id: number) => ({ id, title: `e${id}` }) as unknown as AveryEvent
  const task = (id: number) => ({ id, name: `t${id}` }) as unknown as Task

  it('joins two weeks and keeps an item both weeks carry once', () => {
    // An event crossing Sunday midnight comes back in both weeks' payloads.
    const merged = mergeWeekPayloads([
      { events: [ev(1), ev(2)], tasks: [task(10)] },
      { events: [ev(2), ev(3)], tasks: [task(10), task(11)] },
    ])
    expect(merged.events.map((e) => e.id)).toEqual([1, 2, 3])
    expect(merged.tasks.map((t) => t.id)).toEqual([10, 11])
  })

  it('passes a single week through', () => {
    const merged = mergeWeekPayloads([{ events: [ev(1)], tasks: [] }])
    expect(merged.events).toHaveLength(1)
    expect(merged.tasks).toEqual([])
  })
})

describe('syncWindow', () => {
  const d = (s: string) => new Date(`${s}T00:00:00`)
  it('covers the whole week of a day view, so stepping inside it keeps the window', () => {
    const tue = syncWindow(d('2026-12-01'), 1)
    expect(tue).toEqual({ start: '2026-11-30T00:00:00', end: '2026-12-07T00:00:00' })
    expect(syncWindow(d('2026-12-04'), 1)).toEqual(tue)
    expect(syncWindow(d('2026-12-02'), 3)).toEqual(tue)
  })
  it('spans both weeks when a 3-day view straddles a Sunday', () => {
    expect(syncWindow(d('2026-12-05'), 3)).toEqual({ start: '2026-11-30T00:00:00', end: '2026-12-14T00:00:00' })
  })
  it('is the week itself for the week view', () => {
    expect(syncWindow(d('2026-11-30'), 7)).toEqual({ start: '2026-11-30T00:00:00', end: '2026-12-07T00:00:00' })
  })
})
