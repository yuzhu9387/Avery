import { describe, expect, it } from 'vitest'

import type { Plan, PlanItem, PlanPhase } from '../api/types'
import {
  LABEL_COLORS,
  currentPhaseLabel,
  formatDayRange,
  groupByYear,
  groupItems,
  labelColor,
  labelPalette,
  rowActions,
  shiftCount,
  unscheduledCount,
  weekProgress,
  weekdayShort,
} from './plans'

function makeItem(overrides: Partial<PlanItem> & { id: number }): PlanItem {
  const day = overrides.day ?? '2026-12-01'
  return {
    plan_id: 1,
    day,
    start_time: null,
    duration_minutes: null,
    kind: 'session',
    label: '',
    title: `Item ${overrides.id}`,
    detail: '',
    result: '',
    skipped: false,
    sort_order: 0,
    task_id: null,
    event_id: null,
    state: 'planned',
    effective_day: day,
    effective_start: null,
    effective_end: null,
    completed_at: null,
    ...overrides,
  }
}

function makePlan(overrides: Partial<Plan> & { id: number }): Plan {
  return {
    title: `Plan ${overrides.id}`,
    goal: '',
    why: '',
    status: 'active',
    outcome: null,
    start_date: null,
    end_date: null,
    closed_on: null,
    tag_ids: [],
    default_start_time: null,
    default_minutes: null,
    criteria: [],
    phases: [],
    retro: '',
    final: null,
    created_at: '2026-12-01T00:00:00',
    updated_at: '2026-12-01T00:00:00',
    item_count: 0,
    progress: {
      total: 0, done: 0, skipped: 0, due: 0, missed: 0, adherence: 1,
      health: null, check_in_due: false, phases: [], current_phase_id: null,
    },
    ...overrides,
  }
}

const W01: PlanPhase = { id: 'a', name: 'W01', theme: '建立基准', start_date: '2026-12-01', end_date: '2026-12-06' }
const W02: PlanPhase = { id: 'b', name: 'W02', theme: '有氧基础', start_date: '2026-12-07', end_date: '2026-12-13' }

describe('labelColor', () => {
  it('gives the same label the same colour every time', () => {
    expect(labelColor('训练跑')).toBe(labelColor('训练跑'))
  })

  it('draws real labels from the palette', () => {
    expect(LABEL_COLORS).toContain(labelColor('训练跑'))
    expect(LABEL_COLORS).toContain(labelColor('力量'))
  })

  it('keeps an empty label neutral', () => {
    expect(labelColor('')).toBe('var(--pale)')
  })
})

describe('groupItems', () => {
  it('puts items into their phases and the rest into a last group', () => {
    const groups = groupItems(
      [
        makeItem({ id: 1, day: '2026-12-02' }),
        makeItem({ id: 2, day: '2026-12-08' }),
        makeItem({ id: 3, day: '2027-01-20' }),
      ],
      [W02, W01],
    )
    expect(groups.map((g) => g.phase?.id ?? null)).toEqual(['a', 'b', null])
    expect(groups[2].days[0].items.map((i) => i.id)).toEqual([3])
  })

  it('groups by where the item actually is, not its planned day', () => {
    const moved = makeItem({ id: 1, day: '2026-12-05', effective_day: '2026-12-08' })
    const groups = groupItems([moved], [W01, W02])
    expect(groups[0].total).toBe(0)
    expect(groups[1].days.map((d) => d.day)).toEqual(['2026-12-08'])
  })

  it('still shows a phase with no items', () => {
    const groups = groupItems([], [W01])
    expect(groups).toHaveLength(1)
    expect(groups[0].total).toBe(0)
    expect(groups[0].days).toEqual([])
  })

  it('is one group without a heading when the plan has no phases', () => {
    const groups = groupItems([makeItem({ id: 1 }), makeItem({ id: 2, day: '2026-12-03' })], [])
    expect(groups).toHaveLength(1)
    expect(groups[0].phase).toBeNull()
    expect(groups[0].days.map((d) => d.day)).toEqual(['2026-12-01', '2026-12-03'])
  })

  it('orders a day by start time, untimed last, then by sort order and id', () => {
    const groups = groupItems(
      [
        makeItem({ id: 1, sort_order: 0 }),
        makeItem({ id: 2, effective_start: '2026-12-01T18:00:00' }),
        makeItem({ id: 3, effective_start: '2026-12-01T08:00:00' }),
        makeItem({ id: 4, sort_order: -1 }),
      ],
      [],
    )
    expect(groups[0].days[0].items.map((i) => i.id)).toEqual([3, 2, 4, 1])
  })

  it('counts only sessions that are not skipped', () => {
    const groups = groupItems(
      [
        makeItem({ id: 1, state: 'done' }),
        makeItem({ id: 2, state: 'scheduled' }),
        makeItem({ id: 3, kind: 'rest', state: 'rest' }),
        makeItem({ id: 4, state: 'skipped', skipped: true }),
      ],
      [W01],
    )
    expect([groups[0].done, groups[0].total]).toEqual([1, 2])
  })
})

describe('groupByYear', () => {
  it('groups finished plans by the year they closed, newest first', () => {
    const plans = [
      makePlan({ id: 1, status: 'done', outcome: 'achieved', closed_on: '2026-11-15' }),
      makePlan({ id: 2, status: 'done', outcome: 'dropped', closed_on: '2026-03-02' }),
      makePlan({ id: 3, status: 'done', outcome: 'partial', closed_on: '2025-12-30' }),
      makePlan({ id: 4, status: 'active' }),
    ]
    const years = groupByYear(plans)
    expect(years.map((y) => y.year)).toEqual([2026, 2025])
    expect(years[0].plans.map((p) => p.id)).toEqual([1, 2])
    expect([years[0].finished, years[0].dropped]).toEqual([1, 1])
    expect([years[1].finished, years[1].dropped]).toEqual([1, 0])
  })
})

describe('rowActions', () => {
  const at = (state: PlanItem['state'], extra: Partial<PlanItem> = {}) =>
    rowActions(makeItem({ id: 1, state, ...extra }), 'active')

  it('follows the item state', () => {
    expect(at('done', { task_id: 5 })).toEqual(['toggle', 'result', 'edit', 'delete'])
    expect(at('scheduled', { task_id: 5, event_id: 9 })).toEqual(['toggle', 'edit', 'skip', 'delete'])
    expect(at('missed', { task_id: 5, event_id: 9 })).toEqual(['toggle', 'reschedule', 'skip', 'delete'])
    expect(at('missed')).toEqual(['schedule', 'reschedule', 'skip', 'delete'])
    expect(at('planned')).toEqual(['schedule', 'edit', 'skip', 'delete'])
    expect(at('skipped', { skipped: true })).toEqual(['unskip', 'delete'])
    expect(at('rest', { kind: 'rest' })).toEqual(['edit', 'delete'])
  })

  it('leaves only the result on a finished plan', () => {
    expect(rowActions(makeItem({ id: 1, state: 'done' }), 'done')).toEqual(['result'])
    expect(rowActions(makeItem({ id: 1, state: 'missed' }), 'done')).toEqual(['result'])
    expect(rowActions(makeItem({ id: 1, kind: 'rest', state: 'rest' }), 'done')).toEqual([])
  })
})

describe('shiftCount', () => {
  it('counts what a shift from a day would move', () => {
    const items = [
      makeItem({ id: 1, day: '2026-12-02', state: 'done' }),
      makeItem({ id: 2, day: '2026-12-03', state: 'skipped', skipped: true }),
      makeItem({ id: 3, day: '2026-12-04', state: 'missed' }),
      makeItem({ id: 4, day: '2026-12-10', state: 'scheduled' }),
      makeItem({ id: 5, day: '2026-12-11', kind: 'rest', state: 'rest' }),
    ]
    expect(shiftCount(items, '2026-12-05')).toBe(2)
    expect(shiftCount(items, '2026-12-01')).toBe(3)
  })
})

describe('labels', () => {
  it('formats a day range', () => {
    expect(formatDayRange('2026-12-01', '2027-03-28')).toBe('12/1 – 3/28')
    expect(formatDayRange('2026-12-01', null)).toBe('12/1')
    expect(formatDayRange(null, '2027-03-28')).toBe('3/28')
    expect(formatDayRange(null, null)).toBe('')
  })

  it('names the current phase out of all of them', () => {
    const plan = makePlan({
      id: 1,
      phases: [W01, W02],
      progress: { ...makePlan({ id: 0 }).progress, current_phase_id: 'b' },
    })
    expect(currentPhaseLabel(plan)).toBe('W02 of 2')
    expect(currentPhaseLabel(makePlan({ id: 2 }))).toBeNull()
  })
})

describe('unscheduledCount', () => {
  const items = [
    makeItem({ id: 1, day: '2026-12-02' }),
    makeItem({ id: 2, day: '2026-12-03', task_id: 5, event_id: 9, state: 'scheduled' }),
    makeItem({ id: 3, day: '2026-12-04', task_id: 6, state: 'done' }),
    makeItem({ id: 4, day: '2026-12-05', kind: 'rest', state: 'rest' }),
    makeItem({ id: 5, day: '2026-12-08', state: 'skipped', skipped: true }),
    makeItem({ id: 6, day: '2026-12-09' }),
  ]

  it('counts sessions that have no card yet and are not done or skipped', () => {
    expect(unscheduledCount(items, [W01, W02], {}, '2026-12-01')).toBe(2)
  })

  it('narrows to a phase by planned day, or to given items', () => {
    expect(unscheduledCount(items, [W01, W02], { phaseId: 'a' }, '2026-12-01')).toBe(1)
    expect(unscheduledCount(items, [W01, W02], { phaseId: 'b' }, '2026-12-01')).toBe(1)
    expect(unscheduledCount(items, [W01, W02], { itemIds: [6, 2] }, '2026-12-01')).toBe(1)
  })

  it('leaves past sessions out unless they are named, like the server', () => {
    expect(unscheduledCount(items, [W01, W02], {}, '2026-12-05')).toBe(1)
    expect(unscheduledCount(items, [W01, W02], { phaseId: 'a' }, '2026-12-05')).toBe(0)
    expect(unscheduledCount(items, [W01, W02], { itemIds: [1] }, '2026-12-05')).toBe(1)
  })
})

describe('weekProgress', () => {
  it('counts the sessions sitting in the week of the given day', () => {
    const items = [
      makeItem({ id: 1, effective_day: '2026-11-30', state: 'done' }),
      makeItem({ id: 2, effective_day: '2026-12-02', state: 'scheduled' }),
      makeItem({ id: 3, effective_day: '2026-12-06', state: 'planned' }),
      makeItem({ id: 4, effective_day: '2026-12-03', kind: 'rest', state: 'rest' }),
      makeItem({ id: 5, effective_day: '2026-12-04', state: 'skipped', skipped: true }),
      makeItem({ id: 6, effective_day: '2026-12-07', state: 'planned' }),
    ]
    // 2026-12-01 is a Tuesday; its week runs Monday 11/30 to Sunday 12/6.
    expect(weekProgress(items, '2026-12-01')).toEqual({ done: 1, total: 3 })
  })
})

describe('weekdayShort', () => {
  it('names the day of the week', () => {
    expect(weekdayShort('2026-12-01')).toBe('Tue')
    expect(weekdayShort('2026-12-06')).toBe('Sun')
  })
})

describe('labelPalette', () => {
  it('gives each label in a plan its own colour, in order of first appearance', () => {
    const items = [
      makeItem({ id: 1, day: '2026-12-02', effective_day: '2026-12-02', label: '测试跑' }),
      makeItem({ id: 2, label: '训练跑' }),
      makeItem({ id: 3, label: '力量', sort_order: 1 }),
      makeItem({ id: 4, day: '2026-12-04', effective_day: '2026-12-04', label: '训练跑' }),
      makeItem({ id: 5, day: '2026-12-05', effective_day: '2026-12-05', kind: 'rest', label: '休息' }),
    ]
    const palette = labelPalette(items)
    expect(palette.get('训练跑')).toBe(LABEL_COLORS[0])
    expect(palette.get('力量')).toBe(LABEL_COLORS[1])
    expect(palette.get('测试跑')).toBe(LABEL_COLORS[2])
    expect(palette.get('休息')).toBe('var(--pale)')
  })
})
