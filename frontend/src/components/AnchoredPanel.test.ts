import { describe, expect, it } from 'vitest'

import { placeBeside } from './AnchoredPanel'

const card = (left: number, top: number, w = 200, h = 60) => ({ left, top, right: left + w, bottom: top + h })

describe('placeBeside', () => {
  it('opens to the right of the card when there is room', () => {
    expect(placeBeside(card(100, 200), 320, 300, 1200, 800)).toEqual({ left: 308, top: 200 })
  })

  it('flips to the left when the right side would overflow', () => {
    expect(placeBeside(card(800, 200), 320, 300, 1200, 800)).toEqual({ left: 472, top: 200 })
  })

  it('drops below the card when neither side fits', () => {
    expect(placeBeside(card(100, 100), 320, 300, 500, 800)).toEqual({ left: 100, top: 168 })
  })

  it('lifts the panel so its bottom stays on screen', () => {
    expect(placeBeside(card(100, 700), 320, 300, 1200, 800).top).toBe(800 - 12 - 300)
  })
})
