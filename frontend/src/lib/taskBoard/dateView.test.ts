import { describe, expect, it } from 'vitest'
import { buildTimeline, dateViewModel } from './dateView'
import { mkCtx, mkTask } from './helpers.testutil'

const e = (date: string | null, id: number) => ({ date, task: mkTask({ id }) })
const keys = (items: ReturnType<typeof buildTimeline>) => items.map((i) => i.key)

describe('buildTimeline', () => {
  it('inserts a week divider before each Monday-start week', () => {
    const t = buildTimeline([e('2026-12-02', 1), e('2026-12-03', 2), e('2026-12-08', 3)], '2026-12-01')
    expect(keys(t)).toEqual([
      'month:2026-12',
      'week:2026-11-30',
      'day:2026-12-02',
      'day:2026-12-03',
      'week:2026-12-07',
      'day:2026-12-08',
    ])
    expect(t[0]).toMatchObject({ type: 'month', label: 'December 2026' })
    expect(t[4]).toMatchObject({ type: 'week', label: 'Dec 7 – Dec 13' })
  })

  it('labels a week spanning two months "Nov 30 – Dec 6"', () => {
    const t = buildTimeline([e('2026-12-02', 1)], '2026-12-01')
    expect(t.find((i) => i.type === 'week')?.label).toBe('Nov 30 – Dec 6')
  })

  it('puts the month heading before the first day of the month, mid-week if needed', () => {
    const t = buildTimeline([e('2026-11-30', 1), e('2026-12-01', 2)], '2026-12-01')
    expect(keys(t)).toEqual([
      'month:2026-11',
      'week:2026-11-30',
      'day:2026-11-30',
      'month:2026-12',
      'day:2026-12-01',
    ])
    // month and week starting the same day: month first
    const u = buildTimeline([e('2026-12-31', 1), e('2027-01-04', 2)], '2026-12-01')
    expect(keys(u).slice(-3)).toEqual(['month:2027-01', 'week:2027-01-04', 'day:2027-01-04'])
  })

  it('undated tasks go last with no separators after them', () => {
    const t = buildTimeline([e(null, 9), e('2026-12-02', 1)], '2026-12-01')
    const last = t[t.length - 1]
    expect(last).toMatchObject({ type: 'day', key: 'day:none', date: null, overdue: false })
    expect(t.filter((i) => i.type !== 'day').every((_, idx) => idx < 2)).toBe(true)
    expect(keys(t)).toEqual(['month:2026-12', 'week:2026-11-30', 'day:2026-12-02', 'day:none'])
  })

  it('keeps input order within a day and flags overdue days', () => {
    const t = buildTimeline([e('2026-11-30', 2), e('2026-11-30', 1)], '2026-12-01')
    const day = t.find((i) => i.type === 'day')
    expect(day).toMatchObject({ overdue: true, label: 'Nov 30, Mon' })
    expect(day && day.type === 'day' && day.tasks.map((x) => x.id)).toEqual([2, 1])
  })
})

describe('dateViewModel', () => {
  const done = (id: number, at: string) => mkTask({ id, status: 'done', completed_at: at })

  it('completed status groups by completion date, uncapped', () => {
    const tasks = Array.from({ length: 25 }, (_, i) => done(i + 1, '2026-11-20T10:00:00'))
    const m = dateViewModel([...tasks, mkTask({ id: 99, due_date: '2026-12-05' })], 'completed', mkCtx())
    expect(m.done).toBeNull()
    const days = m.timeline.filter((i) => i.type === 'day')
    expect(days).toHaveLength(1)
    expect(days[0]).toMatchObject({ key: 'day:2026-11-20', overdue: false })
    expect(days[0].type === 'day' && days[0].tasks).toHaveLength(25)
  })

  it('all status caps the done section at 20 and reports capped', () => {
    const tasks = Array.from({ length: 22 }, (_, i) =>
      done(i + 1, `2026-11-${String(i + 1).padStart(2, '0')}T10:00:00`),
    )
    const m = dateViewModel([...tasks, mkTask({ id: 99, due_date: '2026-12-05' })], 'all', mkCtx())
    expect(m.done).toMatchObject({ total: 22, capped: true })
    expect(m.done?.tasks).toHaveLength(20)
    expect(m.done?.tasks[0].id).toBe(22)
    expect(m.timeline.filter((i) => i.type === 'day')).toHaveLength(1)
  })

  it('all status is not capped at 20 or fewer; ongoing has no done section', () => {
    const tasks = [done(1, '2026-11-01T10:00:00'), mkTask({ id: 2, due_date: '2026-12-05' })]
    expect(dateViewModel(tasks, 'all', mkCtx()).done).toMatchObject({ total: 1, capped: false })
    expect(dateViewModel(tasks, 'ongoing', mkCtx()).done).toBeNull()
  })
})
