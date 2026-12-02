/**
 * Calls `onClose` on Escape and stops the event there. Listens on `document` so the
 * event is stopped before it bubbles to the `window` listener that
 * `CalendarOverlayShell` uses to close the whole overlay: a popover, modal or editor
 * on top must close alone. Returns the cleanup function.
 */
export function listenEscape(target: Document | EventTarget, onClose: () => void): () => void {
  const onKey = (e: Event) => {
    if ((e as KeyboardEvent).key !== 'Escape') return
    e.stopPropagation()
    onClose()
  }
  target.addEventListener('keydown', onKey)
  return () => target.removeEventListener('keydown', onKey)
}
