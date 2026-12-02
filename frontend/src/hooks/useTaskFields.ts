import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { createTaskField, listTaskFields, updateTaskField } from '../api/taskFields'
import type { TaskFieldCreateBody, TaskFieldUpdateBody } from '../api/taskFields'
import { qk } from '../api/keys'

export function useTaskFields() {
  return useQuery({ queryKey: qk.taskFields, queryFn: listTaskFields })
}

/** A field change can alter how tasks render and which filters/columns in the saved
 *  view settings are valid, so all three caches are refreshed. */
function useRefreshAfterFieldWrite() {
  const queryClient = useQueryClient()
  return () => {
    queryClient.invalidateQueries({ queryKey: qk.taskFields })
    queryClient.invalidateQueries({ queryKey: ['tasks'] })
    queryClient.invalidateQueries({ queryKey: qk.taskViewSettings })
  }
}

export function useCreateTaskField() {
  const refresh = useRefreshAfterFieldWrite()
  return useMutation({
    mutationFn: (body: TaskFieldCreateBody) => createTaskField(body),
    onSuccess: refresh,
  })
}

export function useUpdateTaskField() {
  const refresh = useRefreshAfterFieldWrite()
  return useMutation({
    mutationFn: ({ id, body }: { id: number; body: TaskFieldUpdateBody }) =>
      updateTaskField(id, body),
    onSuccess: refresh,
  })
}
