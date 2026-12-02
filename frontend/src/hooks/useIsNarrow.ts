import { useSyncExternalStore } from 'react'

/** Below Tailwind's `md` breakpoint: the phone layout (full-width grid, drawer). */
export const NARROW_QUERY = '(max-width: 767px)'

function subscribe(onChange: () => void): () => void {
  if (typeof window === 'undefined' || !window.matchMedia) return () => {}
  const query = window.matchMedia(NARROW_QUERY)
  query.addEventListener('change', onChange)
  return () => query.removeEventListener('change', onChange)
}

function snapshot(): boolean {
  return typeof window !== 'undefined' && !!window.matchMedia && window.matchMedia(NARROW_QUERY).matches
}

/** Whether the viewport is phone-narrow. Live: rotating the phone or resizing the
 *  window switches layouts without a reload. */
export function useIsNarrow(): boolean {
  return useSyncExternalStore(subscribe, snapshot, () => false)
}
