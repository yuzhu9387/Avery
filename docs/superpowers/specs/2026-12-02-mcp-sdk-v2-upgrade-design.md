# Upgrade the MCP Python SDK to 2.x

Status: approved 2026-12-02. Short design (small change).

## Why

Claude's connector client speaks two protocol eras. Its first request on every
connection uses the 2026-07-28 protocol (no `initialize`, header
`MCP-Protocol-Version: 2026-07-28`). SDK 1.29 knows versions up to 2025-11-25,
so `/mcp` answers that request with HTTP 400, and Claude falls back to the
`initialize` handshake. That works (the spec sanctions the fallback) but costs a
failed round trip per connection, and leaves Avery behind the protocol its main
client prefers. SDK 2.x serves both eras from one endpoint.

## Goals

- `/mcp` answers 2026-07-28 requests directly, including `server/discover`.
- Clients on 2025-11-25 and earlier (Claude Code, other MCP clients, Claude's
  own fallback) keep working unchanged.
- Local stdio use (`python -m mcp_server`) keeps working.

## Non-goals

- No change to the tools, their parameters, or their descriptions.
- No change to the OAuth endpoints, tokens, grants, consent page, or the Host
  and Origin checks.
- No use of 2026-only features (subscriptions, multi-round-trip requests).

## Anti-goals

- A request must never run as anyone but the caller whose token it carried, in
  either protocol era.

## Approaches

1. **Upgrade to `mcp>=2.3,<3` (chosen by the user).** The SDK routes each
   request by its `MCP-Protocol-Version` header: 2026-07-28 to a
   single-exchange path, known handshake versions to the legacy stateless
   path. Our door (Host check, Origin check, bearer auth) runs before that
   routing, so both eras pass through it.
2. Stay on 1.29 and accept the extra round trip. Rejected by the user.
3. Hand-roll 2026-07-28 handling on 1.29. More code to own, no SDK support.

## What changes

- Dependency: `mcp>=2.3,<3`. Its new floors (pydantic 2.12, anyio 4.10 on
  Python 3.14, sse-starlette 3, opentelemetry-api, httpx2) are absorbed; our own
  code keeps using `httpx`.
- `FastMCP` becomes `MCPServer` (`mcp.server.mcpserver`); the session manager
  is built on the server's lowlevel server instead of `mcp._mcp_server`.
- Tests that read SDK models switch to snake_case fields (`input_schema`).

## Forced behaviour change: DCR clients with a secret-based auth method

Approved design (remote MCP connector, 2026-12-01): a DCR client receives the
secret it asked for, but the secret is never stored or checked; PKCE and the
exact redirect URI protect the flow. SDK 1.x skipped the secret check when the
stored client had no secret. SDK 2.x rejects, at `/oauth/token`, any client
whose stored method is `client_secret_post` or `client_secret_basic` but whose
stored record has no secret.

*Decision (my call, approved):* when the client store hands a stored DCR client
to the SDK, it presents a client with no stored secret as a public client
(`token_endpoint_auth_method: "none"`). Clients see no difference: they still
receive the registration they asked for and may still send their secret, which
is ignored as before. Discovery metadata is unchanged.

*Alternative not taken now:* store a hash of the DCR secret and verify it. It is
stricter, but needs our own client authenticator and a fallback for clients
registered before the change.

## Hardening

`mcp_server.shared._get_client` uses the caller's access token when one is in
the request context, and otherwise the stdio process's `AVERY_AGENT_TOKEN`
client. SDK 2.x changes how request context reaches tool handlers. When the
process serves HTTP (a remote client factory is configured), a missing access
token now fails closed instead of falling back to the stdio client.

## Verification

- Failing tests first: 2026-07-28 `server/discover`, `tools/list` and
  `tools/call` return 200 and only the caller's data; unauthenticated modern
  requests get 401 with the resource-metadata challenge; the Host check applies;
  legacy and modern calls for different users run concurrently without mixing;
  a DCR client registered with `client_secret_post` completes code exchange and
  refresh; a tool call with no access token in a server process fails closed.
- Full backend suite green.
- End-to-end with the SDK 2 client against a local server through the real OAuth
  flow, once in `auto` mode (2026-07-28) and once in `legacy` mode.

## Left to the builder

Exact test placement, whether to keep or drop now-unused imports, and wording of
comments.
