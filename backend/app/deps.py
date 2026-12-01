"""Request-scoped dependencies shared by every router."""

import hmac

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_session
from app.models import AgentToken, User
from app.services import agent_auth
from app.services import auth as auth_service

# The only workspace that exists today. An agent token is issued with a
# `workspace` value and that value must be honored, not assumed — a "work"
# workspace is planned but has no data of its own yet, so a token scoped to it
# must never be treated as equivalent to `personal`. See the guard below.
SUPPORTED_WORKSPACE = "personal"


_BEARER_PREFIX = "bearer "


def _bearer_token(request: Request) -> str | None:
    """The raw token from an `Authorization: Bearer <token>` header, or None if
    the header is absent. None here means "no Bearer credential was offered at
    all" — distinct from a Bearer credential that turns out not to resolve, so
    callers can tell "fall back to cookie" apart from "this Bearer token is bad,
    say so and stop" (see get_current_user).
    """
    auth_header = request.headers.get("authorization", "")
    if not auth_header.lower().startswith(_BEARER_PREFIX):
        return None
    return auth_header[len(_BEARER_PREFIX):]


async def _resolve_agent_token(
    request: Request, session: AsyncSession
) -> AgentToken | None:
    """Bearer header -> live AgentToken, or None if the header is absent or
    unresolvable. Kept separate from get_current_user so get_agent_scope can
    call it too without duplicating the header parsing."""
    token = _bearer_token(request)
    if token is None:
        return None
    return await agent_auth.resolve(session, token)


async def get_current_user(
    request: Request, session: AsyncSession = Depends(get_session)
) -> User:
    """Bearer agent token -> cookie session, in that order, or 401.

    Every data router hangs off this, so this is also where a machine caller
    enters the system — through the exact same function a human's browser does,
    with the exact same per-user scoping downstream.

    A Bearer header, once present, is authoritative: an invalid, revoked, or
    misscoped Bearer token must fail on its own rather than silently falling
    back to whatever cookie happens to be sitting on the same request. Falling
    back would let a caller believe it authenticated as the agent it claimed to
    be while actually riding on someone else's browser session — the opposite
    of what a scoped, revocable credential is for.
    """
    bearer = _bearer_token(request)
    if bearer is not None:
        agent_token = await agent_auth.resolve(session, bearer)
        if agent_token is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "not authenticated")
        # FAIL CLOSED: only `personal` exists today. A token scoped to anything
        # else (e.g. a future "work" workspace) must be rejected outright rather
        # than silently treated as personal — handing a "work" caller today's
        # personal data is exactly the bug this design exists to prevent.
        if agent_token.workspace != SUPPORTED_WORKSPACE:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                f"workspace {agent_token.workspace!r} is not yet supported",
            )
        user = await session.get(User, agent_token.user_id)
        if user is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "not authenticated")
        return user

    return await _cookie_user(request, session)


async def _cookie_user(request: Request, session: AsyncSession) -> User:
    token = request.cookies.get(auth_service.COOKIE_NAME, "")
    resolved = await auth_service.resolve_session(session, token)
    if resolved is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "not authenticated")
    return resolved[1]


HUMAN_ONLY_DETAIL = (
    "this action requires signing in through the Avery web app; "
    "agent tokens cannot perform it"
)


async def get_cookie_user(
    request: Request, session: AsyncSession = Depends(get_session)
) -> User:
    """Cookie session only, for routes a machine caller must never reach.

    Threat model: an agent token is a scoped, revocable credential held by a
    machine. Routes that could let its holder outlive revocation or take over
    the account must refuse it — minting/listing/revoking agent tokens (a leaked
    token could mint a sibling that survives revocation), changing the email
    (OAuth sign-in auto-links by provider-verified email, so pointing the
    account at an attacker's Google address hands them the account), changing
    the password, and starting or removing a calendar OAuth consent.

    ANY Bearer header is refused with 403, before it is even resolved: valid,
    revoked, or garbage alike. The browser never sends one, so its presence
    means a machine is calling, and it must not fall back to a session cookie
    that happens to ride on the same request (same reasoning as
    get_current_user). Without a Bearer header, this resolves the cookie
    session exactly as get_current_user does.
    """
    if _bearer_token(request) is not None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, HUMAN_ONLY_DETAIL)
    return await _cookie_user(request, session)


async def get_agent_scope(
    request: Request, session: AsyncSession = Depends(get_session)
) -> str | None:
    """The workspace an agent token authenticated this request with, or None for
    a cookie session (the human's own UI, which is not workspace-restricted).

    Deliberately re-resolves the Bearer header rather than reading anything off
    get_current_user's return value — User carries no notion of "which
    workspace authenticated this request", and it must not grow one just to
    thread this through, since that would make the scope look like a property
    of the user instead of the credential.
    """
    agent_token = await _resolve_agent_token(request, session)
    if agent_token is None:
        return None
    return agent_token.workspace


_JOBS_TOKEN_HEADER = "x-jobs-token"


async def verify_jobs_token(request: Request) -> None:
    """Shared-secret auth for the Cloud-Scheduler-facing job endpoints
    (app/routers/jobs.py). There is no user in a cron request, so these do
    not — and must not — hang off get_current_user.

    An unset `JOBS_TOKEN` must refuse every call with 503 rather than let the
    endpoint run unauthenticated. "no token configured" silently becoming "no
    auth required" is exactly how a job endpoint that mutates every user's
    data turns into a public one — fail closed, not open.

    The comparison is constant-time (hmac.compare_digest) because, unlike
    agent_auth.resolve, the attacker here *can* choose which value gets
    compared: this is a single shared secret checked against caller-supplied
    input on every request, not a hash-and-lookup keyed by an unguessable
    token. A naive `==` would leak how many leading bytes matched through
    response timing.

    A stronger alternative when the service does not need
    `--allow-unauthenticated`: make it private and have Cloud Scheduler
    authenticate with an OIDC identity token instead (Cloud Scheduler's HTTP
    target supports an OIDC token pointed at the Cloud Run service's own
    identity, verified by the platform before the request ever reaches this
    code). This shared secret is what works when the service must stay
    publicly reachable.
    """
    if not settings.jobs_token:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "jobs endpoint not configured"
        )
    supplied = request.headers.get(_JOBS_TOKEN_HEADER, "")
    if not hmac.compare_digest(supplied, settings.jobs_token):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "not authenticated")
