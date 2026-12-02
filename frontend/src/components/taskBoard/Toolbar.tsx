import { useRef, useState } from 'react'
import type { ReactNode } from 'react'

import type { FilterCondition, SortSpec, StatusFilter, ViewName } from '../../api/types'
import type { BoardContext } from '../../lib/taskBoard/derive'
import type { BoardField } from '../../lib/taskBoard/fields'
import { isActiveCondition } from '../../lib/taskBoard/filter'
import { IconFilter, IconGear, IconGroup, IconSort, IconStatus } from '../icons'
import { FilterPanel } from './FilterPanel'
import { GroupMenu } from './GroupMenu'
import { NewTaskButton } from './NewTaskButton'
import { Popover } from './Popover'
import { SortMenu } from './SortMenu'
import { StatusMenu } from './StatusMenu'

const BTN =
  'flex h-8 min-w-8 items-center justify-center rounded-[8px] text-ink-muted transition-colors hover:bg-[var(--pale)]/50 hover:text-ink disabled:opacity-30 disabled:hover:bg-transparent'

function MenuButton({
  label,
  icon,
  disabled,
  badge,
  children,
}: {
  label: string
  icon: ReactNode
  disabled?: boolean
  /** Count shown on the button when something is applied. */
  badge?: number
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
        {badge ? (
          <span className="ml-0.5 text-[10px] font-medium leading-none text-ink">{badge}</span>
        ) : null}
      </button>
      <Popover anchor={ref} open={open} onClose={close}>
        {children(close)}
      </Popover>
    </div>
  )
}

/**
 * Right-hand toolbar: status, filter, sort, group, fields, then New Task.
 * Fields is an inert placeholder until Task 14 fills it in; the
 * Gantt-only Timeline toggle and settings gear are omitted until Task 18.
 */
export function Toolbar({
  view,
  status,
  onStatus,
  sort,
  groupBy,
  fields,
  filters,
  ctx,
  onSort,
  onGroupBy,
  onFilters,
}: {
  view: ViewName
  status: StatusFilter
  onStatus: (s: StatusFilter) => void
  /** Absent for the Date view, where sort does not apply. */
  sort: SortSpec | undefined
  groupBy: string | undefined
  fields: BoardField[]
  filters: FilterCondition[]
  ctx: BoardContext
  onSort: (s: SortSpec) => void
  onGroupBy: (key: string) => void
  onFilters: (filters: FilterCondition[]) => void
}) {
  const activeFilters = filters.filter((c) => isActiveCondition(c, fields, ctx)).length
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
      <MenuButton label="Filter" icon={<IconFilter />} badge={activeFilters}>
        {() => <FilterPanel filters={filters} fields={fields} ctx={ctx} onChange={onFilters} />}
      </MenuButton>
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
