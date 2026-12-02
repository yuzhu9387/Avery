import { useEffect } from 'react'
import type { RefObject } from 'react'

import { canScrollX, isSideways } from '../lib/swipeGuard'

/**
 * Keeps a sideways two-finger swipe inside `ref` from becoming the browser's
 * back/forward gesture. A swipe still scrolls whatever inside can scroll that way;
 * only a swipe nothing can use (the content fits, or it is already at that edge)
 * is cancelled. `ready` re-attaches once the element has mounted after a loading state.
 */
export function useSwipeGuard(ref: RefObject<HTMLElement | null>, ready = true) {
  useEffect(() => {
    const root = ref.current
    if (!root || !ready) return
    const onWheel = (e: WheelEvent) => {
      // ctrlKey is a pinch-zoom, not a swipe.
      if (e.ctrlKey || !isSideways(e.deltaX, e.deltaY)) return
      for (let el = e.target instanceof HTMLElement ? e.target : null; el; el = el.parentElement) {
        const overflowX = getComputedStyle(el).overflowX
        if ((overflowX === 'auto' || overflowX === 'scroll') && canScrollX(el, e.deltaX)) return
        if (el === root) break
      }
      e.preventDefault()
    }
    // Non-passive, or preventDefault is ignored.
    root.addEventListener('wheel', onWheel, { passive: false })
    return () => root.removeEventListener('wheel', onWheel)
  }, [ref, ready])
}
