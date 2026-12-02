# Remote MCP server on Cloud Run — design

**Date:** 2026-12-01 (revised 2026-12-02)
**Status:** approved by the user (2026-12-02); implemented on
`feat/remote-mcp-connector`
**Supersedes:** the untracked first draft of this file in the main checkout,
which limited the server to the Claude apps.

## Intent

Today Avery's MCP server (`backend/mcp_server/`) only runs on the user's Mac:
a local stdio process that calls the production API with an agent token from
`AVERY_AGENT_TOKEN`. So only a client on that Mac, configured by hand with a
token, can use it. The Claude mobile app cannot, and neither can an agent
running anywhere else.

The user wants the MCP server **in the cloud, done the standard way**: one
public HTTPS endpoint, `https://avery.dodofamily.com/mcp`, that any MCP
client or bot can connect to with credentials the user granted. That covers
the Claude apps (web, desktop, mobile), Claude Code on any machine, other
assistants such as ChatGPT, Cursor or VS Code, and the user's own headless
bots (小托 and future agents).

## The standard this follows

This is how first-party remote MCP servers work (GitHub's is the reference
example), and what the MCP spec prescribes:

1. **Transport:** MCP Streamable HTTP at a public HTTPS URL. Cloud Run can
   host HTTP MCP servers but not stdio ones.
2. **Auth, two ways to the same endpoint:**
   - **OAuth 2.1 per the MCP authorization spec**, for clients that can open
     a browser: the user pastes the URL, clicks Connect, signs in to Avery,
     clicks Allow, and the client gets its tokens. No token is copied by
     hand.
   - **A bearer token** (`Authorization: Bearer …`), for bots without a
     browser. Avery's existing agent tokens are exactly this, the equivalent
     of GitHub's personal access tokens. GitHub's remote MCP server defaults
     to OAuth and accepts a PAT the same way.
3. **Isolation:** every token belongs to one Avery user; tools take no
   account identifiers; no credential, no access (401).

## Goals

- One endpoint, `https://avery.dodofamily.com/mcp`, served by the existing
  Cloud Run service.
- Any client that implements the MCP authorization spec can connect with
  OAuth: discovery, client registration (Client ID Metadata Documents or
  Dynamic Client Registration), consent on an Avery page, tokens.
- Any bot can connect with an Avery agent token in the `Authorization`
  header.
- The user can create, see and revoke agent tokens, and see and disconnect
  OAuth-connected apps, on Avery's Account page.
- The tools behave the same remotely as over stdio: same names, arguments,
  descriptions and error text, apart from hints that only make sense
  locally. Today that is 11 tools; PR #2 adds `avery_plans` and
  `avery_plan_items`, which must appear remotely with no extra work.
- A connection lasts as long as possible: an OAuth client never has to
  reconnect unless the user disconnects it.
- Every request acts only as the user the credential belongs to.

## Non-goals

- Per-tool or read-only scopes. One scope, `avery`: a credential can do
  whatever the tools can do.
- Multiple workspaces. Everything uses `app.deps.SUPPORTED_WORKSPACE`.
- Retiring stdio. `python -m mcp_server` keeps working unchanged; moving the
  Mac's Claude Code or 小托 to the remote URL is the user's choice later.
- The 2026-07-28 transport changes (sessionless protocol, new headers).
  Claude's docs list support for the 2025-03-26 / 2025-06-18 / 2025-11-25
  specs, and the installed SDK (`mcp` 1.29) speaks up to 2025-11-25.
  Stateless HTTP mode already avoids server-side sessions.
- A client allowlist. Any spec-compliant client may ask; the user decides on
  the consent page.

## Anti-goals (a failure even if it "works")

- Any client gets a token without the user approving it on Avery's consent
  page, signed in with their cookie session (not with a bearer token, not by
  a cross-site POST).
- A token works as anyone other than the user it belongs to, including under
  concurrent requests.
- A credential reaching `/mcp` or `/api/*` can do a human-only action:
  minting, listing or revoking agent tokens, managing connected apps,
  changing email or password, starting or removing a calendar consent
  (locked down in `d81d4a8`).
- A tool accepts an account identifier, interpolates a model-supplied string
  into a URL path, or exposes auth, agent-tokens, jobs or seed
  (`backend/tests/test_mcp_security.py`).
- Fetching a client's metadata document lets anyone make the server request
  internal addresses (SSRF).
- A token appears in a URL.
- The stdio server, or anything using it today, breaks.

## Constraints

**What clients expect** (Claude's connector docs are the most detailed
public description; other clients follow the same spec):

- Discovery: a 401 from the MCP URL with
  `WWW-Authenticate: Bearer resource_metadata="…"`, else the client probes
  `/.well-known/oauth-protected-resource/mcp` and the root form. The
  resource metadata's `resource` must equal the MCP URL exactly. Clients use
  the first `authorization_servers` entry and fetch
  `/.well-known/oauth-authorization-server` (then OIDC discovery). The AS
  metadata's `issuer` must equal that URL's issuer exactly.
- Registration: Claude uses CIMD only when the AS metadata says
  `"client_id_metadata_document_supported": true` and lists `"none"` in
  `token_endpoint_auth_methods_supported`; otherwise DCR. Other clients
  (ChatGPT, Cursor, VS Code) generally use DCR.
- Redirect URIs seen in practice: `https://claude.ai/api/mcp/auth_callback`
  (Claude apps), loopback with a changing port (Claude Code, VS Code; Claude
  Code's CIMD lists `http://localhost/callback` and expects the port to be
  ignored), HTTPS callbacks of other products, and private-use schemes
  (e.g. `cursor://…`).
- PKCE `S256` always; `code_challenge_methods_supported: ["S256"]` required.
  Clients send `resource` (canonical, no trailing slash).
- Tokens: clients refresh on a 401 and shortly before expiry; a dead refresh
  token must get `invalid_grant`; rotate refresh tokens for public clients.
  `/token` takes form-encoded bodies. Discovery, registration and token
  endpoints should answer within 10 s (refresh: 30 s).
- Remote clients like the Claude apps connect from their vendor's servers
  (Anthropic: `160.79.104.0/21`), not the user's device. A WAF or bot rule
  can block them; a redirect to another host drops the `Authorization`
  header.
- Claude: tool results up to ~150,000 characters, 240 s per call.

**From the MCP spec (2025-11-25):** RFC 9728 resource metadata required;
servers accept only tokens issued for them; tokens only in the
`Authorization` header; redirect URIs must be HTTPS or loopback and match
exactly; the consent screen must show the redirect host; refresh tokens
rotate for public clients; access tokens should be short-lived. CIMD fetches
should follow the CIMD draft's SSRF guidance.

**From the SDK (`mcp` 1.29, verified):**

- It provides the authorize, token and register handlers (with PKCE and
  redirect checks), the bearer middleware, `get_access_token()`, and the
  streamable HTTP session manager.
- Its own metadata writes `issuer` with a trailing slash and advertises
  neither CIMD nor `none`, so we serve our own discovery documents.
- Its revocation handler requires `client_secret`, so it rejects every
  public client; we write our own `/oauth/revoke`.
- Its redirect-URI check is exact string match, so loopback port-ignoring
  needs our own check.
- `validate_scope` rejects scopes the client was not registered with, so
  clients built from CIMD documents carry `scope="avery"`.
- DCR defaults a missing auth method to `client_secret_post`, issues a
  secret, and returns the same object it passed to `register_client`. The
  client authenticator skips the secret check when the stored client has no
  secret.
- Auth middleware lives on the app `streamable_http_app()` returns, not on
  its routes. `StreamableHTTPSessionManager.run()` can be entered once per
  instance. In stateless mode a `GET` accepting `text/event-stream` opens an
  SSE stream instead of a 405. The manager takes the low-level server
  (`FastMCP._mcp_server`), and `shared.mcp` has no tools until
  `mcp_server.tools` is imported.
- `pyproject.toml` allows `mcp>=1.6,<2` with no lock file, so a build takes
  the newest 1.x. The pin moves to `mcp>=1.29,<1.30`, the version the tests
  ran against.

**From the code and production:**

- Cloud Run may run several instances (`--max-instances=2`) with
  `min-instances=0`: all new OAuth state lives in the database (Postgres in
  prod, SQLite locally and in tests).
- `app/main.py` mounts the built SPA at `/` with an `index.html` fallback for
  unknown paths; production answers `/.well-known/oauth-authorization-server`
  with that HTML today. New routes go before the mount, and the fallback must
  not cover `/mcp`, `/oauth/*` or `/.well-known/*`.
- Cookies are `SameSite=Lax`; CORS allows only `http://localhost:5173`.
- Production `OAUTH_REDIRECT_BASE` is `https://avery.dodofamily.com`.
  Cloudflare fronts the site and forwards `/.well-known/*`. Whether it
  rewrites `Host` on the way to Cloud Run cannot be seen from outside.
- The tests never run the app's lifespan (httpx `ASGITransport`); the real
  lifespan would touch the dev database and start the scheduler; the tests
  import one module-level app; the SPA mount exists only when
  `frontend/dist` does; and the suite's database override hands every
  request one shared `AsyncSession`.
- Alembic: single head `22d8b03f48f1` on `main`, SQL as module constants,
  `has_table` guard. PR #2 adds `a7d3e9c15b24` on the same parent; whichever
  merges second re-points its `down_revision`.
- `backend/mcp_server` must not import `app`; the app may import
  `mcp_server`.
- Agent tokens can only be issued from the browser console today; there is
  no UI.

## Approaches considered

**Where the MCP server runs**

1. **Inside the existing Cloud Run service, at `/mcp` — chosen.** Shares the
   database, the sign-in, the domain and the deploy. The OAuth endpoints need
   the user's Avery session anyway.
2. A separate Cloud Run service. Independent scaling, but it would need the
   same database and sign-in, plus service-to-service auth back to the API,
   for no gain at this size.

**How clients authenticate**

1. **OAuth 2.1 with Avery as the authorization server, plus agent tokens as
   bearer tokens — chosen.** The MCP standard, and what GitHub does.
2. Cloud Run IAM / IAP (the default in Google's guide to hosting MCP on Cloud
   Run). Only clients holding Google Cloud identities can call; Claude,
   ChatGPT and other outside clients cannot. Rejected.
3. An external identity provider (Google, Auth0, WorkOS…) as the AS. It does
   not know Avery's users, Google supports neither CIMD nor DCR, and the
   token's audience would not be Avery. Rejected.
4. A secret in the URL, or no auth. The URL becomes a password. Rejected.

**Which OAuth clients may connect**

1. **Any spec-compliant client, decided per connection on the consent page —
   chosen** (the user's direction).
2. Claude only (the previous draft). Fails the goal.

**How clients identify themselves**

1. **CIMD and DCR both — chosen.** CIMD is the spec's preferred mechanism and
   what Claude picks when offered; DCR is what most other clients use today.

**How the tools run remotely**

1. **Tools keep calling the REST API, in-process — chosen.** In remote mode
   `AveryClient` sends the caller's token through `httpx.ASGITransport` into
   the same FastAPI app, so every existing guard applies unchanged.
2. Loopback HTTP to `127.0.0.1:$PORT`. Same guards, plus a port setting and a
   TCP hop. Rejected.
3. Rewrite the tools to call `app.services.*`. Two implementations of every
   tool and bypassed router checks. Rejected.

**Token lifetime for OAuth clients**

1. **1-hour access tokens and a non-expiring, rotating refresh token —
   chosen.** What clients expect; the user never reconnects.
2. Non-expiring access token, no refresh. Relies on undocumented client
   behaviour; a leaked token lives forever. Rejected.

## Design

### URLs

`B` is the new setting `PUBLIC_BASE_URL` (prod `https://avery.dodofamily.com`,
no trailing slash). The resource is `B/mcp`; the issuer is `B`.

| Path | What |
|---|---|
| `POST B/mcp` | MCP Streamable HTTP endpoint. Stateless, JSON responses. Our route answers `GET` and `DELETE` with 405. |
| `GET B/.well-known/oauth-protected-resource/mcp` | Resource metadata (RFC 9728). |
| `GET B/.well-known/oauth-protected-resource` | Same document (root fallback). |
| `GET B/.well-known/oauth-authorization-server` | AS metadata (RFC 8414). |
| `GET/POST B/oauth/authorize` | SDK `AuthorizationHandler`. |
| `POST B/oauth/token` | SDK `TokenHandler`. |
| `POST B/oauth/register` | SDK `RegistrationHandler` (DCR). |
| `POST B/oauth/revoke` | Our handler (RFC 7009): revokes the grant, always 200. |
| `GET B/api/oauth/requests/{id}` | Consent page data. Cookie only. |
| `POST B/api/oauth/requests/{id}/approve`, `/deny` | Consent decision. Cookie only. |
| `GET B/api/oauth/grants`, `DELETE B/api/oauth/grants/{id}` | Connected apps on the Account page. Cookie only. |
| `/api/agent-tokens` (existing) | Create, list, revoke agent tokens. Cookie only (already). |
| SPA `/connect?request={id}` | Consent page. |
| SPA `/account` (existing) | Gains an "AI agents & apps" card. |

The OAuth endpoints live under `/oauth/` so they cannot collide with SPA
routes. *My call:* every route is always registered and reads
`PUBLIC_BASE_URL` at request time, answering 404 while it is empty (the
default for local dev and most tests), so one test module can switch the
feature on and off with `monkeypatch`. The SPA fallback never answers these
paths with `index.html`.

### Discovery documents (our own handlers, plain strings)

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

No `offline_access`: refresh tokens are issued anyway, and the spec says not
to advertise it. A 401 from `/mcp` carries
`WWW-Authenticate: Bearer error="invalid_token", resource_metadata="B/.well-known/oauth-protected-resource/mcp"`
(the SDK's `RequireAuthMiddleware` does this).

### OAuth clients

**Redirect-URI policy** (CIMD and DCR alike). A redirect URI is accepted if
it is:

- `https://` with a host; or
- loopback `http://localhost`, `http://127.0.0.1` or `http://[::1]`, any
  port; or
- a private-use scheme (RFC 8252 §7.1, e.g. `cursor://…`), except the
  browser-run ones (`javascript`, `data`, `file`, `vbscript`, `about`,
  `blob`, `view-source`, `filesystem`, browser and extension schemes),
  network protocols that would carry the code to a remote host (`ftp`, `ws`,
  `wss`, …), and OS handlers that are not an MCP client (`mailto`, `tel`,
  `sms`, `intent`, `ms-*` …). The full list is `REFUSED_SCHEMES` in
  `app/services/oauth_clients.py`.

Matching is exact, except that for loopback URIs the port is ignored (RFC
8252 §7.3; Claude Code and VS Code pick a free port per sign-in). The client
model overrides the SDK's `validate_redirect_uri` for that. No fragments.

Why custom schemes and loopback are allowed even though the spec's MCP
profile names only HTTPS and loopback: they deliver the code to an app on
the user's own device, which is *safer* against a remote attacker than an
HTTPS redirect, and real clients (Cursor) use them. PKCE protects the code
in transit.

**CIMD.** `get_client(client_id)` treats a `client_id` beginning `https://`
as a metadata URL:

- Refuse without fetching unless it is `https`, port 443, with a non-empty
  path and no userinfo, query or fragment, and its host resolves only to
  public addresses (no loopback, private, link-local, CGNAT, multicast or
  reserved ranges, IPv4 or IPv6). `MCP_CLIENT_METADATA_HOSTS`, empty by
  default, can restrict hosts further.
- Fetch with a 5 s timeout, no redirects, `Accept: application/json`, at
  most 64 KB, and never with any credential or the
  `Metadata-Flavor: Google` header. Anything but a 200 JSON object is
  "client not found".
- The document's `client_id` must equal the URL exactly; `redirect_uris`
  must be a non-empty list, every entry passing the redirect policy;
  `token_endpoint_auth_method` must be absent or `none`; `client_name` is
  required (spec).
- Build an `OAuthClientInformationFull` with `scope="avery"`,
  `token_endpoint_auth_method="none"`, both grant types.
- **Store it** in `oauth_clients` (kind `cimd`, `fetched_at`). The SDK looks
  the client up on every `/oauth/token` call, refreshes included, and a cold
  Cloud Run instance has no memory, so: `/oauth/authorize` uses a copy
  fetched within 24 hours as is, re-fetches an older one (still using the old
  copy if that fails), and must fetch a client never seen before, while the
  user is there to retry. **`/oauth/token` never fetches**: it uses the stored
  copy, however old, so a refresh can never wait on or fail because of the
  client's website. *(Tightened after the branch review.)*
- The fetch runs with **no database session open** and under an **8-second
  overall deadline** (not just per read), so a slow or trickling host cannot
  pin pooled connections. *(Added after the branch review.)*

SSRF note: the check-then-connect gap leaves a DNS-rebinding window. On
Cloud Run the only internal target is the metadata server, which refuses
requests without `Metadata-Flavor: Google`, and Cloud SQL is reached over a
Unix socket. The builder may close the gap fully by connecting to the
checked IP.

**DCR.** `register_client` accepts a registration whose redirect URIs all
pass the policy (else the SDK's `invalid_redirect_uri`) and that has a
`client_name`, which the consent page needs (*my call*: required rather than
defaulted to "Unnamed app"). Stored in `oauth_clients` (kind `dcr`). *My call:* **the secret is never
stored or checked**: `register_client` stores a copy without it, and the
client receives the registration it asked for, secret included, so it
behaves as it expects; the SDK then skips the check because the stored copy
has none. PKCE and the exact redirect URI are what protect the flow. A
missing `scope` becomes `avery`. Clients that never got a grant are deleted
24 hours after registration (lazily, on the next registration), so open
registration cannot grow the table without bound.

### Consent and the phishing guard

1. The client sends the browser to `/oauth/authorize`. The SDK validates
   client, redirect URI, scope and PKCE, then calls `provider.authorize`.
2. `authorize` checks `resource`: if present it must equal `B/mcp` (trailing
   slash ignored), else `invalid_request`. It stores a **pending request**
   (client id and name, redirect URI and whether it was explicit, state,
   code challenge, scopes, resource) under a random 32-byte id, valid for 10
   minutes, and redirects to `{OAUTH_REDIRECT_BASE}/connect?request={id}`.
3. `/connect` (new SPA page, outside the AuthGate like `/login`):
   - Signed out → `/login?next=/connect?request={id}`.
   - Signed in → `GET /api/oauth/requests/{id}`, then:
     - "**{client name}** wants to use your Avery calendar and to-do list."
     - Who vouches for the name: for CIMD, "Identity published by
       `{client_id host}`"; for DCR, "Name provided by the app itself".
     - "After you allow, you'll be sent to **`{redirect host}`**" (or "to an
       app on this device" for loopback and custom schemes), large enough to
       read.
     - "Signed in as `{email}`."
     - What it can do: read and change events, to-dos, routines, rules,
       reminders and reports; not sign-in details, tokens, connected apps or
       calendar connections.
     - The warning the user chose (option A): "Only allow this if you just
       started connecting {client name} yourself. If someone sent you this
       link, cancel."
     - **Allow** and **Cancel**.
   - Unknown or expired → "This link has expired. Start connecting again from
     your app."
4. **Allow** → `POST /api/oauth/requests/{id}/approve` (`get_cookie_user`:
   any Bearer header is refused with 403). It mints a one-time code (32
   bytes, stored hashed, 5 minutes) bound to the user and the request, and
   returns `redirect_uri?code=…&state=…&iss=B`; the page navigates there.
   **Cancel** → `/deny` returns `redirect_uri?error=access_denied&state=…&iss=B`
   and deletes the request. JSON POSTs under a `SameSite=Lax` cookie, so a
   cross-site form cannot carry the session.
5. The client calls `/oauth/token`; the SDK checks client, redirect URI and
   PKCE; `exchange_authorization_code` marks the code used and creates the
   grant.

*My call:* the pending request and its code share one row in
`oauth_authorization_requests`; expired rows are deleted lazily on the next
write.

### Grants and tokens

A **grant** (`oauth_grants`) is one user's approval of one client:
`user_id`, `client_id`, `client_name`, `redirect_host` (for display and
de-duplication), `scopes`, `resource`, the current and previous refresh-token
hashes and when it rotated, `created_at`, `last_used_at`, `revoked_at`.

An **access token** is an `agent_tokens` row in workspace `personal`, named
after the client (e.g. `Claude (OAuth)`), with two new nullable columns:
`oauth_grant_id` (FK, cascade) and `expires_at`, and it stops resolving the
moment its grant is revoked (checked on every request, so a token minted by a
refresh racing a revoke does not survive it). TTL
`MCP_ACCESS_TOKEN_TTL_SECONDS` (3600), returned as `expires_in`.
`agent_auth.resolve` rejects rows past `expires_at`; rows without it (every
hand-made agent token) behave as today.

- **Code exchange:** create the grant and its first access token; return
  `access_token`, `token_type: "Bearer"`, `expires_in`, `refresh_token`,
  `scope: "avery"`.
- **Refresh:** the token must match the grant's current hash, or its previous
  hash within 2 minutes of the rotation (a lost response). Each refresh token
  is `HMAC(grant's secret salt, previous refresh token)`, so presenting the
  current token advances the chain, and presenting the previous one within
  the grace window returns the same successor again without advancing.
  Overlapping refreshes and retries therefore all end up with the same valid
  token, and a stolen token alone cannot predict the next. A new access token
  is minted each time; the grant's *expired* access-token rows are deleted,
  live ones expire on their own. Anything else, or a revoked grant, is
  `invalid_grant`. *(Deterministic chain added after the branch review.)*
- **Refresh tokens never expire**, so a connection lasts until it is
  revoked.
- **Revocation:** `/oauth/revoke` with either token, `DELETE
  /api/oauth/grants/{id}`, or `DELETE /api/agent-tokens/{id}` on one of a
  grant's access tokens all revoke the whole grant (`revoked_at` on the grant
  and all its access tokens).
- **Reconnecting a web app replaces, it does not pile up** *(my call;
  narrowed during implementation)*: a new grant whose redirect goes to a web
  host revokes the user's earlier live grants with the same `client_id`, or
  the same `client_name` and `redirect_host`. Without this, DCR clients
  (which register anew on every reconnect) would leave a never-expiring
  grant behind each time, since clients may never call `/oauth/revoke`.
  Different apps (Claude, ChatGPT) keep separate grants. A phishing grant
  made through the attacker's own Claude account would also replace the
  victim's Claude grant, so the victim notices. Apps on the user's device
  (loopback or private-use redirects, e.g. Claude Code, Cursor) are *not*
  replaced: Claude Code's CIMD `client_id` is the same on every machine, so
  replacing by id would sign out the user's other machines. Stale device
  grants are visible, with their last-used date, on the Account page.

All secrets are `secrets.token_urlsafe(32)` stored as SHA-256, like agent
tokens.

### Who `/mcp` accepts

The token verifier hashes the bearer and accepts a live `agent_tokens` row:
not revoked, not past `expires_at`, workspace `personal` (fail closed, as in
`get_current_user`), and, if it belongs to a grant, a live grant whose
`resource` is `B/mcp`. That covers both:

- OAuth access tokens (client id taken from the grant), and
- **hand-made agent tokens** for headless bots (client id `agent-token:{id}`).

It returns `scopes=["avery"]`, `expires_at`, `resource` and `subject` (the
user id). Agent tokens and the MCP endpoint are issued by and for the same
service, so this meets the spec's "tokens issued for this server" rule.

A connector access token also works on the REST API, like any agent token;
the in-process tool calls depend on that. Human-only routes refuse it.

### Transport wiring

- One `StreamableHTTPSessionManager` per start, from the low-level server of
  `mcp_server.shared.mcp` after importing `mcp_server.tools`, with
  `stateless=True` and `json_response=True`.
- One async context manager starts it and publishes it for the `/mcp` route
  to find at request time. The FastAPI lifespan uses it after `create_all`
  and the scheduler start; tests use the same helper in a fixture.
- `/mcp` is a single route; in order its ASGI app:
  1. answers 404 if `PUBLIC_BASE_URL` is empty, 405 for anything but `POST`;
  2. checks `Host` against `MCP_ALLOWED_HOSTS` (default the host of
     `PUBLIC_BASE_URL`, plus `localhost:*`/`127.0.0.1:*` when that is local)
     → 421, and a present `Origin` against `B` (plus `http://localhost:*`
     when local) → 403. Requests without `Origin` (server-side clients)
     pass. Before auth, so an unauthenticated smoke test already shows a 421
     if Cloudflare rewrites the host;
  3. runs the SDK's `AuthenticationMiddleware(BearerAuthBackend)` →
     `AuthContextMiddleware` → `RequireAuthMiddleware(["avery"],
     resource_metadata_url)` → the manager's handler (its own transport
     security off, since step 2 did it).
- `_SPAStaticFiles` also excludes `mcp`, `oauth/` and `.well-known/` from
  the `index.html` fallback.

### Tools in remote mode

`mcp_server/shared.py::_get_client()`:

- If `get_access_token()` returns a token: build an `AveryClient` for this
  call with that token, through a factory the app registers at startup
  (`configure_remote_client(factory)`, so `mcp_server` never imports `app`).
  The factory uses `httpx.ASGITransport(app=fastapi_app,
  raise_app_exceptions=False)`. **Never stored in the module global.**
- Otherwise (stdio): the existing env-configured singleton, unchanged.

`AveryClient` gains a `remote` flag that rewrites three messages:

- `AveryAuthError`: "This connection to Avery has expired or was revoked.
  Reconnect Avery in your app's connector settings, or use a new agent
  token."
- `AveryNotFound`: Avery's own detail, without the `AVERY_BASE_URL` / port
  8001 hint.
- `AveryUnavailable`: no uvicorn / `AVERY_BASE_URL` hint.

### Account page: "AI agents & apps"

A new card on `/account`, below Calendar:

- **Connected apps** (`GET /api/oauth/grants`): name, the redirect host or
  "app on this device", whether the name is published (CIMD) or
  self-declared (DCR), connected and last-used dates, **Disconnect**.
- **Agent tokens** (`GET /api/agent-tokens`, now listing only hand-made
  tokens, i.e. `oauth_grant_id IS NULL`): name, created, last used,
  **Revoke**.
- **New token**: a name field; on create, the plaintext is shown once with a
  Copy button, the MCP URL (`B/mcp`), and a ready-to-paste example
  (`Authorization: Bearer …`), plus "You won't see this again."
- A line explaining both: apps that can open a browser connect with the URL
  alone; bots without a browser use a token.
- All of it rides the existing cookie-only routes plus the two new grant
  routes, which use `get_cookie_user` too.

### Login return path

`LoginPage` accepts `?next=`: only a path starting with `/` and not with `//`
or `/\`; anything else is ignored. After password sign-in or sign-up it
navigates there. For Google and Lark, `next` is stashed in `sessionStorage`
before `oauthStart` and popped on the first signed-in render.

### Data (one Alembic revision, after `7c4e9a1b3d52` task_board)

- `oauth_clients`: `client_id` (pk; a URL for CIMD), `kind` (`cimd`/`dcr`),
  `client_info` (JSON of the SDK model, never a secret), `fetched_at`,
  `created_at`.
- `oauth_authorization_requests`: `id` (pk), `client_id`, `client_name`,
  `redirect_uri`, `redirect_uri_provided_explicitly`, `state`,
  `code_challenge`, `scopes`, `resource`, `created_at`, `expires_at`,
  `user_id` (nullable FK, cascade), `code_hash` (nullable, unique),
  `code_expires_at`, `used_at`.
- `oauth_grants`: as above, plus `refresh_salt` (per-grant secret for the
  refresh chain); `user_id` FK cascade; `refresh_token_hash` unique.
- `agent_tokens`: `oauth_grant_id` (nullable FK, cascade), `expires_at`
  (nullable).

### Settings

| Setting | Default | Prod |
|---|---|---|
| `PUBLIC_BASE_URL` | empty = remote MCP and OAuth off | `https://avery.dodofamily.com` |
| `MCP_ALLOWED_HOSTS` | host of `PUBLIC_BASE_URL` | default, unless Cloudflare rewrites `Host` |
| `MCP_CLIENT_METADATA_HOSTS` | empty = any public host | default |
| `MCP_ACCESS_TOKEN_TTL_SECONDS` | 3600 | default |
| `OAUTH_REDIRECT_BASE` (existing) | `http://localhost:5173` | already the prod origin |

### Deploy (documented, not done by this work)

- Cloud Run: add `PUBLIC_BASE_URL` with `--update-env-vars` (not
  `--set-env-vars`, which replaces the set). The migration runs on start.
- Cloudflare: no WAF, Bot Fight Mode or rate-limit rule may challenge
  `/mcp`, `/oauth/*` or `/.well-known/*` (remote clients call from their
  vendors' servers, e.g. Anthropic's `160.79.104.0/21`), and nothing may
  redirect them to another host.
- Smoke test: both metadata documents return JSON (not HTML); `POST /mcp`
  without a token returns 401 with `WWW-Authenticate` (a 421 means Cloudflare
  rewrites `Host`: set `MCP_ALLOWED_HOSTS`); `POST /mcp` with an agent token
  lists the tools.
- `min-instances` stays 0. A cold start runs migrations first, so the first
  discovery request of a connection can approach a 10 s client timeout; a
  retry hits a warm instance. Refresh never needs an outbound fetch.
- Pushing `main` and deploying stay the user's call.

### Docs

`README.md`, a "Connect an AI agent" section replacing the stdio-only
install as the main path:

- **Claude (web, desktop, iOS, Android):** on claude.ai, Connectors → Add →
  Add custom connector, name `Avery`, URL `B/mcp`, keep the detected
  authentication option, Add, Connect, sign in, Allow. The phone apps then
  have it; turn it on per chat from the tools menu. Free plan: one custom
  connector; Team/Enterprise: an owner adds it.
- **Claude Code anywhere:** `claude mcp add --transport http avery B/mcp`,
  then `/mcp` to sign in. Or with a token header for headless use.
- **Other MCP clients** (ChatGPT, Cursor, VS Code…): add a remote MCP server
  with the URL; they sign in the same way.
- **Bots and scripts:** create a token on the Account page; send
  `Authorization: Bearer <token>` to `B/mcp`.
- **Local stdio** (unchanged), for development.
- Disconnecting and revoking; the architecture diagram and stale tool counts
  updated.

`DEPLOY.md`: `PUBLIC_BASE_URL`, the Cloudflare check, the smoke test, and the
first-connection checklist below.

### Checks only real clients can make

- Claude picks CIMD from our metadata and its document's redirect is the
  documented callback; if CIMD fails, "Register automatically" in the
  connector dialog switches Claude to DCR.
- Refresh works after the first hour (a short TTL on the first deploy shows
  it sooner).
- One non-Claude client (e.g. Claude Code with OAuth, or VS Code) completes
  the flow with a loopback redirect.

## Testing (what must be proven)

All through the ASGI app, with no network: the CIMD fetch and DNS lookup are
injectable and mocked. The session manager starts via the shared helper in a
fixture. The concurrent tests give each request its own session on a
temporary SQLite file (the suite's shared session cannot be used
concurrently). The SPA fallback test mounts `_SPAStaticFiles` on a temporary
directory.

- **Discovery:** exact metadata (issuer without trailing slash, CIMD flag,
  `none`, `S256`, resource `B/mcp`); 401 with `WWW-Authenticate` from `/mcp`.
- **End to end, three ways:** a CIMD client with an HTTPS redirect, a DCR
  client with a loopback redirect on a different port than registered, and a
  hand-made agent token: each lists exactly the stdio server's tools over
  `/mcp` and gets the user's own data from a real tool call; the OAuth ones
  also refresh and keep working.
- **Cross-user isolation:** users A and B, each with an OAuth connection and
  an agent token; every credential sees only its own user's tasks and events,
  including when calls for both run concurrently (`asyncio.gather`); A cannot
  read B's task by id (404 through the tool).
- **Clients:** CIMD refused without a fetch for `http`, a non-443 port, a
  private or loopback address, or a host outside `MCP_CLIENT_METADATA_HOSTS`
  when set; refused after fetch for a `client_id` mismatch, a bad redirect,
  oversize or non-JSON; a stale stored copy is used when re-fetch fails. DCR
  refused for `javascript:`, `data:`, non-loopback `http:` redirects or a
  missing name; accepted for HTTPS, loopback and `cursor://`-style URIs.
  Unused DCR clients are pruned.
- **Consent:** approve/deny refuse a Bearer header (403) and no session (401);
  unknown or expired request 404; a code works once; expired code, wrong PKCE
  verifier, changed redirect URI or foreign `resource` refused.
- **Tokens:** an expired access token is 401 at `/mcp` and `/api/*`; refresh
  rotation and the grace window; revoked grant cannot refresh;
  `/oauth/revoke`, `DELETE /api/oauth/grants/{id}` and `DELETE
  /api/agent-tokens/{id}` all cut off `/mcp`; reconnecting the same client
  replaces its grant while a different client's grant survives; an agent
  token in another workspace is refused at `/mcp`.
- **Human-only:** OAuth access tokens and agent tokens are refused by every
  human-only route, including the new grant routes.
- **Disabled:** with `PUBLIC_BASE_URL` empty, `/mcp`, `/oauth/*` and
  `/.well-known/*` are 404, not the SPA.
- **Transport:** wrong `Host` → 421; wrong `Origin` → 403; `GET /mcp` → 405.
- `test_mcp_security.py` and the stdio tests keep passing unchanged.
- **Frontend:** the `next` sanitiser; the consent page's allow, cancel,
  expired and signed-out states and its CIMD/DCR wording; the Account card's
  token creation (plaintext shown once), revoke and disconnect.

## Found along the way, not fixed here

- Google and Lark sign-in keep their `state` and link tokens in process
  memory (`app/services/oauth.py`). With two instances, a callback landing on
  the other one fails. This already affects normal sign-in; for connecting
  an app it matters only if the user signs in with Google or Lark during the
  flow. A separate fix.

## Left to the builder

- Module layout (e.g. `app/services/mcp_oauth.py`, `app/routers/oauth.py`,
  `app/mcp_http.py`, `frontend/src/pages/ConnectPage.tsx`, an
  `AgentsCard` in the Account page).
- How the provider gets a database session outside FastAPI's dependency
  system (injectable, so tests use the test database).
- Consent page and card styling (match `LoginPage` and the existing cards).
- Whether per-call `AveryClient`s share one `ASGITransport`.
- Whether the CIMD fetch pins the connection to the checked IP.

## Sources

- Claude connector docs: https://claude.com/docs/connectors/building/authentication ,
  https://claude.com/docs/connectors/building ,
  https://claude.com/docs/connectors/custom/add-unlisted (read 2026-12-01).
- MCP authorization spec:
  https://modelcontextprotocol.io/specification/2025-11-25/basic/authorization ,
  https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization .
- Hosting MCP on Cloud Run: https://docs.cloud.google.com/run/docs/host-mcp-servers .
- GitHub's remote MCP server (OAuth plus PAT):
  https://docs.github.com/en/copilot/how-tos/context/model-context-protocol/using-the-github-mcp-server .
- RFC 8252 (OAuth for native apps), RFC 7009 (revocation), RFC 9728, RFC 8414.
