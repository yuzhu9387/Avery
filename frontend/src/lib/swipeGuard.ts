/** Scroll metrics of an element that may scroll sideways. */
export interface ScrollBoxX {
  scrollLeft: number
  scrollWidth: number
  clientWidth: number
}

/** A mostly horizontal wheel delta: what a two-finger sideways swipe produces, and
 *  what browsers turn into back/forward when nothing on the page scrolls with it. */
export function isSideways(deltaX: number, deltaY: number): boolean {
  return deltaX !== 0 && Math.abs(deltaX) > Math.abs(deltaY)
}

/** Whether `box` can still scroll in the direction of `deltaX`: it overflows, and it
 *  is not already at the edge the delta moves toward. */
export function canScrollX(box: ScrollBoxX, deltaX: number): boolean {
  const max = box.scrollWidth - box.clientWidth
  if (max <= 1) return false
  return deltaX < 0 ? box.scrollLeft > 0 : box.scrollLeft < max - 1
}
