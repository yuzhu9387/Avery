import type {
  CheckinDecision,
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

export interface TaskInput {
  title: string
  notes?: string
  /** The task's planned date and due date. */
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
  tasks?: TaskInput[]
  status?: 'draft' | 'done'
  outcome?: PlanOutcome | null
  closed_on?: string | null
  retro?: string
}

export type PlanPatch = Partial<Omit<PlanInput, 'tasks' | 'status' | 'outcome' | 'closed_on'>>

/** `day: null` takes the task off the calendar (and clears its time). */
export type TaskPatch = Partial<Omit<TaskInput, 'day'>> & { day?: string | null; skipped?: boolean }

/** A log entry is its note on its day; a weekly review also takes a decision. */
export type CheckinInput =
  | { kind: 'log'; note: string; day?: string }
  | { kind: 'review'; note: string; decision: CheckinDecision; day?: string }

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
  apiSend<{ tasks_archived: number }>('DELETE', `/plans/${id}`)
/** A draft becomes active: from then on a task left undone past its day is missed. */
export const startPlan = (id: number) => apiSend<PlanDetail>('POST', `/plans/${id}/start`)
export const finishPlan = (id: number, body: FinishInput) =>
  apiSend<PlanDetail>('POST', `/plans/${id}/finish`, body)
export const reopenPlan = (id: number) => apiSend<PlanDetail>('POST', `/plans/${id}/reopen`)

export const addPlanTasks = (planId: number, body: TaskInput | TaskInput[]) =>
  apiSend<PlanTask[]>('POST', `/plans/${planId}/tasks`, body)
export const updatePlanTask = (id: number, body: TaskPatch) =>
  apiSend<PlanTask>('PATCH', `/plan-tasks/${id}`, body)
export const deletePlanTask = (id: number) => apiSend<void>('DELETE', `/plan-tasks/${id}`)

export const addCheckin = (planId: number, body: CheckinInput) =>
  apiSend<PlanCheckin>('POST', `/plans/${planId}/checkins`, body)
/** `decision` only on a weekly review. */
export const updateCheckin = (id: number, body: { note?: string; decision?: CheckinDecision; day?: string }) =>
  apiSend<PlanCheckin>('PATCH', `/plan-checkins/${id}`, body)
export const deleteCheckin = (id: number) => apiSend<void>('DELETE', `/plan-checkins/${id}`)
