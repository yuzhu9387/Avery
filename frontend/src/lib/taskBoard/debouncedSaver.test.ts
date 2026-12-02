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

  describe('busy and onIdle', () => {
    const deferred = () => {
      let resolve!: () => void
      let reject!: () => void
      const promise = new Promise<void>((res, rej) => {
        resolve = res
        reject = rej
      })
      return { promise, resolve, reject }
    }

    it('is busy from schedule through the save settling, then calls onIdle', async () => {
      const d = deferred()
      const onIdle = vi.fn()
      const s = createDebouncedSaver<number>(() => d.promise, 100, onIdle)
      expect(s.busy()).toBe(false)
      s.schedule(1)
      expect(s.busy()).toBe(true)
      vi.advanceTimersByTime(100)
      expect(s.busy()).toBe(true) // in flight
      d.resolve()
      await vi.runAllTicks()
      await Promise.resolve()
      await Promise.resolve()
      expect(s.busy()).toBe(false)
      expect(onIdle).toHaveBeenCalledOnce()
      expect(onIdle).toHaveBeenCalledWith(false)
    })

    it('reports failure and clears busy before onIdle runs', async () => {
      const d = deferred()
      let busyAtIdle: boolean | undefined
      const s = createDebouncedSaver<number>(
        () => d.promise,
        100,
        () => {
          busyAtIdle = s.busy()
        },
      )
      s.schedule(1)
      s.flush()
      d.reject()
      await Promise.resolve()
      await Promise.resolve()
      await Promise.resolve()
      expect(busyAtIdle).toBe(false)
    })

    it('stays busy and does not go idle while a newer value is pending', async () => {
      const d = deferred()
      const onIdle = vi.fn()
      const s = createDebouncedSaver<number>(() => d.promise, 100, onIdle)
      s.schedule(1)
      s.flush()
      s.schedule(2)
      d.resolve()
      await Promise.resolve()
      await Promise.resolve()
      expect(onIdle).not.toHaveBeenCalled()
      expect(s.busy()).toBe(true)
    })

    it('a synchronous save counts as in flight until its microtask settles', async () => {
      const onIdle = vi.fn()
      const s = createDebouncedSaver<number>(() => undefined, 100, onIdle)
      s.schedule(1)
      s.flush()
      expect(s.busy()).toBe(true)
      await Promise.resolve()
      await Promise.resolve()
      expect(s.busy()).toBe(false)
      expect(onIdle).toHaveBeenCalledOnce()
    })

    it('failed flag is reported once and then reset', async () => {
      const d = deferred()
      const flags: boolean[] = []
      const s = createDebouncedSaver<number>(
        (v) => (v === 1 ? d.promise : undefined),
        100,
        (f) => flags.push(f),
      )
      s.schedule(1)
      s.flush()
      d.reject()
      await Promise.resolve()
      await Promise.resolve()
      s.schedule(2)
      s.flush()
      await Promise.resolve()
      await Promise.resolve()
      expect(flags).toEqual([true, false])
    })
  })
})
