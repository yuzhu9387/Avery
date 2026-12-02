import { useMemo, useState } from 'react'

import { errorMessage } from '../../api/client'
import type { KanbanViewSettings } from '../../api/types'
import { CategoryEditor } from '../../components/CategoryEditor'
import { useCreateCategory } from '../../hooks/useCreateCategory'
import { useGroupDrop } from '../../hooks/useGroupDrop'
import { useTags } from '../../hooks/useTags'
import { groupTasks } from '../../lib/taskBoard/group'
import { COLUMN_WIDTH, KanbanColumn } from './KanbanColumn'
import type { TaskViewProps } from './types'

const EDITOR_WIDTH = 288

/** One column per group, side by side. The board scrolls sideways inside the view;
 *  the page itself never does. */
export function KanbanView({ tasks, fields, ctx, settings }: TaskViewProps<KanbanViewSettings>) {
  const tagsQuery = useTags(true)
  const [groupOpen, setGroupOpen] = useState(false)
  const [anchor, setAnchor] = useState<{ left: number; top: number } | null>(null)
  const createCategory = useCreateCategory(() => setGroupOpen(false))

  // Card fields that no longer exist are skipped.
  const cardFields = useMemo(
    () =>
      settings.card_fields.flatMap((key) => {
        const f = fields.find((x) => x.key === key)
        return f ? [f] : []
      }),
    [settings.card_fields, fields],
  )
  // Archived tags are passed too, so a task in an archived category lands in its
  // trailing muted column instead of disappearing.
  const groups = useMemo(
    () => groupTasks(tasks, settings.group_by, { tags: tagsQuery.data ?? [], fields, ctx }),
    [tasks, settings.group_by, tagsQuery.data, fields, ctx],
  )
  const { drag, dragProps, dropError } = useGroupDrop({ groups, tasks, settings, fields })

  if (tagsQuery.isLoading) return <p className="text-sm text-ink-faint">Loading tasks…</p>

  return (
    <div className="overflow-x-auto pb-2">
      <div className="flex w-max items-start gap-3">
        {groups.map((group) => (
          <KanbanColumn
            key={group.key}
            group={group}
            cardFields={cardFields}
            ctx={ctx}
            drag={drag}
            dragProps={dragProps}
            dropError={dropError}
          />
        ))}
        <button
          type="button"
          onClick={(e) => {
            const r = e.currentTarget.getBoundingClientRect()
            setAnchor({ left: Math.max(8, Math.min(r.left, window.innerWidth - EDITOR_WIDTH - 16)), top: r.bottom + 8 })
            createCategory.reset()
            setGroupOpen(true)
          }}
          className="shrink-0 rounded-[12px] border border-dashed border-line px-3 py-2 text-left text-sm text-ink-faint hover:text-ink"
          style={{ width: COLUMN_WIDTH }}
        >
          + New group
        </button>
      </div>

      {groupOpen && (
        <CategoryEditor
          anchor={anchor}
          isPending={createCategory.isPending}
          error={errorMessage(createCategory.error)}
          onClose={() => setGroupOpen(false)}
          onSave={(draft) => createCategory.mutate(draft)}
        />
      )}
    </div>
  )
}
