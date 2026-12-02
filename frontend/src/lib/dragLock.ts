/**
 * Two facts about the week grid that its gesture handlers need at once, before
 * React could re-render with them — so module state, not React state.
 *
 * - Whether a card is being dragged. The grid's `touchmove` listener reads it to stop
 *   the page from scrolling under a finger that is dragging a card: the first
 *   `touchmove` after a long press can arrive before React has re-rendered, and a
 *   listener that asked React would let that move start a scroll, which the browser
 *   then finishes with `pointercancel`, dropping the card.
 * - When the grid last scrolled, so a finger that lands mid-fling is read as stopping
 *   the scroll (see `pressCatchesScroll`).
 */
let locked = false
let lastScrollAt = Number.NEGATIVE_INFINITY

export function setDragLock(value: boolean): void {
  locked = value
}

export function isDragLocked(): boolean {
  return locked
}

export function noteGridScroll(at: number): void {
  lastScrollAt = at
}

export function lastGridScrollAt(): number {
  return lastScrollAt
}
