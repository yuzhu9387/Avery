import type { ClientDescription } from '../api/oauth'

/** Who vouches for the name on the consent page: a published client
 *  metadata document (and its host), or nobody but the app itself. */
export function identityLine(client: ClientDescription): string {
  return client.identity === 'published'
    ? `Identity published by ${client.publisher_host}`
    : 'Name provided by the app itself'
}

/** Where a signed-out visitor to the consent page goes: sign-in, then back
 *  to exactly this request. */
export function loginRedirectFor(pathname: string, search: string): string {
  return `/login?next=${encodeURIComponent(pathname + search)}`
}
