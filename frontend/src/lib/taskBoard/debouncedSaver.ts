/**
 * Trailing-edge debounce that keeps only the latest value and can be flushed.
 * `schedule` replaces any pending value; `flush` saves it now (a no-op when nothing
 * is pending), which is what an unmount calls so a pending edit is not lost.
 *
 * `save` may return a promise; the saver tracks saves in flight so `busy()` is true
 * from `schedule` until the last save settles. `onIdle(failed)` runs once the saver
 * goes from busy to idle (`failed` is true if any save since the last idle rejected).
 */
export function createDebouncedSaver<T>(
  save: (value: T) => void | Promise<unknown>,
  delayMs: number,
  onIdle?: (failed: boolean) => void,
) {
  let timer: ReturnType<typeof setTimeout> | null = null
  let pending: { value: T } | null = null
  let inFlight = 0
  let failed = false

  const settle = (ok: boolean) => {
    inFlight -= 1
    if (!ok) failed = true
    if (inFlight === 0 && !pending) {
      const f = failed
      failed = false
      onIdle?.(f)
    }
  }

  const flush = () => {
    if (timer !== null) clearTimeout(timer)
    timer = null
    if (pending) {
      const { value } = pending
      pending = null
      inFlight += 1
      let result: void | Promise<unknown>
      try {
        result = save(value)
      } catch {
        settle(false)
        return
      }
      Promise.resolve(result).then(
        () => settle(true),
        () => settle(false),
      )
    }
  }

  return {
    schedule(value: T) {
      pending = { value }
      if (timer !== null) clearTimeout(timer)
      timer = setTimeout(flush, delayMs)
    },
    flush,
    /** True while a value is waiting out the debounce or a save is in flight. */
    busy: () => pending !== null || inFlight > 0,
  }
}
