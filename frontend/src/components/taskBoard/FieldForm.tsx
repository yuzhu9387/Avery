import { useState } from 'react'

import { errorMessage } from '../../api/client'
import type { FieldType, TaskField } from '../../api/types'
import { useCreateTaskField, useUpdateTaskField } from '../../hooks/useTaskFields'
import {
  MAX_NAME_LENGTH, draftsFromOptions, optionInputs, validateOptions, type DraftOption,
} from '../../lib/taskBoard/options'
import { FIELD_TYPE_LABELS } from '../../lib/taskBoard/fieldTypes'
import { OptionListEditor } from './OptionListEditor'

const TYPES = Object.keys(FIELD_TYPE_LABELS) as FieldType[]
const INPUT = 'rounded-[6px] border border-line bg-surface px-2 py-1 text-sm text-ink'
const isSelect = (t: FieldType) => t === 'single_select' || t === 'multi_select'

/**
 * Create a custom field (`field` omitted) or edit an existing select field's
 * options (`field` given: the type is fixed after creation and the name is
 * renamed from the list row, so only the options are editable here).
 */
export function FieldForm({
  field,
  onDone,
}: {
  field?: TaskField
  /** Called after a successful save; receives the created field when creating. */
  onDone: (created?: TaskField) => void
}) {
  const create = useCreateTaskField()
  const update = useUpdateTaskField()
  const [name, setName] = useState('')
  const [type, setType] = useState<FieldType>(field?.type ?? 'text')
  const [options, setOptions] = useState<DraftOption[]>(() => draftsFromOptions(field?.options ?? []))
  const [error, setError] = useState<string | null>(null)
  const busy = create.isPending || update.isPending
  const showOptions = isSelect(type)

  const save = async () => {
    const trimmed = name.trim()
    if (!field && (trimmed.length < 1 || trimmed.length > MAX_NAME_LENGTH)) {
      setError(`Field name must be 1-${MAX_NAME_LENGTH} characters`)
      return
    }
    const problem = showOptions ? validateOptions(options) : null
    if (problem) {
      setError(problem)
      return
    }
    setError(null)
    try {
      if (field) {
        await update.mutateAsync({ id: field.id, body: { options: optionInputs(options) } })
        onDone()
      } else {
        const created = await create.mutateAsync({
          name: trimmed,
          type,
          ...(showOptions ? { options: optionInputs(options) } : {}),
        })
        onDone(created)
      }
    } catch (e) {
      setError(errorMessage(e))
    }
  }

  return (
    <div className="flex flex-col gap-3 px-3 py-2">
      {!field && (
        <label className="flex flex-col gap-1 text-xs text-ink-muted">
          Name
          <input
            autoFocus
            value={name}
            aria-label="Field name"
            onChange={(e) => setName(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.nativeEvent.isComposing) {
                e.preventDefault()
                void save()
              }
            }}
            className={INPUT}
          />
        </label>
      )}
      <label className="flex flex-col gap-1 text-xs text-ink-muted">
        Type
        <select
          value={type}
          disabled={!!field}
          aria-label="Field type"
          onChange={(e) => setType(e.target.value as FieldType)}
          className={`${INPUT} disabled:opacity-60`}
        >
          {TYPES.map((t) => (
            <option key={t} value={t}>
              {FIELD_TYPE_LABELS[t]}
            </option>
          ))}
        </select>
      </label>
      {showOptions && (
        <div className="flex flex-col gap-1 text-xs text-ink-muted">
          Options
          <OptionListEditor options={options} onChange={setOptions} />
        </div>
      )}
      {error && (
        <p role="alert" className="text-xs text-ink">
          {error}
        </p>
      )}
      <button
        type="button"
        disabled={busy}
        onClick={() => void save()}
        className="self-end rounded-[8px] border border-line-strong px-3 py-1 text-sm text-ink hover:bg-[var(--pale)]/50 disabled:opacity-40"
      >
        {field ? 'Save' : 'Create'}
      </button>
    </div>
  )
}
