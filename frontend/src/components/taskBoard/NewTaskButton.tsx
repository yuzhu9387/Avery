import { useRef, useState } from 'react'

import { errorMessage } from '../../api/client'
import { useCreateCategory } from '../../hooks/useCreateCategory'
import { useCreateTask } from '../../hooks/useTasks'
import { CategoryEditor } from '../CategoryEditor'
import { Modal } from '../Modal'
import { TaskForm } from '../TaskForm'
import { MENU_ROW } from './menuItem'
import { Popover } from './Popover'

const EDITOR_WIDTH = 288

/** Blue-outlined split button: the main part opens the New Task modal, the arrow
 *  opens a menu holding "New Group" (a category). */
export function NewTaskButton() {
  const wrapRef = useRef<HTMLDivElement>(null)
  const [taskOpen, setTaskOpen] = useState(false)
  const [menuOpen, setMenuOpen] = useState(false)
  const [anchor, setAnchor] = useState<{ left: number; top: number } | null>(null)
  const [groupOpen, setGroupOpen] = useState(false)
  const createTask = useCreateTask()

  const saveGroup = useCreateCategory(() => setGroupOpen(false))

  const openGroup = () => {
    const rect = wrapRef.current?.getBoundingClientRect()
    setAnchor(rect ? { left: Math.max(8, rect.right - EDITOR_WIDTH), top: rect.bottom + 8 } : null)
    saveGroup.reset()
    setMenuOpen(false)
    setGroupOpen(true)
  }

  const blue = 'border-[var(--mist-blue)] text-ink'
  return (
    <>
      <div ref={wrapRef} className="relative">
        <div className={`flex items-stretch overflow-hidden rounded-[8px] border-2 ${blue}`}>
          <button
            type="button"
            onClick={() => setTaskOpen(true)}
            className="px-3 py-1.5 text-sm font-medium transition-colors hover:bg-[var(--pale)]/50"
          >
            + New Task
          </button>
          <button
            type="button"
            aria-label="More new options"
            aria-haspopup="menu"
            aria-expanded={menuOpen}
            onClick={() => setMenuOpen((o) => !o)}
            className={`border-l px-2 text-xs transition-colors hover:bg-[var(--pale)]/50 ${blue}`}
          >
            ▾
          </button>
        </div>
        <Popover anchor={wrapRef} open={menuOpen} onClose={() => setMenuOpen(false)}>
          <button type="button" className={MENU_ROW} onClick={openGroup}>
            New Group
          </button>
        </Popover>
      </div>

      {/* Outside the `relative` wrapper: Modal is `absolute inset-0` and must size
          against the overlay's content column, not against this button. */}
      <Modal open={taskOpen} onClose={() => setTaskOpen(false)} title="New task">
        <TaskForm
          submitting={createTask.isPending}
          onCancel={() => setTaskOpen(false)}
          onSubmit={(body) => createTask.mutate(body, { onSuccess: () => setTaskOpen(false) })}
        />
      </Modal>

      {groupOpen && (
        <CategoryEditor
          anchor={anchor}
          isPending={saveGroup.isPending}
          error={errorMessage(saveGroup.error)}
          onClose={() => setGroupOpen(false)}
          onSave={(draft) => saveGroup.mutate(draft)}
        />
      )}
    </>
  )
}
