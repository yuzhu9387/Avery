import type { BoardField } from '../../lib/taskBoard/fields'
import { MENU_ROW } from './menuItem'

export function GroupMenu({
  groupBy,
  fields,
  onChange,
}: {
  groupBy: string
  fields: BoardField[]
  onChange: (key: string) => void
}) {
  // Category leads (as "Custom group"); the rest follow in catalogue order.
  const rows = fields
    .filter((f) => f.groupable)
    .map((f) => ({ key: f.key as string, label: f.key === 'category' ? 'Custom group' : f.label }))
    .sort((a, b) => (a.key === 'category' ? -1 : b.key === 'category' ? 1 : 0))
  return (
    <>
      {rows.map((r) => (
        <button key={r.key} type="button" className={MENU_ROW} onClick={() => onChange(r.key)}>
          <span className="w-4 text-xs">{r.key === groupBy ? '✓' : ''}</span>
          {r.label}
        </button>
      ))}
    </>
  )
}
