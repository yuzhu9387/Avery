import { useEffect } from 'react'

import { listenEscape } from '../../lib/escapeClose'
import { taskColor } from '../../lib/taskBoard/palette'
import { FieldError } from './FieldError'
import { fieldValue } from './fieldPatch'
import { useFieldSave, type FieldEditorProps } from './useFieldSave'

const PANEL_WIDTH = 224
const ROW = 'flex w-full items-center gap-2 px-3 py-1.5 text-left text-sm text-ink hover:bg-[var(--pale)]/50'

/** Single and multi select: a panel of the field's options hung from the clicked
 *  cell (`position: fixed`, so the List's horizontal scroller cannot clip it). Hidden
 *  options are offered only while a task already holds them, as selected rows. */
export function SelectEditor(props: FieldEditorProps) {
  const { task, field, anchor, onClose } = props
  const { save, pending, error } = useFieldSave(props)
  const multi = field.kind === 'multi_select'
  const stored = fieldValue(task, field)
  const selected = new Set<string>(
    multi ? (Array.isArray(stored) ? stored : []) : typeof stored === 'string' ? [stored] : [],
  )
  const options = (field.custom?.options ?? []).filter((o) => !o.hidden || selected.has(o.id))

  useEffect(() => (onClose ? listenEscape(document, onClose) : undefined), [onClose])

  const pick = (id: string) => {
    if (pending) return
    if (!multi) {
      if (selected.has(id)) onClose?.()
      else save(id)
      return
    }
    const next = selected.has(id) ? [...selected].filter((s) => s !== id) : [...selected, id]
    // The server wants a non-empty list; an empty selection is a clear.
    save(next.length === 0 ? null : next, false)
  }

  const left = Math.max(8, Math.min(anchor?.left ?? 16, window.innerWidth - PANEL_WIDTH - 8))
  const top = Math.max(8, Math.min(anchor?.top ?? 16, window.innerHeight - 320))

  return (
    <>
      <div className="fixed inset-0 z-40" onPointerDown={(e) => { e.stopPropagation(); onClose?.() }} />
      <div
        role="listbox"
        aria-label={field.label}
        aria-multiselectable={multi}
        className="fixed z-50 max-h-72 overflow-y-auto rounded-[8px] border border-line bg-surface py-1 shadow-lg"
        style={{ left, top, width: PANEL_WIDTH }}
        onPointerDown={(e) => e.stopPropagation()}
        onClick={(e) => e.stopPropagation()}
      >
        {options.map((o) => (
          <button
            key={o.id}
            type="button"
            role="option"
            aria-selected={selected.has(o.id)}
            disabled={pending}
            className={ROW}
            onClick={() => pick(o.id)}
          >
            <span className="size-2 shrink-0 rounded-full" style={{ background: taskColor(o.color) }} aria-hidden />
            <span className="flex-1 truncate">
              {o.name}
              {o.hidden ? ' (hidden)' : ''}
            </span>
            {selected.has(o.id) && <span aria-hidden>✓</span>}
          </button>
        ))}
        {options.length === 0 && <p className="px-3 py-1.5 text-sm text-ink-faint">No options</p>}
        {!multi && selected.size > 0 && (
          <button type="button" disabled={pending} className={`${ROW} border-t border-line text-ink-muted`} onClick={() => save(null)}>
            Clear
          </button>
        )}
        <div className="px-3">
          <FieldError message={error} />
        </div>
      </div>
    </>
  )
}
