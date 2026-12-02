"""Human-only routes: an agent token must never reach them, even by direct HTTP.

Threat model. An agent token is a scoped, revocable credential handed to a
machine. Anything that would let its holder outlive revocation or take over the
account must stay out of its reach:

- minting/listing/revoking agent tokens — a leaked token could mint a sibling
  that survives revocation of the first;
- changing the account email — OAuth sign-in auto-links by provider-verified
  email, so a token could point the account at an attacker's Google address and
  the attacker could then "Continue with Google" straight in;
- changing the password — direct credential takeover (and on a passwordless
  OAuth account, no current password is even asked for);
- starting or removing a calendar OAuth consent — a human consent flow that only
  makes sense in the account owner's browser.

These routes depend on app.deps.get_cookie_user, which rejects any request that
carries a Bearer header, valid or not, before the route body runs.
"""

from urllib.parse import parse_qs, urlparse

import pytest

SIGNUP = {"email": "owner@example.com", "password": "password123", "name": "Owner"}
HUMAN_ONLY_DETAIL = (
    "this action requires signing in through the Avery web app; "
    "agent tokens cannot perform it"
)


def _configure_google(monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "google_client_id", "test-client-id")
    monkeypatch.setattr(settings, "google_client_secret", "test-client-secret")


@pytest.fixture
async def owner(make_client):
    """A browser signed in by cookie, plus a live agent token for the same user."""
    browser = make_client()
    assert (await browser.post("/api/auth/signup", json=SIGNUP)).status_code == 201
    issued = await browser.post(
        "/api/agent-tokens", json={"name": "Claude Code", "workspace": "personal"}
    )
    assert issued.status_code == 201, issued.text
    return browser, issued.json()


@pytest.fixture
def agent(make_client, owner):
    """A cookie-less client that authenticates only with the owner's agent token."""
    _, issued = owner
    c = make_client()
    c.headers["Authorization"] = f"Bearer {issued['token']}"
    return c


# (method, path, json body) for every route an agent token must not reach. The
# bodies are valid, so a 403 can only come from the auth dependency.
HUMAN_ONLY_ROUTES = [
    ("POST", "/api/agent-tokens", {"name": "sibling", "workspace": "personal"}),
    ("GET", "/api/agent-tokens", None),
    ("DELETE", "/api/agent-tokens/{token_id}", None),
    ("PATCH", "/api/auth/me", {"email": "attacker@gmail.com"}),
    (
        "PATCH",
        "/api/auth/me/password",
        {"current_password": SIGNUP["password"], "new_password": "attacker-pass1"},
    ),
    ("GET", "/api/integrations/google/authorize", None),
    ("DELETE", "/api/integrations/google/calendar", None),
]


@pytest.mark.parametrize(("method", "path", "body"), HUMAN_ONLY_ROUTES)
async def test_valid_agent_token_is_refused_with_403(
    agent, owner, monkeypatch, method, path, body
):
    _configure_google(monkeypatch)  # so authorize can't 501 before auth matters
    _, issued = owner
    response = await agent.request(
        method, path.format(token_id=issued["id"]), json=body
    )
    assert response.status_code == 403, response.text
    assert response.json()["detail"] == HUMAN_ONLY_DETAIL


@pytest.mark.parametrize(("method", "path", "body"), HUMAN_ONLY_ROUTES)
async def test_bearer_header_wins_over_a_valid_cookie(
    owner, monkeypatch, method, path, body
):
    """A Bearer header is refused even when the same request also carries the
    owner's valid session cookie — the browser never sends one, so its presence
    means a machine is calling, and it must not ride on the cookie."""
    _configure_google(monkeypatch)
    browser, issued = owner
    response = await browser.request(
        method,
        path.format(token_id=issued["id"]),
        json=body,
        headers={"Authorization": f"Bearer {issued['token']}"},
    )
    assert response.status_code == 403, response.text
    assert response.json()["detail"] == HUMAN_ONLY_DETAIL


async def test_garbage_bearer_is_403_not_a_cookie_fallback(owner):
    browser, _ = owner
    response = await browser.get(
        "/api/agent-tokens", headers={"Authorization": "Bearer not-a-real-token"}
    )
    assert response.status_code == 403
    assert response.json()["detail"] == HUMAN_ONLY_DETAIL


# ------------------------------------------------- the refusal has no effect


async def test_agent_cannot_mint_a_sibling_that_survives_revocation(agent, owner):
    browser, issued = owner
    assert (
        await agent.post(
            "/api/agent-tokens", json={"name": "sibling", "workspace": "personal"}
        )
    ).status_code == 403
    listed = (await browser.get("/api/agent-tokens")).json()
    assert [t["id"] for t in listed] == [issued["id"]]


async def test_agent_cannot_change_the_account_email(agent, owner):
    browser, _ = owner
    assert (
        await agent.patch("/api/auth/me", json={"email": "attacker@gmail.com"})
    ).status_code == 403
    assert (await browser.get("/api/auth/me")).json()["email"] == SIGNUP["email"]


async def test_agent_cannot_change_the_password(agent, make_client):
    assert (
        await agent.patch(
            "/api/auth/me/password",
            json={"current_password": SIGNUP["password"], "new_password": "attacker-pass1"},
        )
    ).status_code == 403
    fresh = make_client()
    login = await fresh.post(
        "/api/auth/login",
        json={"email": SIGNUP["email"], "password": SIGNUP["password"]},
    )
    assert login.status_code == 200


async def test_agent_cannot_revoke_its_owners_tokens(agent, owner):
    browser, issued = owner
    assert (await agent.delete(f"/api/agent-tokens/{issued['id']}")).status_code == 403
    listed = (await browser.get("/api/agent-tokens")).json()
    assert listed[0]["revoked_at"] is None


# ------------------------------------------- the cookie session still works


async def test_cookie_session_still_manages_agent_tokens(owner):
    browser, issued = owner
    assert (await browser.get("/api/agent-tokens")).status_code == 200
    assert (
        await browser.post(
            "/api/agent-tokens", json={"name": "second", "workspace": "personal"}
        )
    ).status_code == 201
    assert (await browser.delete(f"/api/agent-tokens/{issued['id']}")).status_code == 204


async def test_cookie_session_still_updates_profile_and_password(owner):
    browser, _ = owner
    me = await browser.patch("/api/auth/me", json={"name": "Renamed"})
    assert me.status_code == 200
    assert me.json()["name"] == "Renamed"
    pw = await browser.patch(
        "/api/auth/me/password",
        json={"current_password": SIGNUP["password"], "new_password": "next-password1"},
    )
    assert pw.status_code == 200


async def test_cookie_session_still_runs_calendar_consent(owner, monkeypatch):
    _configure_google(monkeypatch)
    browser, _ = owner
    start = await browser.get("/api/integrations/google/authorize")
    assert start.status_code == 200
    assert parse_qs(urlparse(start.json()["authorize_url"]).query)["state"]
    assert (await browser.delete("/api/integrations/google/calendar")).status_code == 204


async def test_agent_token_still_reaches_ordinary_data_routes(agent):
    """The fix narrows agent tokens; it must not lock them out of the data API
    the MCP server actually uses."""
    assert (await agent.get("/api/tasks")).status_code == 200
    assert (await agent.get("/api/integrations")).status_code == 200
