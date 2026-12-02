import { useMemo } from 'react'
import { useQuery } from '@tanstack/react-query'

import { listEvents } from '../api/events'
import { qk } from '../api/keys'
import type { AveryEvent, TaskViewSettingsDoc, ViewName } from '../api/types'
import { Toolbar } from '../components/taskBoard/Toolbar'
import { ViewTabs } from '../components/taskBoard/ViewTabs'
import { useTaskFields } from '../hooks/useTaskFields'
import { useTasks } from '../hooks/useTasks'
import { useViewSettings } from '../hooks/useViewSettings'
import { formatDate } from '../lib/datetime'
import type { BoardContext } from '../lib/taskBoard/derive'
import { boardFields } from '../lib/taskBoard/fields'
import { applyFilters, applyStatus, isActiveCondition } from '../lib/taskBoard/filter'
import { sortTasks } from '../lib/taskBoard/sort'
import { DateView } from './taskViews/DateView'
import { GanttView } from './taskViews/GanttView'
import { KanbanView } from './taskViews/KanbanView'
import { ListView } from './taskViews/ListView'

type Views = TaskViewSettingsDoc['views']

export default function TasksPage() {
  const { settings, update } = useViewSettings()
  const tasksQuery = useTasks({ include_archived: false })
  const fieldsQuery = useTaskFields()
  // A single, unparameterized fetch, grouped client-side by task_id below.
  const eventsQuery = useQuery({ queryKey: qk.events(), queryFn: () => listEvents() })

  const fields = useMemo(() => boardFields(fieldsQuery.data ?? []), [fieldsQuery.data])
  const ctx = useMemo<BoardContext>(() => {
    const eventsByTask = new Map<number, AveryEvent[]>()
    for (const event of eventsQuery.data ?? []) {
      if (event.task_id === null) continue
      const list = eventsByTask.get(event.task_id)
      if (list) list.push(event)
      else eventsByTask.set(event.task_id, [event])
    }
    return { eventsByTask, today: formatDate(new Date()) }
  }, [eventsQuery.data])

  const active: ViewName = settings?.active_view ?? 'list'
  const viewSettings = settings?.views[active]

  const visible = useMemo(() => {
    if (!settings) return []
    const base = applyFilters(
      applyStatus(tasksQuery.data ?? [], settings.status),
      settings.views[active].filters,
      fields,
      ctx,
    )
    // Sort does not apply to the Date view.
    return active === 'date'
      ? base
      : sortTasks(base, (settings.views[active] as Views['list']).sort, fields, ctx)
  }, [settings, active, tasksQuery.data, fields, ctx])

  // `update` is a no-op until settings load, so nothing renders before then.
  if (!settings || !viewSettings) {
    return <p className="p-6 text-sm text-ink-faint">Loading tasks…</p>
  }

  const onSettings = (patch: Record<string, unknown>) =>
    update((d) => ({ ...d, views: { ...d.views, [active]: { ...d.views[active], ...patch } } }))
  const columns =
    active === 'kanban'
      ? (viewSettings as Views['kanban']).card_fields
      : (viewSettings as Views['list' | 'gantt' | 'date']).columns
  const sortable = active !== 'date' ? (viewSettings as Views['list']) : undefined

  const anyLoading = tasksQuery.isLoading || eventsQuery.isLoading || fieldsQuery.isLoading
  const anyError = tasksQuery.isError || eventsQuery.isError

  const filtering = viewSettings.filters.some((c) => isActiveCondition(c, fields, ctx))
  const viewProps = { tasks: visible, fields, ctx, settings: viewSettings, filtering, onSettings }
  // Kanban and Gantt are framed boards that fill the panel below the toolbar and
  // scroll inside; List and Date flow with the page.
  const framed = active === 'kanban' || active === 'gantt'

  return (
    <div className={framed ? 'flex h-full flex-col p-6' : 'p-6'}>
      <div className="mb-4 flex shrink-0 flex-wrap items-center justify-between gap-3">
        <ViewTabs active={active} onChange={(v) => update((d) => ({ ...d, active_view: v }))} />
        <Toolbar
          view={active}
          status={settings.status}
          onStatus={(status) => update((d) => ({ ...d, status }))}
          sort={sortable?.sort}
          groupBy={sortable?.group_by}
          fields={fields}
          filters={viewSettings.filters}
          ctx={ctx}
          columns={columns}
          onColumns={(cols) => onSettings(active === 'kanban' ? { card_fields: cols } : { columns: cols })}
          onFilters={(filters) => onSettings({ filters })}
          onSort={(sort) => onSettings({ sort })}
          onGroupBy={(group_by) => onSettings({ group_by })}
          gantt={active === 'gantt' ? (viewSettings as Views['gantt']) : undefined}
          onGantt={onSettings}
        />
      </div>

      {anyLoading && <p className="text-sm text-ink-faint">Loading tasks…</p>}
      {anyError && <p className="text-sm text-ink-faint">Couldn't load tasks.</p>}

      {!anyLoading && !anyError && (
        <div className={framed ? 'flex min-h-0 flex-1 flex-col' : undefined}>
          {active === 'date' ? (
            <DateView
              {...viewProps}
              settings={viewSettings as Views['date']}
              status={settings.status}
              onStatus={(status) => update((d) => ({ ...d, status }))}
            />
          ) : active === 'list' ? (
            <ListView {...viewProps} settings={viewSettings as Views['list']} />
          ) : active === 'kanban' ? (
            <KanbanView {...viewProps} settings={viewSettings as Views['kanban']} />
          ) : (
            <GanttView {...viewProps} settings={viewSettings as Views['gantt']} />
          )}
        </div>
      )}
    </div>
  )
}
