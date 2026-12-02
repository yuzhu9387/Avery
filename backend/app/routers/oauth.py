"""The Avery UI's side of OAuth: the consent decision and connected apps.

Cookie only (get_cookie_user: any Bearer header is a 403). A token must never
be able to approve a consent, list or disconnect apps: that would let one
client grant itself, or a sibling, more access.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_session
from app.deps import get_cookie_user
from app.models import User
from app.schemas.oauth import ConnectRequestOut, GrantOut, McpInfoOut, RedirectOut
from app.services import mcp_oauth, oauth_grants

router = APIRouter(prefix="/api/oauth", tags=["oauth"])

_EXPIRED = "this connection request has expired; start connecting again from your app"


@router.get("/requests/{request_id}", response_model=ConnectRequestOut)
async def get_request(
    request_id: str,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_cookie_user),
):
    try:
        row = await mcp_oauth.load_pending(session, request_id)
    except mcp_oauth.PendingNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _EXPIRED) from None
    return ConnectRequestOut(**mcp_oauth.describe(row), expires_at=row.expires_at)


@router.post("/requests/{request_id}/approve", response_model=RedirectOut)
async def approve_request(
    request_id: str,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_cookie_user),
):
    try:
        return RedirectOut(redirect_url=await mcp_oauth.approve(session, user.id, request_id))
    except mcp_oauth.PendingNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _EXPIRED) from None


@router.post("/requests/{request_id}/deny", response_model=RedirectOut)
async def deny_request(
    request_id: str,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_cookie_user),
):
    try:
        return RedirectOut(redirect_url=await mcp_oauth.deny(session, request_id))
    except mcp_oauth.PendingNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _EXPIRED) from None


@router.get("/grants", response_model=list[GrantOut])
async def list_grants(
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_cookie_user),
):
    return [
        GrantOut(**mcp_oauth.describe(g), id=g.id, created_at=g.created_at, last_used_at=g.last_used_at)
        for g in await oauth_grants.list_live(session, user.id)
    ]


@router.delete("/grants/{grant_id}", status_code=status.HTTP_204_NO_CONTENT)
async def disconnect_grant(
    grant_id: int,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_cookie_user),
):
    if not await oauth_grants.revoke_for_user(session, user.id, grant_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "connected app not found")


@router.get("/info", response_model=McpInfoOut)
async def mcp_info(user: User = Depends(get_cookie_user)):
    return McpInfoOut(mcp_url=settings.mcp_resource() if settings.mcp_enabled() else None)
