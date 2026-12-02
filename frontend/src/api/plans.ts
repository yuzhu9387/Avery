import type {
  CheckinDecision,
  DayNote,
  GoalLevel,
  Plan,
  PlanCheckin,
  PlanCriterion,
  PlanDetail,
  PlanOutcome,
  PlanPhase,
  PlanTask,
} from './types'
import { apiGet, apiSend } from './client'

/** List entries on their way to the server: no id means a new one. */
export type GoalInput = { id?: string; text: string; level: GoalLevel }
export type CriterionInput = Partial<Pick<PlanCriterion, 'id' | 'result' | 'actual'>> & {
  text: string
}
export type PhaseInput = Omit<PlanPhase, 'id'> & { id?: string }
export type DayNoteInput = Omit<DayNote, 'id'> & { id?: string }

export interface TaskInput {
  title: string
  notes?: string
  day: string
  /** "HH:MM" or "HH:MM:SS" */
  time?: string | null
  minutes?: number | null
}

export interface PlanInput {
  title: string
  description?: string
  start_date?: string | null
  end_date?: string | null
  tag_ids?: number[]
  goals?: GoalInput[]
  criteria?: CriterionInput[]
  phases?: PhaseInput[]
  day_notes?: DayNoteInput[]
  tasks?: TaskInput[]
  status?: 'draft' | 'done'
  outcome?: PlanOutcome | null
  closed_on?: string | null
  retro?: string
}

export type PlanPatch = Partial<Omit<PlanInput, 'tasks' | 'status' | 'outcome' | 'closed_on'>> & {
  default_start_time?: string | null
  default_minutes?: number | null
}

export type TaskPatch = Partial<TaskInput> & { result?: string; skipped?: boolean }

export interface ScheduleInput {
  task_ids?: number[]
  /** `null`: sessions with no time of their own go to the top of their day. */
  default_start_time?: string | null
  default_minutes?: number
}

export interface FinishInput {
  outcome: PlanOutcome
  criteria: { id: string; result: 'met' | 'missed'; actual: string }[]
  retro: string
  closed_on?: string
}

export const listPlans = () => apiGet<Plan[]>('/plans')
export const getPlan = (id: number) => apiGet<PlanDetail>(`/plans/${id}`)
export const createPlan = (body: PlanInput) => apiSend<Plan>('POST', '/plans', body)
export const updatePlan = (id: number, body: PlanPatch) =>
  apiSend<Plan>('PATCH', `/plans/${id}`, body)
export const deletePlan = (id: number) =>
  apiSend<{ off_calendar: number; tasks_archived: number }>('DELETE', `/plans/${id}`)
export const schedulePlan = (id: number, body: ScheduleInput) =>
  apiSend<PlanDetail>('POST', `/plans/${id}/schedule`, body)
export const finishPlan = (id: number, body: FinishInput) =>
  apiSend<PlanDetail>('POST', `/plans/${id}/finish`, body)
export const reopenPlan = (id: number) => apiSend<PlanDetail>('POST', `/plans/${id}/reopen`)

export const addPlanTasks = (planId: number, body: TaskInput | TaskInput[]) =>
  apiSend<PlanTask[]>('POST', `/plans/${planId}/tasks`, body)
export const updatePlanTask = (id: number, body: TaskPatch) =>
  apiSend<PlanTask>('PATCH', `/plan-tasks/${id}`, body)
export const deletePlanTask = (id: number) => apiSend<void>('DELETE', `/plan-tasks/${id}`)

export const addCheckin = (
  planId: number,
  body: { note: string; decision: CheckinDecision; day?: string },
) => apiSend<PlanCheckin>('POST', `/plans/${planId}/checkins`, body)
export const updateCheckin = (id: number, body: { note?: string; decision?: CheckinDecision }) =>
  apiSend<PlanCheckin>('PATCH', `/plan-checkins/${id}`, body)
export const deleteCheckin = (id: number) => apiSend<void>('DELETE', `/plan-checkins/${id}`)
