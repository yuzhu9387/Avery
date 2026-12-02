import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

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
import type { Task, TaskPatch } from '../api/types'

export function useTasks(params?: Record<string, unknown>) {
  return useQuery({ queryKey: qk.tasks(params), queryFn: () => listTasks(params) })
}

export function useTask(id: number) {
  return useQuery({ queryKey: qk.task(id), queryFn: () => getTask(id) })
}

export function useTaskStats(id: number) {
  return useQuery({ queryKey: qk.taskStats(id), queryFn: () => getTaskStats(id) })
}

export function useCreateTask() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: Partial<Task> & { after_id?: number }) => createTask(body),
    // A new task can change what the Scheduled/Floating split looks like.
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['tasks'] }),
  })
}

/** A task card reads its title, notes and completion from its task, so renaming a
 *  task, editing its notes or ticking it done changes what the week grid, month and
 *  event views show. Refreshing only the task queries left those cards stale until
 *  the 30 s staleTime passed. invalidateCalendar already covers the task queries. */
export function useUpdateTask() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ id, body }: { id: number; body: TaskPatch }) => updateTask(id, body),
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
    mutationFn: (id: number) => archiveTask(id),
    onSuccess: (_data, id) => {
      queryClient.invalidateQueries({ queryKey: ['tasks'] })
      queryClient.invalidateQueries({ queryKey: qk.task(id) })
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
