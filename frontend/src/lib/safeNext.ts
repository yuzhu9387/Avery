/**
 * Where to go after signing in, carried as `/login?next=…`.
 *
 * Only a path on this origin is honoured: it must start with `/` and not `//`
 * or `/\` (both of which a browser treats as another host). Anything else —
 * a full URL, `javascript:`, a bare word — is dropped, so a crafted sign-in
 * link can never bounce the user off-site.
 */
export function safeNext(raw: string | null | undefined): string | null {
  if (!raw || !raw.startsWith('/')) return null
  if (raw.startsWith('//') || raw.startsWith('/\\')) return null
  return raw
}

type KeyValueStorage = Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>

const KEY = 'avery.next'

/** Google and Lark sign-in leave the app and come back to `/`, so `next` waits
 *  in sessionStorage for the first signed-in render (see App.tsx). */
export function stashNext(next: string, storage: KeyValueStorage = sessionStorage): void {
  const safe = safeNext(next)
  if (safe) storage.setItem(KEY, safe)
}

export function popStashedNext(storage: KeyValueStorage = sessionStorage): string | null {
  const raw = storage.getItem(KEY)
  storage.removeItem(KEY)
  return safeNext(raw)
}
