/** The drop marker: a themed bar on a row's top or bottom edge. */
export function InsertionLine({ at }: { at: 'before' | 'after' }) {
  return (
    <div
      aria-hidden
      className={`pointer-events-none absolute inset-x-0 z-20 h-0.5 ${at === 'before' ? 'top-0' : 'bottom-0'}`}
      style={{ background: 'var(--rose-deep)' }}
    />
  )
}
