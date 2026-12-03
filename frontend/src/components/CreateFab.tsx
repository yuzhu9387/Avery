/** The phone's floating "+": the one always-visible way to create, bottom right
 *  and clear of the iPhone home indicator. Above the grid's sticky headers (z-50),
 *  below the calendar panels (z-60) and the drawer (z-70). */
export function CreateFab({ onClick }: { onClick: () => void }) {
  return (
    <button
      type="button"
      aria-label="New"
      className="fixed right-5 z-[55] flex size-14 items-center justify-center rounded-full shadow-lg transition-transform active:scale-95"
      style={{
        bottom: 'calc(1.25rem + env(safe-area-inset-bottom))',
        background: 'var(--rose-deep)',
        color: 'var(--surface-raised)',
      }}
      onClick={onClick}
    >
      <svg width="26" height="26" viewBox="0 0 26 26" aria-hidden>
        <path d="M13 5v16M5 13h16" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" />
      </svg>
    </button>
  )
}
