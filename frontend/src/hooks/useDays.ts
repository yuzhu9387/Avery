import { useMemo } from 'react'
import { useQueries } from '@tanstack/react-query'

import { getWeek } from '../api/calendar'
import { qk } from '../api/keys'
import type { AveryEvent, Task } from '../api/types'
import { mergeWeekPayloads, weeksCovering, type Span } from '../lib/calendarRange'
import { formatDate } from '../lib/datetime'

/**
 * Events and tasks for the `span` days starting at `start`. A 3-day range can
 * straddle two weeks, so this reads every `/weeks/{monday}` it touches — under the
 * same `qk.week` keys `useWeek` uses, so `invalidateCalendar` refreshes it and the
 * week view shares the cache — and merges them.
 */
export function useDays(start: Date, span: Span) {
  const mondays = useMemo(
    () => weeksCovering(start, span).map(formatDate),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [formatDate(start), span],
  )
  const results = useQueries({
    queries: mondays.map((monday) => ({ queryKey: qk.week(monday), queryFn: () => getWeek(monday) })),
  })

  const isSuccess = results.every((r) => r.isSuccess)
  const isError = results.some((r) => r.isError)
  const isLoading = !isError && results.some((r) => r.isLoading)
  // `dataUpdatedAt` changes whenever any week refetches, which is when the merge
  // must be redone; the results array itself is a new identity every render.
  const stamp = results.map((r) => r.dataUpdatedAt).join(',')
  const data = useMemo<{ events: AveryEvent[]; tasks: Task[] } | undefined>(
    () => (isSuccess ? mergeWeekPayloads(results.map((r) => r.data!)) : undefined),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [isSuccess, stamp, mondays],
  )

  return { data, isSuccess, isError, isLoading }
}
