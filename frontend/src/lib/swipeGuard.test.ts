import { describe, expect, it } from 'vitest'

import { canScrollX, isSideways } from './swipeGuard'

describe('isSideways', () => {
  it('is a mostly horizontal delta', () => {
    expect(isSideways(-30, 4)).toBe(true)
    expect(isSideways(12, -3)).toBe(true)
  })
  it('is not a vertical or diagonal-leaning-vertical delta', () => {
    expect(isSideways(0, 20)).toBe(false)
    expect(isSideways(5, 20)).toBe(false)
    expect(isSideways(10, -10)).toBe(false)
    expect(isSideways(0, 0)).toBe(false)
  })
})

describe('canScrollX', () => {
  const box = (scrollLeft: number) => ({ scrollLeft, scrollWidth: 1000, clientWidth: 400 })
  it('nothing to scroll when content fits', () => {
    expect(canScrollX({ scrollLeft: 0, scrollWidth: 400, clientWidth: 400 }, 10)).toBe(false)
    expect(canScrollX({ scrollLeft: 0, scrollWidth: 400, clientWidth: 400 }, -10)).toBe(false)
  })
  it('at the left edge only rightward deltas scroll', () => {
    expect(canScrollX(box(0), -10)).toBe(false)
    expect(canScrollX(box(0), 10)).toBe(true)
  })
  it('at the right edge only leftward deltas scroll', () => {
    expect(canScrollX(box(600), 10)).toBe(false)
    expect(canScrollX(box(599.5), 10)).toBe(false)
    expect(canScrollX(box(600), -10)).toBe(true)
  })
  it('in the middle both directions scroll', () => {
    expect(canScrollX(box(300), 10)).toBe(true)
    expect(canScrollX(box(300), -10)).toBe(true)
  })
})
