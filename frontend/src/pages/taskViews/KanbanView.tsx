import { useMemo, useRef, useState } from 'react'

import { errorMessage } from '../../api/client'
import type { KanbanViewSettings } from '../../api/types'
import { CategoryEditor } from '../../components/CategoryEditor'
import { useCreateCategory } from '../../hooks/useCreateCategory'
import { useGroupDrop } from '../../hooks/useGroupDrop'
import { useSwipeGuard } from '../../hooks/useSwipeGuard'
import { useTags } from '../../hooks/useTags'
import { groupTasks, visibleGroups } from '../../lib/taskBoard/group'
import { COLUMN_WIDTH, KanbanColumn } from './KanbanColumn'
import type { TaskViewProps } from './types'

const EDITOR_WIDTH = 288

/** One full-height column per group, side by side, inside a fixed frame that fills
 *  the panel. The board scrolls sideways inside the frame and each column scrolls its
 *  own cards; the page itself never scrolls sideways. */
export function KanbanView({ tasks, fields, ctx, settings, filtering }: TaskViewProps<KanbanViewSettings>) {
  const tagsQuery = useTags(true)
  const scrollRef = useRef<HTMLDivElement>(null)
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
    () => visibleGroups(groupTasks(tasks, settings.group_by, { tags: tagsQuery.data ?? [], fields, ctx }), filtering),
    [tasks, settings.group_by, tagsQuery.data, fields, ctx, filtering],
  )
  const { drag, dragProps, dropError } = useGroupDrop({ groups, tasks, settings, fields })

  useSwipeGuard(scrollRef, !tagsQuery.isLoading)

  if (tagsQuery.isLoading) return <p className="text-sm text-ink-faint">Loading tasks…</p>

  return (
    <div
      ref={scrollRef}
      className="flex min-h-0 flex-1 flex-col overflow-x-auto overflow-y-hidden overscroll-x-none rounded-[12px] border border-line bg-surface"
    >
      <div className="flex min-h-0 w-max flex-1 gap-3 p-3">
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
          className="shrink-0 self-start rounded-[12px] border border-dashed border-line px-3 py-2 text-left text-sm text-ink-faint hover:text-ink"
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
