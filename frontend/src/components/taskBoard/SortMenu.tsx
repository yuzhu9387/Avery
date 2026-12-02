import type { SortSpec } from '../../api/types'
import type { BoardField } from '../../lib/taskBoard/fields'
import { MENU_ROW } from './menuItem'

export function SortMenu({
  sort,
  fields,
  onChange,
}: {
  sort: SortSpec
  fields: BoardField[]
  onChange: (s: SortSpec) => void
}) {
  const dirButton = (key: string, dir: 'asc' | 'desc', glyph: string) => {
    const on = sort.key === key && sort.dir === dir
    return (
      <button
        type="button"
        aria-label={`Sort by ${key} ${dir === 'asc' ? 'ascending' : 'descending'}`}
        aria-pressed={on}
        onClick={(e) => {
          e.stopPropagation()
          onChange({ key, dir })
        }}
        className={`rounded px-1 text-xs ${on ? 'bg-[var(--pale)] text-ink' : 'text-ink-faint hover:text-ink'}`}
      >
        {glyph}
      </button>
    )
  }
  return (
    <>
      <button type="button" className={MENU_ROW} onClick={() => onChange({ key: 'custom', dir: 'asc' })}>
        <span className="w-4 text-xs">{sort.key === 'custom' ? '✓' : ''}</span>
        Custom
      </button>
      {fields
        .filter((f) => f.sortable)
        .map((f) => (
          <div key={f.key} className={`${MENU_ROW} cursor-pointer`}>
            <button
              type="button"
              className="flex flex-1 items-center gap-2 text-left"
              onClick={() => onChange({ key: f.key, dir: sort.key === f.key ? sort.dir : 'asc' })}
            >
              <span className="w-4 text-xs">{sort.key === f.key ? '✓' : ''}</span>
              {f.label}
            </button>
            {dirButton(f.key, 'asc', '↑')}
            {dirButton(f.key, 'desc', '↓')}
          </div>
        ))}
    </>
  )
}
