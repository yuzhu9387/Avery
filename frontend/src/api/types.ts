export type Verdict = 'pass' | 'over' | 'under'
export type TaskStatus = 'todo' | 'doing' | 'done' | 'archived'
export type Priority = 'low' | 'normal' | 'high'
export type EventSource = 'routine' | 'manual' | 'agent' | 'google' | 'lark'
export type Channel = 'inapp' | 'lark' | 'both'

export interface Tag {
  id: number
  name: string
  color: string
  icon: string | null
  sort_order: number
  archived: boolean
}

export interface Task {
  id: number
  name: string
  tag_ids: number[]
  notes: string
  status: TaskStatus
  due_date: string | null
  est_minutes: number | null
  priority: Priority
  /** The day the task shows on the calendar ("YYYY-MM-DD"); null = unscheduled. */
  planned_date: string | null
  /** Optional start time on planned_date ("HH:MM:SS"); it then spans est_minutes. */
  planned_time: string | null
  created_at: string
  completed_at: string | null
  updated_at: string
  sort_order: number
  custom_fields: Record<string, CustomFieldValue>
  /** Set when the task is a session of a plan. */
  plan_id?: number | null
  /** Set on an occurrence of a repeating series (the rule, and the day it was made
   *  for); `repeat_detached` once it was edited on its own. */
  repeat_rule_id?: number | null
  repeat_index_date?: string | null
  repeat_detached?: boolean
}

export type CustomFieldValue = string | number | boolean | string[]

/** A PATCH /tasks body: `custom_fields` is merged server-side and null clears a value. */
export type TaskPatch = Omit<Partial<Task>, 'custom_fields'> & {
  custom_fields?: Record<string, CustomFieldValue | null>
}

export type FieldType =
  | 'text'
  | 'number'
  | 'date'
  | 'single_select'
  | 'multi_select'
  | 'checkbox'

export interface FieldOption {
  id: string
  name: string
  /** Index into TASK_COLOR_VARS, 0..7. */
  color: number
  hidden: boolean
}

export interface TaskField {
  id: number
  name: string
  type: FieldType
  options: FieldOption[]
  sort_order: number
  hidden: boolean
  created_at: string
}

export type FilterOp =
  | 'is'
  | 'before'
  | 'after'
  | 'empty'
  | 'not_empty'
  | 'any_of'
  | 'none_of'
  | 'contains_any'
  | 'contains_none'
  | 'contains'
  | 'not_contains'
  | 'eq'
  | 'ne'
  | 'gt'
  | 'lt'
  | 'checked'
  | 'unchecked'

export type RelativeDateValue =
  | 'today'
  | 'tomorrow'
  | 'yesterday'
  | 'this_week'
  | 'last_week'
  | 'next_week'
  | 'this_month'
  | 'last_month'
  | 'next_month'
  | 'past_n_days'
  | 'next_n_days'

/** A date filter value; `n` is required for past_n_days / next_n_days and absent otherwise. */
export type DateFilterValue =
  | { kind: 'exact'; date: string }
  | { kind: 'relative'; value: RelativeDateValue; n?: number | null }

export interface FilterCondition {
  /** built-in key (start, due, category, ...) or `cf:<field_id>` */
  field: string
  op: FilterOp
  value?: unknown
}

export interface SortSpec {
  /** 'custom' or a field key */
  key: string
  dir: 'asc' | 'desc'
}

export type ViewName = 'list' | 'kanban' | 'gantt' | 'date'
export type StatusFilter = 'ongoing' | 'completed' | 'all'

export interface ListViewSettings {
  filters: FilterCondition[]
  sort: SortSpec
  group_by: string
  columns: string[]
  collapsed_groups: string[]
}

export interface KanbanViewSettings {
  filters: FilterCondition[]
  sort: SortSpec
  group_by: string
  card_fields: string[]
}

export interface GanttViewSettings {
  filters: FilterCondition[]
  sort: SortSpec
  group_by: string
  columns: string[]
  /** Colour index 0..7. */
  color: number
  working_days_only: boolean
  timeline_mode: boolean
  scale: 'days' | 'weeks' | 'months'
  table_collapsed: boolean
}

export interface DateViewSettings {
  filters: FilterCondition[]
  /** Fields shown on each row, in order. */
  columns: string[]
}

export interface TaskViewSettingsDoc {
  active_view: ViewName
  status: StatusFilter
  views: {
    list: ListViewSettings
    kanban: KanbanViewSettings
    gantt: GanttViewSettings
    date: DateViewSettings
  }
}

export interface AveryEvent {
  id: number
  /** Optional: the to-do this time was spent on (hour totals only). */
  task_id: number | null
  /** The event's own display name — always non-empty, regardless of whether it has
   *  a linked Task. */
  title: string
  start_at: string
  end_at: string
  tag_ids: number[]
  source: EventSource
  routine_block_id: number | null
  /** The provider's id for a mirrored external event (source google/lark). */
  external_id: string | null
  /** A day marker (holiday etc.) from an external calendar: drawn as a banner at
   *  the top of its day and excluded from every ratio. */
  all_day: boolean
  notes: string
  completed_at: string | null
  /** Set on an occurrence of a repeating series (the rule, and the day it was made
   *  for); `repeat_detached` once it was edited on its own. */
  repeat_rule_id?: number | null
  repeat_index_date?: string | null
  repeat_detached?: boolean
}

export type RepeatFreq = 'daily' | 'weekly' | 'monthly'

/** How a series repeats; it starts on the item's own day. */
export interface RepeatSpec {
  freq: RepeatFreq
  interval: number
  /** ISO weekdays, 1 = Mon .. 7 = Sun (weekly). */
  weekdays: number[]
  /** Day of the month (monthly); months without it are skipped. */
  month_day: number | null
  /** Last day (inclusive), or null for never. */
  until: string | null
}

export interface RepeatRule extends RepeatSpec {
  id: number
  kind: 'event' | 'task'
  starts_on: string
  reminder_offsets: number[]
}

/** How far an edit or delete of a series occurrence reaches. */
export type SeriesScope = 'this' | 'following' | 'all'

export interface RepeatChange {
  rule: RepeatRule | null
  /** The occurrence to show now (the edited one unless the change removed it). */
  item_id: number | null
}

/** A series' other occurrences: the next 10 and the last 10. */
export interface Series<T> {
  rule: RepeatRule | null
  upcoming: T[]
  past: T[]
}

export interface RoutineBlock {
  id: number
  routine_id: number
  days: number[]
  start_time: string
  end_time: string
  task_name: string
  tag_ids: number[]
  sort_order: number
}

/** One version of the weekly routine. At most one is active; the rest are history
 *  you can read and switch back to. */
export interface Routine {
  id: number
  name: string
  note: string
  is_active: boolean
  created_at: string
  /** Moves whenever the version changes, including when one of its blocks does.
   *  This is what the version list sorts by. */
  updated_at: string
  blocks: RoutineBlock[]
}

export interface NewRoutine {
  name: string
  note?: string
  is_active?: boolean
  /** Start this version from the active routine's blocks rather than empty. A new
   *  version usually means "the current one, with a change", and starting empty is
   *  how an active routine ends up with no blocks and silently generates nothing. */
  copy_blocks_from_active?: boolean
}

export interface RuleGroup {
  key: string
  label: string
  ratio: number
  tag_ids: number[]
}

/** A patch to an existing rule version. Ratios are editable in place so several
 *  named rules ("chill life", "heavy work") can be kept and tuned rather than
 *  forked on every tweak. `exclude_tag_ids` may only be sent together with
 *  `groups` — the backend refuses it alone, because with no groups in the same
 *  request there is nothing to check it against. */
export interface RuleUpdate {
  name?: string
  note?: string
  groups?: RuleGroup[]
  tolerance?: number
  exclude_tag_ids?: number[]
}

export interface Rule {
  id: number
  name: string
  groups: RuleGroup[]
  tolerance: number
  exclude_tag_ids: number[]
  effective_from: string
  effective_to: string | null
  note: string
  created_at: string
}

export interface GroupResult {
  key: string
  label: string
  ratio: number
  minutes: number
  hours: number
  share_actual: number
  share_target: number
  deviation: number
  verdict: Verdict
}

export interface Metrics {
  has_data: boolean
  total_minutes: number
  total_hours: number
  groups: GroupResult[]
  minutes_by_primary_tag: Record<string, number>
  unassigned_minutes: number
  unassigned_tag_ids: number[]
  untagged_minutes: number
  excluded_minutes: number
  overlaps: number[][]
}

export interface Report {
  id: number
  period_start: string
  period_end: string
  rule_id: number
  rule: Rule
  metrics: Metrics
  narrative: string
  created_at: string
}

/** A reminder is about exactly one event or one task (the other id is null). */
export interface Reminder {
  id: number
  task_id: number | null
  event_id: number | null
  /** The stored fire time. Derived from the target's start when `offset_minutes`
   *  is set (and moved with it until sent); fixed otherwise. */
  remind_at: string
  /** Minutes before the target's start, or null for a fixed-time reminder. */
  offset_minutes: number | null
  channel: Channel
  sent_at: string | null
  read_at: string | null
  dismissed_at: string | null
}

/** Exactly one target and exactly one time. */
export type ReminderTarget = { event_id: number } | { task_id: number }
export type ReminderCreate = ReminderTarget & ({ offset_minutes: number } | { remind_at: string })

export interface ReminderUpdate {
  remind_at?: string
  offset_minutes?: number
  dismissed_at?: string | null
  read?: boolean
}

/** A delivered reminder (sent, not dismissed), as the notification bell lists it. */
export interface AppNotification {
  /** The reminder's id. */
  id: number
  remind_at: string
  sent_at: string
  read_at: string | null
  offset_minutes: number | null
  target: {
    kind: 'event' | 'task'
    id: number
    title: string
    /** The target's start; for an untimed task (`timed: false`) its day at 09:00;
     *  null for a task with no planned day. */
    start_at: string | null
    timed: boolean
    done: boolean
  }
}

export interface WeekPayload {
  week_start: string
  week_end: string
  materialized: boolean
  events: AveryEvent[]
  /** Planned in the week, overdue (current week), or finished late in the week. */
  tasks: Task[]
}

export interface MonthDay {
  date: string
  event_count: number
  total_minutes: number
  minutes_by_primary_tag: Record<string, number>
}

export interface MonthPayload {
  year: number
  month: number
  days: MonthDay[]
}

export interface TaskStats {
  task_id: number
  minutes_this_week: number
  minutes_this_month: number
  minutes_all_time: number
  event_count: number
  upcoming: AveryEvent[]
  recent: AveryEvent[]
}

export interface Evaluation {
  period_start: string
  period_end: string
  rule: Rule
  metrics: Metrics
}

export interface PreviewResult {
  week_start: string
  events: {
    task_name: string
    start_at: string
    end_at: string
    tag_ids: number[]
    routine_block_id: number
  }[]
}

/** What saving a routine with `apply` actually touched. start/end are null when
 *  nothing already generated fell inside the requested range. */
export interface AppliedRange {
  start: string | null
  end: string | null
  deleted: number
  created: number
}

export interface ReplaceBlocksResult {
  routine: Routine
  applied: AppliedRange | null
}

export type PlanStatus = 'draft' | 'active' | 'done'
export type PlanOutcome = 'achieved' | 'partial' | 'missed' | 'dropped'
export type SessionState = 'done' | 'skipped' | 'missed' | 'scheduled' | 'planned'
export type Health = 'on_track' | 'at_risk' | 'off_track'
export type CheckinDecision = 'continue' | 'adjust' | 'drop'
export type GoalLevel = 1 | 2 | 3

export interface PlanGoal {
  id: string
  text: string
  level: GoalLevel
}

export interface PlanCriterion {
  id: string
  text: string
  result: 'met' | 'missed' | null
  actual: string
}

export interface PlanPhase {
  id: string
  name: string
  theme: string
  /** "YYYY-MM-DD", both inclusive. */
  start_date: string
  end_date: string
}

/** A line of text on a day that is not a task — "Rest day". */
export interface DayNote {
  id: string
  day: string
  text: string
}

/** Counts over the plan's tasks; skipped ones are in no denominator. */
export interface PlanProgress {
  total: number
  done: number
  skipped: number
  due: number
  missed: number
  adherence: number
  /** Only for active plans. */
  health: Health | null
  check_in_due: boolean
  phases: { id: string; done: number; total: number }[]
  current_phase_id: string | null
}

/** A plan session: an ordinary task, as the plan sees it. `id` is the task id. */
export interface PlanTask {
  id: number
  plan_id: number
  title: string
  notes: string
  /** The day it sits on: its planned date once on the calendar, its due date before. */
  day: string | null
  /** "HH:MM:SS": its planned time once on the calendar, the time the plan holds before. */
  time: string | null
  minutes: number | null
  result: string
  /** Has a planned date and is not archived, so the calendar shows it. */
  on_calendar: boolean
  state: SessionState
  /** Same as `day`; with `effective_start`/`effective_end`, the slot it occupies
   *  (before it is placed, using the plan's default time). */
  effective_day: string | null
  effective_start: string | null
  effective_end: string | null
  completed_at: string | null
}

export interface PlanSnapshot {
  done: number
  due: number
  missed: number
  skipped: number
  total: number
  adherence: number
  health: Health | null
}

export interface PlanCheckin {
  id: number
  plan_id: number
  day: string
  note: string
  decision: CheckinDecision
  snapshot: PlanSnapshot
  created_at: string
}

export interface Plan {
  id: number
  title: string
  description: string
  status: PlanStatus
  outcome: PlanOutcome | null
  start_date: string | null
  end_date: string | null
  closed_on: string | null
  tag_ids: number[]
  default_start_time: string | null
  default_minutes: number | null
  goals: PlanGoal[]
  criteria: PlanCriterion[]
  phases: PlanPhase[]
  day_notes: DayNote[]
  retro: string
  /** The numbers frozen at finish. */
  final: PlanSnapshot | null
  created_at: string
  updated_at: string
  task_count: number
  progress: PlanProgress
}

export interface PlanDetail extends Plan {
  tasks: PlanTask[]
  checkins: PlanCheckin[]
}
