/**
 * Trailing-edge debounce that keeps only the latest value and can be flushed.
 * `schedule` replaces any pending value; `flush` saves it now (a no-op when nothing
 * is pending), which is what an unmount calls so a pending edit is not lost.
 */
export function createDebouncedSaver<T>(save: (value: T) => void, delayMs: number) {
  let timer: ReturnType<typeof setTimeout> | null = null
  let pending: { value: T } | null = null

  const flush = () => {
    if (timer !== null) clearTimeout(timer)
    timer = null
    if (pending) {
      const { value } = pending
      pending = null
      save(value)
    }
  }

  return {
    schedule(value: T) {
      pending = { value }
      if (timer !== null) clearTimeout(timer)
      timer = setTimeout(flush, delayMs)
    },
    flush,
  }
}
