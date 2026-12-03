import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useBlocker, useSearchParams } from 'react-router-dom'

import { ApiError } from '../api/client'
import type { Routine, RoutineBlock, Tag } from '../api/types'
import { AnchoredPanel } from '../components/AnchoredPanel'
import { ApplyScopeDialog } from '../components/ApplyScopeDialog'
import { BlockForm } from '../components/BlockForm'
import { InlineText } from '../components/InlineText'
import { Modal } from '../components/Modal'
import { VersionDeleteButton } from '../components/VersionDeleteButton'
import type { ColumnKey } from '../hooks/useRoutine'
import {
  classifyDays,
  formatDaySet,
  useCreateRoutine,
  useDeleteRoutine,
  useReplaceBlocks,
  useRoutines,
  useUpdateRoutine,
} from '../hooks/useRoutine'
import { useTagMap } from '../hooks/useTags'
import type { ScopeChoice } from '../lib/applyScope'
import { toApplyRequest } from '../lib/applyScope'
import { formatMinutes, parseLocal } from '../lib/datetime'
import type { BlockFields, RoutineDraft } from '../lib/routineDraft'
import { addBlock, draftFrom, editBlock, isDirty, removeBlock, toBlocksPayload } from '../lib/routineDraft'

/**
 * The five day-groups, laid out as rows rather than columns.
 *
 * This page renders inside `CalendarOverlayShell`, whose window is `max-w-3xl`
 * (768px), leaving roughly 670px of content however wide the screen is. Five
 * columns in 670px is ~130px each, which is not enough for a time range, a task
 * name and a delete control — that is what was pushing text out of the columns.
 *
 * Worth knowing before "fixing" this with breakpoints: Tailwind's `lg:`/`xl:`
 * prefixes match the *viewport*, not this container. On a 1280px screen `xl:` fires
 * while the window is still 768px, so a five-column grid got narrower exactly when
 * it looked like it should get wider.
 */
const GROUP_DEFS: { key: ColumnKey; title: string; presetDays: number[] }[] = [
  { key: 'everyday', title: 'Every day', presetDays: [1, 2, 3, 4, 5, 6, 7] },
  { key: 'weekday', title: 'Mon–Fri', presetDays: [1, 2, 3, 4, 5] },
  { key: 'saturday', title: 'Saturday', presetDays: [6] },
  { key: 'sunday', title: 'Sunday', presetDays: [7] },
  // No preset: a custom block is by definition an arbitrary day set, so its "+"
  // opens the form with nothing chosen. `BlockForm` already prompts for a day and
  // keeps submit disabled until one is picked, so this is a real starting point.
  { key: 'custom', title: 'Custom', presetDays: [] },
]

/** `end_time <= start_time` is how an overnight block (e.g. 23:00–07:00 rest)
 *  is stored, not a validation error — so its duration wraps past midnight
 *  rather than coming out negative. */
function blockMinutes(block: RoutineBlock): number {
  const [sh, sm] = block.start_time.split(':').map(Number)
  const [eh, em] = block.end_time.split(':').map(Number)
  const start = sh * 60 + sm
  let end = eh * 60 + em
  if (end <= start) end += 24 * 60
  return end - start
}

function formatUpdated(stamp: string): string {
  const d = parseLocal(stamp)
  const day = d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
  const hh = d.getHours().toString().padStart(2, '0')
  const mm = d.getMinutes().toString().padStart(2, '0')
  return `${day} ${hh}:${mm}`
}

const LEAVE_PROMPT = 'Discard unsaved changes to this routine?'

type ModalState = { mode: 'newRoutine' }

/** The block editor that opens beside a card. `anchor` is a selector for the card
 *  (or the row's "+") it sits next to. A new block joins the draft only once it is
 *  valid; from then on `id` names its temporary id and it is edited in place. */
type BlockEdit = { routineId: number; anchor: string } & (
  | { mode: 'create'; initialDays: number[]; id: number | null }
  | { mode: 'edit'; id: number }
)

const blockAnchor = (id: number) => `[data-block-id="${id}"]`
const addAnchor = (key: ColumnKey) => `[data-add-group="${key}"]`

export default function RoutinePage() {
  // One query for everything on this page. `RoutineOut` embeds each version's
  // blocks, so the screen can show any version without a second request — and
  // "which version is active" has exactly one source rather than two that can
  // disagree while a mutation is in flight.
  const versionsQuery = useRoutines()
  const tagMap = useTagMap()

  const updateRoutine = useUpdateRoutine()
  const createRoutine = useCreateRoutine()
  // Block edits are a local draft until Save; this one mutation saves the whole set
  // (and, for the active routine, applies it to the calendar).
  const replaceBlocks = useReplaceBlocks()
  const deleteRoutine = useDeleteRoutine()

  const [modal, setModal] = useState<ModalState | null>(null)
  const [blockEdit, setBlockEdit] = useState<BlockEdit | null>(null)
  const [draft, setDraft] = useState<{ routineId: number; d: RoutineDraft } | null>(null)
  const [applyOpen, setApplyOpen] = useState(false)
  const [selectedId, setSelectedId] = useState<number | null>(null)
  // `?block=<id>` arrives from an event's "Edit routine block" link. A routine event
  // does not own its own times — the block that generated it does — so that link has
  // to land on the block itself, not merely on this page.
  const [searchParams, setSearchParams] = useSearchParams()
  const blockParam = searchParams.get('block')
  // Which version's delete is armed ("×" already clicked once, next click confirms)
  // and the error from the version whose delete most recently failed (the 409 for
  // trying to delete the active version, surfaced right on that card).
  const [armedDeleteId, setArmedDeleteId] = useState<number | null>(null)
  const [deleteError, setDeleteError] = useState<{ id: number; message: string } | null>(null)

  const versions = versionsQuery.data ?? []
  const active = versions.find((v) => v.is_active) ?? null
  const selected = versions.find((v) => v.id === selectedId) ?? active

  // Follow the active version until the user tunes to one of their own, and recover
  // if the selected version disappears. Without the membership check a stale
  // `selectedId` would quietly fall back to the active version while the list still
  // highlighted a row that no longer exists.
  useEffect(() => {
    if (selectedId !== null && !versions.some((v) => v.id === selectedId)) setSelectedId(null)
  }, [selectedId, versions])

  // Tune to whichever version owns the requested block and open it for editing.
  useEffect(() => {
    if (!blockParam || versions.length === 0) return
    const id = Number(blockParam)
    const owner = Number.isFinite(id)
      ? versions.find((v) => v.blocks.some((b) => b.id === id))
      : undefined
    const block = owner?.blocks.find((b) => b.id === id)
    if (owner && block) {
      setSelectedId(owner.id)
      setBlockEdit({ mode: 'edit', id: block.id, anchor: blockAnchor(block.id), routineId: owner.id })
    }
    // Consumed either way, including when the block has since been deleted. Leaving
    // it in the URL would re-open the modal the instant the user closed it, and a
    // reload would spring it again.
    setSearchParams(
      (prev) => {
        prev.delete('block')
        return prev
      },
      { replace: true },
    )
  }, [blockParam, versions, setSearchParams])

  // The selected routine's blocks as edited locally. Rebuilt from the server whenever
  // the selection changes or fresh data arrives — but never over unsaved edits, so a
  // background refetch (a rename, another tab) cannot wipe a draft in progress.
  useEffect(() => {
    if (!selected) return
    setDraft((prev) =>
      prev && prev.routineId === selected.id && isDirty(prev.d)
        ? prev
        : { routineId: selected.id, d: draftFrom(selected.blocks) },
    )
  }, [selected])

  const current = draft && selected && draft.routineId === selected.id ? draft.d : null
  const dirty = current !== null && isDirty(current)

  // By default the page follows whichever version is active. If something outside
  // this page (the agent, another tab) activates another version while a draft is
  // dirty, the next refetch would switch `selected` and the sync effect above would
  // replace the draft without asking. So pin the selection to the routine being
  // edited for as long as the draft is dirty, and release an automatic pin once the
  // draft is clean again (saved or discarded) so the page resumes following.
  const autoPinned = useRef(false)
  useEffect(() => {
    if (dirty && selectedId === null && selected) {
      autoPinned.current = true
      setSelectedId(selected.id)
    } else if (!dirty && autoPinned.current) {
      autoPinned.current = false
      setSelectedId(null)
    }
  }, [dirty, selectedId, selected])

  // Every action that would drop a dirty draft asks first; nothing discards silently.
  const confirmDiscard = () => !dirty || window.confirm(LEAVE_PROMPT)

  // Leaving the routine page (but not changing its own ?block= param) while dirty.
  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) =>
      dirty && currentLocation.pathname !== nextLocation.pathname,
  )
  useEffect(() => {
    if (blocker.state !== 'blocked') return
    if (window.confirm(LEAVE_PROMPT)) blocker.proceed()
    else blocker.reset()
  }, [blocker])
  // Closing or reloading the tab while dirty.
  useEffect(() => {
    if (!dirty) return
    const onBeforeUnload = (e: BeforeUnloadEvent) => e.preventDefault()
    window.addEventListener('beforeunload', onBeforeUnload)
    return () => window.removeEventListener('beforeunload', onBeforeUnload)
  }, [dirty])

  const grouped = useMemo(() => {
    const map: Record<ColumnKey, RoutineBlock[]> = {
      everyday: [],
      weekday: [],
      saturday: [],
      sunday: [],
      custom: [],
    }
    for (const block of current?.blocks ?? selected?.blocks ?? []) {
      map[classifyDays(block.days)].push(block)
    }
    for (const key of Object.keys(map) as ColumnKey[]) {
      map[key] = [...map[key]].sort((a, b) => a.start_time.localeCompare(b.start_time))
    }
    return map
  }, [current, selected])

  const closeModal = () => {
    setModal(null)
    createRoutine.reset()
  }

  const updateDraft = (next: (d: RoutineDraft) => RoutineDraft) => {
    if (!selected || !current) return
    setDraft({ routineId: selected.id, d: next(current) })
  }

  const closeBlockEdit = useCallback(() => setBlockEdit(null), [])

  // The block the editor is showing: `null` while a new block is not valid yet,
  // `undefined` when there is nothing to show (no editor, the draft for its routine
  // isn't on screen yet, or the block was deleted from under it).
  const editedBlock: RoutineBlock | null | undefined =
    !blockEdit || !current || draft?.routineId !== blockEdit.routineId
      ? undefined
      : blockEdit.id === null
        ? null
        : current.blocks.find((b) => b.id === blockEdit.id)

  // Close the editor when its block is deleted (its "×") or another version is
  // put on screen. While the draft for its routine is still loading (a deep link
  // just switched versions) it stays open and waits.
  useEffect(() => {
    if (!blockEdit || !selected) return
    if (selected.id !== blockEdit.routineId) setBlockEdit(null)
    else if (current && draft?.routineId === blockEdit.routineId && blockEdit.id !== null
      && !current.blocks.some((b) => b.id === blockEdit.id)) setBlockEdit(null)
  }, [blockEdit, selected, current, draft])

  // Every valid change in the block editor lands in the draft immediately — the
  // editor has no Save of its own; the page's Save bar saves the routine.
  const onBlockChange = (fields: BlockFields) => {
    if (!blockEdit || !selected || !current) return
    if (blockEdit.id !== null) {
      const id = blockEdit.id
      updateDraft((d) => editBlock(d, id, fields))
      return
    }
    // A new block: added on its first valid state. Blocks land on whichever version
    // is on screen, not on the active one — the "+" belongs to the version shown.
    const id = current.nextTempId
    updateDraft((d) => addBlock(d, fields, selected.id))
    setBlockEdit({ ...blockEdit, id })
  }

  const saveDraft = (choice: ScopeChoice | null) => {
    if (!selected || !current) return
    replaceBlocks.mutate(
      {
        routineId: selected.id,
        body: { blocks: toBlocksPayload(current), apply: choice ? toApplyRequest(choice) : null },
      },
      {
        onSuccess: (result) => {
          setApplyOpen(false)
          setDraft({ routineId: result.routine.id, d: draftFrom(result.routine.blocks) })
        },
      },
    )
  }

  const onSave = () => {
    if (!selected || replaceBlocks.isPending) return
    // Only the active routine has occurrences on the calendar to update.
    if (selected.is_active) setApplyOpen(true)
    else saveDraft(null)
  }

  const saveError =
    replaceBlocks.error instanceof ApiError ? replaceBlocks.error.detail : replaceBlocks.error ? 'Could not save.' : null

  const handleDeleteVersion = (id: number) => {
    setDeleteError(null)
    deleteRoutine.mutate(id, {
      onSuccess: () => setArmedDeleteId(null),
      onError: (err) => {
        setArmedDeleteId(null)
        const message = err instanceof ApiError ? err.detail : 'Could not delete this version.'
        setDeleteError({ id, message })
      },
    })
  }

  if (versionsQuery.isLoading) {
    return <p className="p-5 text-sm text-ink-faint">Loading routine…</p>
  }
  if (versionsQuery.isError) {
    return <p className="p-5 text-sm text-ink-faint">Couldn't load the routine.</p>
  }

  if (versions.length === 0) {
    return (
      <div className="p-5">
        <div className="rounded-[12px] border border-line bg-surface p-5">
          <p className="mb-3 text-sm text-ink-muted">
            No routine yet. Create one to start generating weeks automatically.
          </p>
          <button
            type="button"
            onClick={() => setModal({ mode: 'newRoutine' })}
            className="rounded-[8px] bg-[var(--pale)] px-3 py-1.5 text-sm font-medium text-ink transition-opacity hover:opacity-80"
          >
            New routine
          </button>
        </div>
        <Modal open={modal !== null} onClose={closeModal} title="New routine">
          {modal?.mode === 'newRoutine' && (
            <NewRoutineForm
              submitting={createRoutine.isPending}
              error={createRoutine.error instanceof ApiError ? createRoutine.error.detail : null}
              canCopy={false}
              onCancel={closeModal}
              onSubmit={(body) => createRoutine.mutate(body, { onSuccess: closeModal })}
            />
          )}
        </Modal>
      </div>
    )
  }

  return (
    <div className="p-4 sm:p-5">
      {dirty && (
        <div className="sticky top-0 z-10 mb-3 flex flex-wrap items-center justify-between gap-2 rounded-[12px] border border-line bg-[var(--pale)] px-3 py-2">
          <span className="text-sm font-medium text-ink">Unsaved changes to this routine</span>
          <span className="flex items-center gap-2">
            {saveError && !applyOpen && (
              <span className="text-xs text-[var(--over)]">{saveError}</span>
            )}
            <button
              type="button"
              disabled={replaceBlocks.isPending}
              onClick={() => selected && setDraft({ routineId: selected.id, d: draftFrom(selected.blocks) })}
              className="rounded-[8px] px-3 py-1.5 text-sm text-ink-muted transition-colors hover:bg-surface disabled:opacity-50"
            >
              Discard
            </button>
            <button
              type="button"
              disabled={replaceBlocks.isPending}
              onClick={onSave}
              className="rounded-[8px] bg-surface px-3 py-1.5 text-sm font-bold text-ink transition-opacity hover:opacity-80 disabled:opacity-50"
            >
              {replaceBlocks.isPending ? 'Saving…' : 'Save'}
            </button>
          </span>
        </div>
      )}

      <Screen
        version={selected}
        grouped={grouped}
        tagMap={tagMap}
        noneActive={!active}
        activating={updateRoutine.isPending}
        onActivate={() =>
          selected && updateRoutine.mutate({ id: selected.id, body: { is_active: true } })
        }
        activeId={blockEdit?.id ?? null}
        onAdd={(presetDays, key) =>
          selected &&
          setBlockEdit({
            mode: 'create',
            initialDays: presetDays,
            anchor: addAnchor(key),
            id: null,
            routineId: selected.id,
          })
        }
        onEdit={(block) =>
          selected &&
          setBlockEdit({ mode: 'edit', id: block.id, anchor: blockAnchor(block.id), routineId: selected.id })
        }
        onDelete={(block) => updateDraft((d) => removeBlock(d, block.id))}
      />

      <section className="mt-5">
        <div className="mb-2 flex items-center justify-between gap-3">
          <h2 className="text-sm font-semibold text-ink">Versions</h2>
          <button
            type="button"
            onClick={() => confirmDiscard() && setModal({ mode: 'newRoutine' })}
            className="shrink-0 rounded-[8px] bg-[var(--pale)] px-3 py-1.5 text-xs font-medium text-ink transition-opacity hover:opacity-80"
          >
            New routine
          </button>
        </div>

        {updateRoutine.isError && (
          <p className="mb-2 text-xs text-[var(--over)]">Couldn't save that change.</p>
        )}

        <ul className="overflow-hidden rounded-[12px] border border-line bg-surface">
          {versions.map((version) => (
            <VersionRow
              key={version.id}
              version={version}
              isShowing={selected?.id === version.id}
              deleteArmed={armedDeleteId === version.id}
              deleting={deleteRoutine.isPending && deleteRoutine.variables === version.id}
              deleteError={deleteError?.id === version.id ? deleteError.message : null}
              onSelect={() => confirmDiscard() && setSelectedId(version.id)}
              onRename={(name) => updateRoutine.mutate({ id: version.id, body: { name } })}
              onNote={(note) => updateRoutine.mutate({ id: version.id, body: { note } })}
              onActivate={() =>
                confirmDiscard() && updateRoutine.mutate({ id: version.id, body: { is_active: true } })
              }
              onArmDelete={() => {
                setDeleteError(null)
                setArmedDeleteId(version.id)
              }}
              onConfirmDelete={() => handleDeleteVersion(version.id)}
            />
          ))}
        </ul>
      </section>

      <Modal open={modal !== null} onClose={closeModal} title="New routine">
        {modal?.mode === 'newRoutine' && (
          <NewRoutineForm
            submitting={createRoutine.isPending}
            error={createRoutine.error instanceof ApiError ? createRoutine.error.detail : null}
            canCopy={!!selected && selected.blocks.length > 0}
            onCancel={closeModal}
            onSubmit={(body) => createRoutine.mutate(body, { onSuccess: closeModal })}
          />
        )}
      </Modal>

      {blockEdit && editedBlock !== undefined && (
        <AnchoredPanel
          // A new block's anchor stays the row's "+" until it exists; then the panel
          // moves beside the card it just became.
          anchor={blockEdit.id !== null ? blockAnchor(blockEdit.id) : blockEdit.anchor}
          label={blockEdit.mode === 'edit' ? 'Edit block' : 'New block'}
          onClose={closeBlockEdit}
        >
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-ink">
              {blockEdit.mode === 'edit' ? 'Edit block' : 'New block'}
            </h2>
            <button
              type="button"
              aria-label="Close"
              onClick={closeBlockEdit}
              className="rounded-[6px] px-1.5 text-base leading-none text-ink-faint transition-colors hover:text-ink"
            >
              ×
            </button>
          </div>
          <BlockForm
            key={blockEdit.mode === 'edit' ? `edit-${blockEdit.id}` : `create-${blockEdit.anchor}`}
            block={editedBlock ?? undefined}
            initialDays={blockEdit.mode === 'create' ? blockEdit.initialDays : undefined}
            onChange={onBlockChange}
          />
          <p className="mt-1 text-[11px] text-ink-faint">
            Changes go into the draft. Use Save at the top to keep them.
          </p>
        </AnchoredPanel>
      )}

      {applyOpen && (
        <ApplyScopeDialog
          pending={replaceBlocks.isPending}
          error={saveError}
          onCancel={() => {
            setApplyOpen(false)
            replaceBlocks.reset()
          }}
          onConfirm={(choice) => saveDraft(choice)}
        />
      )}
    </div>
  )
}

/**
 * The set on which one version of the routine is playing.
 *
 * A bezel around a recessed screen, the version's name on the front panel, and a
 * lamp lit only while what you are watching is also what generates your weeks.
 *
 * The frame earns its pixels rather than decorating: this page now has two
 * independent states — which version is *on screen* and which version is *active* —
 * and showing an old version in the same flat panel that used to mean "this is your
 * routine" is exactly how someone edits history believing they are editing today.
 */
function Screen({
  version,
  grouped,
  tagMap,
  noneActive,
  activating,
  activeId,
  onActivate,
  onAdd,
  onEdit,
  onDelete,
}: {
  version: Routine | null
  grouped: Record<ColumnKey, RoutineBlock[]>
  tagMap: Map<number, Tag>
  noneActive: boolean
  activating: boolean
  /** The block open in the editor, highlighted on its card. */
  activeId: number | null
  onActivate: () => void
  onAdd: (presetDays: number[], key: ColumnKey) => void
  onEdit: (block: RoutineBlock) => void
  onDelete: (block: RoutineBlock) => void
}) {
  const live = !!version?.is_active
  const all = Object.values(grouped).flat()
  const total = all.reduce((sum, b) => sum + blockMinutes(b), 0)

  return (
    <div
      className="rounded-[16px] border border-line p-2 sm:p-2.5"
      style={{ background: 'var(--pale)', boxShadow: 'var(--shadow-card)' }}
    >
      {/* Front panel */}
      <div className="mb-2 flex items-center gap-2 px-1.5 pt-0.5">
        <span
          aria-hidden
          className="h-2 w-2 shrink-0 rounded-full"
          style={{
            background: live ? 'var(--sage)' : 'var(--line-strong)',
            boxShadow: live ? '0 0 6px var(--sage)' : undefined,
          }}
        />
        <div className="min-w-0 flex-1">
          <div className="truncate font-display text-[15px] leading-tight text-ink">
            {version?.name ?? 'No version selected'}
          </div>
          <div className="truncate text-[11px] text-ink-faint">
            Routine week · {formatMinutes(total)} · {all.length} block{all.length === 1 ? '' : 's'}
            {version?.note ? ` · ${version.note}` : ''}
          </div>
        </div>

        {live ? (
          <span
            className="shrink-0 rounded-full px-2 py-0.5 text-[10px] font-medium uppercase tracking-wide text-ink"
            style={{ background: 'var(--surface-raised)' }}
          >
            On air
          </span>
        ) : (
          <button
            type="button"
            disabled={activating || !version}
            onClick={onActivate}
            className="shrink-0 rounded-full bg-[var(--surface)] px-2.5 py-1 text-[11px] font-medium text-ink transition-opacity hover:opacity-80 disabled:opacity-50"
          >
            {activating ? 'Switching…' : 'Set active'}
          </button>
        )}
      </div>

      {/* Screen */}
      <div className="rounded-[11px] border border-line bg-surface p-2 sm:p-2.5">
        {noneActive && (
          <p
            className="mb-2 rounded-[8px] px-2.5 py-1.5 text-[11px] text-ink-muted"
            style={{ background: 'var(--pale)' }}
          >
            No version is active, so new weeks would generate nothing. Set one active.
          </p>
        )}
        {!live && !noneActive && (
          <p
            className="mb-2 rounded-[8px] px-2.5 py-1.5 text-[11px] text-ink-muted"
            style={{ background: 'var(--pale)' }}
          >
            Showing an older version — edits here change this version, not the one filling in
            your weeks.
          </p>
        )}

        <div className="flex flex-col">
          {GROUP_DEFS.map((group) => (
            <GroupRow
              key={group.key}
              groupKey={group.key}
              title={group.title}
              blocks={grouped[group.key]}
              tagMap={tagMap}
              activeId={activeId}
              onAdd={() => onAdd(group.presetDays, group.key)}
              onEdit={onEdit}
              onDelete={onDelete}
            />
          ))}
        </div>
      </div>
    </div>
  )
}

/** One day-group as a row: a fixed label, then its blocks flowing in time order.
 *  Rows rather than columns because the window is ~670px wide — see GROUP_DEFS. */
function GroupRow({
  groupKey,
  title,
  blocks,
  tagMap,
  activeId,
  onAdd,
  onEdit,
  onDelete,
}: {
  groupKey: ColumnKey
  activeId: number | null
  title: string
  blocks: RoutineBlock[]
  tagMap: Map<number, Tag>
  onAdd: () => void
  onEdit: (block: RoutineBlock) => void
  onDelete: (block: RoutineBlock) => void
}) {
  const totalMinutes = blocks.reduce((sum, b) => sum + blockMinutes(b), 0)

  return (
    <div className="flex items-start gap-2 border-b border-line py-1.5 last:border-b-0">
      <div className="w-[74px] shrink-0 pt-1">
        <div className="truncate text-[11px] font-semibold leading-tight text-ink">{title}</div>
        <div className="text-[10px] leading-tight text-ink-faint">
          {totalMinutes > 0 ? formatMinutes(totalMinutes) : '—'}
        </div>
      </div>

      {/* `min-w-0` lets this shrink below its content's natural width so the pills
       *  wrap instead of stretching the row and overflowing the window. */}
      <div className="flex min-w-0 flex-1 flex-wrap items-center gap-1">
        {blocks.map((block) => (
          <BlockPill
            key={block.id}
            block={block}
            tagMap={tagMap}
            active={block.id === activeId}
            onEdit={() => onEdit(block)}
            onDelete={() => onDelete(block)}
          />
        ))}
        <button
          type="button"
          aria-label={`Add block to ${title}`}
          data-add-group={groupKey}
          data-panel-anchor=""
          onClick={onAdd}
          className="shrink-0 rounded-[7px] border border-dashed border-line px-2 py-1 text-[11px] leading-none text-ink-faint transition-colors hover:border-[var(--line-strong)] hover:text-ink"
        >
          +
        </button>
      </div>
    </div>
  )
}

/**
 * One block, big enough to read at a glance without hovering: the time range,
 * the task name, and its primary category (swatch + name) are all on the card
 * itself rather than behind a tooltip. `title` still carries the day set for a
 * Custom block and the midnight-wrap note — both already spelled out by the
 * row's own label or the crossing itself, so they stay a hover detail rather
 * than fighting the card for space.
 */
function BlockPill({
  block,
  tagMap,
  active,
  onEdit,
  onDelete,
}: {
  block: RoutineBlock
  tagMap: Map<number, Tag>
  active: boolean
  onEdit: () => void
  onDelete: () => void
}) {
  const crossesMidnight = block.end_time <= block.start_time
  const custom = classifyDays(block.days) === 'custom'
  const tag = tagMap.get(block.tag_ids[0])
  const detail = [custom ? formatDaySet(block.days) : null, crossesMidnight ? 'crosses midnight' : null]
    .filter(Boolean)
    .join(' · ')

  return (
    <span
      data-block-id={block.id}
      data-panel-anchor=""
      className="group relative flex w-[196px] max-w-full shrink-0 flex-col gap-1 rounded-[10px] border p-2 pr-5"
      style={{
        background: 'var(--surface-raised)',
        borderColor: active ? 'var(--ink-muted)' : 'var(--line)',
        boxShadow: active ? '0 0 0 1px var(--ink-muted)' : undefined,
      }}
    >
      <button type="button" onClick={onEdit} title={detail || undefined} className="flex min-w-0 flex-col gap-1 text-left">
        <span className="text-[11px] tabular-nums leading-none text-ink-faint">
          {block.start_time.slice(0, 5)}–{block.end_time.slice(0, 5)}
        </span>
        <span className="truncate text-[13px] font-medium leading-[1.4] text-ink">{block.task_name}</span>
        <span className="flex min-w-0 items-center gap-1.5">
          <span
            aria-hidden
            className="h-1.5 w-1.5 shrink-0 rounded-full"
            style={{ background: tag?.color ?? 'var(--line-strong)' }}
          />
          <span className="truncate text-[11px] leading-[1.45] text-ink-muted">
            {tag?.name ?? 'Uncategorized'}
          </span>
        </span>
        {custom && (
          <span className="truncate text-[10px] leading-[1.45] text-ink-faint">{formatDaySet(block.days)}</span>
        )}
      </button>
      <button
        type="button"
        aria-label={`Delete ${block.task_name}`}
        onClick={onDelete}
        // Always occupies its space so nothing shifts on hover; only the colour comes
        // up. Hiding it outright would put delete out of reach on touch.
        className="absolute right-1 top-1 shrink-0 rounded-[4px] px-1 text-[12px] leading-none opacity-45 transition-opacity hover:opacity-100 group-hover:opacity-80"
        style={{ color: 'var(--over)' }}
      >
        ×
      </button>
    </span>
  )
}

function VersionRow({
  version,
  isShowing,
  deleteArmed,
  deleting,
  deleteError,
  onSelect,
  onRename,
  onNote,
  onActivate,
  onArmDelete,
  onConfirmDelete,
}: {
  version: Routine
  isShowing: boolean
  deleteArmed: boolean
  deleting: boolean
  deleteError: string | null
  onSelect: () => void
  onRename: (name: string) => void
  onNote: (note: string) => void
  onActivate: () => void
  onArmDelete: () => void
  onConfirmDelete: () => void
}) {
  const totalMinutes = version.blocks.reduce((sum, b) => sum + blockMinutes(b), 0)

  return (
    <li
      // The whole card is the click target now (item 6) — there is no separate
      // Show/Showing button. A real `<button>` can't hold this card's own inline-
      // editable name/note `<input>`s and its Activate/delete controls (interactive
      // content isn't valid inside a `<button>`), so this is the role/keyboard
      // equivalent instead: `role="button"` + `tabIndex` + Enter/Space, with
      // `aria-pressed` carrying which version is on screen.
      role="button"
      tabIndex={0}
      aria-pressed={isShowing}
      aria-label={`Show ${version.name} on screen`}
      onClick={onSelect}
      onKeyDown={(e) => {
        // Only when the key lands on the card itself — a nested input or button
        // handles its own Enter/Space, and re-triggering onSelect from there would
        // fire it a second time (harmlessly, but pointlessly) on every keystroke.
        if (e.target !== e.currentTarget) return
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault()
          onSelect()
        }
      }}
      // Showing and active are different things and have to look different: one is
      // what you are watching, the other is what fills in your weeks. The left bar
      // marks the former, the pill marks the latter, and a version can be either,
      // both, or neither.
      className="flex cursor-pointer flex-col gap-1 border-b border-line py-2 pl-2 pr-2.5 outline-none last:border-b-0 focus-visible:ring-2 focus-visible:ring-inset"
      style={{
        background: isShowing ? 'var(--pale)' : undefined,
        boxShadow: isShowing ? 'inset 3px 0 0 0 var(--sage)' : undefined,
      }}
    >
      <div className="flex items-center gap-2">
        {/* Half width: at `flex-1` the name and note ran the entire row, so a
         *  three-word name sat in a field wide enough for a sentence. */}
        <div className="min-w-0 basis-1/2">
          <InlineText
            value={version.name}
            onCommit={onRename}
            ariaLabel={`Name of version ${version.id}`}
            className="text-[13px] font-medium leading-[1.4] text-ink"
          />
          <InlineText
            value={version.note}
            onCommit={onNote}
            allowEmpty
            placeholder="Add a note"
            ariaLabel={`Note on version ${version.id}`}
            className="text-[11px] leading-[1.4] text-ink-muted"
          />
        </div>

        <div className="ml-auto w-[104px] shrink-0 text-right text-[10px] leading-tight text-ink-faint">
          <div>
            {version.blocks.length} block{version.blocks.length === 1 ? '' : 's'} ·{' '}
            {formatMinutes(totalMinutes)}
          </div>
          <div>{formatUpdated(version.updated_at)}</div>
        </div>

        <div className="flex shrink-0 items-center gap-1">
          {version.is_active ? (
            <span
              className="rounded-full px-1.5 py-0.5 text-[9px] font-medium uppercase tracking-wide text-ink"
              style={{ background: 'var(--surface-raised)' }}
            >
              Active
            </span>
          ) : (
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation()
                onActivate()
              }}
              className="rounded-[6px] px-1.5 py-1 text-[11px] text-ink-muted transition-colors hover:bg-[var(--surface-raised)] hover:text-ink"
            >
              Activate
            </button>
          )}
          <VersionDeleteButton
            armed={deleteArmed}
            pending={deleting}
            label={version.name}
            onArm={onArmDelete}
            onConfirm={onConfirmDelete}
          />
        </div>
      </div>
      {deleteError && <p className="text-[10px] text-[var(--over)]">{deleteError}</p>}
    </li>
  )
}

function NewRoutineForm({
  submitting,
  error,
  canCopy,
  onCancel,
  onSubmit,
}: {
  submitting: boolean
  error: string | null
  /** Only offer to copy when there is actually something to copy from. */
  canCopy: boolean
  onCancel: () => void
  onSubmit: (body: { name: string; note: string; copy_blocks_from_active: boolean }) => void
}) {
  const [name, setName] = useState('')
  const [note, setNote] = useState('')
  // Defaults to copying: a new version almost always means "the current week, with
  // a change". Starting empty is how an active routine ends up with no blocks and
  // quietly generates nothing, which is a failure with no error message.
  const [copy, setCopy] = useState(true)

  return (
    <form
      className="flex flex-col gap-3"
      onSubmit={(e) => {
        e.preventDefault()
        if (!name.trim()) return
        onSubmit({ name: name.trim(), note: note.trim(), copy_blocks_from_active: canCopy && copy })
      }}
    >
      <label className="flex flex-col gap-1">
        <span className="text-xs text-ink-muted">Name</span>
        <input
          autoFocus
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="Winter weeks"
          className="rounded-[8px] border border-line bg-transparent px-2 py-1.5 text-sm outline-none focus:border-ink-faint"
        />
      </label>

      <label className="flex flex-col gap-1">
        <span className="text-xs text-ink-muted">Note</span>
        <input
          value={note}
          onChange={(e) => setNote(e.target.value)}
          placeholder="Why this version exists"
          className="rounded-[8px] border border-line bg-transparent px-2 py-1.5 text-sm outline-none focus:border-ink-faint"
        />
      </label>

      {canCopy && (
        <label className="flex items-center gap-2 text-sm text-ink-muted">
          <input type="checkbox" checked={copy} onChange={(e) => setCopy(e.target.checked)} />
          Start from the current version's blocks
        </label>
      )}

      <p className="text-xs text-ink-faint">
        The new version becomes active, so it is what fills in new weeks from now on. The current
        one is kept below and you can switch back to it.
      </p>

      {error && <p className="text-xs text-[var(--over)]">{error}</p>}

      <div className="flex justify-end gap-2">
        <button type="button" onClick={onCancel} className="px-3 py-1.5 text-sm text-ink-muted">
          Cancel
        </button>
        <button
          type="submit"
          disabled={submitting || !name.trim()}
          className="rounded-[8px] bg-[var(--pale)] px-3 py-1.5 text-sm font-medium text-ink transition-opacity hover:opacity-80 disabled:opacity-50"
        >
          {submitting ? 'Creating…' : 'Create'}
        </button>
      </div>
    </form>
  )
}
