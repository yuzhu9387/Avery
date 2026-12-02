# Remote MCP Server Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Serve Avery's MCP tools at `https://avery.dodofamily.com/mcp` over Streamable HTTP, reachable by any MCP client through OAuth 2.1 (Avery as the authorization server) and by headless bots through agent tokens, with a consent page and an Account card to manage both.

**Architecture:** Everything lives in the existing FastAPI service. Avery implements the MCP SDK's `OAuthAuthorizationServerProvider` with database-backed clients (CIMD + DCR), pending requests, grants and refresh tokens; OAuth access tokens are `agent_tokens` rows with an expiry and a grant link. `/mcp` verifies the bearer, then the unchanged tools call the REST API in-process through `httpx.ASGITransport` with the caller's own token.

**Tech Stack:** FastAPI, SQLAlchemy async, Alembic, `mcp` 1.29 (FastMCP, auth handlers, `StreamableHTTPSessionManager`), httpx, pytest-asyncio; React 19 + TypeScript + react-query, vitest.

**Spec:** `docs/superpowers/specs/2026-12-01-remote-mcp-connector-design.md`

## Global Constraints

- Backend commands run from `backend/` with the main checkout's venv: `arch -arm64 /Users/guoyuzhu/avery/backend/.venv/bin/python -m pytest -q` (baseline: 493 passed). Frontend commands run from `frontend/` with `arch -arm64` (install once with `arch -arm64 npm ci`).
- `mcp>=1.29,<1.30` in `backend/pyproject.toml`.
- `PUBLIC_BASE_URL` has no trailing slash. Issuer is exactly `PUBLIC_BASE_URL`; resource is exactly `PUBLIC_BASE_URL + "/mcp"`.
- One scope: `avery`. Never advertise `offline_access`.
- Lifetimes: access token 3600 s (`MCP_ACCESS_TOKEN_TTL_SECONDS`); refresh token never expires; refresh grace 120 s; pending request 600 s; authorization code 300 s; stored CIMD copy refreshed after 24 h; ungranted DCR clients pruned after 24 h.
- CIMD fetch: `https`, port 443, public IPs only, 5 s timeout, no redirects, 64 KB max, `Accept: application/json`, no credentials, never `Metadata-Flavor`.
- Secrets: `secrets.token_urlsafe(32)`, stored as SHA-256 hex (reuse `agent_auth._hash`).
- Datetimes are naive local `datetime.now()`, like the rest of the app.
- `backend/mcp_server` never imports `app`.
- Every route a human uses to manage credentials depends on `get_cookie_user` (Bearer → 403).
- No new frontend dependencies. UI copy in English, matching the app.
- Commits end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. A DCR client (ChatGPT, or Claude in DCR mode) registers anew on every reconnect → the user still ends up with one live grant per app, not one per reconnect. Pinned in Task 3 (`test_reconnect_same_app_replaces_grant_even_with_new_client_id`).
2. A loopback redirect whose port differs from the registered one (Claude Code, VS Code) → accepted, and the code is delivered to the requested port; the same port trick on an `https` host → refused. Pinned in Task 2.
3. Two users' tool calls running at the same moment through `/mcp` → each sees only its own data. Pinned in Task 6.
4. A signed-out user opens the consent link on a phone and signs in with a password → lands back on the same `/connect?request=…`. Pinned in Task 7 (`safeNext` tests + browser check).
5. A token refresh lands on a cold instance while the client's metadata URL is unreachable → the stored client copy is used and the refresh succeeds. Pinned in Task 2 (`test_stale_cimd_copy_is_used_when_refetch_fails`) and Task 5 (`test_refresh_succeeds_when_cimd_refetch_fails`).

---

## File Structure

Backend
- `backend/app/config.py` — modify: the four new settings and helpers.
- `backend/app/models/oauth.py` — create: `OAuthClient`, `OAuthAuthorizationRequest`, `OAuthGrant`.
- `backend/app/models/agent_token.py`, `backend/app/models/__init__.py` — modify.
- `backend/alembic/versions/5c1e0a7b3d92_oauth_remote_mcp.py` — create.
- `backend/app/services/agent_auth.py` — modify: expiry, grant link, list filter, revoke cascade.
- `backend/app/services/oauth_clients.py` — create: redirect policy, CIMD fetch, `ClientStore`.
- `backend/app/services/oauth_grants.py` — create: grants, token issue/rotate/revoke, `/mcp` token check.
- `backend/app/services/mcp_oauth.py` — create: `AveryOAuthProvider`, consent functions.
- `backend/app/mcp_http.py` — create: discovery, `/oauth/*`, `/mcp` ASGI app, session-manager runner, remote-client factory, `install(app)`.
- `backend/app/routers/oauth.py`, `backend/app/schemas/oauth.py` — create: consent, grants and info API.
- `backend/app/main.py` — modify: install, lifespan, SPA exclusions.
- `backend/mcp_server/shared.py`, `backend/mcp_server/client.py` — modify: remote client path and messages.
- Tests: `backend/tests/oauth_helpers.py`, `test_oauth_clients.py`, `test_oauth_grants.py`, `test_mcp_oauth.py`, `test_oauth_http.py`, `test_mcp_remote.py`; extend `test_agent_tokens.py`.

Frontend
- `frontend/src/lib/safeNext.ts` (+ `.test.ts`), `frontend/src/lib/mcpSnippet.ts` (+ `.test.ts`).
- `frontend/src/api/oauth.ts`, `frontend/src/api/agentTokens.ts`, `frontend/src/hooks/useAgents.ts`.
- `frontend/src/pages/ConnectPage.tsx`, `frontend/src/components/AgentsCard.tsx`.
- Modify: `frontend/src/main.tsx`, `frontend/src/App.tsx`, `frontend/src/pages/LoginPage.tsx`, `frontend/src/pages/AccountPage.tsx`.

Docs: `README.md`, `DEPLOY.md`.

---

### Task 1: Settings, schema and agent-token changes

**Files:**
- Modify: `backend/pyproject.toml`, `backend/app/config.py`, `backend/app/models/agent_token.py`, `backend/app/models/__init__.py`, `backend/app/services/agent_auth.py`
- Create: `backend/app/models/oauth.py`, `backend/alembic/versions/5c1e0a7b3d92_oauth_remote_mcp.py`
- Test: `backend/tests/test_agent_tokens.py` (extend), `backend/tests/test_oauth_migration.py`

**Interfaces:**
- Produces:
  - `Settings.public_base_url: str = ""`, `mcp_allowed_hosts: str = ""` (comma-separated), `mcp_client_metadata_hosts: str = ""` (comma-separated), `mcp_access_token_ttl_seconds: int = 3600`.
  - `Settings.mcp_enabled() -> bool`, `mcp_issuer() -> str`, `mcp_resource() -> str`, `mcp_allowed_host_list() -> list[str]` (default `[host of public_base_url]`, plus `"localhost:*"`, `"127.0.0.1:*"` when that host is local), `mcp_client_metadata_host_list() -> list[str]`.
  - Models (columns exactly as the spec's Data section): `OAuthClient` (`oauth_clients`, pk `client_id` String(512), `kind` String(8), `client_info` Text, `fetched_at`, `created_at`); `OAuthAuthorizationRequest` (`oauth_authorization_requests`, pk `id` String(64), …, `user_id` FK users CASCADE nullable, `code_hash` String(64) unique nullable); `OAuthGrant` (`oauth_grants`, pk `id` int, `user_id` FK CASCADE indexed, `client_id`, `client_name` String(200), `client_kind` String(8), `redirect_host` String(255) nullable, `scopes`, `resource`, `refresh_token_hash` unique, `prev_refresh_token_hash` indexed nullable, `refresh_rotated_at`, `created_at`, `last_used_at`, `revoked_at`).
  - `AgentToken.oauth_grant_id: int | None` (FK `oauth_grants.id` CASCADE, indexed), `AgentToken.expires_at: datetime | None`.
  - `agent_auth.issue(session, user_id: int, *, name, workspace, expires_at=None, oauth_grant_id=None, commit=True) -> tuple[AgentToken, str]` — note: takes `user_id`; update the one existing caller (`routers/agent_tokens.py`) and tests.
  - `agent_auth.resolve` returns None when `expires_at` is set and in the past.
  - `agent_auth.list_for_user` returns only rows with `oauth_grant_id IS NULL`.

- [ ] **Step 1: Write the failing tests** in `test_agent_tokens.py`:
  - `test_expired_token_does_not_resolve`: issue with `expires_at=datetime.now() - timedelta(seconds=1)` → `resolve(...) is None`; with `+1h` → returns the row.
  - `test_list_hides_oauth_access_tokens`: one hand-made token and one with `oauth_grant_id` set (insert an `OAuthGrant` row) → `list_for_user` returns only the hand-made one.
  - `test_expired_token_is_401_on_the_api`: HTTP `GET /api/tasks` with an expired token's Bearer → 401.
  And `test_oauth_migration.py::test_upgrade_creates_oauth_tables`: run `alembic upgrade head` (via `alembic.command` with `sqlalchemy.url` set to a temp SQLite file) and assert the three tables and the two `agent_tokens` columns exist; then `downgrade("22d8b03f48f1")` removes them.
- [ ] **Step 2: Run** `arch -arm64 /Users/guoyuzhu/avery/backend/.venv/bin/python -m pytest -q tests/test_agent_tokens.py tests/test_oauth_migration.py` — expected: FAIL (missing columns/modules).
- [ ] **Step 3: Implement** settings, models, `agent_auth` changes, the pin, and the migration (revision `5c1e0a7b3d92`, down `22d8b03f48f1`; follow `22d8b03f48f1_routine_skips_and_detached.py` for style and the `has_table` guard; on SQLite add the FK column with `batch_alter_table`).
- [ ] **Step 4: Run** the same tests → PASS; then the full suite → all pass.
- [ ] **Step 5: Commit** `feat(oauth): schema and settings for the remote MCP server`.

### Task 2: OAuth clients — redirect policy, CIMD, DCR store

**Files:**
- Create: `backend/app/services/oauth_clients.py`, `backend/tests/test_oauth_clients.py`, `backend/tests/oauth_helpers.py`

**Interfaces:**
- Consumes: Task 1 models and settings.
- Produces:
  - `redirect_uri_allowed(uri: str) -> bool`, `redirect_uri_matches(registered: str, requested: str) -> bool` (exact; for loopback hosts `localhost`/`127.0.0.1`/`[::1]` with `http`, compare all but the port).
  - `class AveryClientInfo(OAuthClientInformationFull)` overriding `validate_redirect_uri(redirect_uri: AnyUrl | None) -> AnyUrl`, returning the *requested* URI when it matches a registered one; plus `kind: Literal["cimd","dcr"]` (excluded from the JSON it is stored as, or stored alongside — builder's choice).
  - `class ClientMetadataError(Exception)`.
  - `is_public_ip(ip: str) -> bool` (`ipaddress.ip_address(ip).is_global and not .is_multicast`).
  - `async def fetch_client_metadata(url: str, *, http: httpx.AsyncClient, resolve: Callable[[str], Awaitable[list[str]]], allowed_hosts: list[str]) -> AveryClientInfo` — raises `ClientMetadataError`.
  - `class ClientStore(session_factory, *, fetch: Callable[[str], Awaitable[AveryClientInfo]], now: Callable[[], datetime] = datetime.now)` with `async get_client(client_id: str) -> AveryClientInfo | None` and `async register(info: OAuthClientInformationFull) -> None` (raises SDK `RegistrationError(error="invalid_redirect_uri" | "invalid_client_metadata")`).
  - `tests/oauth_helpers.py`: `fake_cimd(docs: dict[str, dict]) -> fetch callable`, `CLAUDE_CIMD_URL = "https://claude.ai/oauth/test-client-metadata"`, `CLAUDE_CALLBACK = "https://claude.ai/api/mcp/auth_callback"`, `pkce_pair() -> tuple[verifier, challenge]`.

- [ ] **Step 1: Write the failing tests:**
  - `test_redirect_policy` (parametrized): allowed — `https://claude.ai/api/mcp/auth_callback`, `http://localhost:33418/cb`, `http://127.0.0.1/callback`, `http://[::1]:9/cb`, `cursor://anysphere.cursor-retrieval/oauth/callback`; refused — `http://example.com/cb`, `javascript:alert(1)`, `data:text/html,x`, `file:///etc/passwd`, `https://claude.ai/cb#frag`, `about:blank`.
  - `test_loopback_port_is_ignored_but_https_port_is_not`: `redirect_uri_matches("http://localhost/callback", "http://localhost:51234/callback")` is True; `("https://a.com/cb", "https://a.com:8443/cb")` is False; `("http://localhost/callback", "http://localhost:5/other")` is False; `AveryClientInfo.validate_redirect_uri` returns the port-bearing URI.
  - `test_cimd_refused_without_fetch` (parametrized): `http://…`, `https://h.com:8443/x`, `https://h.com` (no path), `https://u@h.com/x`, `https://h.com/x?q=1`, a host resolving to `10.0.0.5`, `127.0.0.1`, `169.254.169.254`, `100.64.0.1`, `::1`; and a host outside `allowed_hosts` when that list is non-empty — assert the fake HTTP transport saw zero requests.
  - `test_cimd_refused_after_fetch` (parametrized): `client_id` mismatch, empty `redirect_uris`, a `javascript:` redirect, `token_endpoint_auth_method="client_secret_basic"`, missing `client_name`, non-JSON body, 404, a 70 KB body, a 302.
  - `test_cimd_ok_builds_public_client`: result has `scope == "avery"`, `token_endpoint_auth_method == "none"`, both grant types, the doc's `client_name`, `kind == "cimd"`.
  - `test_cimd_is_stored_and_reused_within_24h`: two `get_client` calls → one fetch.
  - `test_stale_cimd_copy_is_used_when_refetch_fails`: stored copy 25 h old, fetch raises → `get_client` returns the stored copy.
  - `test_unknown_cimd_with_failing_fetch_is_none`.
  - `test_dcr_register_stores_without_secret`: register an `OAuthClientInformationFull` with `client_secret="s"`, `token_endpoint_auth_method="client_secret_post"` → stored `client_info` JSON has no secret; `get_client` returns `client_secret is None`; the passed-in object still has `client_secret == "s"`.
  - `test_dcr_refuses_bad_redirect_and_missing_name`, `test_dcr_missing_scope_becomes_avery`.
  - `test_ungranted_dcr_clients_are_pruned_after_24h`: a 25 h old DCR client with no grant is gone after the next `register`; one with a grant stays.
- [ ] **Step 2: Run** `… -m pytest -q tests/test_oauth_clients.py` → FAIL.
- [ ] **Step 3: Implement** `oauth_clients.py`. Default `resolve` uses `asyncio.get_running_loop().getaddrinfo(host, 443)`; the production `fetch` uses one module-level `httpx.AsyncClient(follow_redirects=False, timeout=5.0)` and reads at most 65,536 bytes via `aiter_bytes`.
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(oauth): client identification by metadata document or registration`.

### Task 3: Grants and tokens

**Files:**
- Create: `backend/app/services/oauth_grants.py`, `backend/tests/test_oauth_grants.py`
- Modify: `backend/app/services/agent_auth.py` (revoke cascade)

**Interfaces:**
- Consumes: Task 1 (`agent_auth.issue/resolve`, models), Task 2 (`AveryClientInfo.kind`).
- Produces:
  - `@dataclass IssuedTokens(access_token: str, refresh_token: str, expires_in: int)`.
  - `redirect_host_of(redirect_uri: str) -> str | None` (`None` for loopback and private-use schemes).
  - `async create_grant(session, *, user_id: int, client_id: str, client_name: str, client_kind: str, redirect_uri: str, scopes: list[str], resource: str) -> IssuedTokens` — revokes the user's live grants with the same `client_id`, or the same `client_name` and `redirect_host`; access token row named `f"{client_name} (OAuth)"`, workspace `SUPPORTED_WORKSPACE`.
  - `async find_by_refresh_token(session, token: str) -> OAuthGrant | None` (current hash, or previous hash within 120 s; live grants only).
  - `async rotate(session, grant: OAuthGrant) -> IssuedTokens` (also deletes the grant's expired access-token rows, sets `last_used_at`).
  - `async revoke_grant(session, grant: OAuthGrant) -> None`; `async revoke_for_user(session, user_id: int, grant_id: int) -> bool`; `async list_live(session, user_id: int) -> list[OAuthGrant]`.
  - `async resolve_mcp_token(session, token: str, *, resource: str) -> AccessToken | None` (SDK `AccessToken`; `client_id` = grant's, or `f"agent-token:{row.id}"`; `scopes=["avery"]`; `expires_at` as int epoch or None; `resource`; `subject=str(user_id)`).
  - `agent_auth.revoke` revokes the whole grant when the row has `oauth_grant_id`.

- [ ] **Step 1: Write the failing tests:**
  - `test_create_grant_issues_working_tokens`: the access token resolves through `agent_auth.resolve` to the user; `expires_in == 3600`; the row's `expires_at` ≈ now + 1 h.
  - `test_reconnect_same_client_id_replaces_grant`.
  - `test_reconnect_same_app_replaces_grant_even_with_new_client_id`: two DCR ids, both named `Claude`, both redirecting to `claude.ai` → first grant revoked and its access token no longer resolves.
  - `test_different_apps_keep_separate_grants`: `Claude`/`claude.ai` and `ChatGPT`/`chatgpt.com` both live.
  - `test_rotate_issues_new_pair_and_old_refresh_works_only_in_grace`: after `rotate`, the old refresh token is found at +60 s and not at +121 s (inject `now`).
  - `test_rotate_keeps_live_access_tokens_and_deletes_expired_ones`.
  - `test_revoked_grant_has_no_refresh_and_no_access`.
  - `test_revoking_an_access_token_row_revokes_its_grant`: `agent_auth.revoke(...)` on the grant's token → `find_by_refresh_token` is None.
  - `test_resolve_mcp_token_accepts_hand_made_agent_tokens`: `client_id == f"agent-token:{id}"`, `expires_at is None`.
  - `test_resolve_mcp_token_refuses` (parametrized): revoked, expired, workspace `"work"`, grant revoked, grant with a different `resource`.
- [ ] **Step 2: Run** `… -m pytest -q tests/test_oauth_grants.py` → FAIL.
- [ ] **Step 3: Implement** `oauth_grants.py` and the `agent_auth.revoke` cascade (import inside the function to avoid a cycle if needed).
- [ ] **Step 4: Run** → PASS; full suite → pass.
- [ ] **Step 5: Commit** `feat(oauth): grants with rotating refresh tokens`.

### Task 4: The provider and the consent decision

**Files:**
- Create: `backend/app/services/mcp_oauth.py`, `backend/tests/test_mcp_oauth.py`

**Interfaces:**
- Consumes: Task 2 `ClientStore`, `AveryClientInfo`; Task 3 `create_grant`, `find_by_refresh_token`, `rotate`, `revoke_grant`, `resolve_mcp_token`.
- Produces:
  - `class AveryOAuthProvider(session_factory, clients: ClientStore)` implementing every method of the SDK's `OAuthAuthorizationServerProvider[AuthorizationCode, RefreshToken, AccessToken]`. `authorize` validates `resource` (equal to `settings.mcp_resource()` ignoring one trailing slash, else `AuthorizeError("invalid_request", …)`), defaults empty scopes to `["avery"]`, stores the pending request, returns `f"{settings.oauth_redirect_base}/connect?request={id}"`. `load_authorization_code` requires: code hash match, same client, approved, not used, not expired; sets `subject=str(user_id)`. `exchange_authorization_code` marks it used and calls `create_grant`, returning `OAuthToken(access_token, token_type="Bearer", expires_in, refresh_token, scope="avery")`. `load_refresh_token` / `exchange_refresh_token` wrap Task 3 (client id must match). `load_access_token` delegates to `resolve_mcp_token`. `revoke_token` revokes the token's grant (no-op for hand-made agent tokens).
  - `class PendingNotFound(Exception)`.
  - `async load_pending(session, request_id: str) -> OAuthAuthorizationRequest` (raises `PendingNotFound` if missing, expired, or already approved).
  - `async approve(session, user_id: int, request_id: str) -> str` — returns `redirect_uri` with `code`, `state` (if any) and `iss=settings.mcp_issuer()` via the SDK's `construct_redirect_uri`.
  - `async deny(session, request_id: str) -> str` — `error=access_denied`, `state`, `iss`; deletes the row.
  - Pending rows: lazily delete expired, unapproved rows and used rows on each `authorize`.

- [ ] **Step 1: Write the failing tests** (provider driven directly, client store from Task 2 with `fake_cimd`):
  - `test_authorize_rejects_foreign_resource` (`https://evil.example/mcp`) and accepts `B/mcp/`.
  - `test_authorize_returns_connect_url_and_pending_row`.
  - `test_approve_then_exchange_returns_bearer_tokens`: redirect URL has `code`, the original `state`, `iss=B`; exchange returns `token_type == "Bearer"`, `scope == "avery"`, `expires_in == 3600`.
  - `test_code_is_single_use`, `test_expired_code_is_refused` (inject time), `test_code_of_another_client_is_refused`.
  - `test_pending_expires_after_10_minutes`, `test_approve_twice_fails`, `test_deny_returns_access_denied_and_deletes`.
  - `test_refresh_through_provider_rotates`, `test_refresh_with_other_clients_token_is_refused`.
  - `test_revoke_token_revokes_grant` (with either token).
- [ ] **Step 2: Run** `… -m pytest -q tests/test_mcp_oauth.py` → FAIL.
- [ ] **Step 3: Implement** `mcp_oauth.py`.
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(oauth): authorization server provider and consent decisions`.

### Task 5: HTTP endpoints — discovery, `/oauth/*`, consent and grants API

**Files:**
- Create: `backend/app/mcp_http.py`, `backend/app/routers/oauth.py`, `backend/app/schemas/oauth.py`, `backend/tests/test_oauth_http.py`
- Modify: `backend/app/main.py`, `backend/tests/conftest.py` (an opt-in fixture only)

**Interfaces:**
- Consumes: Task 4 provider and consent functions; Task 3 `list_live`, `revoke_for_user`.
- Produces:
  - `mcp_http.configure(*, session_factory, fetch=None) -> None` (tests swap the database and the CIMD fetch); module state holds the `ClientStore` and `AveryOAuthProvider`.
  - `mcp_http.install(app: FastAPI) -> None`: inserts, before the SPA mount, the Starlette routes for `/.well-known/oauth-protected-resource/mcp`, `/.well-known/oauth-protected-resource`, `/.well-known/oauth-authorization-server`, `/oauth/authorize` (SDK `AuthorizationHandler`), `/oauth/token` (SDK `TokenHandler` + `ClientAuthenticator`), `/oauth/register` (SDK `RegistrationHandler` with `ClientRegistrationOptions(enabled=True, valid_scopes=["avery"], default_scopes=["avery"])`), `/oauth/revoke` (ours: form `token`, optional `client_id`; always 200 `{}`; CORS like the SDK's). Each answers 404 when `settings.mcp_enabled()` is False.
  - Discovery JSON exactly as the spec's "Discovery documents" section, from `settings` at request time.
  - Router `/api/oauth` (all `get_cookie_user`): `GET /requests/{id}` → `ConnectRequestOut{client_name: str, identity: "published" | "self_declared", publisher_host: str | None, redirect_host: str | None, expires_at: datetime}`; `POST /requests/{id}/approve` and `/deny` → `{redirect_url: str}`; `GET /grants` → `list[GrantOut{id, client_name, identity, publisher_host, redirect_host, created_at, last_used_at}]`; `DELETE /grants/{id}` → 204 or 404; `GET /info` → `{mcp_url: str | None}`. `PendingNotFound` → 404 `"this connection request has expired"`.
  - `_SPAStaticFiles` fallback excludes `mcp`, `oauth/…`, `.well-known/…`.
  - Test fixture `remote_mcp` in `test_oauth_http.py` (or `oauth_helpers.py`): monkeypatches `settings.public_base_url = "https://avery.test"` and `settings.oauth_redirect_base = "https://avery.test"`, builds a temp-file SQLite engine with `create_all`, overrides `get_session` with a per-request session from it, calls `mcp_http.configure(session_factory=…, fetch=fake_cimd(...))`, yields a factory of httpx clients on `ASGITransport(app)` with `base_url="https://avery.test"`, restores everything after.
  - Helper `oauth_helpers.connect(client_http, browser_http, *, cimd: bool, redirect_uri: str) -> dict` that runs register (if DCR) → authorize → `GET /api/oauth/requests/{id}` → approve → token, returning the token response.

- [ ] **Step 1: Write the failing tests:**
  - `test_metadata_documents_are_exact`: AS metadata `issuer == "https://avery.test"` (no slash), `authorization_endpoint == "https://avery.test/oauth/authorize"`, `client_id_metadata_document_supported is True`, `"none" in token_endpoint_auth_methods_supported`, `code_challenge_methods_supported == ["S256"]`, `scopes_supported == ["avery"]`, no `offline_access` anywhere; both PRM URLs return `resource == "https://avery.test/mcp"`, `authorization_servers == ["https://avery.test"]`.
  - `test_everything_is_404_when_disabled` (parametrized over the seven paths plus `/mcp`) with `public_base_url = ""`.
  - `test_spa_fallback_skips_mcp_paths`: mount `_SPAStaticFiles` on a temp dir holding `index.html`; `/mcp`, `/oauth/token`, `/.well-known/x` → 404; `/tasks` → the HTML.
  - `test_full_flow_cimd_and_dcr` (parametrized): `connect(...)` succeeds for a CIMD client with `CLAUDE_CALLBACK` and a DCR client with `http://127.0.0.1:{port}/callback` registered as `http://127.0.0.1/callback`; then `grant_type=refresh_token` returns a new pair.
  - `test_refresh_succeeds_when_cimd_refetch_fails`: age the stored copy 25 h, make the fake fetch raise, refresh → 200.
  - `test_token_refuses_bad_pkce_and_changed_redirect`.
  - `test_consent_api_refuses_bearer_and_anonymous` (parametrized over the six `/api/oauth/*` routes plus `POST /api/agent-tokens` and `PATCH /api/auth/me`): a real OAuth access token as Bearer → 403, no cookie → 401.
  - `test_unknown_request_is_404`.
  - `test_revoke_endpoint_is_200_and_revokes` (also 200 for an unknown token).
  - `test_grants_list_and_disconnect`: after connecting, `GET /api/oauth/grants` shows one grant with `identity == "published"` and `redirect_host == "claude.ai"`; `DELETE` → 204 and refresh now `invalid_grant`; another user's grant id → 404.
  - `test_agent_token_list_excludes_oauth_tokens` (HTTP).
- [ ] **Step 2: Run** `… -m pytest -q tests/test_oauth_http.py` → FAIL.
- [ ] **Step 3: Implement** `mcp_http.py` (minus `/mcp`), the router and schemas; call `mcp_http.install(app)` and `app.include_router(oauth_router.router)` in `main.py`; default `configure` uses `app.database.SessionLocal` and the real fetch.
- [ ] **Step 4: Run** → PASS; full suite → pass.
- [ ] **Step 5: Commit** `feat(oauth): discovery, OAuth endpoints and the consent API`.

### Task 6: `/mcp` and remote tools

**Files:**
- Modify: `backend/app/mcp_http.py`, `backend/app/main.py`, `backend/mcp_server/shared.py`, `backend/mcp_server/client.py`
- Create: `backend/tests/test_mcp_remote.py`

**Interfaces:**
- Consumes: Task 5 (`install`, `configure`, the `remote_mcp` fixture, `connect` helper); Task 3 `resolve_mcp_token` via the provider.
- Produces:
  - `mcp_http.running() -> AsyncContextManager[None]`: builds a `StreamableHTTPSessionManager(app=shared.mcp._mcp_server, stateless=True, json_response=True, security_settings=None)` after `import mcp_server.tools`, enters `run()`, publishes it for the route, clears it on exit. Lifespan: `async with mcp_http.running(): yield` after `start_scheduler()`.
  - The `/mcp` route (registered by `install`): 404 when disabled; 405 for non-POST; 421 when `Host` not in `settings.mcp_allowed_host_list()` (support `name:*` entries); 403 when `Origin` is present and not `settings.mcp_issuer()` (or `http://localhost:*` when local); then `AuthenticationMiddleware(BearerAuthBackend(ProviderTokenVerifier(provider)))` → `AuthContextMiddleware` → `RequireAuthMiddleware(["avery"], f"{issuer}/.well-known/oauth-protected-resource/mcp")` → `StreamableHTTPASGIApp`-equivalent calling the published manager (503 if none is running).
  - `mcp_server.shared.configure_remote_client(factory: Callable[[str], AveryClient] | None) -> None`; `_get_client()` returns `factory(token.token)` when `get_access_token()` is not None and a factory is set; else the stdio singleton. Never assigns `_client` in the remote path.
  - `AveryClient(..., remote: bool = False)`; remote messages exactly as the spec's "Tools in remote mode".
  - `install(app)` registers the factory: `AveryClient(base_url="http://avery.internal", token=token, transport=ASGITransport(app=app, raise_app_exceptions=False), remote=True)`.
  - Test helper `mcp_rpc(http, token: str | None, method: str, params: dict | None = None, *, headers: dict | None = None) -> httpx.Response` posting JSON-RPC 2.0 with `Accept: application/json, text/event-stream` and `MCP-Protocol-Version: 2025-11-25`.

- [ ] **Step 1: Write the failing tests:**
  - `test_mcp_401_has_resource_metadata`: no token → 401 and `WWW-Authenticate` contains `resource_metadata="https://avery.test/.well-known/oauth-protected-resource/mcp"`.
  - `test_get_and_delete_are_405`, `test_wrong_host_is_421`, `test_wrong_origin_is_403`, `test_missing_origin_passes` (with a valid token).
  - `test_tools_list_matches_stdio` (parametrized: CIMD OAuth token, DCR OAuth token, hand-made agent token): `tools/list` names == `{t.name for t in await shared.mcp.list_tools()}` (do not hardcode 11).
  - `test_tool_call_returns_own_data`: create a task as the user via the cookie API, `tools/call avery_tasks {"action": "list"}` → contains it.
  - `test_cross_user_isolation_concurrent`: users A and B each with an OAuth token and an agent token, each owning one distinctly named task; `asyncio.gather` of eight `avery_tasks list` calls interleaving all four credentials → every result contains only its owner's task; A calling `avery_tasks {"action": "get", "task_id": <B's id>}` → tool error mentioning not found.
  - `test_expired_access_token_is_401_then_refresh_works` (inject expiry), `test_revoked_grant_is_401`, `test_other_workspace_agent_token_is_401`.
  - `test_remote_auth_error_message_mentions_reconnecting`: `AveryClient(remote=True)` against a mock transport returning 401 → message contains "Reconnect Avery" and not `AVERY_AGENT_TOKEN`; `remote=False` unchanged.
  - `test_stdio_path_unchanged`: with no access token in context, `_get_client()` returns the `_install`ed singleton (existing `tests/mcp_helpers._install`).
- [ ] **Step 2: Run** `… -m pytest -q tests/test_mcp_remote.py` → FAIL.
- [ ] **Step 3: Implement.** The fixture enters `mcp_http.running()` itself since tests never run the lifespan.
- [ ] **Step 4: Run** → PASS; full suite (incl. `test_mcp_security.py`, `test_mcp_server.py`) → pass.
- [ ] **Step 5: Smoke-run locally:** start uvicorn with `PUBLIC_BASE_URL=http://localhost:8001` on port 8001 from the worktree; `curl -s localhost:8001/.well-known/oauth-authorization-server` → JSON; `curl -s -o /dev/null -w '%{http_code}' -X POST localhost:8001/mcp` → `401`.
- [ ] **Step 6: Commit** `feat(mcp): serve the tools over streamable HTTP at /mcp`.

### Task 7: Frontend — sign-in return path and the consent page

**Files:**
- Create: `frontend/src/lib/safeNext.ts`, `frontend/src/lib/safeNext.test.ts`, `frontend/src/api/oauth.ts`, `frontend/src/pages/ConnectPage.tsx`
- Modify: `frontend/src/main.tsx`, `frontend/src/App.tsx`, `frontend/src/pages/LoginPage.tsx`

**Interfaces:**
- Consumes: Task 5's `/api/oauth/requests/*` shapes.
- Produces:
  - `safeNext(raw: string | null | undefined): string | null`; `stashNext(next: string): void`; `popStashedNext(): string | null` (sessionStorage key `avery.next`, validated through `safeNext`, removed on read).
  - `api/oauth.ts`: `ConnectRequest`, `Grant` types mirroring Task 5; `getConnectRequest(id)`, `approveConnect(id) -> {redirect_url}`, `denyConnect(id) -> {redirect_url}`, `listGrants()`, `disconnectGrant(id)`, `getMcpInfo() -> {mcp_url: string | null}`. Ids go through `encodeURIComponent`.
  - Route `{ path: '/connect', element: <ConnectPage /> }` next to `/login`.

- [ ] **Step 1: Write the failing test** `safeNext.test.ts`: `/connect?request=abc` kept; `null`, `''`, `https://evil.com`, `//evil.com`, `/\\evil.com`, `javascript:alert(1)` → `null`; `popStashedNext` returns a stashed value once, then `null`, and refuses a stashed `//evil.com`.
- [ ] **Step 2: Run** `arch -arm64 npx vitest run src/lib/safeNext.test.ts` → FAIL.
- [ ] **Step 3: Implement** `safeNext.ts`; LoginPage: `Navigate` to `safeNext(params.get('next')) ?? '/'`, `stashNext` before `oauthStart`, link flow assigns `next ?? '/'`; App: `const [stashed] = useState(popStashedNext)` in the signed-in branch → `<Navigate to={stashed} replace />` when set; ConnectPage with the states and the exact copy from the spec's "Consent and the phishing guard" section (signed-out → `/login?next=` + encoded path and query; expired → the expired copy; Allow/Cancel → `window.location.assign(redirect_url)`; buttons disabled while pending).
- [ ] **Step 4: Run** vitest → PASS; `arch -arm64 npx tsc -b` → no errors; `arch -arm64 npm run lint` → clean.
- [ ] **Step 5: Browser check** (backend with `PUBLIC_BASE_URL=http://localhost:8001`, Vite on 5173, a local test account): create a pending request by opening `http://localhost:8001/oauth/authorize?...` for a DCR client registered with `http://127.0.0.1:9/callback`; signed out → lands on login with `next`, password sign-in returns to `/connect`; the page shows the app name, "Name provided by the app itself", "an app on this device", the warning; Cancel navigates to the callback with `error=access_denied`. Screenshot.
- [ ] **Step 6: Commit** `feat(frontend): consent page for connecting AI apps`.

### Task 8: Frontend — "AI agents & apps" on the Account page

**Files:**
- Create: `frontend/src/api/agentTokens.ts`, `frontend/src/hooks/useAgents.ts`, `frontend/src/components/AgentsCard.tsx`, `frontend/src/lib/mcpSnippet.ts`, `frontend/src/lib/mcpSnippet.test.ts`
- Modify: `frontend/src/pages/AccountPage.tsx`

**Interfaces:**
- Consumes: Task 7 `api/oauth.ts`; existing `/api/agent-tokens`.
- Produces:
  - `api/agentTokens.ts`: `AgentToken {id, name, workspace, created_at, last_used_at, revoked_at}`, `IssuedAgentToken = AgentToken & {token: string}`, `listAgentTokens()`, `createAgentToken({name})`, `revokeAgentToken(id)`.
  - `hooks/useAgents.ts`: `useAgentTokens`, `useCreateAgentToken`, `useRevokeAgentToken`, `useGrants`, `useDisconnectGrant`, `useMcpInfo` (react-query, invalidating their own lists).
  - `mcpConfigSnippet(url: string, token: string): string` — pretty-printed JSON `{"mcpServers":{"avery":{"type":"http","url":url,"headers":{"Authorization":"Bearer " + token}}}}`.
  - `AgentsCard` rendered on `/account` below Calendar.

- [ ] **Step 1: Write the failing test** `mcpSnippet.test.ts`: parses as JSON; `mcpServers.avery.url === url`; header equals `Bearer ${token}`.
- [ ] **Step 2: Run** vitest → FAIL.
- [ ] **Step 3: Implement** the snippet, API, hooks and card: Connected apps list (name, `redirect_host ?? "app on this device"`, "Published identity" vs "Self-declared name", connected/last used, Disconnect with confirm); Agent tokens list (name, created, last used, Revoke with confirm, revoked ones hidden); New token form (name required) → shows the token once with Copy, the MCP URL, the snippet, and "You won't see this token again."; the one-line explanation; when `mcp_url` is null, "Remote MCP is not enabled on this server." in place of the URL and snippet.
- [ ] **Step 4: Run** vitest, `tsc -b`, lint → clean.
- [ ] **Step 5: Browser check:** create a token, see it once, copy works, it lists, revoke removes it; after Task 7's flow approved, the app shows under Connected apps and Disconnect removes it. Screenshot.
- [ ] **Step 6: Commit** `feat(frontend): manage agent tokens and connected apps`.

### Task 9: Docs

**Files:**
- Modify: `README.md`, `DEPLOY.md`

- [ ] **Step 1:** README: add "Connect an AI agent" with the five subsections from the spec's Docs section (Claude apps; Claude Code `claude mcp add --transport http avery https://avery.dodofamily.com/mcp`; other MCP clients; bots and scripts with the Account-page token and `Authorization: Bearer`; local stdio for development); point the old "issue a token from the console" step at the Account page; update the architecture diagram (`MCP client` → `/mcp`), the `mcp_server/` description ("stdio MCP server exposing 4 intent-shaped tools") and the test count.
- [ ] **Step 2:** DEPLOY.md: a "Remote MCP server" section: `gcloud run services update avery --update-env-vars=PUBLIC_BASE_URL=https://avery.dodofamily.com`; the Cloudflare check (no challenge on `/mcp`, `/oauth/*`, `/.well-known/*`; Anthropic `160.79.104.0/21`; no cross-host redirects); the smoke test (three curls with expected codes, and what a 421 means: set `MCP_ALLOWED_HOSTS`, using gcloud's `^;^` delimiter for comma values); cold-start note; first-connection checklist.
- [ ] **Step 3:** Re-read both for stale tool counts or claims ("no UI for this yet").
- [ ] **Step 4: Commit** `docs: connect AI agents to the remote MCP server`.

### Task 10: Whole-branch verification

- [ ] **Step 1:** Full backend suite → all pass (493 + new). Frontend: `vitest run`, `tsc -b`, `lint`, `npm run build` → clean.
- [ ] **Step 2:** `alembic upgrade head` against a temp SQLite file from scratch → succeeds.
- [ ] **Step 3:** Local end-to-end with a real MCP client: run backend with `PUBLIC_BASE_URL=http://localhost:8001`; use the SDK's Python client (`mcp.client.streamable_http` + `OAuthClientProvider`, redirect handler printing the URL) in a scratchpad script, approve in the browser pane, and list tools; separately call `/mcp` with an Account-page token via curl.
- [ ] **Step 4:** Independent review of the whole branch (security focus: consent CSRF, token scoping, SSRF, redirect policy), fix findings, re-run Step 1.
- [ ] **Step 5:** Open the PR against `main` (not merged, not deployed), noting the PR #2 migration re-pointing and the stale untracked draft in the main checkout.
