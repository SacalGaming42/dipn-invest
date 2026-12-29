import base64
import logging
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import TypedDict

import aiosmtplib
import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)


class Attachment(TypedDict):
    filename: str
    data: bytes


async def _send_via_resend(to: str, subject: str, html: str) -> None:
    """Send via Resend's HTTPS API. Used when RESEND_API_KEY is configured —
    needed on PaaS like Railway that block outbound SMTP ports."""
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            "https://api.resend.com/emails",
            headers={
                "Authorization": f"Bearer {settings.RESEND_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "from": settings.RESEND_FROM,
                "to": [to],
                "subject": subject,
                "html": html,
            },
        )
        resp.raise_for_status()


async def _send_via_smtp(to: str, subject: str, html: str) -> None:
    msg = MIMEMultipart("alternative")
    msg["From"] = settings.SMTP_FROM
    msg["To"] = to
    msg["Subject"] = subject
    msg.attach(MIMEText(html, "html", "utf-8"))

    await aiosmtplib.send(
        msg,
        hostname=settings.SMTP_HOST,
        port=settings.SMTP_PORT,
        username=settings.SMTP_USER or None,
        password=settings.SMTP_PASSWORD or None,
        use_tls=settings.SMTP_TLS,
        start_tls=settings.SMTP_STARTTLS,
        timeout=20.0,
    )


async def send_email(to: str, subject: str, html: str) -> None:
    # Provider auto-routing: Resend wins if configured (HTTPS — works on
    # Railway and similar PaaS that block SMTP ports). SMTP is the legacy
    # fallback for local dev with MailHog and self-hosted deploys.
    provider = "resend" if settings.RESEND_API_KEY else "smtp"

    if provider == "smtp" and not settings.SMTP_HOST:
        logger.info("No email provider configured — skipping email to %s | subject: %s", to, subject)
        return

    try:
        if provider == "resend":
            await _send_via_resend(to, subject, html)
        else:
            await _send_via_smtp(to, subject, html)
        logger.info("EMAIL_SENT provider=%s to=%s subject=%s", provider, to, subject)
    except Exception:
        logger.exception("EMAIL_FAILED provider=%s to=%s subject=%s", provider, to, subject)


async def send_email_with_attachment(
    to: str,
    subject: str,
    html: str,
    attachment: "Attachment",
) -> None:
    """Send email with a single binary attachment. Falls back to send_email
    (no attachment) if the provider does not support it or is unconfigured."""
    provider = "resend" if settings.RESEND_API_KEY else "smtp"

    if provider == "smtp" and not settings.SMTP_HOST:
        logger.info("No email provider configured — skipping attachment email to %s", to)
        return

    try:
        if provider == "resend":
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    "https://api.resend.com/emails",
                    headers={
                        "Authorization": f"Bearer {settings.RESEND_API_KEY}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "from": settings.RESEND_FROM,
                        "to": [to],
                        "subject": subject,
                        "html": html,
                        "attachments": [{
                            "filename": attachment["filename"],
                            "content": base64.b64encode(attachment["data"]).decode(),
                        }],
                    },
                )
                resp.raise_for_status()
        else:
            msg = MIMEMultipart("mixed")
            msg["From"] = settings.SMTP_FROM
            msg["To"] = to
            msg["Subject"] = subject
            alt = MIMEMultipart("alternative")
            alt.attach(MIMEText(html, "html", "utf-8"))
            msg.attach(alt)
            part = MIMEApplication(attachment["data"], Name=attachment["filename"])
            part["Content-Disposition"] = f'attachment; filename="{attachment["filename"]}"'
            msg.attach(part)
            await aiosmtplib.send(
                msg,
                hostname=settings.SMTP_HOST,
                port=settings.SMTP_PORT,
                username=settings.SMTP_USER or None,
                password=settings.SMTP_PASSWORD or None,
                use_tls=settings.SMTP_TLS,
                start_tls=settings.SMTP_STARTTLS,
                timeout=20.0,
            )
        logger.info("EMAIL_ATTACHMENT_SENT provider=%s to=%s subject=%s file=%s",
                    provider, to, subject, attachment["filename"])
    except Exception:
        logger.exception("EMAIL_ATTACHMENT_FAILED provider=%s to=%s subject=%s",
                         provider, to, subject)


async def send_verification_email(to: str, token: str) -> None:
    link = f"{settings.FRONTEND_URL}/verify-email?token={token}"
    html = f"""
    <p>Bună ziua,</p>
    <p>Confirmați adresa de email DIPN Invest apăsând pe linkul de mai jos:</p>
    <p><a href="{link}">{link}</a></p>
    <p>Linkul expiră în 24 de ore.</p>
    <p>Dacă nu ați creat un cont, ignorați acest email.</p>
    """
    await send_email(to, "Verificați adresa de email — DIPN Invest", html)


async def send_password_reset_email(to: str, token: str) -> None:
    link = f"{settings.FRONTEND_URL}/reset-password?token={token}"
    html = f"""
    <p>Bună ziua,</p>
    <p>Am primit o cerere de resetare a parolei pentru contul dvs. DIPN Invest.</p>
    <p><a href="{link}">Resetați parola</a></p>
    <p>Linkul expiră în 60 de minute.</p>
    <p>Dacă nu ați solicitat resetarea, ignorați acest email.</p>
    """
    await send_email(to, "Resetare parolă — DIPN Invest", html)


async def send_account_recovery_email(to: str, token: str) -> None:
    link = f"{settings.FRONTEND_URL}/recover-account?token={token}"
    html = f"""
    <p>Bună ziua,</p>
    <p>Contul dvs. DIPN Invest a fost marcat pentru ștergere.</p>
    <p>Dacă v-ați răzgândit, puteți anula ștergerea în termen de 30 de zile:</p>
    <p><a href="{link}">Recuperați contul</a></p>
    <p>După 30 de zile, datele dvs. personale vor fi anonimizate și nu vor mai putea fi recuperate.</p>
    """
    await send_email(to, "Recuperare cont — DIPN Invest", html)


async def send_email_change_email(to: str, token: str) -> None:
    link = f"{settings.FRONTEND_URL}/confirm-email-change?token={token}"
    html = f"""
    <p>Bună ziua,</p>
    <p>Ați solicitat schimbarea adresei de email pe contul dvs. DIPN Invest.</p>
    <p>Confirmați noua adresă apăsând pe linkul de mai jos:</p>
    <p><a href="{link}">{link}</a></p>
    <p>Linkul expiră în 2 ore.</p>
    <p>Dacă nu ați solicitat această schimbare, ignorați acest email.</p>
    """
    await send_email(to, "Confirmare schimbare email — DIPN Invest", html)
