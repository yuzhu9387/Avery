import { describe, expect, it } from 'vitest'

import { identityLine, loginRedirectFor } from './consentCopy'
import { safeNext } from './safeNext'

const base = { client_name: 'Claude', publisher_host: null, redirect_host: null }

describe('identityLine', () => {
  it('names who publishes a client metadata document', () => {
    expect(identityLine({ ...base, identity: 'published', publisher_host: 'claude.ai' })).toBe(
      'Identity published by claude.ai',
    )
  })

  it('says a self-registered app named itself', () => {
    expect(identityLine({ ...base, identity: 'self_declared' })).toBe('Name provided by the app itself')
  })
})

describe('loginRedirectFor', () => {
  it('sends a signed-out visitor to sign in and back to the same request', () => {
    const target = loginRedirectFor('/connect', '?request=abc_-1')
    expect(target).toBe('/login?next=%2Fconnect%3Frequest%3Dabc_-1')
    const next = new URLSearchParams(target.split('?')[1]).get('next')
    expect(safeNext(next)).toBe('/connect?request=abc_-1')
  })
})
