/** The round done/not-done toggle shared by List rows and Kanban cards. */
export function CompletionCircle({
  name,
  done,
  pending,
  onToggle,
}: {
  name: string
  done: boolean
  pending: boolean
  onToggle: () => void
}) {
  return (
    <button
      type="button"
      aria-label={done ? `Mark ${name} not done` : `Mark ${name} done`}
      aria-pressed={done}
      disabled={pending}
      onClick={onToggle}
      className="flex size-5 shrink-0 items-center justify-center rounded-full border text-[11px] leading-none"
      style={
        done
          ? { background: 'var(--pass)', borderColor: 'var(--pass)', color: 'var(--surface-raised)' }
          : { borderColor: 'var(--line-strong)' }
      }
    >
      {done ? '✓' : ''}
    </button>
  )
}
