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
