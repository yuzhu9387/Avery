import { useRef, useState } from 'react'
import type { ReactNode } from 'react'

import type { FilterCondition, GanttViewSettings, SortSpec, StatusFilter, ViewName } from '../../api/types'
import type { BoardContext } from '../../lib/taskBoard/derive'
import type { BoardField } from '../../lib/taskBoard/fields'
import { isActiveCondition } from '../../lib/taskBoard/filter'
import { IconFilter, IconGear, IconGroup, IconSliders, IconSort, IconStatus, IconTimeline } from '../icons'
import { FilterPanel } from './FilterPanel'
import { FieldsPanel } from './FieldsPanel'
import { GanttScaleToggle } from './GanttScaleToggle'
import { GanttSettings } from './GanttSettings'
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
 * On the Gantt view it also carries the Days/Weeks/Months switch, the Timeline
 * toggle and the Gantt settings gear.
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
  columns,
  onColumns,
  onSort,
  onGroupBy,
  onFilters,
  gantt,
  onGantt,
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
  /** Visible field keys of the active view (`card_fields` in Kanban, row fields in Date). */
  columns: string[]
  onColumns: (cols: string[]) => void
  onSort: (s: SortSpec) => void
  onGroupBy: (key: string) => void
  onFilters: (filters: FilterCondition[]) => void
  /** The Gantt view's own settings; present only on that view. */
  gantt?: Pick<GanttViewSettings, 'color' | 'working_days_only' | 'timeline_mode' | 'scale'>
  onGantt?: (patch: Partial<GanttViewSettings>) => void
}) {
  const activeFilters = filters.filter((c) => isActiveCondition(c, fields, ctx)).length
  return (
    <div className="flex items-center gap-1">
      {view === 'gantt' && gantt && onGantt && (
        <div className="mr-2">
          <GanttScaleToggle scale={gantt.scale} onChange={(scale) => onGantt({ scale })} />
        </div>
      )}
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
      <MenuButton label="Fields" icon={<IconGear />}>
        {() => <FieldsPanel fields={fields} columns={columns} onColumns={onColumns} />}
      </MenuButton>
      {view === 'gantt' && gantt && onGantt && (
        <>
          <button
            type="button"
            aria-label="Timeline"
            title="Timeline mode: hide the table"
            aria-pressed={gantt.timeline_mode}
            onClick={() => onGantt({ timeline_mode: !gantt.timeline_mode })}
            className={`${BTN} ${gantt.timeline_mode ? 'bg-[var(--pale)] text-ink' : ''}`}
          >
            <IconTimeline />
          </button>
          <MenuButton label="Gantt settings" icon={<IconSliders />}>
            {() => (
              <GanttSettings
                color={gantt.color}
                workingDaysOnly={gantt.working_days_only}
                onChange={onGantt}
              />
            )}
          </MenuButton>
        </>
      )}
      <div className="ml-2">
        <NewTaskButton />
      </div>
    </div>
  )
}
