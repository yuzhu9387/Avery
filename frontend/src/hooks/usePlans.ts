import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { QueryClient } from '@tanstack/react-query'

import {
  addCheckin,
  addPlanItems,
  createPlan,
  deleteCheckin,
  deletePlan,
  deletePlanItem,
  finishPlan,
  getPlan,
  listPlans,
  reopenPlan,
  schedulePlan,
  shiftPlan,
  updateCheckin,
  updatePlan,
  updatePlanItem,
} from '../api/plans'
import type {
  FinishInput,
  ItemInput,
  ItemPatch,
  PlanInput,
  PlanPatch,
  ScheduleInput,
} from '../api/plans'
import type { CheckinDecision } from '../api/types'
import { invalidateCalendar } from '../api/invalidate'
import { qk } from '../api/keys'

interface PlanPatchArgs { id: number; body: PlanPatch }
interface ScheduleArgs { id: number; body: ScheduleInput }
interface ShiftArgs { id: number; body: { days: number; from_day?: string } }
interface FinishArgs { id: number; body: FinishInput }
interface ItemPatchArgs { id: number; body: ItemPatch }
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
export const useUpdatePlan = () =>
  usePlanWrite(({ id, body }: PlanPatchArgs) => updatePlan(id, body))
export const useDeletePlan = () => useCalendarWrite((id: number) => deletePlan(id))
export const useSchedulePlan = () =>
  useCalendarWrite(({ id, body }: ScheduleArgs) => schedulePlan(id, body))
export const useShiftPlan = () => useCalendarWrite(({ id, body }: ShiftArgs) => shiftPlan(id, body))
export const useFinishPlan = () =>
  useCalendarWrite(({ id, body }: FinishArgs) => finishPlan(id, body))
export const useReopenPlan = () => useCalendarWrite((id: number) => reopenPlan(id))

export const useAddPlanItems = () =>
  usePlanWrite(({ planId, body }: { planId: number; body: ItemInput | ItemInput[] }) =>
    addPlanItems(planId, body),
  )
export const useUpdatePlanItem = () =>
  useCalendarWrite(({ id, body }: ItemPatchArgs) => updatePlanItem(id, body))
export const useDeletePlanItem = () => useCalendarWrite((id: number) => deletePlanItem(id))

export const useAddCheckin = () =>
  usePlanWrite(({ planId, body }: CheckinInputArgs) => addCheckin(planId, body))
export const useUpdateCheckin = () =>
  usePlanWrite(({ id, body }: { id: number; body: Parameters<typeof updateCheckin>[1] }) =>
    updateCheckin(id, body),
  )
export const useDeleteCheckin = () => usePlanWrite((id: number) => deleteCheckin(id))
