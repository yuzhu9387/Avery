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
import type { CheckinDecision, PlanDetail } from '../api/types'
import { invalidateCalendar } from '../api/invalidate'
import { qk } from '../api/keys'
import { applyPlanPatch } from '../lib/plans'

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
const PLAN_PATCH = ['plan-patch'] as const

/** Every in-place edit on the plan page saves through this.
 *
 *  - Edits run one at a time, in order (`scope`): each sends a whole list, so two
 *    in flight at once could land out of order and undo each other.
 *  - The patch goes into the cached plan before the request goes out, so the next
 *    edit — often a click right after a blur saved the last one — is computed
 *    from it (see `latest` on the plan page), not from props that have not
 *    re-rendered yet. A failure puts the cache back.
 *  - The plan is refetched once the queue is empty, so a refetch between two
 *    queued edits cannot briefly undo the second. A new category retags the
 *    plan's tasks and cards, so it settles like a calendar write. */
export function useUpdatePlan() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationKey: PLAN_PATCH,
    scope: { id: 'plan-patch' },
    mutationFn: ({ id, body }: PlanPatchArgs) => updatePlan(id, body),
    onMutate: async ({ id, body }: PlanPatchArgs) => {
      const previous = queryClient.getQueryData<PlanDetail>(qk.plan(id))
      if (previous) queryClient.setQueryData(qk.plan(id), applyPlanPatch(previous, body))
      await queryClient.cancelQueries({ queryKey: qk.plan(id) })
      return { previous }
    },
    onError: (_error, { id }, context) => {
      if (context?.previous) queryClient.setQueryData(qk.plan(id), context.previous)
    },
    onSettled: () => {
      // This mutation still counts as running here.
      if (queryClient.isMutating({ mutationKey: PLAN_PATCH }) <= 1) invalidateCalendar(queryClient)
    },
  })
}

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
