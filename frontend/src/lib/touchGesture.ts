/**
 * What a press on the calendar means, decided by WHO pressed: a mouse keeps the
 * desktop gestures exactly as they were; a finger (or a pen, which can scroll too)
 * has to tell "I am about to scroll" apart from "I mean this spot".
 *
 * A finger landing on the screen fires `pointerdown` before the browser knows
 * whether a scroll is coming, so nothing may happen on press. The browser itself
 * settles it later: a scroll ends in `pointercancel` and never produces a `click`;
 * a tap produces `click`. These functions are the pure part of that arbitration —
 * the hooks own the timers and listeners.
 */

/** Hold this long without moving and a press becomes a long press. */
export const LONG_PRESS_MS = 500
/** A finger wobbles; under this many px in either axis it has not moved. */
export const TOUCH_SLOP_PX = 8
/** A mouse starts a card drag past this many px (unchanged desktop behaviour). */
export const MOUSE_DRAG_PX = 6

export function isMousePointer(pointerType: string): boolean {
  return pointerType === 'mouse'
}

/** The grid must have been still this long before a finger's press counts. */
export const SCROLL_SETTLE_MS = 150

/**
 * A finger that lands while the grid is still scrolling is catching a fling, not
 * choosing a spot: browsers send it `pointerdown` but no `click`, and if it then
 * rests there — as people do while reading — it would otherwise ripen into a long
 * press. Such a press is part of scrolling and does nothing. A mouse is never
 * affected.
 */
export function pressCatchesScroll(pointerType: string, lastScrollAt: number, now: number): boolean {
  return !isMousePointer(pointerType) && now - lastScrollAt < SCROLL_SETTLE_MS
}

export type SlotGestureState =
  | { kind: 'idle' }
  | { kind: 'pressing'; x: number; y: number }
  | { kind: 'released' }
  | { kind: 'longPressed' }

export type SlotGestureEvent =
  | { type: 'down'; pointerType: string; x: number; y: number }
  | { type: 'move'; x: number; y: number }
  | { type: 'up' }
  | { type: 'cancel' }
  | { type: 'longPress' }
  | { type: 'click' }

/**
 * - `createNow`: open quick-create at the press (mouse only, as before).
 * - `placeholder`: a tap on empty time: show a placeholder block there.
 * - `openAtPress`: a long press: open quick-create at the press.
 */
export type SlotEffect = 'none' | 'createNow' | 'placeholder' | 'openAtPress'

const IDLE: SlotGestureState = { kind: 'idle' }

/** One step of the empty-slot gesture. Every `down` starts over, so a gesture
 *  whose ending never arrived (a long press with no trailing click) cannot leak
 *  into the next one. */
export function slotGesture(
  state: SlotGestureState,
  event: SlotGestureEvent,
): { state: SlotGestureState; effect: SlotEffect } {
  switch (event.type) {
    case 'down':
      if (isMousePointer(event.pointerType)) return { state: IDLE, effect: 'createNow' }
      return { state: { kind: 'pressing', x: event.x, y: event.y }, effect: 'none' }
    case 'move':
      if (
        state.kind === 'pressing' &&
        (Math.abs(event.x - state.x) > TOUCH_SLOP_PX || Math.abs(event.y - state.y) > TOUCH_SLOP_PX)
      ) {
        return { state: IDLE, effect: 'none' }
      }
      return { state, effect: 'none' }
    case 'up':
      if (state.kind === 'pressing') return { state: { kind: 'released' }, effect: 'none' }
      return { state, effect: 'none' }
    case 'cancel':
      return { state: IDLE, effect: 'none' }
    case 'longPress':
      if (state.kind === 'pressing') return { state: { kind: 'longPressed' }, effect: 'openAtPress' }
      return { state, effect: 'none' }
    case 'click':
      if (state.kind === 'released') return { state: IDLE, effect: 'placeholder' }
      return { state: IDLE, effect: 'none' }
  }
}

/**
 * A pointer moved `dx`/`dy` from where it pressed a card. Mouse: past 6px is a drag,
 * at any time. Touch/pen: once the long press has lifted the card it is already a
 * drag; before that, moving past the slop means the finger is scrolling, so the
 * press is abandoned and the card stays put.
 */
export function cardMoveDecision(
  pointerType: string,
  dx: number,
  dy: number,
  longPressed: boolean,
): 'drag' | 'abandon' | 'wait' {
  if (isMousePointer(pointerType)) {
    return Math.abs(dx) > MOUSE_DRAG_PX || Math.abs(dy) > MOUSE_DRAG_PX ? 'drag' : 'wait'
  }
  if (longPressed) return 'drag'
  return Math.abs(dx) > TOUCH_SLOP_PX || Math.abs(dy) > TOUCH_SLOP_PX ? 'abandon' : 'wait'
}
