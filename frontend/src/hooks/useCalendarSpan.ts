import { useCallback, useState } from 'react'

import { parseSpan, type Span } from '../lib/calendarRange'

const STORAGE_KEY = 'avery.calendar.span'
const PHONE_DEFAULT: Span = 3

function readStored(): Span {
  try {
    return parseSpan(window.localStorage.getItem(STORAGE_KEY)) ?? PHONE_DEFAULT
  } catch {
    // Private mode or storage disabled: the default is fine.
    return PHONE_DEFAULT
  }
}

/**
 * How many days the time grid shows. A phone remembers its own pick (Day / 3 Days /
 * Week) in localStorage — per device, which is exactly the scope a screen-size
 * choice should have — and starts on 3 days. A wide screen is always the week: the
 * desktop toolbar's Week/Month switch is unchanged and never reads this.
 */
export function useCalendarSpan(narrow: boolean): [Span, (span: Span) => void] {
  const [stored, setStored] = useState<Span>(readStored)
  const setSpan = useCallback((span: Span) => {
    setStored(span)
    try {
      window.localStorage.setItem(STORAGE_KEY, String(span))
    } catch {
      // Not persisted; the choice still applies for this visit.
    }
  }, [])
  return [narrow ? stored : 7, setSpan]
}

/** For pages other than the grid (the month view's drawer) that switch the grid's
 *  span and then navigate to it. */
export function storeCalendarSpan(span: Span): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, String(span))
  } catch {
    // Not persisted.
  }
}
