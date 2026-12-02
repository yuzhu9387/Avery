import { useEffect, useRef, useState } from 'react'

import { errorMessage } from '../../api/client'
import type { TaskField } from '../../api/types'
import { useTaskFields, useUpdateTaskField } from '../../hooks/useTaskFields'
import { moveColumn, panelOrder, toggleColumn } from '../../lib/taskBoard/columns'
import { FIELD_TYPE_LABELS } from '../../lib/taskBoard/fieldTypes'
import type { BoardField } from '../../lib/taskBoard/fields'
import { IconEye, IconEyeOff, IconGrip } from '../icons'
import { InlineText } from '../InlineText'
import { FieldForm } from './FieldForm'
import { MENU_ROW } from './menuItem'

type Page = { kind: 'list' } | { kind: 'create' } | { kind: 'options'; field: TaskField }

const ICON_BTN = 'px-1 text-ink-faint hover:text-ink disabled:opacity-30'
const TEXT_BTN = 'shrink-0 px-1 text-xs text-ink-muted hover:text-ink'

function BackHeader({ title, onBack }: { title: string; onBack: () => void }) {
  return (
    <div className="flex items-center gap-1 px-3 py-1.5">
      <button type="button" aria-label="Back" onClick={onBack} className={`${ICON_BTN} text-base`}>
        ‹
      </button>
      <h2 className="text-sm font-medium text-ink">{title}</h2>
    </div>
  )
}

/**
 * "Customize" panel: which fields are columns (or Kanban card fields) and in what
 * order, plus custom field management. `columns` is the active view's visible key
 * list (the Date view's row fields included). Adding a field or form
 * renders as a sub-page of this one popover so Escape only ever has one layer.
 */
export function FieldsPanel({
  fields,
  columns,
  onColumns,
}: {
  fields: BoardField[]
  columns: string[]
  onColumns: (cols: string[]) => void
}) {
  const allFields = useTaskFields()
  const update = useUpdateTaskField()
  const [page, setPage] = useState<Page>({ kind: 'list' })
  const [showHidden, setShowHidden] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [dragKey, setDragKey] = useState<string | null>(null)

  // Writes finish after an await; read the columns as they are by then, not as
  // they were when the click happened.
  const colsRef = useRef(columns)
  useEffect(() => {
    colsRef.current = columns
  }, [columns])
  const addColumn = (key: string) => {
    onColumns(toggleColumn(colsRef.current, key, true))
  }

  const run = async (op: () => Promise<unknown>) => {
    setError(null)
    try {
      await op()
    } catch (e) {
      setError(errorMessage(e))
    }
  }

  if (page.kind === 'create') {
    return (
      <div className="w-[22rem] max-w-[85vw]">
        <BackHeader title="Add custom field" onBack={() => setPage({ kind: 'list' })} />
        <FieldForm
          onDone={(created) => {
            if (created) addColumn(`cf:${created.id}`)
            setPage({ kind: 'list' })
          }}
        />
      </div>
    )
  }
  if (page.kind === 'options') {
    return (
      <div className="w-[22rem] max-w-[85vw]">
        <BackHeader title={`Options: ${page.field.name}`} onBack={() => setPage({ kind: 'list' })} />
        <FieldForm field={page.field} onDone={() => setPage({ kind: 'list' })} />
      </div>
    )
  }

  const { visible, hidden } = panelOrder(fields, columns)
  const rows = [...visible, ...hidden]
  const hiddenFields = (allFields.data ?? []).filter((f) => f.hidden)

  const rename = (f: TaskField, name: string) =>
    run(() => update.mutateAsync({ id: f.id, body: { name } }))
  const hideField = (f: TaskField) =>
    run(() => update.mutateAsync({ id: f.id, body: { hidden: true } }))
  const unhideField = (f: TaskField) =>
    run(async () => {
      await update.mutateAsync({ id: f.id, body: { hidden: false } })
      addColumn(`cf:${f.id}`)
    })

  const step = (key: string, delta: -1 | 1) => {
    const other = columns[columns.indexOf(key) + delta]
    if (other) onColumns(moveColumn(columns, key, other))
  }

  return (
    <div className="w-[22rem] max-w-[85vw] py-1">
      <h2 className="px-3 py-1.5 text-sm font-medium text-ink">Customize</h2>
      <ul>
        {rows.map((f) => {
          const on = columns.includes(f.key)
          return (
            <li
              key={f.key}
              onDragOver={(e) => dragKey && on && e.preventDefault()}
              onDrop={(e) => {
                e.preventDefault()
                if (dragKey && on) onColumns(moveColumn(columns, dragKey, f.key))
                setDragKey(null)
              }}
              className={`flex items-center gap-1 px-3 py-1 hover:bg-[var(--pale)]/50 ${
                dragKey === f.key ? 'opacity-50' : ''
              }`}
            >
              <>
                  <button
                    type="button"
                    draggable={on}
                    disabled={!on}
                    aria-label={`Reorder ${f.label}`}
                    onDragStart={() => setDragKey(f.key)}
                    onDragEnd={() => setDragKey(null)}
                    onKeyDown={(e) => {
                      if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
                        e.preventDefault()
                        step(f.key, e.key === 'ArrowUp' ? -1 : 1)
                      }
                    }}
                    className={`${ICON_BTN} cursor-grab`}
                  >
                    <IconGrip />
                  </button>
                  <button
                    type="button"
                    aria-label={on ? `Hide ${f.label} column` : `Show ${f.label} column`}
                    aria-pressed={on}
                    onClick={() => onColumns(toggleColumn(columns, f.key, !on))}
                    className={ICON_BTN}
                  >
                    {on ? <IconEye /> : <IconEyeOff />}
                  </button>
              </>
              {f.custom ? (
                <InlineText
                  value={f.label}
                  ariaLabel={`Rename ${f.label}`}
                  onCommit={(name) => void rename(f.custom!, name)}
                  className="text-sm text-ink"
                />
              ) : (
                <span className={`flex-1 truncate px-1 text-sm ${on ? 'text-ink' : 'text-ink-muted'}`}>
                  {f.label}
                </span>
              )}
              {f.custom && (
                <>
                  <span className="shrink-0 text-xs text-ink-faint">{FIELD_TYPE_LABELS[f.custom.type]}</span>
                  {(f.custom.type === 'single_select' || f.custom.type === 'multi_select') && (
                    <button
                      type="button"
                      onClick={() => setPage({ kind: 'options', field: f.custom! })}
                      className={TEXT_BTN}
                    >
                      Options
                    </button>
                  )}
                  <button type="button" onClick={() => void hideField(f.custom!)} className={TEXT_BTN}>
                    Hide
                  </button>
                </>
              )}
            </li>
          )
        })}
      </ul>
      {error && (
        <p role="alert" className="px-3 py-1 text-xs text-ink">
          {error}
        </p>
      )}
      <button type="button" onClick={() => setPage({ kind: 'create' })} className={`${MENU_ROW} justify-between`}>
        Add custom field <span aria-hidden>›</span>
      </button>
      {hiddenFields.length > 0 && (
        <div className="border-t border-line">
          <button
            type="button"
            aria-expanded={showHidden}
            onClick={() => setShowHidden((s) => !s)}
            className={MENU_ROW}
          >
            <span aria-hidden>{showHidden ? '▾' : '▸'}</span> Hidden fields ({hiddenFields.length})
          </button>
          {showHidden &&
            hiddenFields.map((f) => (
              <div key={f.id} className="flex items-center gap-2 px-3 py-1">
                <span className="flex-1 truncate text-sm text-ink-muted">{f.name}</span>
                <span className="shrink-0 text-xs text-ink-faint">{FIELD_TYPE_LABELS[f.type]}</span>
                <button type="button" onClick={() => void unhideField(f)} className={TEXT_BTN}>
                  Unhide
                </button>
              </div>
            ))}
        </div>
      )}
    </div>
  )
}
