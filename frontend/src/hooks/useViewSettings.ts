import { useCallback, useEffect, useMemo, useRef } from 'react'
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
 * on unmount; a settings refetch during a pending or in-flight save keeps the cache, and the
 * query is refetched once the saver goes idle (after success to converge, after
 * failure to show the server's copy).
 */
export function useViewSettings(): {
  settings: TaskViewSettingsDoc | undefined
  update: (fn: (d: TaskViewSettingsDoc) => TaskViewSettingsDoc) => void
} {
  const queryClient = useQueryClient()
  // Declared before the query so its queryFn can ask whether a local save is
  // outstanding; the ref breaks the declaration cycle.
  const busyRef = useRef<() => boolean>(() => false)

  const { data } = useQuery({
    queryKey: qk.taskViewSettings,
    queryFn: async () => {
      const fresh = await getViewSettings()
      // While a local save is pending or in flight the server's copy is older than
      // the cache; keep the cache. It converges when the saver goes idle.
      if (busyRef.current()) {
        const cached = queryClient.getQueryData<TaskViewSettingsDoc>(qk.taskViewSettings)
        if (cached) return cached
      }
      return fresh
    },
  })

  const saver = useMemo(
    () =>
      createDebouncedSaver<TaskViewSettingsDoc>(
        (doc) => putViewSettings(doc),
        SAVE_DEBOUNCE_MS,
        // Idle after a success: converge on the server's doc. After a failure: show
        // the server's copy. Both are one refetch, now that busy() is false.
        () => {
          void queryClient.invalidateQueries({ queryKey: qk.taskViewSettings })
        },
      ),
    [queryClient],
  )
  useEffect(() => {
    busyRef.current = saver.busy
  }, [saver])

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
