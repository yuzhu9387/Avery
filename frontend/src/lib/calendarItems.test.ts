import { describe, expect, it } from 'vitest'

import type { AveryEvent, Task } from '../api/types'
import { eventItem, gridTasks, monthTasksByDay, stripTasksByDay, taskItem } from './calendarItems'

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
  task_id: null,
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

const WEEK = ['2026-11-30', '2026-12-01', '2026-12-02', '2026-12-03', '2026-12-04', '2026-12-05', '2026-12-06']
const TODAY = '2026-12-02'

describe('taskItem', () => {
  it('returns null without a time', () => {
    expect(taskItem(task({ planned_date: '2026-12-03' }))).toBeNull()
    expect(taskItem(task())).toBeNull()
  })

  it('spans est_minutes, defaulting to 30', () => {
    const a = taskItem(task({ planned_date: '2026-12-03', planned_time: '23:45:00' }))!
    expect([a.start_at, a.end_at]).toEqual(['2026-12-03T23:45:00', '2026-12-04T00:15:00'])
    const b = taskItem(task({ planned_date: '2026-12-03', planned_time: '09:00:00', est_minutes: 90 }))!
    expect(b.end_at).toBe('2026-12-03T10:30:00')
    expect(b).toMatchObject({ kind: 'task', taskId: 7, title: 'Fill form', tag_ids: [2], all_day: false })
  })

  it('id is negative and never collides with an event id', () => {
    const t = taskItem(task({ planned_date: '2026-12-03', planned_time: '09:00:00' }))!
    expect(t.id).toBe(-7)
    expect(eventItem(event()).id).toBe(7)
    expect(eventItem(event())).toMatchObject({ kind: 'event', taskId: null })
  })

  it('reads done from the task status', () => {
    const t = taskItem(task({ planned_date: '2026-12-03', planned_time: '09:00:00', status: 'done', completed_at: '2026-12-03T09:20:00' }))!
    expect(t.completed_at).toBe('2026-12-03T09:20:00')
  })
})

describe('stripTasksByDay', () => {
  it('puts untimed tasks on their day', () => {
    const strip = stripTasksByDay([task({ planned_date: '2026-12-04' })], WEEK, TODAY)
    expect(strip.get('2026-12-04')).toEqual([{ task: expect.objectContaining({ id: 7 }), overdueFrom: null }])
  })

  it('moves overdue tasks to today with overdueFrom, timed or not', () => {
    const late = task({ id: 1, name: 'b late', planned_date: '2026-11-30', planned_time: '09:00:00' })
    const today = task({ id: 2, name: 'a today', planned_date: TODAY })
    const strip = stripTasksByDay([today, late], WEEK, TODAY)
    expect(strip.get(TODAY)!.map((e) => [e.task.id, e.overdueFrom])).toEqual([
      [1, '2026-11-30'],
      [2, null],
    ])
    expect(strip.get('2026-11-30')).toBeUndefined()
  })

  it('shows a late-finished task on its completion day', () => {
    const done = task({ planned_date: '2026-11-25', status: 'done', completed_at: '2026-12-01T18:00:00' })
    expect(stripTasksByDay([done], WEEK, TODAY).get('2026-12-01')).toHaveLength(1)
  })

  it('leaves done-on-time tasks on their planned day', () => {
    const done = task({ planned_date: '2026-12-01', status: 'done', completed_at: '2026-12-01T08:00:00' })
    expect(stripTasksByDay([done], WEEK, TODAY).get('2026-12-01')).toHaveLength(1)
  })

  it('keeps timed tasks out of the strip unless overdue or finished late', () => {
    const timed = task({ planned_date: '2026-12-03', planned_time: '09:00:00' })
    expect(stripTasksByDay([timed], WEEK, TODAY).size).toBe(0)
  })
})

describe('gridTasks', () => {
  it('draws only timed tasks that are neither overdue nor finished late', () => {
    const onTime = task({ id: 1, planned_date: '2026-12-03', planned_time: '09:00:00' })
    const overdue = task({ id: 2, planned_date: '2026-11-30', planned_time: '09:00:00' })
    const lateDone = task({ id: 3, planned_date: '2026-11-30', planned_time: '09:00:00', status: 'done', completed_at: '2026-12-01T10:00:00' })
    const untimed = task({ id: 4, planned_date: '2026-12-03' })
    expect(gridTasks([onTime, overdue, lateDone, untimed], TODAY).map((t) => t.id)).toEqual([1])
  })
})

describe('missed repeating tasks', () => {
  // A daily series (rule 9) with occurrences on every day of the week; ids are 100 + day.
  const occ = (day: string, over: Partial<Task> = {}) =>
    task({
      id: 100 + Number(day.slice(8, 10)),
      name: 'Water',
      planned_date: day,
      repeat_rule_id: 9,
      repeat_index_date: day,
      ...over,
    })

  it("shows today's occurrence on today with the missed count", () => {
    const tasks = [occ('2026-11-30'), occ('2026-12-01'), occ(TODAY), occ('2026-12-03')]
    const strip = stripTasksByDay(tasks, WEEK, TODAY)
    expect(strip.get(TODAY)!.map((e) => [e.task.id, e.overdueFrom, e.missed])).toEqual([[102, null, 2]])
  })

  it('older missed occurrences stay on their own days', () => {
    const tasks = [occ('2026-11-30'), occ('2026-12-01'), occ(TODAY)]
    const strip = stripTasksByDay(tasks, WEEK, TODAY)
    expect(strip.get('2026-11-30')!.map((e) => [e.task.id, e.missed ?? 0])).toEqual([[130, 0]])
    expect(strip.get('2026-12-01')!.map((e) => e.task.id)).toEqual([101])
  })

  it('the latest missed represents a series without one today', () => {
    const tasks = [occ('2026-11-30'), occ('2026-12-01', { status: 'done', completed_at: '2026-12-01T09:00:00' }), occ('2026-11-29')]
    const strip = stripTasksByDay(tasks, WEEK, TODAY)
    expect(strip.get(TODAY)!.map((e) => [e.task.id, e.overdueFrom, e.missed])).toEqual([[130, '2026-11-30', 2]])
    expect(strip.get('2026-11-30')).toBeUndefined()
    // Done on its day: greyed there, not missed.
    expect(strip.get('2026-12-01')!.map((e) => e.task.id)).toEqual([101])
  })

  it('counts one entry per series', () => {
    const other = (day: string) => occ(day, { id: 200 + Number(day.slice(8, 10)), name: 'Stretch', repeat_rule_id: 10 })
    const tasks = [occ('2026-12-01'), occ(TODAY), other('2026-11-30'), other('2026-12-01')]
    const today = stripTasksByDay(tasks, WEEK, TODAY).get(TODAY)!
    expect(today.map((e) => [e.task.name, e.missed])).toEqual([
      ['Stretch', 2],
      ['Water', 1],
    ])
  })

  it('a timed representative leaves the grid; missed timed ones stay on theirs', () => {
    const tasks = [
      occ('2026-11-30', { planned_time: '08:00:00' }),
      occ('2026-12-01', { planned_time: '08:00:00' }),
      occ(TODAY, { planned_time: '08:00:00' }),
      occ('2026-12-03', { planned_time: '08:00:00' }),
    ]
    expect(gridTasks(tasks, TODAY).map((t) => t.id).sort()).toEqual([101, 103, 130])
    expect(stripTasksByDay(tasks, WEEK, TODAY).get(TODAY)!.map((e) => [e.task.id, e.missed])).toEqual([[102, 2]])
  })

  it('a series with nothing missed is placed as usual', () => {
    const tasks = [occ(TODAY), occ('2026-12-03', { planned_time: '09:00:00' })]
    expect(stripTasksByDay(tasks, WEEK, TODAY).get(TODAY)!.map((e) => [e.task.id, e.missed ?? 0])).toEqual([[102, 0]])
    expect(gridTasks(tasks, TODAY).map((t) => t.id)).toEqual([103])
  })

  it('a one-off overdue task still moves to today', () => {
    const once = task({ id: 1, name: 'Once', planned_date: '2026-11-30' })
    const strip = stripTasksByDay([once, occ('2026-12-01')], WEEK, TODAY)
    expect(strip.get(TODAY)!.map((e) => [e.task.id, e.overdueFrom])).toEqual([
      [1, '2026-11-30'],
      [101, '2026-12-01'],
    ])
  })
})

describe('monthTasksByDay', () => {
  it('puts timed and untimed tasks on their day, overdue on today, as task items', () => {
    const timed = task({ id: 1, name: 'timed', planned_date: '2026-12-03', planned_time: '09:00:00' })
    const untimed = task({ id: 2, name: 'untimed', planned_date: '2026-12-04' })
    const late = task({ id: 3, name: 'late', planned_date: '2026-11-20' })
    const byDay = monthTasksByDay([timed, untimed, late], WEEK, TODAY)
    expect(byDay.get('2026-12-03')!.map((i) => [i.id, i.kind, i.all_day])).toEqual([[-1, 'task', false]])
    expect(byDay.get('2026-12-04')!.map((i) => [i.id, i.all_day])).toEqual([[-2, true]])
    expect(byDay.get(TODAY)!.map((i) => i.taskId)).toEqual([3])
  })
})

describe('missed plan sessions', () => {
  // Sessions of plan 3; ids are 300 + day. Each is a one-off task, but a plan's
  // missed sessions stay on their own days like a repeating series' do.
  const run = (day: string, over: Partial<Task> = {}) =>
    task({ id: 300 + Number(day.slice(8, 10)), name: `Run ${day.slice(8, 10)}`, planned_date: day, plan_id: 3, ...over })

  it("shows today's session on today with how many were missed; the rest stay put", () => {
    const tasks = [run('2026-11-30'), run('2026-12-01'), run(TODAY), run('2026-12-04')]
    const strip = stripTasksByDay(tasks, WEEK, TODAY)
    expect(strip.get(TODAY)!.map((e) => [e.task.id, e.overdueFrom, e.missed])).toEqual([[302, null, 2]])
    expect(strip.get('2026-11-30')!.map((e) => e.task.id)).toEqual([330])
    expect(strip.get('2026-12-01')!.map((e) => e.task.id)).toEqual([301])
  })

  it('the latest missed session stands for a plan with none today', () => {
    const tasks = [run('2026-11-30'), run('2026-12-01')]
    const strip = stripTasksByDay(tasks, WEEK, TODAY)
    expect(strip.get(TODAY)!.map((e) => [e.task.id, e.overdueFrom, e.missed])).toEqual([[301, '2026-12-01', 2]])
    expect(strip.get('2026-11-30')!.map((e) => e.task.id)).toEqual([330])
  })

  it('missed timed sessions stay on their own days on the grid', () => {
    const tasks = [run('2026-12-01', { planned_time: '06:30:00' }), run(TODAY, { planned_time: '06:30:00' })]
    expect(gridTasks(tasks, TODAY).map((t) => t.id)).toEqual([301])
  })
})
