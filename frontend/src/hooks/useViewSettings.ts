import { useCallback, useEffect, useMemo } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'

import { getViewSettings, putViewSettings } from '../api/taskViews'
import { qk } from '../api/keys'
import type { TaskViewSettingsDoc } from '../api/types'
import { createDebouncedSaver } from '../lib/taskBoard/debouncedSaver'

const SAVE_DEBOUNCE_MS = 400

/**
 * The board's per-account view settings. `update` applies the change to the query
 * cache at once (so two rapid updates compose: the second mutator reads the first's
 * result from the cache) and saves with a debounced PUT. A pending save is flushed
 * on unmount; a failed save invalidates the query so the UI shows the server's copy.
 */
export function useViewSettings(): {
  settings: TaskViewSettingsDoc | undefined
  update: (fn: (d: TaskViewSettingsDoc) => TaskViewSettingsDoc) => void
} {
  const queryClient = useQueryClient()
  const { data } = useQuery({ queryKey: qk.taskViewSettings, queryFn: getViewSettings })

  const saver = useMemo(
    () =>
      createDebouncedSaver<TaskViewSettingsDoc>((doc) => {
        putViewSettings(doc).catch(() => {
          queryClient.invalidateQueries({ queryKey: qk.taskViewSettings })
        })
      }, SAVE_DEBOUNCE_MS),
    [queryClient],
  )

  useEffect(() => () => saver.flush(), [saver])

  const update = useCallback(
    (fn: (d: TaskViewSettingsDoc) => TaskViewSettingsDoc) => {
      const current = queryClient.getQueryData<TaskViewSettingsDoc>(qk.taskViewSettings)
      if (!current) return
      const next = fn(current)
      // A refetch landing mid-edit must not overwrite what the user just changed.
      void queryClient.cancelQueries({ queryKey: qk.taskViewSettings })
      queryClient.setQueryData(qk.taskViewSettings, next)
      saver.schedule(next)
    },
    [queryClient, saver],
  )

  return { settings: data, update }
}
