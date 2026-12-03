import { useEffect, useState } from 'react'

/** The current time, re-read at the top of every minute, so a "now" marker moves
 *  on its own and today's highlight follows midnight. */
export function useNow(): Date {
  const [now, setNow] = useState(() => new Date())
  useEffect(() => {
    let timer: number
    const schedule = () => {
      // A little past the minute boundary, so the new minute has surely begun.
      timer = window.setTimeout(() => {
        setNow(new Date())
        schedule()
      }, 60_000 - (Date.now() % 60_000) + 50)
    }
    schedule()
    return () => window.clearTimeout(timer)
  }, [])
  return now
}
