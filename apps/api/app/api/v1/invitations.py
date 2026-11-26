"""Team invitation token inspection and single-use acceptance endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthenticatedContext, get_current_auth, get_optional_auth
from app.core.config import Settings, get_settings
from app.core.csrf import enforce_csrf_protection, enforce_trusted_origin
from app.core.security import set_auth_cookies
from app.db.session import get_db
from app.schemas.auth import AuthSessionResponse
from app.schemas.onboarding import (
    AcceptInvitationNewUserRequest,
    AcceptInvitationTokenRequest,
    InvitationInspectResponse,
)
from app.services.invitation_service import TeamInvitationService

router = APIRouter(prefix="/invitations")


def _client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("X-Forwarded-For", "").strip()
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


def _request_id(request: Request) -> str | None:
    req_id = getattr(request.state, "request_id", None)
    if isinstance(req_id, str) and req_id:
        return req_id
    return request.headers.get("X-Request-ID")


@router.get(
    "/inspect",
    response_model=InvitationInspectResponse,
    summary="Inspect non-sensitive invitation metadata from an invitation token",
)
async def inspect_invitation(
    request: Request,
    token: str = Query(min_length=16, max_length=512),
    auth_ctx: AuthenticatedContext | None = Depends(get_optional_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> InvitationInspectResponse:
    return await TeamInvitationService(db, settings).inspect_token(
        raw_token=token.strip(),
        current_user=auth_ctx.user if auth_ctx else None,
        client_ip=_client_ip(request),
    )


@router.post(
    "/accept",
    dependencies=[Depends(enforce_csrf_protection)],
    summary="Accept a team invitation as an already-authenticated user",
)
async def accept_invitation_authenticated(
    request: Request,
    payload: AcceptInvitationTokenRequest,
    auth_ctx: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    return await TeamInvitationService(db, settings).accept_authenticated(
        raw_token=payload.token,
        current_user=auth_ctx.user,
        client_ip=_client_ip(request),
        request_id=_request_id(request),
    )


@router.post(
    "/accept-new-user",
    response_model=AuthSessionResponse,
    dependencies=[Depends(enforce_trusted_origin)],
    summary="Create a new user account from a valid single-use invitation and sign in",
)
async def accept_invitation_new_user(
    request: Request,
    response: Response,
    payload: AcceptInvitationNewUserRequest,
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> AuthSessionResponse:
    session_resp, access_token, refresh_token, csrf_token = await TeamInvitationService(
        db, settings
    ).accept_new_user(
        payload=payload,
        client_ip=_client_ip(request),
        user_agent=request.headers.get("User-Agent"),
        request_id=_request_id(request),
    )
    set_auth_cookies(
        response,
        access_token=access_token,
        refresh_token=refresh_token,
        csrf_token=csrf_token,
        remember_me=False,
        settings=settings,
    )
    response.headers[settings.CSRF_HEADER_NAME] = csrf_token
    return session_resp
