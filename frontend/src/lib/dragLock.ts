/**
 * Whether a card is being dragged right now. The week grid's `touchmove` listener
 * reads this to stop the page from scrolling under a finger that is dragging a card.
 *
 * A module flag rather than React state: the first `touchmove` after a long press
 * can arrive before React has re-rendered with the new drag state, and a listener
 * that asked React would let that first move start a scroll — which the browser
 * then finishes with `pointercancel`, dropping the card.
 */
let locked = false

export function setDragLock(value: boolean): void {
  locked = value
}

export function isDragLocked(): boolean {
  return locked
}
