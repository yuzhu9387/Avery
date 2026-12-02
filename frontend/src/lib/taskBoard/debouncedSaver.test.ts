import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { createDebouncedSaver } from './debouncedSaver'

describe('createDebouncedSaver', () => {
  beforeEach(() => vi.useFakeTimers())
  afterEach(() => vi.useRealTimers())

  it('saves only the latest value after the delay', () => {
    const save = vi.fn()
    const s = createDebouncedSaver<number>(save, 100)
    s.schedule(1)
    vi.advanceTimersByTime(50)
    s.schedule(2)
    vi.advanceTimersByTime(99)
    expect(save).not.toHaveBeenCalled()
    vi.advanceTimersByTime(1)
    expect(save).toHaveBeenCalledOnce()
    expect(save).toHaveBeenCalledWith(2)
  })

  it('flush saves the pending value at once and the timer does not fire again', () => {
    const save = vi.fn()
    const s = createDebouncedSaver<number>(save, 100)
    s.schedule(7)
    s.flush()
    expect(save).toHaveBeenCalledWith(7)
    vi.advanceTimersByTime(500)
    expect(save).toHaveBeenCalledOnce()
  })

  it('flush with nothing pending does nothing', () => {
    const save = vi.fn()
    createDebouncedSaver<number>(save, 100).flush()
    expect(save).not.toHaveBeenCalled()
  })
})
