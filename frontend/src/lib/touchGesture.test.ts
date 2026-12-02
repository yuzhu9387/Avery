import { describe, expect, it } from 'vitest'

import {
  LONG_PRESS_MS,
  SCROLL_SETTLE_MS,
  TOUCH_SLOP_PX,
  cardMoveDecision,
  isMousePointer,
  pressCatchesScroll,
  slotGesture,
  type SlotGestureEvent,
  type SlotGestureState,
  type SlotEffect,
} from './touchGesture'

const idle: SlotGestureState = { kind: 'idle' }

/** Feed events through the reducer; return the final state and every effect. */
function run(events: SlotGestureEvent[], start: SlotGestureState = idle) {
  let state = start
  const effects: SlotEffect[] = []
  for (const event of events) {
    const out = slotGesture(state, event)
    state = out.state
    effects.push(out.effect)
  }
  return { state, effects }
}

const mouseDown: SlotGestureEvent = { type: 'down', pointerType: 'mouse', x: 100, y: 200 }
const touchDown: SlotGestureEvent = { type: 'down', pointerType: 'touch', x: 100, y: 200 }

describe('constants', () => {
  it('pins the spec values', () => {
    expect(LONG_PRESS_MS).toBe(500)
    expect(TOUCH_SLOP_PX).toBe(8)
  })
})

describe('isMousePointer', () => {
  it('only a mouse is a mouse', () => {
    expect(isMousePointer('mouse')).toBe(true)
    expect(isMousePointer('touch')).toBe(false)
    expect(isMousePointer('pen')).toBe(false)
    expect(isMousePointer('')).toBe(false)
  })
})

describe('slotGesture: mouse keeps the desktop behaviour', () => {
  it('creates on press, at once', () => {
    const { state, effects } = run([mouseDown])
    expect(effects).toEqual(['createNow'])
    expect(state.kind).toBe('idle')
  })

  it('the click that follows a mouse press does nothing more', () => {
    const { effects } = run([mouseDown, { type: 'up' }, { type: 'click' }])
    expect(effects).toEqual(['createNow', 'none', 'none'])
  })
})

describe('slotGesture: touch never creates on press', () => {
  it('a touch press alone does nothing', () => {
    const { state, effects } = run([touchDown])
    expect(effects).toEqual(['none'])
    expect(state.kind).toBe('pressing')
  })

  it('pen behaves like touch', () => {
    const { effects } = run([{ type: 'down', pointerType: 'pen', x: 0, y: 0 }])
    expect(effects).toEqual(['none'])
  })

  it('a tap (down, up, click) drops a placeholder', () => {
    const { state, effects } = run([touchDown, { type: 'up' }, { type: 'click' }])
    expect(effects).toEqual(['none', 'none', 'placeholder'])
    expect(state.kind).toBe('idle')
  })

  it('moving past the slop is a scroll: nothing, even if a click arrives', () => {
    const { state, effects } = run([
      touchDown,
      { type: 'move', x: 100, y: 200 + TOUCH_SLOP_PX + 1 },
      { type: 'up' },
      { type: 'click' },
    ])
    expect(effects).toEqual(['none', 'none', 'none', 'none'])
    expect(state.kind).toBe('idle')
  })

  it('a small wobble inside the slop still counts as a tap', () => {
    const { effects } = run([
      touchDown,
      { type: 'move', x: 100 + TOUCH_SLOP_PX, y: 200 - TOUCH_SLOP_PX },
      { type: 'up' },
      { type: 'click' },
    ])
    expect(effects).toEqual(['none', 'none', 'none', 'placeholder'])
  })

  it('pointercancel (the browser took over to scroll) leaves nothing behind', () => {
    const { state, effects } = run([touchDown, { type: 'cancel' }, { type: 'click' }])
    expect(effects).toEqual(['none', 'none', 'none'])
    expect(state.kind).toBe('idle')
  })

  it('a long press opens at the press, and its trailing click adds no placeholder', () => {
    const { state, effects } = run([
      touchDown,
      { type: 'longPress' },
      { type: 'up' },
      { type: 'click' },
    ])
    expect(effects).toEqual(['none', 'openAtPress', 'none', 'none'])
    expect(state.kind).toBe('idle')
  })

  it('a long-press timer that fires after the finger moved away does nothing', () => {
    const { effects } = run([
      touchDown,
      { type: 'move', x: 100, y: 240 },
      { type: 'longPress' },
    ])
    expect(effects).toEqual(['none', 'none', 'none'])
  })

  it('a long-press timer that fires after a quick tap does nothing', () => {
    const { effects } = run([touchDown, { type: 'up' }, { type: 'longPress' }, { type: 'click' }])
    expect(effects).toEqual(['none', 'none', 'none', 'placeholder'])
  })

  it('a stray click with no press before it does nothing', () => {
    expect(run([{ type: 'click' }]).effects).toEqual(['none'])
  })

  it('a new press starts over after a long press whose click never came', () => {
    const afterLongPress = run([touchDown, { type: 'longPress' }, { type: 'up' }]).state
    const { effects } = run([touchDown, { type: 'up' }, { type: 'click' }], afterLongPress)
    expect(effects).toEqual(['none', 'none', 'placeholder'])
  })
})

describe('pressCatchesScroll', () => {
  it('a finger landing while the grid is still scrolling is stopping a fling', () => {
    expect(pressCatchesScroll('touch', 1000, 1000 + SCROLL_SETTLE_MS - 1)).toBe(true)
    expect(pressCatchesScroll('pen', 1000, 1010)).toBe(true)
  })

  it('once the grid has been still for the settle time, a press is a press', () => {
    expect(pressCatchesScroll('touch', 1000, 1000 + SCROLL_SETTLE_MS)).toBe(false)
  })

  it('a grid that never scrolled never swallows a press', () => {
    expect(pressCatchesScroll('touch', Number.NEGATIVE_INFINITY, 0)).toBe(false)
  })

  it('never applies to a mouse (desktop behaviour is unchanged)', () => {
    expect(pressCatchesScroll('mouse', 1000, 1001)).toBe(false)
  })
})

describe('cardMoveDecision', () => {
  it('mouse drags past 6px, at any time', () => {
    expect(cardMoveDecision('mouse', 7, 0, false)).toBe('drag')
    expect(cardMoveDecision('mouse', 0, -7, false)).toBe('drag')
    expect(cardMoveDecision('mouse', 5, 5, false)).toBe('wait')
  })

  it('touch that moves before the long press is a scroll', () => {
    expect(cardMoveDecision('touch', TOUCH_SLOP_PX + 1, 0, false)).toBe('abandon')
    expect(cardMoveDecision('touch', 0, -(TOUCH_SLOP_PX + 1), false)).toBe('abandon')
    expect(cardMoveDecision('pen', 0, 9, false)).toBe('abandon')
  })

  it('touch inside the slop keeps waiting for the long press', () => {
    expect(cardMoveDecision('touch', 5, 0, false)).toBe('wait')
    expect(cardMoveDecision('touch', TOUCH_SLOP_PX, TOUCH_SLOP_PX, false)).toBe('wait')
  })

  it('touch after the long press is already a drag', () => {
    expect(cardMoveDecision('touch', 40, 80, true)).toBe('drag')
  })
})
