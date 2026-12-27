"""SMTP transactional and marketing email dispatcher with header injection guards."""

from __future__ import annotations

import secrets
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage


@dataclass(frozen=True)
class EmailDispatchResult:
    ok: bool
    mode: str
    message_id: str
    status_text: str


def _strip_crlf(value: str) -> str:
    return str(value or "").replace("\r", " ").replace("\n", " ").strip()


def render_email_template(text: str, variables: dict[str, str]) -> str:
    out = str(text or "")
    for k, v in variables.items():
        out = out.replace(f"{{{{{k}}}}}", str(v))
    return out


def send_email(
    *,
    mode: str,
    smtp_host: str,
    smtp_port: int,
    use_tls: bool,
    username: str,
    password: str,
    from_name: str,
    from_email: str,
    to_email: str,
    subject: str,
    html_body: str,
    timeout: int = 10,
) -> EmailDispatchResult:
    safe_subject = _strip_crlf(subject)[:200]
    safe_to = _strip_crlf(to_email)[:160]
    safe_from = _strip_crlf(from_email)[:160]
    safe_from_name = _strip_crlf(from_name)[:80]
    mid = f"EML-{secrets.token_hex(6).upper()}"

    if mode != "live" or not smtp_host or not safe_from:
        return EmailDispatchResult(
            ok=True,
            mode="sandbox",
            message_id=mid,
            status_text="queued_sandbox" if smtp_host else "queued_missing_smtp",
        )

    msg = EmailMessage()
    msg["Subject"] = safe_subject
    msg["From"] = f"{safe_from_name} <{safe_from}>" if safe_from_name else safe_from
    msg["To"] = safe_to
    msg["Message-ID"] = f"<{mid}@rasa.ir>"
    msg.set_content("این ایمیل در قالب HTML ارسال شده است.")
    msg.add_alternative(html_body, subtype="html")

    try:
        if smtp_port == 465:
            ctx = ssl.create_default_context()
            with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=timeout, context=ctx) as server:
                if username and password:
                    server.login(username, password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(smtp_host, smtp_port, timeout=timeout) as server:
                if use_tls:
                    ctx = ssl.create_default_context()
                    server.starttls(context=ctx)
                if username and password:
                    server.login(username, password)
                server.send_message(msg)
        return EmailDispatchResult(ok=True, mode="live", message_id=mid, status_text="sent")
    except Exception as exc:
        return EmailDispatchResult(ok=False, mode="live", message_id="", status_text=f"smtp_error: {type(exc).__name__}")
