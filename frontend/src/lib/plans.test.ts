import { describe, expect, it } from 'vitest'

import type { DayNote, Plan, PlanPhase, PlanTask } from '../api/types'
import {
  applyPlanPatch,
  currentPhaseLabel,
  deleteSummary,
  formatDayRange,
  formatSlot,
  groupByYear,
  groupSessions,
  levelLabel,
  moveItem,
  schedulable,
  slotDraft,
  slotPatch,
  weekProgress,
  weekdayShort,
} from './plans'

function task(id: number, day: string | null, over: Partial<PlanTask> = {}): PlanTask {
  return {
    id,
    plan_id: 1,
    title: `Session ${id}`,
    notes: '',
    day,
    time: null,
    minutes: null,
    result: '',
    event_id: null,
    state: 'planned',
    effective_day: day,
    effective_start: null,
    effective_end: null,
    completed_at: null,
    ...over,
  }
}

const phase = (id: string, start: string, end: string): PlanPhase => ({
  id,
  name: id,
  theme: '',
  start_date: start,
  end_date: end,
})

const note = (id: string, day: string, text = 'Rest day'): DayNote => ({ id, day, text })

function plan(over: Partial<Plan>): Plan {
  return {
    id: 1,
    title: 'p',
    description: '',
    status: 'active',
    outcome: null,
    start_date: null,
    end_date: null,
    closed_on: null,
    tag_ids: [],
    default_start_time: null,
    default_minutes: null,
    goals: [],
    criteria: [],
    phases: [],
    day_notes: [],
    retro: '',
    final: null,
    created_at: '2026-12-01T00:00:00',
    updated_at: '2026-12-01T00:00:00',
    task_count: 0,
    progress: {
      total: 0,
      done: 0,
      skipped: 0,
      due: 0,
      missed: 0,
      adherence: 1,
      health: null,
      check_in_due: false,
      phases: [],
      current_phase_id: null,
    },
    ...over,
  }
}

describe('groupSessions', () => {
  const phases = [phase('base', '2026-12-01', '2026-12-06'), phase('build', '2026-12-07', '2026-12-13')]

  it('puts tasks and notes into their phases by day, the rest into later groups', () => {
    const groups = groupSessions(
      [task(1, '2026-12-02'), task(2, '2026-12-08'), task(3, '2026-12-20'), task(4, null)],
      phases,
      [note('n1', '2026-12-01')],
    )
    expect(groups.map((g) => g.key)).toEqual(['base', 'build', 'other', 'undated'])
    expect(groups[0].days.map((d) => d.day)).toEqual(['2026-12-01', '2026-12-02'])
    expect(groups[0].days[0].notes.map((n) => n.id)).toEqual(['n1'])
    expect(groups[0].days[0].tasks).toEqual([])
    expect(groups[3].days[0].day).toBeNull()
  })

  it('groups by where the task actually is, not its planned day', () => {
    const moved = task(1, '2026-12-02', { effective_day: '2026-12-09' })
    const groups = groupSessions([moved], phases, [])
    expect(groups[0].days).toEqual([])
    expect(groups[1].days[0].tasks.map((t) => t.id)).toEqual([1])
  })

  it('shows every phase, even an empty one, and one plain group without phases', () => {
    expect(groupSessions([], phases, []).map((g) => g.key)).toEqual(['base', 'build'])
    const plain = groupSessions([task(1, '2026-12-02')], [], [])
    expect(plain.map((g) => g.key)).toEqual(['all'])
    expect(plain[0].phase).toBeNull()
  })

  it('orders a day by start, untimed last, then by id', () => {
    const groups = groupSessions(
      [
        task(3, '2026-12-02'),
        task(2, '2026-12-02', { effective_start: '2026-12-02T09:00:00' }),
        task(1, '2026-12-02', { effective_start: '2026-12-02T06:30:00' }),
        task(4, '2026-12-02'),
      ],
      [],
      [],
    )
    expect(groups[0].days[0].tasks.map((t) => t.id)).toEqual([1, 2, 3, 4])
  })

  it('counts done out of what is not skipped', () => {
    const groups = groupSessions(
      [
        task(1, '2026-12-02', { state: 'done' }),
        task(2, '2026-12-03', { state: 'skipped' }),
        task(3, '2026-12-04', { state: 'missed' }),
      ],
      phases,
      [],
    )
    expect([groups[0].done, groups[0].total]).toEqual([1, 2])
  })
})

describe('schedulable', () => {
  it('lists what has no card and is not done or skipped, ticking today and later', () => {
    const rows = schedulable(
      [
        task(1, '2026-12-01'),
        task(2, '2026-12-05'),
        task(3, '2026-12-06', { event_id: 9, state: 'scheduled' }),
        task(4, '2026-12-07', { state: 'done' }),
        task(5, '2026-12-08', { state: 'skipped' }),
        task(6, null),
      ],
      '2026-12-02',
    )
    expect(rows.map((r) => [r.task.id, r.checked])).toEqual([
      [1, false],
      [2, true],
    ])
  })
})

describe('formatSlot', () => {
  it('shows the card or planned slot, else the time or length alone', () => {
    expect(
      formatSlot(task(1, '2026-12-02', { effective_start: '2026-12-02T06:30:00', effective_end: '2026-12-02T07:26:00' })),
    ).toBe('06:30–07:26')
    expect(formatSlot(task(1, '2026-12-02', { time: '06:30:00' }))).toBe('06:30')
    expect(formatSlot(task(1, '2026-12-02', { minutes: 40 }))).toBe('40 min')
    expect(formatSlot(task(1, '2026-12-02'))).toBe('')
  })
})

describe('moveItem', () => {
  it('moves one entry to a new index', () => {
    expect(moveItem(['a', 'b', 'c'], 0, 2)).toEqual(['b', 'c', 'a'])
    expect(moveItem(['a', 'b', 'c'], 2, 0)).toEqual(['c', 'a', 'b'])
    expect(moveItem(['a', 'b', 'c'], 1, 1)).toEqual(['a', 'b', 'c'])
  })
})

describe('levelLabel', () => {
  it('names the level', () => {
    expect(levelLabel(1)).toBe('L1')
    expect(levelLabel(3)).toBe('L3')
  })
})

describe('groupByYear', () => {
  it('groups finished plans by the year they closed, newest first', () => {
    const groups = groupByYear([
      plan({ id: 1, status: 'done', closed_on: '2025-06-01', outcome: 'achieved' }),
      plan({ id: 2, status: 'done', closed_on: '2026-03-01', outcome: 'dropped' }),
      plan({ id: 3, status: 'done', closed_on: '2026-09-01', outcome: 'achieved' }),
      plan({ id: 4, status: 'active' }),
    ])
    expect(groups.map((g) => [g.year, g.plans.map((p) => p.id), g.finished, g.dropped])).toEqual([
      [2026, [3, 2], 1, 1],
      [2025, [1], 1, 0],
    ])
  })
})

describe('weekProgress', () => {
  it('counts the sessions in the week of the given day, skipped left out', () => {
    const tasks = [
      task(1, '2026-11-30', { state: 'done' }),
      task(2, '2026-12-02'),
      task(3, '2026-12-03', { state: 'skipped' }),
      task(4, '2026-12-07'),
    ]
    expect(weekProgress(tasks, '2026-12-02')).toEqual({ done: 1, total: 2 })
  })
})

describe('labels', () => {
  it('formats a day range', () => {
    expect(formatDayRange('2026-12-01', '2027-01-10')).toBe('12/1 – 1/10')
    expect(formatDayRange('2026-12-01', null)).toBe('12/1')
    expect(formatDayRange(null, null)).toBe('')
  })

  it('names the current phase out of all of them', () => {
    const p = plan({
      phases: [phase('W01', '2026-12-01', '2026-12-06'), phase('W02', '2026-12-07', '2026-12-13')],
    })
    p.progress.current_phase_id = 'W02'
    expect(currentPhaseLabel(p)).toBe('W02 of 2')
  })

  it('names the day of the week', () => {
    expect(weekdayShort('2026-12-02')).toBe('Wed')
  })
})

describe('slotPatch', () => {
  const carded = task(1, '2026-12-05', {
    day: '2026-12-05',
    time: '08:15:00',
    minutes: 60,
    event_id: 9,
    state: 'scheduled',
    // The card was dragged to 12/3 at 10:00 for 90 minutes.
    effective_day: '2026-12-03',
    effective_start: '2026-12-03T10:00:00',
    effective_end: '2026-12-03T11:30:00',
  })

  it('starts from where the session actually sits', () => {
    expect(slotDraft(carded)).toEqual({ day: '2026-12-03', time: '10:00', minutes: '90' })
  })

  it('sends only what differs from what is shown — so a dragged card can go back', () => {
    expect(slotPatch(carded, { day: '2026-12-05', time: '10:00', minutes: '90' })).toEqual({ day: '2026-12-05' })
    expect(slotPatch(carded, { day: '2026-12-03', time: '08:15', minutes: '90' })).toEqual({ time: '08:15:00' })
    expect(slotPatch(carded, { day: '2026-12-03', time: '10:00', minutes: '60' })).toEqual({ minutes: 60 })
    expect(slotPatch(carded, slotDraft(carded))).toEqual({})
  })

  it('clears a time or length that is emptied, and never writes a length nobody set', () => {
    const untimed = task(2, '2026-12-05')
    expect(slotDraft(untimed)).toEqual({ day: '2026-12-05', time: '', minutes: '' })
    expect(slotPatch(untimed, { day: '2026-12-05', time: '06:30', minutes: '' })).toEqual({ time: '06:30:00' })
    const timed = task(3, '2026-12-05', { time: '06:30:00', minutes: 40 })
    expect(slotPatch(timed, { day: '2026-12-05', time: '', minutes: '' })).toEqual({ time: null, minutes: null })
  })
})

describe('applyPlanPatch', () => {
  it('folds a patch into the plan so the next edit builds on it', () => {
    const before = plan({ title: 'Old', goals: [{ id: 'a', text: 'A', level: 1 }] })
    const after = applyPlanPatch(before, {
      title: 'New',
      goals: [
        { id: 'a', text: 'A, reworded', level: 2 },
        { text: 'B', level: 3 },
      ],
    })
    expect(after.title).toBe('New')
    expect(after.goals[0]).toEqual({ id: 'a', text: 'A, reworded', level: 2 })
    expect(after.goals[1].text).toBe('B')
    expect(after.goals[1].id).toMatch(/^new-/)
    expect(after.progress).toBe(before.progress)
  })

  it('gives new criteria, phases and notes an id and the fields a saved one has', () => {
    const after = applyPlanPatch(plan({}), {
      criteria: [{ text: 'Finish' }],
      phases: [{ name: 'Base', theme: '', start_date: '2026-12-01', end_date: '2026-12-06' }],
      day_notes: [{ id: '', day: '2026-12-02', text: 'Rest day' }],
    })
    expect(after.criteria[0]).toMatchObject({ text: 'Finish', result: null, actual: '' })
    expect(after.criteria[0].id).toMatch(/^new-/)
    expect(after.phases[0].id).toMatch(/^new-/)
    expect(after.day_notes[0].id).toMatch(/^new-/)
  })
})

describe('deleteSummary', () => {
  it('says what leaves the calendar for an open plan', () => {
    const p = { ...plan({}), tasks: [task(1, '2026-12-05'), task(2, '2026-12-01', { state: 'done' })], checkins: [] }
    expect(deleteSummary(p)).toBe(
      '1 session that has not happened comes off your calendar and to-do list. 1 completed session stays as an ordinary to-do.',
    )
  })

  it('says nothing else changes for a finished plan, whose sessions were settled when it closed', () => {
    const p = {
      ...plan({ status: 'done' }),
      tasks: [task(1, '2026-12-05', { state: 'missed' }), task(2, '2026-12-01', { state: 'done' })],
      checkins: [],
    }
    expect(deleteSummary(p)).toBe('1 completed session stays as an ordinary to-do. Nothing else changes.')
  })
})
