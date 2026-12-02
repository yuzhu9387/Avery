import { useEffect, useRef } from 'react'
import type { ReactNode, RefObject } from 'react'

/**
 * A small dropdown hung under `anchor` (the positioned wrapper that holds the
 * trigger button). Closes on an outside click or Escape. Clicks inside the anchor
 * are not "outside", so the trigger itself can toggle without a close/reopen race.
 */
export function Popover({
  anchor,
  open,
  onClose,
  children,
  align = 'right',
}: {
  anchor: RefObject<HTMLElement | null>
  open: boolean
  onClose: () => void
  children: ReactNode
  align?: 'left' | 'right'
}) {
  const panelRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    const onDown = (e: MouseEvent) => {
      const target = e.target as Node
      if (panelRef.current?.contains(target)) return
      if (anchor.current?.contains(target)) return
      onClose()
    }
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    document.addEventListener('mousedown', onDown)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onDown)
      document.removeEventListener('keydown', onKey)
    }
  }, [open, anchor, onClose])

  if (!open) return null
  return (
    <div
      ref={panelRef}
      className={`absolute top-full z-30 mt-1 min-w-[10rem] rounded-[8px] border border-line bg-surface py-1 shadow-lg ${
        align === 'right' ? 'right-0' : 'left-0'
      }`}
    >
      {children}
    </div>
  )
}
