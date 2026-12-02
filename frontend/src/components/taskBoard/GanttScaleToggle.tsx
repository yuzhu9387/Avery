import type { GanttScale } from '../../lib/taskBoard/gantt'

const SCALES: { value: GanttScale; label: string }[] = [
  { value: 'days', label: 'Days' },
  { value: 'weeks', label: 'Weeks' },
  { value: 'months', label: 'Months' },
]

/** Days / Weeks / Months switch for the Gantt timeline, shown in the toolbar row. */
export function GanttScaleToggle({ scale, onChange }: { scale: GanttScale; onChange: (scale: GanttScale) => void }) {
  return (
    <div role="group" aria-label="Timeline scale" className="flex rounded-[8px] border border-line p-0.5 text-xs">
      {SCALES.map((s) => (
        <button
          key={s.value}
          type="button"
          aria-pressed={scale === s.value}
          onClick={() => onChange(s.value)}
          className={`rounded-[6px] px-2.5 py-1 ${
            scale === s.value ? 'bg-[var(--pale)] text-ink' : 'text-ink-muted hover:text-ink'
          }`}
        >
          {s.label}
        </button>
      ))}
    </div>
  )
}
