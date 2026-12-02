import { describe, expect, it, vi } from 'vitest'

import { listenEscape } from './escapeClose'

/** Minimal bubbling stand-in: dispatch to `doc` first, then to `win` unless stopped. */
function press(doc: EventTarget, win: EventTarget, key: string) {
  let stopped = false
  const event = { type: 'keydown', key, stopPropagation: () => (stopped = true) } as unknown as Event
  const fire = (t: EventTarget) => {
    // EventTarget.dispatchEvent needs a real Event; route through listeners directly.
    ;(t as unknown as { __l: Array<(e: Event) => void> }).__l.forEach((l) => l(event))
  }
  fire(doc)
  if (!stopped) fire(win)
}

function fakeTarget(): EventTarget {
  const listeners: Array<(e: Event) => void> = []
  return {
    __l: listeners,
    addEventListener: (_: string, l: (e: Event) => void) => listeners.push(l),
    removeEventListener: (_: string, l: (e: Event) => void) => {
      const i = listeners.indexOf(l)
      if (i >= 0) listeners.splice(i, 1)
    },
  } as unknown as EventTarget
}

describe('listenEscape', () => {
  it('closes and keeps Escape from reaching the window overlay listener', () => {
    const doc = fakeTarget()
    const win = fakeTarget()
    const overlay = vi.fn()
    win.addEventListener('keydown', overlay)
    const onClose = vi.fn()
    listenEscape(doc, onClose)
    press(doc, win, 'Escape')
    expect(onClose).toHaveBeenCalledTimes(1)
    expect(overlay).not.toHaveBeenCalled()
  })

  it('ignores other keys and lets them through', () => {
    const doc = fakeTarget()
    const win = fakeTarget()
    const overlay = vi.fn()
    win.addEventListener('keydown', overlay)
    const onClose = vi.fn()
    listenEscape(doc, onClose)
    press(doc, win, 'a')
    expect(onClose).not.toHaveBeenCalled()
    expect(overlay).toHaveBeenCalledTimes(1)
  })

  it('stops listening after cleanup', () => {
    const doc = fakeTarget()
    const win = fakeTarget()
    const onClose = vi.fn()
    const off = listenEscape(doc, onClose)
    off()
    press(doc, win, 'Escape')
    expect(onClose).not.toHaveBeenCalled()
  })
})
