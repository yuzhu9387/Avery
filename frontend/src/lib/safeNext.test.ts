import { describe, expect, it } from 'vitest'

import { popStashedNext, safeNext, stashNext } from './safeNext'

function memoryStorage(): Pick<Storage, 'getItem' | 'setItem' | 'removeItem'> {
  const data = new Map<string, string>()
  return {
    getItem: (k) => data.get(k) ?? null,
    setItem: (k, v) => void data.set(k, v),
    removeItem: (k) => void data.delete(k),
  }
}

describe('safeNext', () => {
  it('keeps a same-origin path with its query', () => {
    expect(safeNext('/connect?request=abc')).toBe('/connect?request=abc')
    expect(safeNext('/')).toBe('/')
  })

  it.each([null, undefined, '', 'https://evil.com', '//evil.com', '/\\evil.com', 'javascript:alert(1)', 'connect'])(
    'refuses %s',
    (raw) => {
      expect(safeNext(raw)).toBeNull()
    },
  )
})

describe('stashNext / popStashedNext', () => {
  it('returns a stashed path once, then nothing', () => {
    const storage = memoryStorage()
    stashNext('/connect?request=abc', storage)
    expect(popStashedNext(storage)).toBe('/connect?request=abc')
    expect(popStashedNext(storage)).toBeNull()
  })

  it('refuses a stashed value that is not a same-origin path', () => {
    const storage = memoryStorage()
    storage.setItem('avery.next', '//evil.com')
    expect(popStashedNext(storage)).toBeNull()
    expect(storage.getItem('avery.next')).toBeNull()
  })

  it('never stashes an unsafe value', () => {
    const storage = memoryStorage()
    stashNext('https://evil.com', storage)
    expect(popStashedNext(storage)).toBeNull()
  })
})
