import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { QueryClient } from '@tanstack/react-query'

import {
  archiveTask,
  createTask,
  getTask,
  getTaskStats,
  listTasks,
  moveTask,
  updateTask,
} from '../api/tasks'
import { invalidateCalendar } from '../api/invalidate'
import { qk } from '../api/keys'
import type { SeriesScope, Task, TaskPatch } from '../api/types'

export function useTasks(params?: Record<string, unknown>) {
  return useQuery({ queryKey: qk.tasks(params), queryFn: () => listTasks(params) })
}

export function useTask(id: number) {
  return useQuery({ queryKey: qk.task(id), queryFn: () => getTask(id) })
}

export function useTaskStats(id: number) {
  return useQuery({ queryKey: qk.taskStats(id), queryFn: () => getTaskStats(id) })
}

/** A new task can land on the calendar (a planned day and time) and in the
 *  ratios, not only in the task lists — so everything the calendar reads refreshes,
 *  or a task made from the week view would not appear until the cache went stale. */
export function afterTaskCreated(queryClient: QueryClient): void {
  invalidateCalendar(queryClient)
}

export function useCreateTask() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: Partial<Task> & { after_id?: number }) => createTask(body),
    onSuccess: () => afterTaskCreated(queryClient),
  })
}

/** A task is drawn on the week and month views (its strip or slot), so renaming,
 *  re-planning or ticking it changes what they show. Refreshing only the task
 *  queries left them stale until the 30 s staleTime passed. invalidateCalendar
 *  already covers the task queries. */
export function useUpdateTask() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ id, body, scope }: { id: number; body: TaskPatch; scope?: SeriesScope }) =>
      updateTask(id, body, scope),
    onSuccess: (_data, { id }) => {
      invalidateCalendar(queryClient)
      queryClient.invalidateQueries({ queryKey: qk.task(id) })
      // Ticking a plan's to-do here completes that session in its plan.
      queryClient.invalidateQueries({ queryKey: ['plans'] })
      queryClient.invalidateQueries({ queryKey: ['plan'] })
    },
  })
}

/** Archiving can remove a task from what the routine and rule pickers show —
 *  the week grid names tasks by id and rule evaluation groups by tag through
 *  events, both of which read stale if those caches are not also dropped. */
export function useArchiveTask() {
  const queryClient = useQueryClient()
  return useMutation({
    // A bare id archives one task; `{id, scope}` reaches further along a series.
    mutationFn: (arg: number | { id: number; scope?: SeriesScope }) =>
      typeof arg === 'number' ? archiveTask(arg) : archiveTask(arg.id, arg.scope),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['tasks'] })
      // Every occurrence's page may have changed with a series scope.
      queryClient.invalidateQueries({ queryKey: ['task'] })
      queryClient.invalidateQueries({ queryKey: ['week'] })
      queryClient.invalidateQueries({ queryKey: ['evaluate'] })
      // Archiving a plan's to-do releases that session in its plan.
      queryClient.invalidateQueries({ queryKey: ['plans'] })
      queryClient.invalidateQueries({ queryKey: ['plan'] })
    },
  })
}

/** A move against a neighbour that no longer exists is a 404 and changes nothing
 *  server-side, so on error the refetch is what corrects the stale UI. */
export function useMoveTask() {
  const queryClient = useQueryClient()
  const refresh = () => queryClient.invalidateQueries({ queryKey: ['tasks'] })
  return useMutation({
    mutationFn: ({ id, body }: { id: number; body: { after_id?: number; before_id?: number } }) =>
      moveTask(id, body),
    onSuccess: refresh,
    onError: refresh,
  })
}
