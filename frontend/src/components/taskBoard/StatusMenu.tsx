import type { StatusFilter } from '../../api/types'
import { MENU_ROW } from './menuItem'

const OPTIONS: { value: StatusFilter; label: string }[] = [
  { value: 'ongoing', label: 'Ongoing' },
  { value: 'completed', label: 'Completed' },
  { value: 'all', label: 'All tasks' },
]

export function StatusMenu({ status, onChange }: { status: StatusFilter; onChange: (s: StatusFilter) => void }) {
  return (
    <>
      {OPTIONS.map((o) => (
        <button key={o.value} type="button" className={MENU_ROW} onClick={() => onChange(o.value)}>
          <span className="w-4 text-xs">{o.value === status ? '✓' : ''}</span>
          {o.label}
        </button>
      ))}
    </>
  )
}
