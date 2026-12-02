import { useRef, useState } from 'react'
import type { ReactNode } from 'react'

import type { SortSpec, StatusFilter, ViewName } from '../../api/types'
import type { BoardField } from '../../lib/taskBoard/fields'
import { IconFilter, IconGear, IconGroup, IconSort, IconStatus } from '../icons'
import { GroupMenu } from './GroupMenu'
import { NewTaskButton } from './NewTaskButton'
import { Popover } from './Popover'
import { SortMenu } from './SortMenu'
import { StatusMenu } from './StatusMenu'

const BTN =
  'flex h-8 w-8 items-center justify-center rounded-[8px] text-ink-muted transition-colors hover:bg-[var(--pale)]/50 hover:text-ink disabled:opacity-30 disabled:hover:bg-transparent'

function MenuButton({
  label,
  icon,
  disabled,
  children,
}: {
  label: string
  icon: ReactNode
  disabled?: boolean
  children: (close: () => void) => ReactNode
}) {
  const ref = useRef<HTMLDivElement>(null)
  const [open, setOpen] = useState(false)
  const close = () => setOpen(false)
  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        aria-label={label}
        title={label}
        aria-haspopup="menu"
        aria-expanded={open}
        disabled={disabled}
        onClick={() => setOpen((o) => !o)}
        className={`${BTN} ${open ? 'bg-[var(--pale)] text-ink' : ''}`}
      >
        {icon}
      </button>
      <Popover anchor={ref} open={open} onClose={close}>
        {children(close)}
      </Popover>
    </div>
  )
}

/**
 * Right-hand toolbar: status, filter, sort, group, fields, then New Task.
 * Filter and Fields are inert placeholders until Tasks 13 and 14 fill them in; the
 * Gantt-only Timeline toggle and settings gear are omitted until Task 18.
 */
export function Toolbar({
  view,
  status,
  onStatus,
  sort,
  groupBy,
  fields,
  onSort,
  onGroupBy,
}: {
  view: ViewName
  status: StatusFilter
  onStatus: (s: StatusFilter) => void
  /** Absent for the Date view, where sort does not apply. */
  sort: SortSpec | undefined
  groupBy: string | undefined
  fields: BoardField[]
  onSort: (s: SortSpec) => void
  onGroupBy: (key: string) => void
}) {
  return (
    <div className="flex items-center gap-1">
      <MenuButton label="Status" icon={<IconStatus />}>
        {(close) => (
          <StatusMenu
            status={status}
            onChange={(s) => {
              onStatus(s)
              close()
            }}
          />
        )}
      </MenuButton>
      {/* Task 13 */}
      <button type="button" aria-label="Filter" title="Filter" disabled className={BTN}>
        <IconFilter />
      </button>
      <MenuButton label="Sort" icon={<IconSort />} disabled={view === 'date' || !sort}>
        {() => sort && <SortMenu sort={sort} fields={fields} onChange={onSort} />}
      </MenuButton>
      {view !== 'date' && groupBy !== undefined && (
        <MenuButton label="Group" icon={<IconGroup />}>
          {(close) => (
            <GroupMenu
              groupBy={groupBy}
              fields={fields}
              onChange={(k) => {
                onGroupBy(k)
                close()
              }}
            />
          )}
        </MenuButton>
      )}
      {/* Task 14 */}
      <button type="button" aria-label="Fields" title="Fields" disabled className={BTN}>
        <IconGear />
      </button>
      <div className="ml-2">
        <NewTaskButton />
      </div>
    </div>
  )
}
