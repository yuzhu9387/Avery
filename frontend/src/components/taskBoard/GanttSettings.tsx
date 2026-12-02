import type { GanttViewSettings } from '../../api/types'
import { TASK_COLOR_VARS, taskColor } from '../../lib/taskBoard/palette'

/** The Gantt gear's panel: bar display colour and the working-days switch. */
export function GanttSettings({
  color,
  workingDaysOnly,
  onChange,
}: {
  color: number
  workingDaysOnly: boolean
  onChange: (patch: Partial<Pick<GanttViewSettings, 'color' | 'working_days_only'>>) => void
}) {
  return (
    <div className="w-60 px-3 py-2 text-sm">
      <p className="mb-1.5 text-xs font-medium text-ink-faint">Display colour</p>
      <div className="mb-3 flex flex-wrap gap-1.5" role="group" aria-label="Display colour">
        {TASK_COLOR_VARS.map((_, i) => (
          <button
            key={i}
            type="button"
            aria-label={`Colour ${i + 1}`}
            aria-pressed={color === i}
            onClick={() => onChange({ color: i })}
            className="size-6 rounded-full border border-line"
            style={{
              background: taskColor(i),
              boxShadow: color === i ? '0 0 0 2px var(--surface), 0 0 0 3.5px var(--ink)' : undefined,
            }}
          />
        ))}
      </div>
      <label className="flex cursor-pointer items-center gap-2 text-ink">
        <input
          type="checkbox"
          checked={workingDaysOnly}
          onChange={(e) => onChange({ working_days_only: e.target.checked })}
        />
        Calculate working days only
      </label>
    </div>
  )
}
