import { useMutation, useQueryClient } from '@tanstack/react-query'

import { invalidateCalendar } from '../api/invalidate'
import { qk } from '../api/keys'
import { createTag } from '../api/tags'
import type { CategoryDraft } from '../components/CategoryEditor'

/** Creates a category (a "group"). Shared by the toolbar's New Group and the List
 *  view's "+ New group" row; `onCreated` runs after the caches are refreshed. */
export function useCreateCategory(onCreated?: () => void) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (draft: CategoryDraft) =>
      createTag({ name: draft.name, color: draft.color, description: draft.description }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: qk.tags })
      invalidateCalendar(queryClient)
      onCreated?.()
    },
  })
}
