import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { QueryClient } from '@tanstack/react-query'

import {
  addCheckin,
  addPlanTasks,
  createPlan,
  deleteCheckin,
  deletePlan,
  deletePlanTask,
  finishPlan,
  getPlan,
  listPlans,
  reopenPlan,
  schedulePlan,
  updateCheckin,
  updatePlan,
  updatePlanTask,
} from '../api/plans'
import type {
  FinishInput,
  PlanInput,
  PlanPatch,
  ScheduleInput,
  TaskInput,
  TaskPatch,
} from '../api/plans'
import type { CheckinDecision } from '../api/types'
import { invalidateCalendar } from '../api/invalidate'
import { qk } from '../api/keys'

interface PlanPatchArgs { id: number; body: PlanPatch }
interface ScheduleArgs { id: number; body: ScheduleInput }
interface FinishArgs { id: number; body: FinishInput }
interface TaskPatchArgs { id: number; body: TaskPatch }
interface CheckinInputArgs {
  planId: number
  body: { note: string; decision: CheckinDecision; day?: string }
}

export function usePlans() {
  return useQuery({ queryKey: qk.plans, queryFn: listPlans })
}

export function usePlan(id: number) {
  return useQuery({ queryKey: qk.plan(id), queryFn: () => getPlan(id) })
}

function invalidatePlans(queryClient: QueryClient) {
  queryClient.invalidateQueries({ queryKey: ['plans'] })
  queryClient.invalidateQueries({ queryKey: ['plan'] })
}

/** A write that only changes the plan itself. */
function usePlanWrite<A, R>(fn: (args: A) => Promise<R>) {
  const queryClient = useQueryClient()
  return useMutation({ mutationFn: fn, onSettled: () => invalidatePlans(queryClient) })
}

/** A write that can also create, move or remove calendar cards and to-dos.
 *  `invalidateCalendar` already drops the plan queries too. */
function useCalendarWrite<A, R>(fn: (args: A) => Promise<R>) {
  const queryClient = useQueryClient()
  return useMutation({ mutationFn: fn, onSettled: () => invalidateCalendar(queryClient) })
}

export const useCreatePlan = () => usePlanWrite((body: PlanInput) => createPlan(body))
// A new category retags the plan's open tasks and cards, so this is a calendar write.
export const useUpdatePlan = () =>
  useCalendarWrite(({ id, body }: PlanPatchArgs) => updatePlan(id, body))
export const useDeletePlan = () => useCalendarWrite((id: number) => deletePlan(id))
export const useSchedulePlan = () =>
  useCalendarWrite(({ id, body }: ScheduleArgs) => schedulePlan(id, body))
export const useFinishPlan = () =>
  useCalendarWrite(({ id, body }: FinishArgs) => finishPlan(id, body))
export const useReopenPlan = () => useCalendarWrite((id: number) => reopenPlan(id))

// Sessions are tasks, so adding one changes the Tasks page too.
export const useAddPlanTasks = () =>
  useCalendarWrite(({ planId, body }: { planId: number; body: TaskInput | TaskInput[] }) =>
    addPlanTasks(planId, body),
  )
export const useUpdatePlanTask = () =>
  useCalendarWrite(({ id, body }: TaskPatchArgs) => updatePlanTask(id, body))
export const useDeletePlanTask = () => useCalendarWrite((id: number) => deletePlanTask(id))

export const useAddCheckin = () =>
  usePlanWrite(({ planId, body }: CheckinInputArgs) => addCheckin(planId, body))
export const useUpdateCheckin = () =>
  usePlanWrite(({ id, body }: { id: number; body: Parameters<typeof updateCheckin>[1] }) =>
    updateCheckin(id, body),
  )
export const useDeleteCheckin = () => usePlanWrite((id: number) => deleteCheckin(id))
