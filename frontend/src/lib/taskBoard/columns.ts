import type { BoardField } from './fields'

/** Turn a column on (append to the end, once) or off (remove). Returns a new array. */
export function toggleColumn(cols: string[], key: string, on: boolean): string[] {
  const has = cols.includes(key)
  if (on) return has ? cols : [...cols, key]
  return has ? cols.filter((k) => k !== key) : cols
}

/** Move `fromKey` to where `toKey` sits: dragging down lands after it, up lands before. */
export function moveColumn(cols: string[], fromKey: string, toKey: string): string[] {
  const from = cols.indexOf(fromKey)
  const to = cols.indexOf(toKey)
  if (from < 0 || to < 0 || from === to) return cols
  const next = [...cols]
  next.splice(from, 1)
  next.splice(to, 0, fromKey)
  return next
}

/**
 * Panel row order: visible fields first in `cols` order, then the rest in
 * `fields` order. Keys in `cols` that match no field are dropped from the list.
 */
export function panelOrder(
  fields: BoardField[],
  cols: string[],
): { visible: BoardField[]; hidden: BoardField[] } {
  const byKey = new Map(fields.map((f) => [f.key as string, f]))
  const seen = new Set<string>()
  const visible: BoardField[] = []
  for (const key of cols) {
    const f = byKey.get(key)
    if (!f || seen.has(key)) continue
    seen.add(key)
    visible.push(f)
  }
  return { visible, hidden: fields.filter((f) => !seen.has(f.key)) }
}
