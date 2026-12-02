import { useRef, useState } from 'react'

import type { CustomFieldValue, Priority } from '../../api/types'
import { parseMinutesInput, parseNumberInput, shouldCommitDate } from '../../lib/taskBoard/inputs'
import { FieldError } from './FieldError'
import { fieldValue } from './fieldPatch'
import { useFieldSave, type FieldEditorProps } from './useFieldSave'
import { SelectEditor } from './SelectEditor'

const INPUT =
  'w-full rounded-[5px] border bg-[var(--surface-raised)] px-1.5 py-0.5 text-sm text-ink outline-none'

/** A text / number / estimate input: Enter or blur commits, Escape cancels. */
function TypedInput(props: FieldEditorProps) {
  const { task, field, onClose } = props
  const { save, error } = useFieldSave(props)
  const stored = fieldValue(task, field)
  const initial = stored === null ? '' : String(stored)
  const [draft, setDraft] = useState(initial)
  const [invalid, setInvalid] = useState(false)
  // Escape closes the editor, and removing a focused input may still blur it; once
  // settled (committed or cancelled) a late blur must not commit again.
  const settled = useRef(false)

  const commit = () => {
    if (settled.current) return
    let value: CustomFieldValue | null
    if (field.kind === 'text') {
      value = draft.trim() === '' ? null : draft
    } else {
      const n = field.key === 'estimate' ? parseMinutesInput(draft) : parseNumberInput(draft)
      if (n === 'invalid') {
        setInvalid(true)
        return
      }
      value = n
    }
    setInvalid(false)
    if (draft === initial || (value === null && initial === '')) {
      settled.current = true
      onClose?.()
      return
    }
    settled.current = true
    save(value, true, () => {
      settled.current = false
    })
  }

  return (
    <div>
      <input
        autoFocus
        value={draft}
        inputMode={field.kind === 'text' ? undefined : 'decimal'}
        maxLength={field.kind === 'text' ? 2000 : undefined}
        placeholder={field.key === 'estimate' ? 'minutes' : undefined}
        aria-label={field.label}
        aria-invalid={invalid}
        onChange={(e) => {
          setDraft(e.target.value)
          setInvalid(false)
        }}
        onClick={(e) => e.stopPropagation()}
        onKeyDown={(e) => {
          e.stopPropagation()
          if (e.key === 'Enter' && !e.nativeEvent.isComposing) {
            e.preventDefault()
            commit()
          } else if (e.key === 'Escape') {
            settled.current = true
            onClose?.()
          }
        }}
        onBlur={commit}
        className={INPUT}
        style={{ borderColor: invalid ? 'var(--over)' : 'var(--line-strong)' }}
      />
      {invalid && <FieldError message="Enter a valid number" />}
      <FieldError message={error} />
    </div>
  )
}

function DateEditor(props: FieldEditorProps) {
  const { task, field, onClose } = props
  const { save, pending, error } = useFieldSave(props)
  const stored = fieldValue(task, field)
  const storedText = typeof stored === 'string' ? stored : ''
  // Local draft: `change` only updates it, because every segment edit of an already
  // full date (month "0" then "3") yields a complete but wrong date. Saving happens on
  // Enter or on leaving the editor, and only for a finished, changed date.
  const [draft, setDraft] = useState(storedText)
  const commit = () => {
    if (pending || !shouldCommitDate(draft, storedText)) return false
    save(draft)
    return true
  }
  return (
    <div>
      <div
        className="flex items-center gap-1"
        // Focus moving between the input and Clear stays inside the editor; only
        // leaving it commits (a complete changed draft) or closes (anything else).
        onBlur={(e) => {
          if (e.currentTarget.contains(e.relatedTarget as Node | null)) return
          if (!commit() && !pending && !error) onClose?.()
        }}
      >
        <input
          autoFocus
          type="date"
          aria-label={field.label}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onClick={(e) => e.stopPropagation()}
          onKeyDown={(e) => {
            e.stopPropagation()
            if (e.key === 'Escape') onClose?.()
            else if (e.key === 'Enter' && !e.nativeEvent.isComposing) {
              e.preventDefault()
              if (!commit()) onClose?.()
            }
          }}
          className={INPUT}
          style={{ borderColor: 'var(--line-strong)' }}
        />
        {stored !== null && (
          <button
            type="button"
            aria-label={`Clear ${field.label}`}
            disabled={pending}
            // Both are needed: Safari/Firefox don't focus a button on click, so mousedown
            // would blur the input (relatedTarget null) and unmount Clear before its click;
            // Tab still moves focus here, which the wrapper's relatedTarget check allows.
            onMouseDown={(e) => e.preventDefault()}
            onClick={() => save(null)}
            className="px-1 text-xs text-ink-faint hover:text-ink"
          >
            ✕
          </button>
        )}
      </div>
      <FieldError message={error} />
    </div>
  )
}

const PRIORITIES: Priority[] = ['high', 'normal', 'low']

function PriorityEditor(props: FieldEditorProps) {
  const { task, field, onClose } = props
  const { save, pending, error } = useFieldSave(props)
  return (
    <div>
      <select
        autoFocus
        aria-label={field.label}
        value={task.priority}
        onChange={(e) => !pending && save(e.target.value)}
        onBlur={() => !pending && !error && onClose?.()}
        onClick={(e) => e.stopPropagation()}
        onKeyDown={(e) => {
          e.stopPropagation()
          if (e.key === 'Escape') onClose?.()
        }}
        className={INPUT}
        style={{ borderColor: 'var(--line-strong)' }}
      >
        {PRIORITIES.map((p) => (
          <option key={p} value={p}>
            {p[0].toUpperCase() + p.slice(1)}
          </option>
        ))}
      </select>
      <FieldError message={error} />
    </div>
  )
}

function CheckboxEditor(props: FieldEditorProps) {
  const { task, field } = props
  const { save, pending, error } = useFieldSave(props)
  const checked = fieldValue(task, field) === true
  return (
    <div>
      <input
        type="checkbox"
        aria-label={field.label}
        checked={checked}
        disabled={pending}
        onChange={() => save(!checked, false)}
        onClick={(e) => e.stopPropagation()}
      />
      <FieldError message={error} />
    </div>
  )
}

/** One editor per field kind. Writes only through `useUpdateTask`. Escape cancels
 *  the edit and never reaches the Tasks overlay's own Escape handler. */
export function FieldEditor(props: FieldEditorProps) {
  switch (props.field.kind) {
    case 'text':
    case 'number':
      return <TypedInput {...props} />
    case 'date':
      return <DateEditor {...props} />
    case 'priority':
      return <PriorityEditor {...props} />
    case 'single_select':
    case 'multi_select':
      return <SelectEditor {...props} />
    case 'checkbox':
      return <CheckboxEditor {...props} />
    default:
      return null
  }
}
