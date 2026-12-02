import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import type { ReactNode } from 'react'
import { Navigate, useLocation, useSearchParams } from 'react-router-dom'

import { ApiError, errorMessage } from '../api/client'
import { approveConnect, denyConnect, getConnectRequest } from '../api/oauth'
import type { ConnectRequest } from '../api/oauth'
import { useMe } from '../hooks/useAuth'

const PRIMARY =
  'flex-1 rounded-[8px] bg-[var(--pale)] px-3 py-2 text-sm font-medium text-ink transition-opacity hover:opacity-80 disabled:opacity-50'
const SECONDARY =
  'flex-1 rounded-[8px] border border-line bg-surface px-3 py-2 text-sm font-medium text-ink transition-colors hover:bg-[var(--pale)]/50 disabled:opacity-50'

/**
 * The consent page an AI app sends the browser to (`/connect?request=…`, via the
 * backend's /oauth/authorize). It sits outside the App layout like `/login`: a
 * signed-out visitor is sent to sign in and brought back here with `next`.
 *
 * Allow and Cancel are POSTs under the session cookie; the server answers with
 * where to send the browser (the app's redirect URI, with a code or an error).
 * The page says plainly who is asking, who vouches for that name, and where the
 * browser goes next, because anyone can start a connection and send the link.
 */
export default function ConnectPage() {
  const [params] = useSearchParams()
  const location = useLocation()
  const requestId = params.get('request') ?? ''
  const me = useMe()
  const request = useQuery({
    queryKey: ['oauth-request', requestId],
    queryFn: () => getConnectRequest(requestId),
    enabled: Boolean(me.data && requestId),
    retry: false,
  })

  if (me.isPending) return <Shell>{null}</Shell>
  if (!me.data) {
    const next = encodeURIComponent(location.pathname + location.search)
    return <Navigate to={`/login?next=${next}`} replace />
  }

  const expired =
    !requestId || (request.error instanceof ApiError && request.error.status === 404)
  return (
    <Shell>
      {expired ? (
        <p className="text-sm text-ink">This link has expired. Start connecting again from your app.</p>
      ) : request.isError ? (
        <p className="text-sm text-[var(--over)]">{errorMessage(request.error)}</p>
      ) : request.data ? (
        <Consent requestId={requestId} request={request.data} email={me.data.email} />
      ) : (
        <p className="text-sm text-ink-muted">Loading…</p>
      )}
    </Shell>
  )
}

function Shell({ children }: { children: ReactNode }) {
  return (
    <div className="flex h-full items-center justify-center overflow-y-auto p-6">
      <div className="w-full max-w-sm">
        <div className="mb-6 flex flex-col items-center gap-2">
          <img src="/avery-logo.png" alt="" width={48} height={48} />
          <span className="font-display text-2xl font-semibold tracking-tight">Avery</span>
        </div>
        {children !== null && (
          <div className="rounded-[12px] border border-line bg-surface p-6">{children}</div>
        )}
      </div>
    </div>
  )
}

function Consent({
  requestId,
  request,
  email,
}: {
  requestId: string
  request: ConnectRequest
  email: string
}) {
  const [pending, setPending] = useState<'allow' | 'cancel' | null>(null)
  const [error, setError] = useState<string | null>(null)
  const name = request.client_name

  const decide = async (choice: 'allow' | 'cancel') => {
    setPending(choice)
    setError(null)
    try {
      const { redirect_url } = await (choice === 'allow' ? approveConnect : denyConnect)(requestId)
      // Leave the button pending while the browser navigates to the app.
      window.location.assign(redirect_url)
    } catch (e) {
      setPending(null)
      setError(errorMessage(e))
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <div>
        <h1 className="text-lg">
          <strong>{name}</strong> wants to use your Avery calendar and to-do list.
        </h1>
        <p className="mt-1 text-xs text-ink-muted">
          {request.identity === 'published'
            ? `Identity published by ${request.publisher_host}`
            : 'Name provided by the app itself'}
        </p>
      </div>

      <p className="text-sm text-ink">
        {request.redirect_host ? (
          <>
            After you allow, you'll be sent to <strong className="text-base">{request.redirect_host}</strong>.
          </>
        ) : (
          <>After you allow, you'll return to an app on this device.</>
        )}
      </p>

      <p className="text-sm text-ink-muted">
        It will be able to read and change your events, to-dos, routines, rules, reminders and
        reports. It can't change your sign-in details, tokens, connected apps or calendar
        connections.
      </p>

      <p className="rounded-[8px] border border-line bg-[var(--pale)]/40 p-3 text-sm text-ink">
        Only allow this if you just started connecting {name} yourself. If someone sent you this
        link, cancel.
      </p>

      <p className="text-xs text-ink-faint">Signed in as {email}.</p>

      {error && <p className="text-xs text-[var(--over)]">{error}</p>}

      <div className="flex gap-2">
        <button type="button" className={SECONDARY} disabled={pending !== null} onClick={() => decide('cancel')}>
          {pending === 'cancel' ? 'Cancelling…' : 'Cancel'}
        </button>
        <button type="button" className={PRIMARY} disabled={pending !== null} onClick={() => decide('allow')}>
          {pending === 'allow' ? 'Allowing…' : 'Allow'}
        </button>
      </div>
    </div>
  )
}
