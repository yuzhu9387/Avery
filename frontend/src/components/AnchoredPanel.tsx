import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'

import { listenEscape } from '../lib/escapeClose'

const GAP = 8
const MARGIN = 12

export interface PanelBox {
  left: number
  top: number
}

/** Where a `width`×`height` panel goes next to `anchor`, inside a viewport of
 *  `vw`×`vh`: to the right if it fits, else to the left, else below; then
 *  clamped so no edge leaves the screen. */
export function placeBeside(
  anchor: { left: number; right: number; top: number; bottom: number },
  width: number,
  height: number,
  vw: number,
  vh: number,
): PanelBox {
  let left: number
  let top = anchor.top
  if (anchor.right + GAP + width <= vw - MARGIN) left = anchor.right + GAP
  else if (anchor.left - GAP - width >= MARGIN) left = anchor.left - GAP - width
  else {
    left = anchor.left
    top = anchor.bottom + GAP
  }
  left = Math.max(MARGIN, Math.min(left, vw - MARGIN - width))
  top = Math.max(MARGIN, Math.min(top, vh - MARGIN - height))
  return { left, top }
}

/**
 * A panel that opens beside an element on the page and follows it on scroll and
 * resize. `anchor` is a CSS selector, re-resolved on every layout, so the panel
 * stays put next to an element React re-rendered or moved. Closes on Escape or a
 * click anywhere outside it.
 */
export function AnchoredPanel({
  anchor,
  width = 320,
  label,
  onClose,
  children,
  consumeOutsideClick = false,
}: {
  anchor: string
  width?: number
  label: string
  onClose: () => void
  children: ReactNode
  /** When true, a press outside the panel only closes it: the press (and the click
   *  it becomes) is swallowed, so whatever sits underneath — an empty calendar slot,
   *  a day cell — does not also act on it. Presses on `[data-panel-anchor]` elements
   *  still go through, so another card can swap the panel. */
  consumeOutsideClick?: boolean
}) {
  const ref = useRef<HTMLDivElement>(null)
  const [box, setBox] = useState<PanelBox | null>(null)

  useLayoutEffect(() => {
    const place = () => {
      const el = document.querySelector(anchor)
      const panel = ref.current
      if (!panel) return
      const height = panel.offsetHeight
      const vw = window.innerWidth
      const vh = window.innerHeight
      // On a phone the panel is narrowed to the screen (see `maxWidth` below), and
      // placement must use the width it will actually have.
      const w = Math.min(width, vw - 2 * MARGIN)
      const r = el?.getBoundingClientRect()
      const next = r
        ? placeBeside(r, w, height, vw, vh)
        : { left: Math.max(MARGIN, (vw - w) / 2), top: Math.max(MARGIN, (vh - height) / 2) }
      // This runs after every render; only a real move may set state, or it loops.
      setBox((prev) => (prev && prev.left === next.left && prev.top === next.top ? prev : next))
    }
    place()
    // Content can grow (a validation line appears), and the anchor can move when
    // the draft re-renders the row it sits in.
    const ro = new ResizeObserver(place)
    if (ref.current) ro.observe(ref.current)
    window.addEventListener('scroll', place, true)
    window.addEventListener('resize', place)
    return () => {
      ro.disconnect()
      window.removeEventListener('scroll', place, true)
      window.removeEventListener('resize', place)
    }
  })

  useEffect(() => {
    // On `document`, stopped there: Escape closes this panel alone, not also a
    // calendar overlay (Tasks, Routine) listening on `window` underneath.
    const stopEscape = listenEscape(document, onClose)
    const onDown = (e: PointerEvent) => {
      const target = e.target as Node
      if (ref.current?.contains(target)) return
      // A click on the anchor itself (or another block) is handled by its own
      // button; closing here first would just re-open the panel.
      if ((target as Element).closest?.('[data-panel-anchor]')) return
      if (consumeOutsideClick) {
        // Capture phase on window runs before any handler on the page, so stopping
        // here keeps the press from reaching them; the click that follows the press
        // is swallowed too (briefly — a press that never becomes a click must not
        // leave a trap for an unrelated click later).
        e.stopPropagation()
        const swallow = (ev: Event) => {
          ev.stopPropagation()
          ev.preventDefault()
        }
        window.addEventListener('click', swallow, { capture: true, once: true })
        window.setTimeout(() => window.removeEventListener('click', swallow, { capture: true }), 600)
      }
      onClose()
    }
    window.addEventListener('pointerdown', onDown, { capture: consumeOutsideClick })
    return () => {
      stopEscape()
      window.removeEventListener('pointerdown', onDown, { capture: consumeOutsideClick })
    }
  }, [onClose, consumeOutsideClick])

  return (
    <div
      ref={ref}
      role="dialog"
      aria-label={label}
      className="fixed z-50 max-h-[calc(100vh-24px)] overflow-y-auto border border-line p-4"
      style={{
        left: box?.left ?? -9999,
        top: box?.top ?? 0,
        width,
        maxWidth: `calc(100vw - ${2 * MARGIN}px)`,
        background: 'var(--surface-raised)',
        borderRadius: 'var(--radius)',
        boxShadow: 'var(--shadow-card)',
      }}
    >
      {children}
    </div>
  )
}
