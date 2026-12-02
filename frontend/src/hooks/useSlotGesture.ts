import { useCallback, useEffect, useRef } from 'react'

import type { SlotClick } from '../components/WeekGrid'
import { lastGridScrollAt } from '../lib/dragLock'
import {
  LONG_PRESS_MS,
  pressCatchesScroll,
  slotGesture,
  type SlotGestureEvent,
  type SlotGestureState,
} from '../lib/touchGesture'

/**
 * A press on empty grid time, arbitrated by `slotGesture`:
 *
 *   mouse press            -> `onCreateNow` at once (the desktop behaviour)
 *   finger tap             -> `onPlaceholder` (a block to tap again)
 *   finger held still      -> `onLongPress` after LONG_PRESS_MS
 *   finger moved / cancel  -> nothing: that was a scroll
 *
 * The slot is fixed where the press landed; a tap's `click` and a long press both
 * act on it. One instance serves every day column — only one press is ever live.
 */
export function useSlotGesture(handlers: {
  onCreateNow: (slot: SlotClick) => void
  onPlaceholder: (slot: SlotClick) => void
  onLongPress: (slot: SlotClick) => void
}) {
  const latest = useRef(handlers)
  latest.current = handlers
  const state = useRef<SlotGestureState>({ kind: 'idle' })
  const slot = useRef<SlotClick | null>(null)
  const teardown = useRef<(() => void) | null>(null)

  useEffect(() => () => teardown.current?.(), [])

  const apply = useCallback((event: SlotGestureEvent) => {
    const out = slotGesture(state.current, event)
    state.current = out.state
    const at = slot.current
    if (!at) return
    if (out.effect === 'createNow') latest.current.onCreateNow(at)
    else if (out.effect === 'placeholder') latest.current.onPlaceholder(at)
    else if (out.effect === 'openAtPress') latest.current.onLongPress(at)
  }, [])

  const onPointerDown = useCallback(
    (e: React.PointerEvent, at: SlotClick) => {
      teardown.current?.()
      slot.current = at
      apply({ type: 'down', pointerType: e.pointerType, x: e.clientX, y: e.clientY })
      // A mouse press has already resolved; only a finger waits to see what it is.
      if (state.current.kind !== 'pressing') return
      // A finger stopping a fling is still scrolling: nothing, even if it rests.
      if (pressCatchesScroll(e.pointerType, lastGridScrollAt(), performance.now())) {
        apply({ type: 'cancel' })
        return
      }

      // Only this press's own pointer: a second finger (a pinch) must not end it.
      const pointerId = e.pointerId
      const timer = window.setTimeout(() => apply({ type: 'longPress' }), LONG_PRESS_MS)
      const end = () => {
        window.clearTimeout(timer)
        window.removeEventListener('pointermove', onMove)
        window.removeEventListener('pointerup', onUp)
        window.removeEventListener('pointercancel', onCancel)
        if (teardown.current === end) teardown.current = null
      }
      const onMove = (ev: PointerEvent) => {
        if (ev.pointerId !== pointerId) return
        apply({ type: 'move', x: ev.clientX, y: ev.clientY })
        if (state.current.kind === 'idle') end()
      }
      const onUp = (ev: PointerEvent) => {
        if (ev.pointerId !== pointerId) return
        apply({ type: 'up' })
        end()
      }
      const onCancel = (ev: PointerEvent) => {
        if (ev.pointerId !== pointerId) return
        apply({ type: 'cancel' })
        end()
      }
      teardown.current = end
      window.addEventListener('pointermove', onMove)
      window.addEventListener('pointerup', onUp)
      window.addEventListener('pointercancel', onCancel)
    },
    [apply],
  )

  /** The browser's own verdict that the press was a tap: it never sends `click`
   *  after a scroll. */
  const onClick = useCallback(() => apply({ type: 'click' }), [apply])

  return { onPointerDown, onClick }
}
