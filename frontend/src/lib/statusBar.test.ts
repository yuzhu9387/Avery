import { describe, expect, it } from 'vitest'

import { statusSegments } from './statusBar'

describe('statusSegments', () => {
  it('fills up to the current status', () => {
    expect(statusSegments('doing').map((s) => [s.key, s.label, s.filled, s.current])).toEqual([
      ['todo', 'Todo', true, false],
      ['doing', 'Doing', true, true],
      ['done', 'Done', false, false],
    ])
    expect(statusSegments('done').every((s) => s.filled)).toBe(true)
    expect(statusSegments('todo').map((s) => s.filled)).toEqual([true, false, false])
  })

  it('leaves nothing current for an archived task', () => {
    expect(statusSegments('archived').some((s) => s.current)).toBe(false)
  })
})
