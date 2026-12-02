import { useMemo, useState } from 'react'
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
  // `dataUpdatedAt` changes whenever any week refetches, which is when the merge
  // must be redone; the results array itself is a new identity every render.
  const stamp = results.map((r) => r.dataUpdatedAt).join(',')
  const current = useMemo<{ events: AveryEvent[]; tasks: Task[] } | undefined>(
    () => (isSuccess ? mergeWeekPayloads(results.map((r) => r.data!)) : undefined),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [isSuccess, stamp, mondays],
  )

  // While a newly reached week loads, keep showing what was on screen: unmounting
  // the grid for a "Loading…" line threw its scroll position back to midnight on
  // every step into an uncached week — every other step on the phone's 3-day view.
  // Items from the old range simply fall outside the new days and are not drawn.
  const [previous, setPrevious] = useState(current)
  if (current && current !== previous) setPrevious(current)
  const data = current ?? previous

  return {
    /** What to draw: this range's data, or the last range's while this one loads. */
    data,
    /** This range itself has loaded (gate anything that must not run on stale data). */
    isSuccess,
    isError,
    /** Nothing to draw yet at all (the first load). */
    isLoading: !isError && !data,
  }
}
