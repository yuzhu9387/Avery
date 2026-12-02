import { useRef, useState } from 'react'

import type { Tag } from '../../api/types'
import { TagChip } from '../TagChip'

const AT_REST =
  'rounded-[6px] border border-transparent bg-transparent px-1.5 outline-none transition-colors hover:border-line hover:bg-[var(--pale)]/50 focus:border-line focus:bg-[var(--surface-raised)]'

/**
 * Text that edits in place over several lines. Reads as text at rest; Enter
 * saves (Shift+Enter starts a new line), Escape reverts, leaving the field saves.
 *
 * `rows` fixes its height: longer text scrolls inside the box instead of
 * stretching the page.
 */
export function InlineTextarea({
  value,
  onCommit,
  ariaLabel,
  placeholder,
  rows = 2,
  className = '',
  allowEmpty = true,
  disabled = false,
  autoFocus = false,
  onCancel,
}: {
  value: string
  onCommit: (next: string) => void
  ariaLabel: string
  placeholder?: string
  rows?: number
  className?: string
  allowEmpty?: boolean
  disabled?: boolean
  autoFocus?: boolean
  /** Called when the field is left without a change (Escape, or blur unchanged). */
  onCancel?: () => void
}) {
  const [draft, setDraft] = useState<string | null>(null)
  const cancelled = useRef(false)

  const commit = () => {
    if (cancelled.current) {
      cancelled.current = false
      onCancel?.()
      return
    }
    if (draft === null) {
      onCancel?.()
      return
    }
    const next = draft.trim()
    setDraft(null)
    if ((!next && !allowEmpty) || next === value) {
      onCancel?.()
      return
    }
    onCommit(next)
  }

  return (
    <textarea
      value={draft ?? value}
      rows={rows}
      placeholder={placeholder}
      aria-label={ariaLabel}
      disabled={disabled}
      autoFocus={autoFocus}
      onChange={(e) => setDraft(e.target.value)}
      onKeyDown={(e) => {
        e.stopPropagation()
        if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
          e.preventDefault()
          e.currentTarget.blur()
        } else if (e.key === 'Escape') {
          cancelled.current = true
          setDraft(null)
          e.currentTarget.blur()
          cancelled.current = false
        }
      }}
      onBlur={commit}
      className={`block w-full resize-none overflow-y-auto py-1 ${AT_REST} disabled:hover:border-transparent disabled:hover:bg-transparent ${className}`}
    />
  )
}

/** A date that edits in place. It saves when you leave the field or press Enter
 *  — not on every change, which a keyboard user typing a year would turn into a
 *  run of half-typed dates. Escape reverts. Clearing it sends `null` when
 *  `clearable`. */
export function InlineDate({
  value,
  onCommit,
  ariaLabel,
  min,
  max,
  clearable = false,
  disabled = false,
  className = '',
}: {
  value: string | null
  onCommit: (next: string | null) => void
  ariaLabel: string
  min?: string
  max?: string
  clearable?: boolean
  disabled?: boolean
  className?: string
}) {
  const [draft, setDraft] = useState<string | null>(null)
  const cancelled = useRef(false)

  const commit = () => {
    if (cancelled.current) {
      cancelled.current = false
      return
    }
    if (draft === null) return
    const next = draft || null
    setDraft(null)
    if (next === value) return
    if (next === null && !clearable) return
    onCommit(next)
  }

  return (
    <input
      type="date"
      value={draft ?? value ?? ''}
      min={min}
      max={max}
      aria-label={ariaLabel}
      disabled={disabled}
      onChange={(e) => setDraft(e.target.value)}
      onKeyDown={(e) => {
        if (e.key === 'Enter') {
          e.preventDefault()
          e.currentTarget.blur()
        } else if (e.key === 'Escape') {
          cancelled.current = true
          setDraft(null)
          e.currentTarget.blur()
          cancelled.current = false
        }
      }}
      onBlur={commit}
      className={`py-0.5 text-xs text-ink-muted tabular-nums ${AT_REST} disabled:hover:border-transparent disabled:hover:bg-transparent ${className}`}
    />
  )
}

/** The plan's category: shows as its chip, picks from a native list. */
export function CategoryPicker({
  tags,
  value,
  onChange,
  disabled = false,
}: {
  tags: Tag[]
  value: number | undefined
  onChange: (tagId: number | null) => void
  disabled?: boolean
}) {
  const current = tags.find((t) => t.id === value)
  return (
    <span className="relative inline-flex items-center">
      {current ? (
        <TagChip tag={current} size="xs" />
      ) : (
        <span className="rounded-full border border-dashed border-line px-2 py-px text-[11px] text-ink-faint">
          {disabled ? 'No category' : 'Add category'}
        </span>
      )}
      {!disabled && (
        <select
          aria-label="Category"
          value={value ?? ''}
          onChange={(e) => onChange(e.target.value ? Number(e.target.value) : null)}
          className="absolute inset-0 cursor-pointer opacity-0"
        >
          <option value="">No category</option>
          {tags.map((t) => (
            <option key={t.id} value={t.id}>
              {t.name}
            </option>
          ))}
        </select>
      )}
    </span>
  )
}
