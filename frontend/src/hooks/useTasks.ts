import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { QueryClient } from '@tanstack/react-query'

import { archiveTask, createTask, getTask, getTaskStats, listTasks, updateTask } from '../api/tasks'
import { invalidateCalendar } from '../api/invalidate'
import { qk } from '../api/keys'
import type { Task } from '../api/types'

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
    mutationFn: (body: Partial<Task>) => createTask(body),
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
    mutationFn: ({ id, body }: { id: number; body: Partial<Task> }) => updateTask(id, body),
    onSuccess: (_data, { id }) => {
      invalidateCalendar(queryClient)
      queryClient.invalidateQueries({ queryKey: qk.task(id) })
    },
  })
}

/** Archiving can remove a task from what the routine and rule pickers show —
 *  the week grid names tasks by id and rule evaluation groups by tag through
 *  events, both of which read stale if those caches are not also dropped. */
export function useArchiveTask() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => archiveTask(id),
    onSuccess: (_data, id) => {
      queryClient.invalidateQueries({ queryKey: ['tasks'] })
      queryClient.invalidateQueries({ queryKey: qk.task(id) })
      queryClient.invalidateQueries({ queryKey: ['week'] })
      queryClient.invalidateQueries({ queryKey: ['evaluate'] })
    },
  })
}
