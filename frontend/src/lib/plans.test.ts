import { describe, expect, it } from 'vitest'

import type { Plan, PlanCheckin, PlanPhase, PlanTask } from '../api/types'
import {
  currentPhase,
  daysLeft,
  planResults,
  applyPlanPatch,
  currentPhaseLabel,
  deleteSummary,
  formatDayRange,
  formatSlot,
  groupByYear,
  groupTasks,
  levelLabel,
  moveItem,
  nextFreeDay,
  slotDraft,
  slotPatch,
  weekProgress,
  weekdayShort,
} from './plans'

function task(id: number, day: string | null, over: Partial<PlanTask> = {}): PlanTask {
  return {
    id,
    plan_id: 1,
    title: `Task ${id}`,
    notes: '',
    day,
    time: null,
    minutes: null,
    state: 'planned',
    start: null,
    end: null,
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
    goals: [],
    criteria: [],
    phases: [],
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

describe('groupTasks', () => {
  const phases = [phase('base', '2026-12-01', '2026-12-06'), phase('build', '2026-12-07', '2026-12-13')]

  it('puts tasks into their phases by day, the rest into later groups', () => {
    const groups = groupTasks(
      [task(1, '2026-12-02'), task(2, '2026-12-08'), task(3, '2026-12-20'), task(4, null)],
      phases,
    )
    expect(groups.map((g) => g.key)).toEqual(['base', 'build', 'other', 'undated'])
    expect(groups[0].days.map((d) => d.day)).toEqual(['2026-12-02'])
    expect(groups[2].phase).toBeNull()
    expect(groups[3].days[0].day).toBeNull()
  })

  it('shows every phase, even an empty one, and one plain group without phases', () => {
    expect(groupTasks([], phases).map((g) => g.key)).toEqual(['base', 'build'])
    const plain = groupTasks([task(1, '2026-12-02')], [])
    expect(plain.map((g) => g.key)).toEqual(['all'])
    expect(plain[0].phase).toBeNull()
    expect(groupTasks([], [])).toEqual([])
  })

  it('orders a day by start, untimed last, then by id', () => {
    const groups = groupTasks(
      [
        task(3, '2026-12-02'),
        task(2, '2026-12-02', { start: '2026-12-02T09:00:00' }),
        task(1, '2026-12-02', { start: '2026-12-02T06:30:00' }),
        task(4, '2026-12-02'),
      ],
      [],
    )
    expect(groups[0].days[0].tasks.map((t) => t.id)).toEqual([1, 2, 3, 4])
  })

  it('counts done out of what is not skipped', () => {
    const groups = groupTasks(
      [
        task(1, '2026-12-02', { state: 'done' }),
        task(2, '2026-12-03', { state: 'skipped' }),
        task(3, '2026-12-04', { state: 'missed' }),
      ],
      phases,
    )
    expect([groups[0].done, groups[0].total]).toEqual([1, 2])
  })
})

describe('nextFreeDay', () => {
  const base = phase('base', '2026-12-01', '2026-12-06')

  it('is the first day of a phase ahead with nothing on it', () => {
    expect(nextFreeDay(base, [], '2026-11-20')).toBe('2026-12-01')
    expect(nextFreeDay(base, [task(1, '2026-12-01'), task(2, '2026-12-02')], '2026-11-20')).toBe('2026-12-03')
  })

  it('starts from today while the phase is under way, and a skipped task frees its day', () => {
    expect(nextFreeDay(base, [task(1, '2026-12-03')], '2026-12-03')).toBe('2026-12-04')
    expect(nextFreeDay(base, [task(1, '2026-12-03', { state: 'skipped' })], '2026-12-03')).toBe('2026-12-03')
  })

  it('falls back to where it started when every day is taken, or the phase is over', () => {
    const full = ['01', '02', '03', '04', '05', '06'].map((d, i) => task(i, `2026-12-${d}`))
    expect(nextFreeDay(base, full, '2026-11-20')).toBe('2026-12-01')
    expect(nextFreeDay(base, [], '2026-12-20')).toBe('2026-12-01')
  })
})

describe('formatSlot', () => {
  it('shows the slot it takes, else its length alone', () => {
    expect(formatSlot(task(1, '2026-12-02', { start: '2026-12-02T06:30:00', end: '2026-12-02T07:26:00' }))).toBe(
      '06:30–07:26',
    )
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
  it('counts the tasks in the week of the given day, skipped left out', () => {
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
  // Planned for 12/5 08:15, then moved on the calendar to 12/3 at 10:00 for 90 minutes.
  const moved = task(1, '2026-12-03', {
    time: '10:00:00',
    minutes: 90,
    start: '2026-12-03T10:00:00',
    end: '2026-12-03T11:30:00',
  })

  it('starts from where the task actually sits', () => {
    expect(slotDraft(moved)).toEqual({ day: '2026-12-03', time: '10:00', minutes: '90' })
  })

  it('sends only what differs from what is shown, so a moved task can go back', () => {
    expect(slotPatch(moved, { day: '2026-12-05', time: '10:00', minutes: '90' })).toEqual({ day: '2026-12-05' })
    expect(slotPatch(moved, { day: '2026-12-03', time: '08:15', minutes: '90' })).toEqual({ time: '08:15:00' })
    expect(slotPatch(moved, { day: '2026-12-03', time: '10:00', minutes: '60' })).toEqual({ minutes: 60 })
    expect(slotPatch(moved, slotDraft(moved))).toEqual({})
  })

  it('takes it off the calendar when the day is emptied, leaving the time to the server', () => {
    expect(slotPatch(moved, { day: '', time: '10:00', minutes: '90' })).toEqual({ day: null })
    expect(slotPatch(moved, { day: '', time: '', minutes: '90' })).toEqual({ day: null })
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

  it('gives new criteria and phases an id and the fields a saved one has', () => {
    const after = applyPlanPatch(plan({}), {
      criteria: [{ text: 'Finish' }],
      phases: [{ name: 'Base', theme: '', start_date: '2026-12-01', end_date: '2026-12-06' }],
    })
    expect(after.criteria[0]).toMatchObject({ text: 'Finish', result: null, actual: '' })
    expect(after.criteria[0].id).toMatch(/^new-/)
    expect(after.phases[0].id).toMatch(/^new-/)
  })
})

describe('deleteSummary', () => {
  it('says what leaves the calendar for an open plan', () => {
    const p = { ...plan({}), tasks: [task(1, '2026-12-05'), task(2, '2026-12-01', { state: 'done' })], checkins: [] }
    expect(deleteSummary(p)).toBe(
      '1 task that has not happened comes off your calendar and to-do list. 1 completed task stays as an ordinary to-do.',
    )
  })

  it('says nothing else changes for a finished plan, whose tasks were settled when it closed', () => {
    const p = {
      ...plan({ status: 'done' }),
      tasks: [task(1, '2026-12-05', { state: 'missed' }), task(2, '2026-12-01', { state: 'done' })],
      checkins: [],
    }
    expect(deleteSummary(p)).toBe('1 completed task stays as an ordinary to-do. Nothing else changes.')
  })
})

describe('planResults', () => {
  const log = (id: number, day: string, note: string, created = `${day}T08:00:00`): PlanCheckin => ({
    id, plan_id: 1, kind: 'log', day, note, decision: null, snapshot: {}, created_at: created,
  })
  const review = (id: number, day: string): PlanCheckin => ({
    id, plan_id: 1, kind: 'review', day, note: 'week', decision: 'continue', snapshot: {}, created_at: `${day}T21:00:00`,
  })

  it('lists only finished tasks, in day order, each with the logs of its day', () => {
    const rows = planResults(
      [
        task(2, '2026-11-21', { state: 'done' }),
        task(1, '2026-11-17', { state: 'done' }),
        task(3, '2026-11-19', { state: 'missed' }),
        task(4, '2026-12-05', { state: 'planned' }),
      ],
      [log(10, '2026-11-17', 'Easy 4 km'), log(11, '2026-11-19', 'Skipped, sick'), review(12, '2026-11-21')],
    )
    expect(rows.map((r) => r.task.id)).toEqual([1, 2])
    expect(rows[0].logs.map((l) => l.note)).toEqual(['Easy 4 km'])
    // A weekly review is not a result.
    expect(rows[1].logs).toEqual([])
  })

  it('keeps several logs of one day oldest first', () => {
    const rows = planResults(
      [task(1, '2026-11-17', { state: 'done' })],
      [log(11, '2026-11-17', 'second', '2026-11-17T20:00:00'), log(10, '2026-11-17', 'first', '2026-11-17T07:50:00')],
    )
    expect(rows[0].logs.map((l) => l.note)).toEqual(['first', 'second'])
  })

  it('counts an undated finished task on the day it was finished', () => {
    const rows = planResults(
      [task(1, null, { state: 'done', completed_at: '2026-11-18T07:40:00' })],
      [log(10, '2026-11-18', 'Ran anyway')],
    )
    expect(rows[0]).toMatchObject({ day: '2026-11-18', logs: [{ note: 'Ran anyway' }] })
  })
})

describe('daysLeft', () => {
  it('counts whole days to the end date, across a year end and a DST change', () => {
    expect(daysLeft('2027-02-07', '2026-12-03')).toBe(66)
    expect(daysLeft('2026-11-02', '2026-10-31')).toBe(2)
  })
  it('is 0 on the last day and null once it has passed or without an end', () => {
    expect(daysLeft('2026-12-03', '2026-12-03')).toBe(0)
    expect(daysLeft('2026-12-02', '2026-12-03')).toBeNull()
    expect(daysLeft(null, '2026-12-03')).toBeNull()
  })
})

describe('currentPhase', () => {
  it('names the current phase with its place in the plan', () => {
    const plan = {
      phases: [phase('a', '2026-11-30', '2026-12-20'), phase('b', '2026-12-21', '2027-01-17')],
      progress: { current_phase_id: 'b' },
    } as unknown as Plan
    expect(currentPhase(plan)).toEqual({ name: 'b', index: 2, count: 2 })
    expect(currentPhase({ ...plan, progress: { current_phase_id: null } } as unknown as Plan)).toBeNull()
  })
})
