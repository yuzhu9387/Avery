import { useState } from 'react'
import type { FormEvent } from 'react'

import type { IssuedAgentToken } from '../api/agentTokens'
import { errorMessage } from '../api/client'
import type { Grant } from '../api/oauth'
import {
  useAgentTokens,
  useCreateAgentToken,
  useDisconnectGrant,
  useGrants,
  useMcpInfo,
  useRevokeAgentToken,
} from '../hooks/useAgents'
import { mcpConfigSnippet } from '../lib/mcpSnippet'

const INPUT = 'rounded-[8px] border border-line bg-surface px-2 py-1.5 text-sm text-ink'
const BUTTON =
  'rounded-[8px] bg-[var(--pale)] px-3 py-1.5 text-sm font-medium text-ink transition-opacity hover:opacity-80 disabled:opacity-50'
const QUIET =
  'text-xs text-ink-faint transition-colors hover:text-[var(--over)] disabled:opacity-50'

function day(iso: string | null): string {
  return iso ? new Date(iso).toLocaleDateString() : 'never'
}

/**
 * Everything that reaches Avery through its MCP server, in one place: apps
 * connected with OAuth (they asked, the user approved on /connect) and agent
 * tokens made by hand for bots that cannot open a browser.
 */
export function AgentsCard() {
  const info = useMcpInfo()
  const mcpUrl = info.data?.mcp_url ?? null

  return (
    <section className="mt-5 rounded-[12px] border border-line bg-surface p-5">
      <h2 className="text-sm font-semibold text-ink">AI agents &amp; apps</h2>
      <p className="mt-1 text-xs text-ink-faint">
        Apps that can open a browser (Claude, ChatGPT, Claude Code, Cursor…) connect with the
        URL alone and ask you to approve. Bots without a browser use a token instead.
      </p>

      {mcpUrl ? (
        <div className="mt-3 flex items-center gap-2">
          <code className="min-w-0 flex-1 truncate rounded-[8px] border border-line px-2 py-1.5 text-xs">
            {mcpUrl}
          </code>
          <CopyButton text={mcpUrl} label="Copy URL" />
        </div>
      ) : (
        info.isSuccess && (
          <p className="mt-3 text-xs text-ink-faint">Remote MCP is not enabled on this server.</p>
        )
      )}

      <ConnectedApps />
      <AgentTokens mcpUrl={mcpUrl} />
    </section>
  )
}

function CopyButton({ text, label }: { text: string; label: string }) {
  const [copied, setCopied] = useState(false)
  return (
    <button
      type="button"
      className={BUTTON}
      onClick={async () => {
        await navigator.clipboard.writeText(text)
        setCopied(true)
        window.setTimeout(() => setCopied(false), 1500)
      }}
    >
      {copied ? 'Copied' : label}
    </button>
  )
}

function ConnectedApps() {
  const grants = useGrants()
  return (
    <div className="mt-5">
      <h3 className="text-xs font-medium text-ink-muted">Connected apps</h3>
      {grants.isLoading && <p className="mt-2 text-xs text-ink-faint">Checking…</p>}
      {grants.isError && <p className="mt-2 text-xs text-ink-faint">Couldn't load connected apps.</p>}
      {grants.data?.length === 0 && <p className="mt-2 text-xs text-ink-faint">No apps connected yet.</p>}
      {grants.data && grants.data.length > 0 && (
        <ul className="mt-1">
          {grants.data.map((grant) => (
            <GrantRow key={grant.id} grant={grant} />
          ))}
        </ul>
      )}
    </div>
  )
}

function GrantRow({ grant }: { grant: Grant }) {
  const disconnect = useDisconnectGrant()
  const [armed, setArmed] = useState(false)
  return (
    <li className="flex items-start justify-between gap-3 border-t border-line py-2.5 first:border-t-0">
      <div>
        <div className="text-sm font-medium">{grant.client_name}</div>
        <div className="text-xs text-ink-faint">
          {grant.redirect_host ?? 'App on this device'} ·{' '}
          {grant.identity === 'published'
            ? `published by ${grant.publisher_host}`
            : 'self-declared name'}
        </div>
        <div className="text-xs text-ink-faint">
          Connected {day(grant.created_at)} · last used {day(grant.last_used_at)}
        </div>
      </div>
      <div className="flex flex-col items-end">
        <button
          type="button"
          className={QUIET}
          disabled={disconnect.isPending}
          onClick={() => (armed ? disconnect.mutate(grant.id) : setArmed(true))}
          onBlur={() => setArmed(false)}
        >
          {disconnect.isPending ? 'Disconnecting…' : armed ? 'Click again to confirm' : 'Disconnect'}
        </button>
        {disconnect.isError && (
          <span className="text-xs text-ink-faint">{errorMessage(disconnect.error)}</span>
        )}
      </div>
    </li>
  )
}

function AgentTokens({ mcpUrl }: { mcpUrl: string | null }) {
  const tokens = useAgentTokens()
  const live = tokens.data?.filter((t) => !t.revoked_at) ?? []
  return (
    <div className="mt-5">
      <h3 className="text-xs font-medium text-ink-muted">Agent tokens</h3>
      {tokens.isLoading && <p className="mt-2 text-xs text-ink-faint">Checking…</p>}
      {tokens.isError && <p className="mt-2 text-xs text-ink-faint">Couldn't load tokens.</p>}
      {tokens.isSuccess && live.length === 0 && (
        <p className="mt-2 text-xs text-ink-faint">No tokens yet.</p>
      )}
      {live.length > 0 && (
        <ul className="mt-1">
          {live.map((token) => (
            <TokenRow key={token.id} id={token.id} name={token.name}
              created={token.created_at} lastUsed={token.last_used_at} />
          ))}
        </ul>
      )}
      <NewToken mcpUrl={mcpUrl} />
    </div>
  )
}

function TokenRow({ id, name, created, lastUsed }: { id: number; name: string; created: string; lastUsed: string | null }) {
  const revoke = useRevokeAgentToken()
  const [armed, setArmed] = useState(false)
  return (
    <li className="flex items-start justify-between gap-3 border-t border-line py-2.5 first:border-t-0">
      <div>
        <div className="text-sm font-medium">{name}</div>
        <div className="text-xs text-ink-faint">
          Created {day(created)} · last used {day(lastUsed)}
        </div>
      </div>
      <div className="flex flex-col items-end">
        <button
          type="button"
          className={QUIET}
          disabled={revoke.isPending}
          onClick={() => (armed ? revoke.mutate(id) : setArmed(true))}
          onBlur={() => setArmed(false)}
        >
          {revoke.isPending ? 'Revoking…' : armed ? 'Click again to confirm' : 'Revoke'}
        </button>
        {revoke.isError && <span className="text-xs text-ink-faint">{errorMessage(revoke.error)}</span>}
      </div>
    </li>
  )
}

function NewToken({ mcpUrl }: { mcpUrl: string | null }) {
  const create = useCreateAgentToken()
  const [name, setName] = useState('')
  const [issued, setIssued] = useState<IssuedAgentToken | null>(null)

  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (create.isPending || !name.trim()) return
    create.mutate(
      { name: name.trim() },
      {
        onSuccess: (token) => {
          setIssued(token)
          setName('')
        },
      },
    )
  }

  if (issued) {
    return (
      <div className="mt-3 flex flex-col gap-2 rounded-[8px] border border-line p-3">
        <p className="text-xs text-ink">
          Token for <strong>{issued.name}</strong>. You won't see this token again.
        </p>
        <div className="flex items-center gap-2">
          <code className="min-w-0 flex-1 truncate rounded-[8px] border border-line px-2 py-1.5 text-xs">
            {issued.token}
          </code>
          <CopyButton text={issued.token} label="Copy" />
        </div>
        {mcpUrl && (
          <>
            <p className="text-xs text-ink-faint">
              Send it as <code>Authorization: Bearer …</code> to {mcpUrl}. For example, in an MCP
              client's config:
            </p>
            <pre className="overflow-x-auto rounded-[8px] border border-line p-2 text-xs">
              {mcpConfigSnippet(mcpUrl, issued.token)}
            </pre>
            <CopyButton text={mcpConfigSnippet(mcpUrl, issued.token)} label="Copy config" />
          </>
        )}
        <button type="button" className="self-start text-xs text-ink-faint" onClick={() => setIssued(null)}>
          Done
        </button>
      </div>
    )
  }

  return (
    <form onSubmit={submit} className="mt-3 flex items-center gap-2">
      <input
        className={`${INPUT} min-w-0 flex-1`}
        placeholder="Token name, e.g. Lark bot"
        value={name}
        maxLength={120}
        onChange={(e) => setName(e.target.value)}
      />
      <button type="submit" className={BUTTON} disabled={create.isPending || !name.trim()}>
        {create.isPending ? 'Creating…' : 'New token'}
      </button>
      {create.isError && <span className="text-xs text-ink-faint">{errorMessage(create.error)}</span>}
    </form>
  )
}
