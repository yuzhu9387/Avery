import type { ViewName } from '../../api/types'

const TABS: { view: ViewName; label: string }[] = [
  { view: 'list', label: 'List' },
  { view: 'kanban', label: 'Kanban' },
  { view: 'gantt', label: 'Gantt' },
  { view: 'date', label: 'Date' },
]

export function ViewTabs({ active, onChange }: { active: ViewName; onChange: (v: ViewName) => void }) {
  return (
    <div role="tablist" aria-label="Task views" className="flex items-center gap-1">
      {TABS.map((t) => {
        const on = t.view === active
        return (
          <button
            key={t.view}
            type="button"
            role="tab"
            aria-selected={on}
            onClick={() => onChange(t.view)}
            className={`rounded-[8px] px-3 py-1.5 text-sm transition-colors ${
              on ? 'bg-[var(--pale)] font-medium text-ink' : 'text-ink-faint hover:text-ink'
            }`}
          >
            {t.label}
          </button>
        )
      })}
    </div>
  )
}
