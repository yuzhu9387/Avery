import { taskColor } from '../../lib/taskBoard/palette'

export function OptionChip({ name, color }: { name: string; color: number }) {
  return (
    <span
      className="inline-flex max-w-full items-center truncate rounded-full px-2 py-px text-xs text-ink"
      style={{ background: taskColor(color) }}
    >
      {name}
    </span>
  )
}
