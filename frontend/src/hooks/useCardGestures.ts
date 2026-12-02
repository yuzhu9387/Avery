import { useCallback, useEffect, useRef } from 'react'

import { lastGridScrollAt } from '../lib/dragLock'
import {
  LONG_PRESS_MS,
  MOUSE_DRAG_PX,
  cardMoveDecision,
  isMousePointer,
  pressCatchesScroll,
} from '../lib/touchGesture'

// macOS's default double-click threshold is 500ms. A tighter window here was
// clipping genuine double-clicks — a second press 300ms after the first would miss
// it and navigate instead of completing, which reads as the page yanking the user
// away mid-click. 450ms sits just under the platform default so real double-clicks
// land inside it, at the cost of a card opening ~0.45s after a single click.
const DOUBLE_CLICK_MS = 450
export const MOVE_TOLERANCE_PX = MOUSE_DRAG_PX

/** What a drag needs from the press that started it. The React synthetic event cannot
 *  be held past its handler — `currentTarget` is nulled — so the pieces are copied out. */
export interface GestureOrigin {
  el: HTMLElement
  clientX: number
  clientY: number
  pointerId: number
}

/**
 * Arbitrates the three gestures a card supports over one pointer stream.
 *
 *   move >6px, any time  -> drag (the card lifts) at once
 *   quick press, alone   -> open the detail page
 *   quick press, twice   -> toggle completion
 *
 * With a mouse there is no hold to wait out: movement past the tolerance is what
 * starts the drag, however early in the press it happens.
 *
 * A finger is different: moving is how it scrolls the grid. For touch and pen,
 * moving before the long press abandons the press (the browser scrolls, the card
 * stays put), and only holding still for `LONG_PRESS_MS` lifts the card into a drag
 * — the way Lark and Google Calendar behave on a phone.
 *
 * Opening waits out the double-click window rather than firing on pointer-up. The
 * browser dispatches click before dblclick, so navigating on the first press would
 * leave the page before the second could arrive — the delay is the whole reason this
 * is a hook and not three handlers.
 *
 * `onDragStart` is optional: a month cell is a day, not a timeline, so there is
 * nowhere inside one to drop a card. Callers that omit it get the two press
 * gestures and no drag — see the guard in `onMove` for why moving past tolerance
 * there still has to abandon the gesture rather than silently doing nothing.
 */
export function useCardGestures({
  onOpen,
  onToggleComplete,
  onDragStart,
}: {
  onOpen: () => void
  onToggleComplete: (point: { x: number; y: number }) => void
  onDragStart?: (origin: GestureOrigin) => void
}) {
  const clickTimer = useRef<number | undefined>(undefined)
  const press = useRef<{ x: number; y: number; lifted: boolean } | null>(null)
  // The teardown for whichever press is currently in flight, if any. Timers are
  // owned by this hook and clearTimeout is safe to call from anywhere, but the
  // pointermove/up/cancel listeners a press adds live on `window` and are not tied
  // to this component's lifetime — unmounting mid-press does not remove them on its
  // own. Stashing the active press's own `cleanup` here lets the unmount effect
  // reach in and tear them down too, instead of leaving a phantom `onUp` armed that
  // fires (and can navigate) after the card is gone.
  const activePressCleanup = useRef<(() => void) | null>(null)

  useEffect(
    () => () => {
      window.clearTimeout(clickTimer.current)
      activePressCleanup.current?.()
      activePressCleanup.current = null
    },
    [],
  )

  const onPointerDown = useCallback(
    (e: React.PointerEvent) => {
      // A finger stopping a fling is part of the scroll: it neither opens, nor
      // completes, nor (however long it rests) lifts the card.
      if (pressCatchesScroll(e.pointerType, lastGridScrollAt(), performance.now())) return
      // A second press inside the window completes; it is not the start of a gesture.
      if (clickTimer.current !== undefined) {
        window.clearTimeout(clickTimer.current)
        clickTimer.current = undefined
        press.current = null
        const point = { x: e.clientX, y: e.clientY }
        if (isMousePointer(e.pointerType)) {
          onToggleComplete(point)
          return
        }
        // A finger's second press is only a double-tap once it lifts without
        // travelling: tapping a card and then swiping from it to scroll must not
        // mark it done. (The first tap's pending open is dropped either way.)
        const secondPointerType = e.pointerType
        const secondPointerId = e.pointerId
        const endSecond = () => {
          window.removeEventListener('pointermove', onSecondMove)
          window.removeEventListener('pointerup', onSecondUp)
          window.removeEventListener('pointercancel', onSecondCancel)
          if (activePressCleanup.current === endSecond) activePressCleanup.current = null
        }
        const onSecondMove = (ev: PointerEvent) => {
          if (ev.pointerId !== secondPointerId) return
          if (cardMoveDecision(secondPointerType, ev.clientX - point.x, ev.clientY - point.y, false) === 'abandon') {
            endSecond()
          }
        }
        const onSecondUp = (ev: PointerEvent) => {
          if (ev.pointerId !== secondPointerId) return
          endSecond()
          onToggleComplete(point)
        }
        const onSecondCancel = (ev: PointerEvent) => {
          if (ev.pointerId === secondPointerId) endSecond()
        }
        activePressCleanup.current = endSecond
        window.addEventListener('pointermove', onSecondMove)
        window.addEventListener('pointerup', onSecondUp)
        window.addEventListener('pointercancel', onSecondCancel)
        return
      }

      const origin: GestureOrigin = {
        el: e.currentTarget as HTMLElement,
        clientX: e.clientX,
        clientY: e.clientY,
        pointerId: e.pointerId,
      }
      press.current = { x: e.clientX, y: e.clientY, lifted: false }
      const pointerType = e.pointerType

      // Touch/pen only: holding still lifts the card. Cleared by any ending of the
      // press (moving away, lifting, cancel, unmount) via `cleanup`.
      let holdTimer: number | undefined
      if (!isMousePointer(pointerType) && onDragStart) {
        holdTimer = window.setTimeout(() => {
          holdTimer = undefined
          const state = press.current
          if (!state || state.lifted) return
          state.lifted = true
          onDragStart(origin)
        }, LONG_PRESS_MS)
      }

      const cleanup = () => {
        window.clearTimeout(holdTimer)
        window.removeEventListener('pointermove', onMove)
        window.removeEventListener('pointerup', onUp)
        window.removeEventListener('pointercancel', onCancel)
        // This press is over one way or another — it is no longer the one the
        // unmount effect needs to reach.
        if (activePressCleanup.current === cleanup) activePressCleanup.current = null
      }
      // Reachable from unmount for as long as this press is in flight.
      activePressCleanup.current = cleanup

      // Only this press's own pointer: a second finger (a pinch) must not drive it.
      const own = (ev: PointerEvent) => ev.pointerId === origin.pointerId

      const onMove = (ev: PointerEvent) => {
        if (!own(ev)) return
        const state = press.current
        if (!state || state.lifted) return
        const decision = cardMoveDecision(pointerType, ev.clientX - state.x, ev.clientY - state.y, false)
        if (decision === 'wait') return
        if (decision === 'abandon') {
          // A finger moving before the long press is scrolling the grid.
          press.current = null
          cleanup()
          return
        }
        if (onDragStart) {
          // Movement past tolerance starts the drag at once, at any point during
          // the press. `lifted` marks the press as claimed by the drag so `onUp`
          // resolves it without falling through to navigation; the pointerup/
          // pointercancel listeners stay armed so this hook still gets to run that
          // cleanup when the drag itself ends.
          state.lifted = true
          onDragStart(origin)
          return
        }
        // No drag target for this view (e.g. a month cell) — moving past tolerance
        // abandons the gesture: it is not a drag (nowhere to drop it) and no longer
        // a click (the pointer travelled).
        press.current = null
        cleanup()
      }

      const onUp = (ev: PointerEvent) => {
        if (!own(ev)) return
        const state = press.current
        press.current = null
        cleanup()
        // A lifted card resolves as a drag however short its travel — it must not
        // fall through and open the page.
        if (!state || state.lifted) return
        clickTimer.current = window.setTimeout(() => {
          clickTimer.current = undefined
          onOpen()
        }, DOUBLE_CLICK_MS)
      }

      const onCancel = (ev: PointerEvent) => {
        if (!own(ev)) return
        press.current = null
        cleanup()
      }

      // Not `once`: another pointer's event must not use up these listeners.
      // `cleanup` removes them when this press ends.
      window.addEventListener('pointermove', onMove)
      window.addEventListener('pointerup', onUp)
      window.addEventListener('pointercancel', onCancel)
    },
    [onOpen, onToggleComplete, onDragStart],
  )

  return { onPointerDown }
}
