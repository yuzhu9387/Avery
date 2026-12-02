import { useCallback, useEffect, useRef, useState } from 'react'

import { listenEscape } from '../lib/escapeClose'
import { MOVE_TOLERANCE_PX } from './useCardGestures'

export interface DragEnd {
  taskId: number
  fromGroup: string
  toGroup: string
  /** Insert position among the target group's displayed rows; null means its end. */
  index: number | null
}

export interface DragState {
  taskId: number
  fromGroup: string
  /** Where the pointer currently is; null when it is outside every group. */
  over: { group: string; index: number | null; allowed: boolean } | null
}

/** A press on these starts their own action, not a drag. The title link is left out
 *  on purpose: below the tolerance it stays a click. */
const INTERACTIVE = 'button, input, select, textarea, [role="dialog"], [data-no-drag]'

/** Where a pointer at `y` over `el` would insert: before or after a row, the top of
 *  the group over a `data-board-edge="start"` zone, else the group's end. */
function insertAt(el: HTMLElement, y: number): number | null {
  if (el.dataset.boardEdge === 'start') return 0
  const raw = el.dataset.boardIndex
  if (raw === undefined) return null
  const index = Number(raw)
  const r = el.getBoundingClientRect()
  return y > r.top + r.height / 2 ? index + 1 : index
}

/**
 * Pointer drag for rows and cards. View-agnostic: it only knows group keys and
 * task ids, found through `data-board-group` (a row, header or empty-group zone)
 * and `data-board-index` (a row's position in its group). Movement past
 * `MOVE_TOLERANCE_PX` starts the drag, so a click is still a click. Escape, a
 * cancelled pointer or a drop outside every group ends it without calling `onDrop`.
 * `canDrop` decides the not-allowed cursor and whether `onDrop` fires.
 */
export function useBoardDrag({
  onDrop,
  canDrop,
}: {
  onDrop: (end: DragEnd) => void
  canDrop: (fromGroup: string, toGroup: string) => boolean
}) {
  const [drag, setDrag] = useState<DragState | null>(null)
  const latest = useRef({ onDrop, canDrop })
  useEffect(() => {
    latest.current = { onDrop, canDrop }
  })
  const teardown = useRef<(() => void) | null>(null)
  useEffect(() => () => teardown.current?.(), [])

  const onPointerDown = useCallback((e: React.PointerEvent, taskId: number, fromGroup: string) => {
    if (e.button !== 0 || teardown.current) return
    const target = e.target as HTMLElement
    // Portalled popovers bubble through React but are not inside the row.
    if (!e.currentTarget.contains(target) || target.closest(INTERACTIVE)) return
    const start = { x: e.clientX, y: e.clientY }
    let dragging = false
    let over: DragState['over'] = null
    // Whether `setDrag` has run for this drag yet; later moves only re-render on a change.
    let published = false

    const body = document.body
    const prev = { select: body.style.userSelect, cursor: body.style.cursor }
    const noSelect = (ev: Event) => ev.preventDefault()
    // A native anchor/image drag would fire pointercancel and kill this gesture.
    const noNativeDrag = (ev: Event) => ev.preventDefault()
    document.addEventListener('dragstart', noNativeDrag)
    let stopEscape: (() => void) | null = null

    const swallowClick = () => {
      const eat = (ev: Event) => {
        ev.stopPropagation()
        ev.preventDefault()
      }
      window.addEventListener('click', eat, { capture: true, once: true })
      // No click follows when the pointer was released over a different element.
      window.setTimeout(() => window.removeEventListener('click', eat, { capture: true }), 0)
    }

    const end = () => {
      window.removeEventListener('pointermove', onMove)
      window.removeEventListener('pointerup', onUp)
      window.removeEventListener('pointercancel', onCancel)
      document.removeEventListener('selectstart', noSelect)
      document.removeEventListener('dragstart', noNativeDrag)
      stopEscape?.()
      body.style.userSelect = prev.select
      body.style.cursor = prev.cursor
      if (dragging) setDrag(null)
      if (teardown.current === end) teardown.current = null
    }
    teardown.current = end

    const onMove = (ev: PointerEvent) => {
      if (!dragging) {
        if (Math.abs(ev.clientX - start.x) <= MOVE_TOLERANCE_PX && Math.abs(ev.clientY - start.y) <= MOVE_TOLERANCE_PX) return
        dragging = true
        body.style.userSelect = 'none'
        document.addEventListener('selectstart', noSelect)
        window.getSelection()?.removeAllRanges()
        stopEscape = listenEscape(document, () => {
          end()
          // The button is still down: the click comes at its release, not now.
          const arm = () => {
            window.removeEventListener('pointerup', arm, true)
            window.removeEventListener('pointercancel', arm, true)
            swallowClick()
          }
          window.addEventListener('pointerup', arm, true)
          window.addEventListener('pointercancel', arm, true)
        })
      }
      const zone = document.elementFromPoint(ev.clientX, ev.clientY)?.closest<HTMLElement>('[data-board-group]')
      const group = zone?.dataset.boardGroup
      const prev = over
      over = zone && group !== undefined ? { group, index: insertAt(zone, ev.clientY), allowed: latest.current.canDrop(fromGroup, group) } : null
      body.style.cursor = over && !over.allowed ? 'not-allowed' : 'grabbing'
      const changed =
        prev === null || over === null
          ? prev !== over
          : prev.group !== over.group || prev.index !== over.index || prev.allowed !== over.allowed
      if (!published || changed) {
        published = true
        setDrag({ taskId, fromGroup, over })
      }
    }

    const onUp = () => {
      const landed = dragging && over?.allowed ? over : null
      end()
      if (!dragging) return
      swallowClick()
      if (landed) latest.current.onDrop({ taskId, fromGroup, toGroup: landed.group, index: landed.index })
    }
    const onCancel = () => {
      const was = dragging
      end()
      if (was) swallowClick()
    }

    window.addEventListener('pointermove', onMove)
    window.addEventListener('pointerup', onUp, { once: true })
    window.addEventListener('pointercancel', onCancel, { once: true })
  }, [])

  const dragProps = useCallback(
    (taskId: number, groupKey: string) => ({ onPointerDown: (e: React.PointerEvent) => onPointerDown(e, taskId, groupKey) }),
    [onPointerDown],
  )

  return { drag, dragProps }
}
