"""Mail Service: sends invitation and login-reset links through the firm's own SMTP server."""

from __future__ import annotations

import logging
import smtplib
import ssl
from email.message import EmailMessage

from backend.api.config import get_settings

logger = logging.getLogger("justitia.mail")


def _send(to: str, subject: str, body: str) -> None:
    cfg = get_settings()
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = cfg.mail_from, to, subject
    msg.set_content(body)
    tls = ssl.create_default_context()
    if cfg.smtp_security == "tls":
        server = smtplib.SMTP_SSL(cfg.smtp_host, cfg.smtp_port, timeout=10, context=tls)
    else:
        server = smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=10)
    with server:
        if cfg.smtp_security == "starttls":
            server.starttls(context=tls)
        if cfg.smtp_user:
            server.login(cfg.smtp_user, cfg.smtp_password)
        server.send_message(msg)


def send_link(purpose: str, to: str, token: str, expiry_hours: int) -> str | None:
    """Email a single-use link. Returns None when sent, else a reason for the Admin."""
    base = get_settings().app_base_url
    lasts = f"{expiry_hours // 24} days" if expiry_hours > 72 else f"{expiry_hours} hours"
    if purpose == "invite":
        subject = "Your invitation to Justitia"
        body = (
            "You have been invited to Justitia.\n\n"
            f"Set up your account here:\n{base}/invite/{token}\n\n"
            f"The link works once and expires in {lasts}. You will need an authenticator "
            "app on your phone.\n\nIf you did not expect this, ignore this email.\n"
        )
    else:
        subject = "Reset your Justitia login"
        body = (
            "Your administrator sent you a link to reset your Justitia login.\n\n"
            f"Choose a new password and set up 2FA again here:\n{base}/reset/{token}\n\n"
            f"The link works once and expires in {lasts}.\n\n"
            "If you did not ask for this, tell your administrator.\n"
        )
    try:
        _send(to, subject, body)
    except smtplib.SMTPRecipientsRefused:
        reason = "The mail server refused this address."
    except smtplib.SMTPAuthenticationError:
        reason = "The mail server rejected Justitia's sign-in. Check the SMTP settings."
    except (smtplib.SMTPException, OSError) as exc:
        logger.warning("mail failed: %s", type(exc).__name__)
        reason = "The mail server could not be reached or did not accept the message."
    else:
        return None
    return reason
