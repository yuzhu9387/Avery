# Remote MCP connector for the Claude apps — design

**Date:** 2026-12-01
**Status:** draft, awaiting approval
**Supersedes:** the untracked first draft of this file written earlier today
(same path, main checkout). This version keeps that draft's shape and
changes four things after checking the current MCP spec and Claude's
connector docs (see "What changed from the first draft").

## Intent

The user wants Avery's MCP tools in the Claude mobile app, so they can ask
Claude about and change their calendar and to-dos from their phone. Today the
Avery MCP server (`backend/mcp_server/`) is a local stdio process: it runs on
the Mac and calls the REST API with an agent token from `AVERY_AGENT_TOKEN`.

The Claude mobile apps cannot run a local process. They only use *remote
connectors*: an HTTPS URL added on claude.ai (Connectors → Add → Add custom
connector), which is then available in the web, desktop and mobile
apps of the same Claude account. claude.ai offers no field for a static
bearer token: a connector is either authless or uses OAuth. The user chose
**OAuth, with Avery as its own authorization server**, over a secret URL,
because a URL that is itself the password leaks through logs and screenshots.

## What changed from the first draft

1. **Client identification: CIMD first, DCR as fallback.** The current MCP
   spec (2025-11-25, and 2026-07-28) makes Client ID Metadata Documents the
   preferred registration mechanism and marks Dynamic Client Registration as
   deprecated. Claude supports both and uses CIMD whenever the authorization
   server advertises it. The first draft had DCR only.
2. **Short-lived access tokens plus a rotating refresh token**, instead of a
   non-expiring access token with no refresh. Claude's docs describe refresh
   on 401 and before expiry, and ask for refresh-token rotation for public
   clients; how Claude treats a token with no `expires_in` is undocumented.
   The user-visible result is the same as before: the connection never needs
   to be redone (the refresh token itself never expires).
3. **Tools reach the REST API in-process** (httpx's ASGI transport into the
   same FastAPI app), not over a loopback TCP connection. Same guards, no port
   setting, identical in tests and production.
4. **Our own discovery documents** instead of the SDK's, because the SDK
   writes `issuer` with a trailing slash (`https://avery.dodofamily.com/`),
   which fails the exact-match rule, and it does not advertise CIMD or the
   `none` client auth method Claude needs to choose CIMD.

## Goals

- From claude.ai (web), add a custom connector with the URL
  `https://avery.dodofamily.com/mcp`. Claude opens an Avery page; the user
  signs in if needed and taps **Allow**. From then on every Avery tool works
  in the Claude mobile app, the desktop app and the web.
- The tools behave the same remotely as over stdio: same names, arguments,
  descriptions and error text (except the few hints that only make sense
  locally). Today that is 11 tools; PR #2 adds `avery_plans` and
  `avery_plan_items`, and they must appear remotely with no extra work.
- The connection lasts as long as possible: the user never has to reconnect
  unless they disconnect or revoke it.
- Every request acts only as the user who approved it. Nothing a model sends
  can name another account.
- Revocable from both sides: disconnecting in Claude, or revoking the
  connector's token in Avery, cuts Claude off.

## Non-goals

- A "Connected apps" screen in the Avery UI. Revocation works through
  Claude's disconnect, through `DELETE /api/agent-tokens/{id}`, and through
  the one-grant rule below.
- Moving Claude Code, Claude desktop on the Mac, or the Lark bot (小托) off
  stdio. `python -m mcp_server` keeps working unchanged.
- Per-tool or read-only scopes. There is one scope, `avery`; a grant can do
  whatever the tools can do.
- Multiple workspaces. Grants use `app.deps.SUPPORTED_WORKSPACE`.
- The 2026-07-28 transport changes (sessionless protocol, `Mcp-Method`
  headers). Claude's docs list support for the 2025-03-26, 2025-06-18 and
  2025-11-25 specs, and the installed SDK (`mcp` 1.29) speaks up to
  2025-11-25. Stateless HTTP mode already avoids server-side sessions.

## Anti-goals (a failure even if it "works")

- A client other than Claude can obtain a token.
- A connector token can do a human-only action: minting, listing or revoking
  agent tokens, changing email or password, or starting or removing a
  calendar consent (locked down in `d81d4a8`).
- A tool accepts an account identifier, interpolates a model-supplied string
  into a URL path, or exposes auth, agent-tokens, jobs or seed
  (`backend/tests/test_mcp_security.py`).
- One user's token ever serves another user's call, including under
  concurrent requests.
- A consent is approved without the user's live cookie session, for example
  with a bearer token or by a cross-site POST.
- The stdio server, or anything that uses it today, breaks.
- A token appears in a URL.

## Constraints

**From Claude's connector docs** (sources at the end):

- Hosted Claude apps (web, desktop, mobile) redirect to
  `https://claude.ai/api/mcp/auth_callback`. An older support article said it
  may move to `https://claude.com/api/mcp/auth_callback`; we allow both.
- Claude connects from Anthropic's servers (range `160.79.104.0/21`), not
  from the phone. The server must be public on 443, with an A record. A WAF or
  bot rule can block it. A redirect to another host drops the
  `Authorization` header.
- Discovery: a 401 from `/mcp` with
  `WWW-Authenticate: Bearer resource_metadata="…"`; otherwise Claude probes
  `/.well-known/oauth-protected-resource/mcp`, then the root form. The
  resource metadata's `resource` must equal the MCP URL exactly. Claude uses
  only the first `authorization_servers` entry, then fetches
  `/.well-known/oauth-authorization-server` (then OIDC discovery).
- Client registration: CIMD is used only when the AS metadata has
  `"client_id_metadata_document_supported": true` **and** lists `"none"` in
  `token_endpoint_auth_methods_supported`; otherwise DCR. The custom-connector
  dialog lets the user switch between "Use Claude's published identity"
  (CIMD) and "Register automatically" (DCR); it pre-selects the detected one.
  Claude's exact CIMD URL for claude.ai is not documented.
- Claude always sends PKCE `S256` and `resource` (canonical, no trailing
  slash). The AS must advertise `code_challenge_methods_supported: ["S256"]`.
  Requested scopes come from the 401's `scope` parameter, else the resource
  metadata's `scopes_supported`; Claude adds `offline_access` only if the AS
  lists it.
- Tokens: Claude refreshes on a 401 and up to five minutes before expiry. A
  dead refresh token must get `invalid_grant`. `/token` must accept
  form-encoded bodies. Discovery, registration and token endpoints should
  answer within 10 s (refresh: 30 s). Whether Claude calls the revocation
  endpoint on disconnect is not documented.
- Tool results up to about 150,000 characters; tool calls time out at 240 s.
- Free plans allow one custom connector. On Team/Enterprise an owner must add
  it for the organization.

**From the MCP spec (2025-11-25):** RFC 9728 resource metadata is required;
clients must send `resource`; the server must only accept tokens issued for
it; tokens only in the `Authorization` header, never in a query string;
exact redirect-URI matching; the AS must display the redirect host during
consent; refresh tokens must rotate for public clients; access tokens should
be short-lived.

**From the code:**

- MCP SDK `mcp` 1.29 (pinned `>=1.6,<2`) provides the OAuth handlers
  (authorize, token, register, revoke), PKCE and redirect checks, bearer
  middleware, `get_access_token()`, and the streamable HTTP session manager.
  Facts the wiring must respect (verified against 1.29):
  - Auth middleware lives on the Starlette app `streamable_http_app()`
    returns, not on its routes. Copying routes alone leaves `/mcp` with no
    auth context.
  - `StreamableHTTPSessionManager.run()` can be entered once per instance.
    Tests start the app repeatedly, so build a manager per app lifespan.
  - FastMCP's default host enables DNS-rebinding protection for localhost
    only; `Host: avery.dodofamily.com` would get a 421 unless
    `TransportSecuritySettings` allows it.
  - `OAuthClientMetadata.validate_scope` rejects any scope the client was not
    registered with, so a client built from a CIMD document must carry
    `scope="avery"`.
  - The SDK's DCR handler defaults a missing `token_endpoint_auth_method` to
    `client_secret_post` and issues a secret; its client authenticator
    compares plaintext and skips the check when the stored client has no
    secret.
- Cloud Run may run several instances and restarts freely: all OAuth state
  lives in the database (Postgres in prod, SQLite locally and in tests).
- `app/main.py` mounts the built SPA at `/` as a catch-all that serves
  `index.html` for unknown paths. New routes must sit before it, and the
  fallback must not answer `/mcp`, `/oauth/*` or `/.well-known/*` with HTML.
- Session cookies are `SameSite=Lax`; CORS allows only
  `http://localhost:5173`.
- Alembic: single head (`22d8b03f48f1` on `main`), SQL as module constants, a
  `has_table` guard. PR #2 adds `a7d3e9c15b24` on the same parent; whichever
  merges second re-points its `down_revision`.
- `backend/mcp_server` must not import `app` (the stdio process must start
  without the app's settings). The app may import `mcp_server`.

## Approaches considered

**Who issues the tokens**

1. **Avery is its own OAuth authorization server — chosen** (the user picked
   this earlier). Users sign in with their existing Avery account (password,
   Google or Lark) and approve on an Avery page; the token is bound to that
   user.
2. **An external identity provider (Google, Auth0, WorkOS…) as the AS.** None
   of them knows Avery's users or can bind a token to Avery's resource
   without extra mapping; Google supports neither CIMD nor DCR, so the user
   would have to create OAuth clients by hand; and the token's audience would
   be the provider, not Avery. More moving parts and a paid or third-party
   dependency for a one-person app. Rejected.
3. **Secret in the URL, no auth.** Rejected by the user.

**How the tools run remotely**

1. **Tools keep calling the REST API, in-process — chosen.** The access token
   Claude holds *is* an Avery agent token. In remote mode `AveryClient`
   sends it through an `httpx.ASGITransport` into the same FastAPI app. Every
   existing guard applies unchanged: per-user scoping in each router, the
   workspace check, the human-only refusal, revocation.
2. Loopback HTTP to `127.0.0.1:$PORT` (the first draft). Same guards, but a
   port setting, a TCP hop and a different code path in tests. Rejected in
   favour of 1.
3. Rewrite the tools to call `app.services.*` directly. Forks every tool
   into two implementations and bypasses the router-level checks. Rejected.

**How Claude identifies itself**

1. **CIMD, with DCR as fallback — chosen.** Claude picks CIMD when we
   advertise it: the `client_id` is an HTTPS URL on claude.ai whose document
   we fetch, so the client's identity and name come from claude.ai itself,
   and there is no client table to fill. DCR stays available, restricted to
   Claude's callback, so that if CIMD misbehaves the user can pick "Register
   automatically" in the connector dialog without a redeploy.
2. DCR only (the first draft). Works today, but deprecated in the latest
   spec, and every reconnect registers a new client row.
3. CIMD only. Least code, but no fallback if Claude's CIMD flow has a quirk
   we can only discover in production.

**Token lifetime**

1. **1-hour access tokens, non-expiring rotating refresh token — chosen.**
   What Claude's docs describe; satisfies the spec's "should be short-lived";
   the user never reconnects.
2. Non-expiring access token, no refresh token (the first draft). Simpler,
   but relies on undocumented Claude behaviour for tokens without
   `expires_in`, and a leaked token lives forever.

## Design

### URLs

`B` is the new setting `PUBLIC_BASE_URL` (prod: `https://avery.dodofamily.com`,
no trailing slash). The resource is `B/mcp`; the issuer is `B`.

| Path | What |
|---|---|
| `POST B/mcp` | MCP Streamable HTTP endpoint, bearer-protected. Stateless, JSON responses; `GET`/`DELETE` answer 405. |
| `GET B/.well-known/oauth-protected-resource/mcp` | Resource metadata (RFC 9728). |
| `GET B/.well-known/oauth-protected-resource` | Same document (root fallback). |
| `GET B/.well-known/oauth-authorization-server` | AS metadata (RFC 8414). |
| `GET/POST B/oauth/authorize` | SDK `AuthorizationHandler`. |
| `POST B/oauth/token` | SDK `TokenHandler`. |
| `POST B/oauth/register` | SDK `RegistrationHandler` (DCR fallback). |
| `POST B/oauth/revoke` | SDK `RevocationHandler`. |
| `GET B/api/oauth/requests/{id}` | Consent page data. Cookie only. |
| `POST B/api/oauth/requests/{id}/approve` and `/deny` | Consent decision. Cookie only. |
| SPA `/connect?request={id}` | Consent page. |

The OAuth endpoints live under `/oauth/` rather than the SDK's root paths so
they cannot collide with SPA routes; our own AS metadata points at them.

All of this exists only when `PUBLIC_BASE_URL` is set. Unset (the default
for local dev and for most tests), none of these routes are registered and
the SPA fallback answers them 404, never `index.html`.

### Discovery documents (served by our own handlers, plain strings)

Resource metadata:

```json
{
  "resource": "https://avery.dodofamily.com/mcp",
  "authorization_servers": ["https://avery.dodofamily.com"],
  "scopes_supported": ["avery"],
  "bearer_methods_supported": ["header"],
  "resource_name": "Avery"
}
```

AS metadata:

```json
{
  "issuer": "https://avery.dodofamily.com",
  "authorization_endpoint": "https://avery.dodofamily.com/oauth/authorize",
  "token_endpoint": "https://avery.dodofamily.com/oauth/token",
  "registration_endpoint": "https://avery.dodofamily.com/oauth/register",
  "revocation_endpoint": "https://avery.dodofamily.com/oauth/revoke",
  "scopes_supported": ["avery"],
  "response_types_supported": ["code"],
  "grant_types_supported": ["authorization_code", "refresh_token"],
  "code_challenge_methods_supported": ["S256"],
  "token_endpoint_auth_methods_supported": ["none", "client_secret_post", "client_secret_basic"],
  "revocation_endpoint_auth_methods_supported": ["none", "client_secret_post", "client_secret_basic"],
  "client_id_metadata_document_supported": true
}
```

No `offline_access`: refresh tokens are issued regardless, and the spec says
not to advertise it. The 401 from `/mcp` carries
`WWW-Authenticate: Bearer error="invalid_token", resource_metadata="B/.well-known/oauth-protected-resource/mcp"`
(the SDK's `RequireAuthMiddleware` already does this).

### Restricting clients to Claude

Two allowlists, both settings:

- `MCP_ALLOWED_REDIRECT_URIS`, default
  `https://claude.ai/api/mcp/auth_callback` and
  `https://claude.com/api/mcp/auth_callback`.
- `MCP_CLIENT_METADATA_HOSTS`, default `claude.ai` and `claude.com`.

**CIMD.** `get_client(client_id)` treats a `client_id` that starts with
`https://` as a metadata URL:

- Refuse without fetching unless it is `https`, on an allowlisted host,
  default port, with a non-empty path, and no userinfo, query or fragment.
- Fetch with a 5 s timeout, no redirects, `Accept: application/json`, at
  most 64 KB. Anything but a 200 JSON object is "client not found".
- The document's `client_id` must equal the URL exactly; `redirect_uris` must
  be a non-empty list; `token_endpoint_auth_method` must be absent or `none`.
- The client's usable redirect URIs are the document's, intersected with
  `MCP_ALLOWED_REDIRECT_URIS`. An empty intersection is "client not found".
  (So Claude Code's document, whose redirects are loopback, is refused.)
- Build an `OAuthClientInformationFull` with `scope="avery"`,
  `token_endpoint_auth_method="none"`, both grant types, and the document's
  `client_name`.
- Cache successes in process for 10 minutes. Do not cache failures.

The host allowlist is also the SSRF guard: we only ever fetch from claude.ai
or claude.com.

**DCR.** `register_client` accepts a registration only if every redirect URI
is in `MCP_ALLOWED_REDIRECT_URIS`; otherwise the SDK's
`invalid_redirect_uri`. Clients are stored in `oauth_clients`. *My call:*
**every DCR client is stored as a public client** — any secret the SDK
issued is dropped before storage, so it is never stored or checked. What
protects the flow is PKCE plus the fixed claude.ai redirect, not the secret;
this avoids keeping plaintext secrets in the database. A missing `scope`
defaults to `avery`.

The consent page shows the client name and the redirect host for both kinds.
For a CIMD client the name comes from claude.ai's own document, so the page
can say it is verified.

### Authorization flow

1. Claude sends the browser to `/oauth/authorize`. The SDK validates the
   client, redirect URI, scope and PKCE presence, then calls
   `provider.authorize(client, params)`.
2. `authorize` checks `resource`: if present it must equal `B/mcp` (trailing
   slash ignored), else `invalid_request`. It stores a **pending
   authorization request** (client id and name, redirect URI and whether it
   was explicit, state, code challenge, scopes, resource) under a random id
   (32 bytes), valid for 10 minutes, and returns a redirect to
   `{OAUTH_REDIRECT_BASE}/connect?request={id}` (the frontend origin; same as
   `B` in prod, `:5173` in dev).
3. `/connect` (new SPA page, outside the AuthGate like `/login`):
   - Not signed in → `/login?next=/connect?request={id}`.
   - Signed in → `GET /api/oauth/requests/{id}` and show:
     - "**Claude** wants to use your Avery calendar and to-do list."
     - "Signed in as `email`." (so a user with two accounts sees which one)
     - What it can do: read and change events, to-dos, routines, rules,
       reminders and reports; it cannot change sign-in details, agent
       tokens or calendar connections.
     - "You'll return to `claude.ai`." (the redirect host, required by the
       spec)
     - The phishing warning (see the open question).
     - **Allow** and **Cancel**.
   - Unknown or expired request → "This link has expired. Start the
     connection again from Claude."
4. **Allow** → `POST /api/oauth/requests/{id}/approve`, cookie only
   (`get_cookie_user`: any Bearer header gets 403). It mints a one-time code
   (32 bytes, stored hashed, valid 5 minutes) bound to the user and to
   everything in the pending request, and returns
   `redirect_uri?code=…&state=…&iss=B`; the page navigates there.
   **Cancel** → `…/deny` returns `redirect_uri?error=access_denied&state=…&iss=B`
   and deletes the request. Both are JSON POSTs under a `SameSite=Lax`
   cookie, so a cross-site form cannot carry the session.
5. Claude calls `/oauth/token`. The SDK checks the client, the redirect URI
   and PKCE, then `exchange_authorization_code` marks the code used and
   creates the grant (next section).

*My call:* the pending request and its code share one table row
(`oauth_authorization_requests`): approve fills in `user_id`, `code_hash`
and `code_expires_at`; exchange sets `used_at`. Expired rows are deleted
lazily whenever a new one is written.

### Grants and tokens

A **grant** (`oauth_grants` row) is one user's approval of one client:
`user_id`, `client_id`, `client_name`, `scopes`, `resource`, the current
refresh token's hash, the previous one's hash and when it was rotated,
`created_at`, `last_used_at`, `revoked_at`.

An **access token** is an `agent_tokens` row, named
`Claude connector`, in workspace `personal`, with two new nullable columns:
`oauth_grant_id` (FK to the grant, cascade delete) and `expires_at`.
Lifetime 1 hour (`MCP_ACCESS_TOKEN_TTL_SECONDS`, default 3600), returned as
`expires_in`. `agent_auth.resolve` starts rejecting rows whose `expires_at`
has passed; rows without `expires_at` (every token issued for stdio) behave
exactly as today.

- **Code exchange:** create the grant and its first access token; return
  `access_token`, `token_type: "Bearer"`, `expires_in`, `refresh_token`,
  `scope: "avery"`.
- **Refresh:** the presented token must match the grant's current hash, or
  its previous hash within 2 minutes of the rotation (covers a refresh
  response lost in transit). Rotate: issue a new refresh token, keep the old
  hash as "previous", mint a new access token, delete this grant's *expired*
  access-token rows. Earlier access tokens stay valid until they expire, so
  two overlapping refreshes cannot cut each other off. Anything else, or a
  revoked grant, is `invalid_grant`.
- **Refresh tokens never expire.** This is what keeps the connection alive
  indefinitely, per the user's earlier "as long as possible" preference.
- **Revocation** (Claude's `/oauth/revoke` with either token) revokes the
  whole grant: `revoked_at` on the grant and on all its access tokens.
- **Revoking from Avery:** `DELETE /api/agent-tokens/{id}` on a connector
  token also revokes its grant, otherwise Claude would just refresh.
- **One live grant per user** *(my call, from the first draft)*: creating a
  grant revokes the user's earlier grants. Claude may never call
  `/oauth/revoke`, and refresh tokens never expire, so without this rule
  live grants would pile up with every reconnect. Cost: two *different*
  Claude accounts cannot both connect to the same Avery user (the same
  Claude account's web, desktop and mobile apps share one connection).
  Benefit: if someone else ever obtains a grant, the user's own Claude stops
  working, which they will notice.

All secrets are `secrets.token_urlsafe(32)` and stored as SHA-256 hashes,
like agent tokens.

### Verifying calls to `/mcp`

The token verifier hashes the bearer and returns an SDK `AccessToken` only
if the `agent_tokens` row exists, is not revoked, has not expired, **has an
`oauth_grant_id`**, and its grant is live with `resource` equal to `B/mcp`.
It returns `client_id` from the grant, `scopes=["avery"]`, `expires_at`,
`resource` and `subject` (the user id). Tokens issued by hand for stdio have
no grant, so they are refused at `/mcp`.

A connector access token is also accepted by the REST API, exactly like any
agent token: the MCP endpoint and `/api/*` are one service for one resource
owner, and the in-process tool calls depend on it. The human-only routes
still refuse it.

### Transport wiring

- One `StreamableHTTPSessionManager` per app lifespan, built from the
  existing `mcp_server.shared.mcp` server, with `stateless=True`,
  `json_response=True` and `TransportSecuritySettings` allowing the
  `PUBLIC_BASE_URL` host (plus `localhost:*` / `127.0.0.1:*` when the base
  URL is local). Origins: `B`, plus `http://localhost:*` in dev. A request
  without an `Origin` (Claude's servers) passes; a wrong `Origin` gets 403,
  a wrong `Host` 421.
- The FastAPI lifespan enters `manager.run()` after `create_all` and the
  scheduler start.
- `/mcp` is a single route whose ASGI app is the SDK's
  `AuthenticationMiddleware(BearerAuthBackend)` → `AuthContextMiddleware` →
  `RequireAuthMiddleware(["avery"], resource_metadata_url)` → the session
  manager's handler. The route looks the manager up at request time, since
  it is per lifespan.
- The SPA fallback in `_SPAStaticFiles` also excludes `mcp`, `oauth/` and
  `.well-known/`, so a disabled or mistyped endpoint is a 404, not HTML.

### Tools in remote mode

`mcp_server/shared.py::_get_client()` becomes:

- If `get_access_token()` (the SDK's per-request context) returns a token:
  build an `AveryClient` for this call, carrying that token, through a
  factory the app registers at startup (`configure_remote_client(factory)`),
  so `mcp_server` never imports `app`. The app's factory uses
  `httpx.ASGITransport(app=fastapi_app, raise_app_exceptions=False)` (so an
  unhandled error is a 500 response, not an exception escaping into the
  tool). **Never stored in the module global**: one user's client must not
  serve another's call.
- Otherwise (stdio): the existing env-configured singleton, unchanged.

`AveryClient` gains a `remote` flag that changes three messages:

- `AveryAuthError`: "Avery's connection to Claude has expired or was
  revoked. Reconnect Avery in Claude's connector settings." (instead of
  "update `AVERY_AGENT_TOKEN`").
- `AveryNotFound`: Avery's own detail only, without the `AVERY_BASE_URL` /
  port 8001 hint.
- `AveryUnavailable`: no uvicorn / `AVERY_BASE_URL` hint (it should not
  happen in-process at all).

### Login return path

`LoginPage` accepts `?next=`. Only same-origin paths are accepted: it must
start with `/` and not with `//` or `/\`. Anything else is ignored. After
password sign-in or sign-up, navigate to `next`. For Google and Lark, stash
`next` in `sessionStorage` before `oauthStart`; the first signed-in render
pops it and navigates there. Without `next`, nothing changes.

### Data (one Alembic revision on `22d8b03f48f1`)

- `oauth_clients` (DCR only): `client_id` (pk), `client_info` (JSON of the
  SDK's client model, secret removed), `created_at`.
- `oauth_authorization_requests`: `id` (pk, random), `client_id`,
  `client_name`, `redirect_uri`, `redirect_uri_provided_explicitly`,
  `state`, `code_challenge`, `scopes`, `resource`, `created_at`,
  `expires_at`, `user_id` (nullable FK, cascade), `code_hash` (nullable,
  unique), `code_expires_at`, `used_at`.
- `oauth_grants`: as above, `user_id` FK cascade, `refresh_token_hash`
  unique.
- `agent_tokens`: `oauth_grant_id` (nullable FK → `oauth_grants.id`,
  cascade), `expires_at` (nullable).

### Settings

| Setting | Default | Prod |
|---|---|---|
| `PUBLIC_BASE_URL` | empty = remote MCP and OAuth off | `https://avery.dodofamily.com` |
| `MCP_ALLOWED_REDIRECT_URIS` | Claude's two callbacks | default |
| `MCP_CLIENT_METADATA_HOSTS` | `claude.ai`, `claude.com` | default |
| `MCP_ACCESS_TOKEN_TTL_SECONDS` | 3600 | default |
| `OAUTH_REDIRECT_BASE` (existing) | `http://localhost:5173` | already the prod origin |

### Deploy (documented, not done by this work)

- Cloud Run: add `PUBLIC_BASE_URL` with `--update-env-vars` (not
  `--set-env-vars`, which replaces the whole set). The migration runs on
  start, as today.
- Cloudflare: make sure no WAF, Bot Fight Mode or rate-limit rule challenges
  `160.79.104.0/21` on `/mcp`, `/oauth/*` and `/.well-known/*` (or skip those
  paths), and that nothing redirects them to another host. Checked at deploy
  time; there is no Cloudflare access from here.
- Smoke test with curl: both metadata documents, and a 401 with
  `WWW-Authenticate` from `POST /mcp`.
- Then connect from claude.ai (next section). Pushing `main` and deploying
  stay the user's call.

### Docs

- `README.md`: a "Use Avery from the Claude apps (remote connector)" section
  next to the stdio install: add on claude.ai → Connectors → Add → Add
  custom connector, name `Avery`, URL `https://<host>/mcp`, keep
  the detected authentication option, Add, then Connect → Avery's page →
  sign in → Allow. On the phone: nothing to add; the connector is already in
  the account; turn it on for a chat from the tools menu. Free plan: one
  custom connector. Team/Enterprise: an owner adds it. Disconnect or revoke.
  If "Use Claude's published identity" fails, switch to "Register
  automatically". Update the architecture diagram and the stale tool counts.
- `DEPLOY.md`: a section for `PUBLIC_BASE_URL`, the Cloudflare check, the
  curl smoke test, and the first-connection checklist below.

### Checks only the first real connection can make

- That claude.ai picks CIMD from our metadata, and that its document's
  redirect URI is the documented callback. If CIMD fails, DCR is one click
  away in the connector dialog.
- Whether Claude calls `/oauth/revoke` on disconnect (the one-grant rule
  covers either way).
- That refresh works after the first hour (set the TTL to 5 minutes on a
  first deploy to see it sooner, if wanted).

## Testing (what must be proven)

All through the ASGI app, with no network (the CIMD fetch is injectable and
mocked):

- Discovery: exact metadata values (issuer without trailing slash, CIMD flag,
  `none`, `S256`, resource `B/mcp`); 401 with `WWW-Authenticate` from `/mcp`.
- End to end, for both a CIMD client and a DCR client: authorize → consent
  data → approve → token (PKCE) → `tools/list` over `/mcp` returns exactly
  the stdio server's tool names → a real tool call (`avery_tasks` list)
  returns the user's own data → refresh → the new token works.
- **Cross-user isolation:** users A and B both connect; A's token sees only
  A's tasks and events and B's only B's, including when the two calls run
  concurrently (`asyncio.gather`); A's token cannot read B's task by id
  (404 through the tool).
- Clients: CIMD from a non-allowlisted host is refused without a fetch;
  `client_id` mismatch, non-allowlisted redirect, oversized or non-JSON
  documents are refused; DCR with a non-allowlisted redirect is refused.
- Consent: approve and deny refuse a Bearer header (403) and no session
  (401); unknown or expired request is 404; a code works once; an expired
  code, a wrong PKCE verifier, a changed redirect URI or a foreign `resource`
  are refused.
- Tokens: an expired access token is 401 at `/mcp` and at `/api/*`; a
  rotated refresh token works within the grace period and not after; a
  revoked grant cannot refresh; `/oauth/revoke` and
  `DELETE /api/agent-tokens/{id}` both cut off `/mcp`; a new grant revokes
  the user's previous one.
- A connector token is refused by every human-only route; a stdio agent
  token is refused at `/mcp`.
- `PUBLIC_BASE_URL` unset: `/mcp`, `/oauth/*` and `/.well-known/*` are 404,
  not the SPA.
- Transport: wrong `Host` → 421, wrong `Origin` → 403.
- `test_mcp_security.py` and the stdio tests keep passing unchanged.
- Frontend: the `next` sanitiser (pure function, unit-tested) and the
  consent page's allow / cancel / expired / signed-out states.

## Open question for the user

**How strong should the phishing guard be?** The allowlists prove the
client is *a* Claude, not *your* Claude. Someone could add Avery as a
connector in their own Claude account and send you the resulting link; you
would see the real Avery page saying "Claude wants to use your Avery", and
if you tapped Allow, their Claude would get your calendar. Open sign-up means
other Avery users can exist.

- **A (recommended):** accept it, as Google and GitHub consent screens do,
  and make the page say plainly: "Only continue if you just tapped Connect in
  your own Claude. If someone sent you this link, cancel." The pending link
  expires after 10 minutes, and the one-grant rule disconnects your own
  Claude if it ever happens, so you would notice.
- **B:** you first tap "Connect Claude" in Avery's account page, which opens
  a 10-minute window; the consent page refuses outside it. A link someone
  else sends you is then useless. Cost: one more step each time you connect,
  and a small piece of account UI.

## Left to the builder

- Module layout (e.g. `app/services/mcp_oauth.py` for the provider,
  `app/routers/oauth.py` for the consent API, `app/mcp_http.py` for the
  wiring, `frontend/src/pages/ConnectPage.tsx`).
- How the provider gets a database session outside FastAPI's dependency
  system (it must be injectable so tests use the test database).
- Consent page styling (match `LoginPage`).
- Whether the per-call `AveryClient` shares one `ASGITransport`.

## Sources

- Claude connector docs: https://claude.com/docs/connectors/building/authentication ,
  https://claude.com/docs/connectors/building ,
  https://claude.com/docs/connectors/custom/add-unlisted (read 2026-12-01).
- MCP authorization spec: https://modelcontextprotocol.io/specification/2025-11-25/basic/authorization
  and https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization .
