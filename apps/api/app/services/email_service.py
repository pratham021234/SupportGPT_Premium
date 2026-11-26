"""Transactional email abstraction, SMTP delivery, and branded HTML templates."""

from __future__ import annotations

import html
from dataclasses import dataclass
from email.message import EmailMessage
from pathlib import Path
from typing import Literal, Protocol
from urllib.parse import quote
from uuid import uuid4

import aiosmtplib

from app.core.config import Settings
from app.core.logging import get_logger

logger = get_logger(__name__)

EmailDeliveryStatus = Literal["sent", "smtp_unconfigured", "delivery_failed", "dev_outbox"]


@dataclass(frozen=True, slots=True)
class EmailDeliveryResult:
    """Truthful outcome of an outbound email dispatch attempt."""

    sent: bool
    status: EmailDeliveryStatus
    detail: str


class EmailProvider(Protocol):
    """Abstraction allowing SMTP or future transactional providers."""

    async def send_email(
        self,
        *,
        recipient: str,
        subject: str,
        html_body: str,
        text_body: str,
    ) -> EmailDeliveryResult: ...


class SmtpEmailProvider:
    """Async SMTP email sender backed by aiosmtplib."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def send_email(
        self,
        *,
        recipient: str,
        subject: str,
        html_body: str,
        text_body: str,
    ) -> EmailDeliveryResult:
        if not self._settings.is_smtp_configured:
            if (
                self._settings.ENVIRONMENT == "development"
                and self._settings.DEV_AUTH_OUTBOX_ENABLED
            ):
                return self._write_dev_outbox(
                    recipient=recipient,
                    subject=subject,
                    html_body=html_body,
                    text_body=text_body,
                )
            return EmailDeliveryResult(
                sent=False,
                status="smtp_unconfigured",
                detail="SMTP delivery is not configured in this environment.",
            )

        assert self._settings.SMTP_HOST is not None
        assert self._settings.SMTP_FROM_EMAIL is not None

        msg = EmailMessage()
        msg["From"] = f"{self._settings.SMTP_FROM_NAME} <{self._settings.SMTP_FROM_EMAIL}>"
        msg["To"] = recipient
        msg["Subject"] = subject
        msg.set_content(text_body)
        msg.add_alternative(html_body, subtype="html")

        password = (
            self._settings.SMTP_PASSWORD.get_secret_value()
            if self._settings.SMTP_PASSWORD is not None
            else None
        )

        try:
            await aiosmtplib.send(
                msg,
                hostname=self._settings.SMTP_HOST,
                port=self._settings.SMTP_PORT,
                username=self._settings.SMTP_USER or None,
                password=password,
                start_tls=self._settings.SMTP_USE_TLS,
                timeout=self._settings.SMTP_TIMEOUT_SECONDS,
            )
            return EmailDeliveryResult(
                sent=True,
                status="sent",
                detail="Email delivered via SMTP.",
            )
        except Exception as exc:
            logger.error("smtp_delivery_failed", error_type=type(exc).__name__)
            return EmailDeliveryResult(
                sent=False,
                status="delivery_failed",
                detail=f"SMTP delivery failed ({type(exc).__name__}).",
            )

    def _write_dev_outbox(
        self,
        *,
        recipient: str,
        subject: str,
        html_body: str,
        text_body: str,
    ) -> EmailDeliveryResult:
        """Development-only local preview writer; strictly forbidden outside development."""
        outbox_dir = Path(__file__).resolve().parents[2] / ".dev_outbox"
        outbox_dir.mkdir(parents=True, exist_ok=True)
        filename = outbox_dir / f"email-{uuid4()}.txt"
        filename.write_text(
            f"To: {recipient}\nSubject: {subject}\n\n{text_body}\n\n--- HTML ---\n{html_body}\n",
            encoding="utf-8",
        )
        return EmailDeliveryResult(
            sent=False,
            status="dev_outbox",
            detail="Saved preview email to apps/api/.dev_outbox (SMTP not configured).",
        )


def _render_branded_email(
    *,
    preheader: str,
    heading: str,
    greeting: str,
    intro: str,
    cta_label: str,
    cta_url: str,
    expiration_note: str,
    security_notice: str,
) -> tuple[str, str]:
    safe_heading = html.escape(heading)
    safe_greeting = html.escape(greeting)
    safe_intro = html.escape(intro)
    safe_cta_label = html.escape(cta_label)
    safe_cta_url = html.escape(cta_url, quote=True)
    safe_exp = html.escape(expiration_note)
    safe_sec = html.escape(security_notice)

    html_body = f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>{safe_heading}</title>
  </head>
  <body
    style="margin:0;padding:0;background-color:#faf9f6;color:#111827;
           font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;"
  >
    <div style="display:none;max-height:0;overflow:hidden;">{html.escape(preheader)}</div>
    <table
      role="presentation"
      width="100%"
      cellspacing="0"
      cellpadding="0"
      style="padding:32px 16px;"
    >
      <tr>
        <td align="center">
          <table
            role="presentation"
            width="100%"
            cellspacing="0"
            cellpadding="0"
            style="max-width:560px;background-color:#ffffff;border:1px solid #e5e1d8;
                   border-radius:14px;overflow:hidden;"
          >
            <tr>
              <td style="padding:24px 32px;background-color:#0f1622;color:#f8fafc;">
                <span style="font-size:18px;font-weight:700;letter-spacing:-0.02em;">
                  SupportGPT
                </span>
                <span
                  style="margin-left:8px;font-size:11px;letter-spacing:0.08em;
                         text-transform:uppercase;color:#94a3b8;"
                >
                  Enterprise
                </span>
              </td>
            </tr>
            <tr>
              <td style="padding:32px;">
                <h1 style="margin:0 0 16px;font-size:22px;line-height:1.3;color:#111827;">
                  {safe_heading}
                </h1>
                <p style="margin:0 0 12px;font-size:15px;line-height:1.6;color:#475569;">
                  {safe_greeting}
                </p>
                <p style="margin:0 0 24px;font-size:15px;line-height:1.6;color:#475569;">
                  {safe_intro}
                </p>
                <table role="presentation" cellspacing="0" cellpadding="0" style="margin:0 0 24px;">
                  <tr>
                    <td style="border-radius:10px;background-color:#1d4ed8;">
                      <a
                        href="{safe_cta_url}"
                        style="display:inline-block;padding:12px 24px;font-size:14px;
                               font-weight:600;color:#ffffff;text-decoration:none;"
                      >
                        {safe_cta_label}
                      </a>
                    </td>
                  </tr>
                </table>
                <p style="margin:0 0 12px;font-size:13px;line-height:1.6;color:#475569;">
                  <strong>Expiration:</strong> {safe_exp}
                </p>
                <p
                  style="margin:0 0 16px;font-size:12px;line-height:1.6;
                         color:#64748b;word-break:break-all;"
                >
                  Direct link: {safe_cta_url}
                </p>
                <div style="border-top:1px solid #e5e1d8;padding-top:16px;margin-top:20px;">
                  <p style="margin:0;font-size:12px;line-height:1.6;color:#64748b;">
                    <strong>Security Notice:</strong> {safe_sec}
                  </p>
                </div>
              </td>
            </tr>
          </table>
        </td>
      </tr>
    </table>
  </body>
</html>"""

    text_body = (
        f"SupportGPT — {heading}\n\n"
        f"{greeting}\n\n"
        f"{intro}\n\n"
        f"{cta_label}: {cta_url}\n\n"
        f"Expiration: {expiration_note}\n"
        f"Security Notice: {security_notice}\n"
    )
    return (html_body, text_body)


class AuthEmailService:
    """Coordinates branded verification and password-reset emails."""

    def __init__(self, settings: Settings, provider: EmailProvider | None = None) -> None:
        self._settings = settings
        self._provider: EmailProvider = provider or SmtpEmailProvider(settings)

    async def send_verification_email(
        self,
        *,
        recipient_email: str,
        full_name: str,
        organization_name: str,
        raw_token: str,
    ) -> EmailDeliveryResult:
        base_url = self._settings.FRONTEND_PUBLIC_URL.rstrip("/")
        verify_url = f"{base_url}/verify-email?token={quote(raw_token, safe='')}"
        hours = self._settings.EMAIL_VERIFICATION_EXPIRE_HOURS
        html_body, text_body = _render_branded_email(
            preheader="Verify your email address to activate your SupportGPT workspace.",
            heading="Verify your email address",
            greeting=f"Hello {full_name},",
            intro=(
                f"You created a SupportGPT account for {organization_name}. "
                "Verify your work email address below to activate your workspace."
            ),
            cta_label="Verify Email Address",
            cta_url=verify_url,
            expiration_note=f"This single-use link expires in {hours} hours.",
            security_notice=(
                "If you did not create a SupportGPT account, no further action is needed "
                "and you can safely ignore this message."
            ),
        )
        return await self._provider.send_email(
            recipient=recipient_email,
            subject="Verify your SupportGPT email address",
            html_body=html_body,
            text_body=text_body,
        )

    async def send_password_reset_email(
        self,
        *,
        recipient_email: str,
        full_name: str,
        raw_token: str,
    ) -> EmailDeliveryResult:
        base_url = self._settings.FRONTEND_PUBLIC_URL.rstrip("/")
        reset_url = f"{base_url}/reset-password?token={quote(raw_token, safe='')}"
        minutes = self._settings.PASSWORD_RESET_EXPIRE_MINUTES
        html_body, text_body = _render_branded_email(
            preheader="Reset your SupportGPT password.",
            heading="Reset your password",
            greeting=f"Hello {full_name},",
            intro=(
                "We received a request to reset the password for your SupportGPT account. "
                "Use the button below to choose a new password."
            ),
            cta_label="Reset Password",
            cta_url=reset_url,
            expiration_note=f"This single-use link expires in {minutes} minutes.",
            security_notice=(
                "Resetting your password will revoke all active SupportGPT sessions. "
                "If you did not request a password reset, you can safely ignore this email."
            ),
        )
        return await self._provider.send_email(
            recipient=recipient_email,
            subject="Reset your SupportGPT password",
            html_body=html_body,
            text_body=text_body,
        )

    async def send_team_invitation_email(
        self,
        *,
        recipient_email: str,
        organization_name: str,
        inviter_name: str,
        role_names: list[str],
        raw_token: str,
        expires_in_hours: int,
    ) -> EmailDeliveryResult:
        base_url = self._settings.FRONTEND_PUBLIC_URL.rstrip("/")
        accept_url = f"{base_url}/accept-invite?token={quote(raw_token, safe='')}"
        roles_display = ", ".join(role_names) if role_names else "Organization Member"
        html_body, text_body = _render_branded_email(
            preheader=f"You have been invited to join {organization_name} on SupportGPT.",
            heading=f"Invitation to join {organization_name}",
            greeting="Hello,",
            intro=(
                f"{inviter_name} invited you to join {organization_name} on SupportGPT with the "
                f"following role(s): {roles_display}. Accept your invitation below to access the "
                "workspace."
            ),
            cta_label="Accept Invitation",
            cta_url=accept_url,
            expiration_note=f"This single-use invitation expires in {expires_in_hours} hours.",
            security_notice=(
                "Only accept this invitation if you expected to join this workspace. "
                "Do not forward this personal invitation link."
            ),
        )
        return await self._provider.send_email(
            recipient=recipient_email,
            subject=f"You're invited to join {organization_name} on SupportGPT",
            html_body=html_body,
            text_body=text_body,
        )
