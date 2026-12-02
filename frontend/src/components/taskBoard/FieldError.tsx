/** An inline server or validation message under an editor. */
export function FieldError({ message }: { message: string | null }) {
  if (!message) return null
  return (
    <p role="alert" className="mt-0.5 text-xs" style={{ color: 'var(--over)' }}>
      {message}
    </p>
  )
}
