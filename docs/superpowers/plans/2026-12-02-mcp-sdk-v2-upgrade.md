# MCP SDK 2.x Upgrade Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Serve both MCP protocol eras (2026-07-28 and 2025-11-25 and earlier) at `/mcp` by upgrading to `mcp>=2.3,<3`, with no change to tools or OAuth behaviour.

**Architecture:** The SDK's `StreamableHTTPSessionManager` routes by `MCP-Protocol-Version`; our `McpEndpoint` door (Host, Origin, bearer auth) stays in front of it. The client store presents secretless DCR clients as public clients so SDK 2's stricter client authenticator keeps the approved "secret never stored or checked" behaviour.

**Tech Stack:** Python 3.12 (prod) / 3.14 (local), FastAPI, `mcp` 2.x, pytest-asyncio.

**Spec:** `docs/superpowers/specs/2026-12-02-mcp-sdk-v2-upgrade-design.md`

## Global Constraints

- `mcp>=2.3,<3` in `backend/pyproject.toml`.
- Tools, tool parameters, tool descriptions and server instructions unchanged; server name stays `avery`.
- OAuth endpoints, discovery documents, token formats and the consent page unchanged.
- Local stdio (`python -m mcp_server`) keeps working.
- Tests run with `arch -x86_64 .venv/bin/python -m pytest` from `backend/`.

## Review Focus

1. A 2026-07-28 request must run as the caller only; check the auth context reaches tool handlers on the modern path and the legacy stateless path.
2. A modern request with a bad or missing token must get 401 with `resource_metadata`, not a protocol-level error that hides the auth challenge.
3. Host and Origin checks must apply to modern requests exactly as to legacy ones.
4. DCR clients registered with `client_secret_post` or `client_secret_basic` must still exchange codes and refresh.
5. Request bodies over SDK 2's 4 MiB default get 413; tool arguments never approach that, so no override.

---

### Task 1: Tests for the 2026-07-28 era (RED on SDK 1.29)

**Files:** Test: `backend/tests/test_mcp_remote.py`

- [ ] Add a `modern_rpc(http, token, method, params=None, *, headers=None)` helper: headers `MCP-Protocol-Version: 2026-07-28`, `Mcp-Method: <method>`, `Mcp-Name: <params["name"]>` for `tools/call`; `params._meta` carries `io.modelcontextprotocol/protocolVersion: 2026-07-28` and `io.modelcontextprotocol/clientCapabilities: {}`.
- [ ] `test_modern_discover_lists_both_eras`: `server/discover` → 200; result advertises `2026-07-28` and `2025-11-25`.
- [ ] `test_modern_tools_list_matches_stdio`: tool names equal `shared.mcp.list_tools()` names.
- [ ] `test_modern_tool_call_returns_own_data`: a task created by the caller is in `avery_tasks list`; another user's task is not.
- [ ] `test_modern_unauthenticated_is_401_with_resource_metadata` and `test_modern_wrong_host_is_421`.
- [ ] `test_cross_user_isolation_both_eras_concurrent`: alice legacy + bob modern + alice modern + bob legacy calls gathered; each sees only their own task.
- [ ] Run: expect the modern tests to FAIL with 400 on 1.29; commit.

### Task 2: Fail closed without an access token in a server process

**Files:** Modify: `backend/mcp_server/shared.py`; Test: `backend/tests/test_mcp_remote.py`

- [ ] `test_server_process_without_token_fails_closed`: with a remote factory configured and no access token in context, `_get_client()` raises `AveryConfigError` and never builds the stdio client. RED.
- [ ] In `_get_client`, when `_remote_factory` is set and no access token is present, raise `AveryConfigError`. GREEN; commit.

### Task 3: DCR client with a secret-based method (guard for SDK 2)

**Files:** Modify: `backend/tests/oauth_helpers.py` (`connect(..., auth_method="none")` sends the registered secret at `/oauth/token`; `refresh` sends it too); Modify: `backend/app/services/oauth_clients.py` (`ClientStore.get_client`); Test: `backend/tests/test_oauth_http.py`

- [ ] `test_dcr_client_secret_post_can_exchange_and_refresh` and the `client_secret_basic` variant: register with that method, run `connect`, then `refresh` → 200. Passes on 1.29 (guard); must still pass after Task 4.
- [ ] Unit test in `test_oauth_clients.py`: `get_client` of a stored DCR client registered with `client_secret_post` returns `token_endpoint_auth_method == "none"` and no secret. RED; implement; GREEN; commit.

### Task 4: Upgrade the SDK and port

**Files:** Modify: `backend/pyproject.toml`, `backend/mcp_server/shared.py`, `backend/mcp_server/server.py` (docstrings), `backend/mcp_server/tools/__init__.py` (docstring), `backend/app/mcp_http.py`, tests reading SDK models (`test_mcp_security.py`, `test_mcp_card_semantics.py`, others the suite surfaces).

- [ ] `mcp>=2.3,<3`; install; `FastMCP` → `MCPServer`; session manager `app=` the server's lowlevel server.
- [ ] Full suite green, including Tasks 1–3; commit.

### Task 5: End-to-end with real SDK 2 clients, docs

- [ ] Run a local server; drive the full OAuth flow with the SDK 2 client in `auto` mode and in `legacy` mode; list tools and call `avery_today` in each. Record results in the ledger.
- [ ] README/DEPLOY: mention that `/mcp` serves protocol 2026-07-28 and earlier versions, if either names protocol versions; commit.
