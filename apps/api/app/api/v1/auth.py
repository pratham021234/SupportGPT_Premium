"""Authentication, verification, password reset, and session endpoints."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthenticatedContext, get_current_auth
from app.core.config import Settings, get_settings
from app.core.csrf import enforce_csrf_protection, enforce_trusted_origin
from app.core.security import clear_auth_cookies, set_auth_cookies, set_csrf_cookie
from app.core.tokens import create_csrf_token, verify_csrf_token
from app.db.session import get_db
from app.schemas.auth import (
    AuthSessionResponse,
    CsrfTokenResponse,
    ForgotPasswordRequest,
    GenericActionResponse,
    LoginRequest,
    RegisterRequest,
    RegisterResponse,
    ResendVerificationRequest,
    ResetPasswordRequest,
    SessionsListResponse,
    UserProfile,
    VerifyEmailRequest,
    VerifyEmailResponse,
)
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth")


def _client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("X-Forwarded-For", "").strip()
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


def _user_agent(request: Request) -> str | None:
    return request.headers.get("User-Agent")


@router.get(
    "/csrf",
    response_model=CsrfTokenResponse,
    summary="Issue double-submit CSRF token cookie",
)
async def get_csrf_token(
    request: Request,
    response: Response,
    settings: Settings = Depends(get_settings),
) -> CsrfTokenResponse:
    existing = request.cookies.get(settings.CSRF_COOKIE_NAME)
    if existing is not None and verify_csrf_token(existing, settings):
        token = existing
    else:
        token = create_csrf_token(settings)
        set_csrf_cookie(response, csrf_token=token, settings=settings)
    response.headers[settings.CSRF_HEADER_NAME] = token
    return CsrfTokenResponse(csrf_token=token)


@router.post(
    "/register",
    response_model=RegisterResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new Organization Owner and initial workspace",
)
async def register(
    payload: RegisterRequest,
    request: Request,
    _: None = Depends(enforce_trusted_origin),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> RegisterResponse:
    service = AuthService(session=db, settings=settings)
    return await service.register_organization_owner(
        payload,
        client_ip=_client_ip(request),
        user_agent=_user_agent(request),
    )


@router.post(
    "/verify-email",
    response_model=VerifyEmailResponse,
    summary="Consume single-use email verification token",
)
async def verify_email(
    payload: VerifyEmailRequest,
    request: Request,
    _: None = Depends(enforce_trusted_origin),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> VerifyEmailResponse:
    service = AuthService(session=db, settings=settings)
    return await service.verify_email(
        payload,
        client_ip=_client_ip(request),
        user_agent=_user_agent(request),
    )


@router.post(
    "/resend-verification",
    response_model=GenericActionResponse,
    summary="Resend email verification link without disclosing account existence",
)
async def resend_verification(
    payload: ResendVerificationRequest,
    request: Request,
    _: None = Depends(enforce_trusted_origin),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> GenericActionResponse:
    service = AuthService(session=db, settings=settings)
    return await service.resend_verification(
        payload,
        client_ip=_client_ip(request),
        user_agent=_user_agent(request),
    )


@router.post(
    "/login",
    response_model=AuthSessionResponse,
    summary="Authenticate user and issue HttpOnly session cookies",
)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    _: None = Depends(enforce_trusted_origin),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> AuthSessionResponse:
    service = AuthService(session=db, settings=settings)
    session_resp, access_token, refresh_token, csrf_token, remember_me = await service.login(
        payload,
        client_ip=_client_ip(request),
        user_agent=_user_agent(request),
    )
    set_auth_cookies(
        response,
        access_token=access_token,
        refresh_token=refresh_token,
        csrf_token=csrf_token,
        remember_me=remember_me,
        settings=settings,
    )
    response.headers[settings.CSRF_HEADER_NAME] = csrf_token
    return session_resp


@router.post(
    "/refresh",
    response_model=AuthSessionResponse,
    summary="Rotate refresh token and issue a fresh short-lived access token",
)
async def refresh_session(
    request: Request,
    response: Response,
    _: None = Depends(enforce_csrf_protection),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> AuthSessionResponse:
    service = AuthService(session=db, settings=settings)
    raw_refresh = request.cookies.get(settings.REFRESH_COOKIE_NAME)
    try:
        (
            session_resp,
            access_token,
            new_refresh,
            csrf_token,
            remember_me,
        ) = await service.refresh_session(
            raw_refresh,
            client_ip=_client_ip(request),
            user_agent=_user_agent(request),
        )
    except Exception:
        clear_auth_cookies(response, settings)
        raise

    set_auth_cookies(
        response,
        access_token=access_token,
        refresh_token=new_refresh,
        csrf_token=csrf_token,
        remember_me=remember_me,
        settings=settings,
    )
    response.headers[settings.CSRF_HEADER_NAME] = csrf_token
    return session_resp


@router.post(
    "/logout",
    response_model=GenericActionResponse,
    summary="Revoke current session and clear authentication cookies",
)
async def logout(
    request: Request,
    response: Response,
    _: None = Depends(enforce_csrf_protection),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> GenericActionResponse:
    service = AuthService(session=db, settings=settings)
    await service.logout(
        access_token=request.cookies.get(settings.ACCESS_COOKIE_NAME),
        raw_refresh_token=request.cookies.get(settings.REFRESH_COOKIE_NAME),
        client_ip=_client_ip(request),
        user_agent=_user_agent(request),
    )
    clear_auth_cookies(response, settings)
    return GenericActionResponse(message="Signed out successfully.")


@router.post(
    "/logout-all",
    response_model=GenericActionResponse,
    summary="Sign out from all sessions (or all other sessions when keep_current=true)",
)
async def logout_all(
    request: Request,
    response: Response,
    keep_current: bool = Query(default=False),
    _: None = Depends(enforce_csrf_protection),
    auth: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> GenericActionResponse:
    service = AuthService(session=db, settings=settings)
    revoked_count = await service.logout_all(
        user=auth.user,
        current_session=auth.session,
        keep_current=keep_current,
        client_ip=_client_ip(request),
        user_agent=_user_agent(request),
    )
    if not keep_current:
        clear_auth_cookies(response, settings)
        return GenericActionResponse(
            message=f"Signed out from all active sessions ({revoked_count} revoked)."
        )
    return GenericActionResponse(
        message=f"Signed out from all other sessions ({revoked_count} revoked)."
    )


@router.get(
    "/me",
    response_model=UserProfile,
    summary="Return safe authenticated user profile and organization memberships",
)
async def get_me(
    auth: AuthenticatedContext = Depends(get_current_auth),
) -> UserProfile:
    return auth.profile


@router.get(
    "/sessions",
    response_model=SessionsListResponse,
    summary="List active authentication sessions for the current user",
)
async def list_sessions(
    auth: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> SessionsListResponse:
    service = AuthService(session=db, settings=settings)
    return await service.list_sessions(user=auth.user, current_session=auth.session)


@router.delete(
    "/sessions/{session_id}",
    response_model=GenericActionResponse,
    summary="Revoke a specific session belonging to the authenticated user",
)
async def revoke_session(
    session_id: UUID,
    request: Request,
    response: Response,
    _: None = Depends(enforce_csrf_protection),
    auth: AuthenticatedContext = Depends(get_current_auth),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> GenericActionResponse:
    service = AuthService(session=db, settings=settings)
    revoked_current = await service.revoke_session(
        user=auth.user,
        current_session=auth.session,
        target_session_id=session_id,
        client_ip=_client_ip(request),
        user_agent=_user_agent(request),
    )
    if revoked_current:
        clear_auth_cookies(response, settings)
    return GenericActionResponse(message="Session revoked successfully.")


@router.post(
    "/forgot-password",
    response_model=GenericActionResponse,
    summary="Request a password reset email without revealing account existence",
)
async def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    _: None = Depends(enforce_trusted_origin),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> GenericActionResponse:
    service = AuthService(session=db, settings=settings)
    return await service.forgot_password(
        payload,
        client_ip=_client_ip(request),
        user_agent=_user_agent(request),
    )


@router.post(
    "/reset-password",
    response_model=GenericActionResponse,
    summary="Reset password with single-use token and revoke all existing sessions",
)
async def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    response: Response,
    _: None = Depends(enforce_trusted_origin),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> GenericActionResponse:
    service = AuthService(session=db, settings=settings)
    result = await service.reset_password(
        payload,
        client_ip=_client_ip(request),
        user_agent=_user_agent(request),
    )
    clear_auth_cookies(response, settings)
    return result
