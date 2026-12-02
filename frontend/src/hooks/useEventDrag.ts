import { useCallback, useEffect, useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'

import { moveEvent, updateEvent } from '../api/events'
import { updateTask } from '../api/tasks'
import { invalidateCalendar } from '../api/invalidate'
import type { AveryEvent } from '../api/types'
import type { CalendarItem } from '../lib/calendarItems'
import type { GestureOrigin } from './useCardGestures'
import { dayColumnDelta, resolveDrag, taskPatchFromDrag } from '../lib/drag'
import type { DragPlan, TaskTimePatch } from '../lib/drag'
import { setDragLock } from '../lib/dragLock'
import { pxToMinutes } from '../lib/geometry'

/** A live pointer offset for whichever event is mid-drag. Purely visual — the
 *  authoritative bounds only change once the pointer lifts and the mutation lands. */
export interface DragDraft {
  eventId: number
  kind: 'move' | 'resize'
  edge?: 'start' | 'end'
  dx: number
  dy: number
}

/**
 * Ends a drag when its pointer lifts or is cancelled anywhere, as a safety net
 * behind the captured element's own listeners. If that element leaves the DOM
 * mid-drag (a re-render replaced it), its capture is lost and its listeners never
 * hear the end — leaving the drag lock on, which blocks touch scrolling of the grid.
 * Registered after the element's listeners, so on a normal drop the element's
 * handler (which commits) runs first and this finds the drag already finished.
 * Returns the function that removes it.
 */
function endDragWithPointer(pointerId: number, finish: () => void): () => void {
  const onEnd = (ev: PointerEvent) => {
    if (ev.pointerId === pointerId) finish()
  }
  window.addEventListener('pointerup', onEnd)
  window.addEventListener('pointercancel', onEnd)
  return () => {
    window.removeEventListener('pointerup', onEnd)
    window.removeEventListener('pointercancel', onEnd)
  }
}

/**
 * Binds pointer gestures on the week grid to the pure planner in `lib/drag.ts`.
 *
 * The live pixel offset lives in state so the dragged block follows the cursor
 * without refetching. The mutation only fires once, on pointer-up, after
 * `resolveDrag` turns the gesture into a request — or decides nothing moved, in
 * which case this does nothing and the gesture reads as a click.
 *
 * Takes `pxPerHour` rather than reading `GRID.basePxPerHour` directly so drag math
 * stays correct at any zoom level.
 */
export function useEventDrag(pxPerHour: number) {
  const queryClient = useQueryClient()
  const [draft, setDraft] = useState<DragDraft | null>(null)
  // Leaving the page mid-drag must not leave the grid unable to scroll by touch.
  useEffect(() => () => setDragLock(false), [])

  // Every key an event is visible through — see invalidateCalendar for why all of them.
  const settle = useCallback(() => invalidateCalendar(queryClient), [queryClient])

  const move = useMutation({
    mutationFn: ({ id, start_at }: { id: number; start_at: string }) => moveEvent(id, start_at),
    onSettled: settle,
  })

  const patch = useMutation({
    mutationFn: ({ id, body }: { id: number; body: Partial<AveryEvent> }) =>
      updateEvent(id, body),
    onSettled: settle,
  })

  // A timed task stores a start and a length, not an end: the same gesture plan is
  // translated into its own fields (see taskPatchFromDrag).
  const patchTask = useMutation({
    mutationFn: ({ id, body }: { id: number; body: TaskTimePatch }) => updateTask(id, body),
    onSettled: settle,
  })
  const commit = useCallback(
    (item: CalendarItem, plan: DragPlan) => {
      if (item.kind === 'task' && item.taskId !== null) {
        patchTask.mutate({ id: item.taskId, body: taskPatchFromDrag(item, plan) })
      } else if (plan.kind === 'move') {
        move.mutate({ id: item.id, start_at: plan.start_at })
      } else {
        patch.mutate({ id: item.id, body: plan.body })
      }
    },
    [move, patch, patchTask],
  )

  const beginMove = useCallback(
    (event: CalendarItem, origin: GestureOrigin) => {
      const el = origin.el
      // `closest`, not `parentElement`. The card's parent is a `display: contents`
      // wrapper (WeekGrid groups the card with its resize handles), and such an
      // element generates no box — `getBoundingClientRect()` on it is all zeros. That
      // made `columnWidth` 0, which the guard in `dayColumnDelta` turns into "no day
      // change", so dragging only ever adjusted the time within the original day.
      // Measured live rather than assumed so the shift stays right across window
      // resizes and zoom changes.
      const columnRect = el.closest('[data-day-column]')?.getBoundingClientRect()
      const columnLeft = columnRect?.left ?? 0
      const columnWidth = columnRect?.width ?? 0
      const originX = origin.clientX
      const originY = origin.clientY

      // Pointer capture lets this element keep receiving move/up events once the
      // cursor leaves the card's bounds.
      el.setPointerCapture(origin.pointerId)
      setDragLock(true)
      setDraft({ eventId: event.id, kind: 'move', dx: 0, dy: 0 })

      const handleMove = (ev: PointerEvent) => {
        setDraft({ eventId: event.id, kind: 'move', dx: ev.clientX - originX, dy: ev.clientY - originY })
      }

      let finished = false
      const finish = () => {
        if (finished) return
        finished = true
        el.removeEventListener('pointermove', handleMove)
        el.removeEventListener('pointerup', handleUp)
        el.removeEventListener('pointercancel', handleCancel)
        stopSafetyNet()
        try {
          el.releasePointerCapture(origin.pointerId)
        } catch {
          // The pointer is already gone on a cancel; releasing it again is not an error.
        }
        setDragLock(false)
        setDraft(null)
      }

      const handleUp = (ev: PointerEvent) => {
        const deltaMinutes = pxToMinutes(ev.clientY - originY, pxPerHour)
        const deltaDays = dayColumnDelta(ev.clientX, columnLeft, columnWidth)
        finish()
        const plan = resolveDrag(event, { kind: 'move', deltaMinutes, deltaDays })
        if (!plan || plan.kind !== 'move') return
        commit(event, plan)
      }

      // A cancelled gesture must clear the draft. Without this the card stays drawn at
      // a time it does not occupy until the next render.
      const handleCancel = () => finish()
      const stopSafetyNet = endDragWithPointer(origin.pointerId, finish)

      el.addEventListener('pointermove', handleMove)
      el.addEventListener('pointerup', handleUp, { once: true })
      el.addEventListener('pointercancel', handleCancel, { once: true })
    },
    [commit, pxPerHour],
  )

  const onPointerDownResize = useCallback(
    (event: CalendarItem) => (e: React.PointerEvent, edge: 'start' | 'end') => {
      const el = e.currentTarget as HTMLElement
      const originY = e.clientY
      const pointerId = e.pointerId

      el.setPointerCapture(pointerId)
      setDragLock(true)
      setDraft({ eventId: event.id, kind: 'resize', edge, dx: 0, dy: 0 })

      const handleMove = (ev: PointerEvent) => {
        setDraft({ eventId: event.id, kind: 'resize', edge, dx: 0, dy: ev.clientY - originY })
      }

      let finished = false
      const finish = () => {
        if (finished) return
        finished = true
        el.removeEventListener('pointermove', handleMove)
        el.removeEventListener('pointerup', handleUp)
        el.removeEventListener('pointercancel', handleCancel)
        stopSafetyNet()
        try {
          el.releasePointerCapture(pointerId)
        } catch {
          // The pointer is already gone on a cancel; releasing it again is not an error.
        }
        setDragLock(false)
        setDraft(null)
      }

      const handleUp = (ev: PointerEvent) => {
        const deltaMinutes = pxToMinutes(ev.clientY - originY, pxPerHour)
        finish()
        const plan = resolveDrag(event, { kind: 'resize', edge, deltaMinutes })
        if (!plan || plan.kind !== 'patch') return
        commit(event, plan)
      }

      // A cancelled gesture must clear the draft, for the same reason as beginMove.
      const handleCancel = () => finish()
      const stopSafetyNet = endDragWithPointer(pointerId, finish)

      el.addEventListener('pointermove', handleMove)
      el.addEventListener('pointerup', handleUp, { once: true })
      el.addEventListener('pointercancel', handleCancel, { once: true })
    },
    [commit, pxPerHour],
  )

  return { draft, beginMove, onPointerDownResize }
}
