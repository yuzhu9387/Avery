import { useRef, useState } from 'react'

import { TASK_COLOR_VARS, taskColor } from '../../lib/taskBoard/palette'
import {
  MAX_NAME_LENGTH, MAX_OPTIONS, addOption, moveOption, updateOption, type DraftOption,
} from '../../lib/taskBoard/options'
import { IconEye, IconEyeOff } from '../icons'

const INPUT = 'rounded-[6px] border border-line bg-surface px-2 py-1 text-sm text-ink'
const ICON_BTN = 'px-1 text-ink-faint hover:text-ink disabled:opacity-30'

function Swatch({ color, label, onClick }: { color: number; label: string; onClick?: () => void }) {
  return (
    <button
      type="button"
      aria-label={label}
      onClick={onClick}
      className="h-4 w-4 shrink-0 rounded-full border border-line-strong"
      style={{ background: taskColor(color) }}
    />
  )
}

/**
 * Edits a select field's options. It can add, rename, recolour, reorder and hide
 * an option, but never remove one: a hidden option keeps its id and stays in the
 * list so tasks that use it are unaffected. Array order is the display order.
 */
export function OptionListEditor({
  options,
  onChange,
}: {
  options: DraftOption[]
  onChange: (next: DraftOption[]) => void
}) {
  const [newName, setNewName] = useState('')
  const [pickerFor, setPickerFor] = useState<string | null>(null)
  const counter = useRef(0)
  const full = options.length >= MAX_OPTIONS

  const add = () => {
    const name = newName.trim()
    if (!name || full) return
    counter.current += 1
    onChange(addOption(options, name, `new-${counter.current}`))
    setNewName('')
  }

  return (
    <div className="flex flex-col gap-1">
      {options.map((o, i) => (
        <div key={o.key} className={o.hidden ? 'opacity-60' : ''}>
          <div className="flex items-center gap-1.5">
            <Swatch
              color={o.color}
              label={`Colour for ${o.name || 'option'}`}
              onClick={() => setPickerFor(pickerFor === o.key ? null : o.key)}
            />
            <input
              value={o.name}
              maxLength={MAX_NAME_LENGTH * 2}
              aria-label="Option name"
              onChange={(e) => onChange(updateOption(options, o.key, { name: e.target.value }))}
              className={`${INPUT} min-w-0 flex-1`}
            />
            <button
              type="button"
              aria-label="Move option up"
              disabled={i === 0}
              onClick={() => onChange(moveOption(options, o.key, -1))}
              className={ICON_BTN}
            >
              ↑
            </button>
            <button
              type="button"
              aria-label="Move option down"
              disabled={i === options.length - 1}
              onClick={() => onChange(moveOption(options, o.key, 1))}
              className={ICON_BTN}
            >
              ↓
            </button>
            <button
              type="button"
              aria-label={o.hidden ? 'Show option' : 'Hide option'}
              title={o.hidden ? 'Hidden: click to show' : 'Hide option'}
              onClick={() => onChange(updateOption(options, o.key, { hidden: !o.hidden }))}
              className={ICON_BTN}
            >
              {o.hidden ? <IconEyeOff /> : <IconEye />}
            </button>
          </div>
          {pickerFor === o.key && (
            <div className="flex gap-1.5 py-1.5 pl-1">
              {TASK_COLOR_VARS.map((_, c) => (
                <Swatch
                  key={c}
                  color={c}
                  label={`Colour ${c + 1}`}
                  onClick={() => {
                    onChange(updateOption(options, o.key, { color: c }))
                    setPickerFor(null)
                  }}
                />
              ))}
            </div>
          )}
        </div>
      ))}
      <div className="mt-1 flex items-center gap-1.5">
        <input
          value={newName}
          placeholder={full ? `Limit of ${MAX_OPTIONS} reached` : 'New option'}
          disabled={full}
          aria-label="New option name"
          onChange={(e) => setNewName(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.nativeEvent.isComposing) {
              e.preventDefault()
              add()
            }
          }}
          className={`${INPUT} min-w-0 flex-1`}
        />
        <button
          type="button"
          disabled={full || !newName.trim()}
          onClick={add}
          className="text-sm text-ink-muted hover:text-ink disabled:opacity-40"
        >
          Add
        </button>
      </div>
    </div>
  )
}
