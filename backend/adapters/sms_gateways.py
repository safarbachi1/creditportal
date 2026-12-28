"""Kavenegar and Melipayamak REST API adapters with safe sandbox mode.

Kavenegar documented endpoints:
  - Pattern/OTP: POST https://api.kavenegar.com/v1/{API-KEY}/verify/lookup.json
    Fields: receptor, template, token, token2, token3, type (sms|call)
  - Plain SMS:   POST https://api.kavenegar.com/v1/{API-KEY}/sms/send.json
    Fields: receptor, sender, message

Melipayamak documented endpoints:
  - Pattern/OTP: POST https://rest.payamak-panel.com/api/SendSMS/BaseServiceNumber
    JSON fields: username, password, bodyId, to, text (semicolon-separated tokens)
  - Plain SMS:   POST https://rest.payamak-panel.com/api/SendSMS/SendSMS
    JSON fields: username, password, from, to, text, isFlash
"""

from __future__ import annotations

import json
import secrets
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class SmsDispatchResult:
    ok: bool
    provider: str
    mode: str
    endpoint: str
    message_id: str
    status_code: int
    status_text: str
    request_preview: dict[str, Any]
    response_preview: dict[str, Any]


def _render_raw_text(template_text: str, tokens: list[str]) -> str:
    rendered = template_text or ""
    for idx, val in enumerate(tokens, start=1):
        rendered = rendered.replace(f"{{token{idx}}}", str(val))
    if tokens:
        rendered = rendered.replace("{token}", str(tokens[0]))
    return rendered


def send_sms(
    *,
    provider: str,
    mode: str,
    receptor: str,
    tokens: list[str],
    api_key: str = "",
    username: str = "",
    password: str = "",
    sender_line: str = "",
    kavenegar_template: str = "",
    melipayamak_body_id: str = "",
    raw_text: str = "",
    use_pattern: bool = True,
    timeout: int = 10,
) -> SmsDispatchResult:
    clean_tokens = [str(t).strip()[:80] for t in tokens[:3]]
    provider = provider.lower().strip()
    mode = "live" if mode == "live" else "sandbox"

    if provider == "kavenegar":
        if use_pattern and kavenegar_template:
            endpoint = "https://api.kavenegar.com/v1/<API_KEY>/verify/lookup.json"
            actual_url = f"https://api.kavenegar.com/v1/{urllib.parse.quote(api_key, safe='')}/verify/lookup.json"
            params: dict[str, str] = {
                "receptor": receptor,
                "template": kavenegar_template,
                "type": "sms",
            }
            if len(clean_tokens) >= 1:
                params["token"] = clean_tokens[0]
            if len(clean_tokens) >= 2:
                params["token2"] = clean_tokens[1]
            if len(clean_tokens) >= 3:
                params["token3"] = clean_tokens[2]
        else:
            endpoint = "https://api.kavenegar.com/v1/<API_KEY>/sms/send.json"
            actual_url = f"https://api.kavenegar.com/v1/{urllib.parse.quote(api_key, safe='')}/sms/send.json"
            params = {
                "receptor": receptor,
                "message": _render_raw_text(raw_text, clean_tokens),
            }
            if sender_line:
                params["sender"] = sender_line

        preview = {**params}
        if mode == "sandbox" or not api_key:
            mid = f"KVN-{secrets.randbelow(9000000) + 1000000}"
            return SmsDispatchResult(
                ok=True,
                provider="kavenegar",
                mode="sandbox",
                endpoint=endpoint,
                message_id=mid,
                status_code=200,
                status_text="queued_sandbox" if api_key else "queued_missing_key",
                request_preview=preview,
                response_preview={
                    "return": {"status": 200, "message": "تایید شد (sandbox)"},
                    "entries": {"messageid": mid, "receptor": receptor, "status": 5},
                },
            )

        encoded = urllib.parse.urlencode(params).encode("utf-8")
        req = urllib.request.Request(actual_url, data=encoded, method="POST")
        req.add_header("Content-Type", "application/x-www-form-urlencoded")
        return _execute_http_json(req, "kavenegar", endpoint, preview, timeout)

    # Melipayamak
    if use_pattern and melipayamak_body_id:
        endpoint = "https://rest.payamak-panel.com/api/SendSMS/BaseServiceNumber"
        try:
            body_id_val: int | str = int(str(melipayamak_body_id).strip())
        except ValueError:
            body_id_val = str(melipayamak_body_id).strip()
        payload: dict[str, Any] = {
            "username": username,
            "password": password,
            "bodyId": body_id_val,
            "to": receptor,
            "text": ";".join(clean_tokens),
        }
        preview = {**payload, "password": "***" if password else ""}
    else:
        endpoint = "https://rest.payamak-panel.com/api/SendSMS/SendSMS"
        payload = {
            "username": username,
            "password": password,
            "from": sender_line,
            "to": receptor,
            "text": _render_raw_text(raw_text, clean_tokens),
            "isFlash": False,
        }
        preview = {**payload, "password": "***" if password else ""}

    if mode == "sandbox" or not username or not password:
        mid = f"MPY-{secrets.randbelow(900000000000) + 100000000000}"
        return SmsDispatchResult(
            ok=True,
            provider="melipayamak",
            mode="sandbox",
            endpoint=endpoint,
            message_id=mid,
            status_code=200,
            status_text="queued_sandbox" if (username and password) else "queued_missing_credentials",
            request_preview=preview,
            response_preview={"Value": mid, "RetStatus": 1, "StrRetStatus": "Ok (sandbox)"},
        )

    raw_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(endpoint, data=raw_bytes, method="POST")
    req.add_header("Content-Type", "application/json; charset=utf-8")
    return _execute_http_json(req, "melipayamak", endpoint, preview, timeout)


def _execute_http_json(
    req: urllib.request.Request,
    provider: str,
    endpoint: str,
    preview: dict[str, Any],
    timeout: int,
) -> SmsDispatchResult:
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # nosec B310
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                parsed = json.loads(raw)
            except json.JSONDecodeError:
                parsed = {"raw": raw[:300]}
            if provider == "kavenegar":
                ret = parsed.get("return", {})
                status = int(ret.get("status", resp.status))
                entries = parsed.get("entries")
                if isinstance(entries, list) and entries:
                    mid = str(entries[0].get("messageid", ""))
                elif isinstance(entries, dict):
                    mid = str(entries.get("messageid", ""))
                else:
                    mid = ""
                return SmsDispatchResult(
                    ok=(status == 200),
                    provider=provider,
                    mode="live",
                    endpoint=endpoint,
                    message_id=mid,
                    status_code=status,
                    status_text=str(ret.get("message", "ok")),
                    request_preview=preview,
                    response_preview=parsed,
                )
            ret_status = int(parsed.get("RetStatus", 1 if resp.status == 200 else 0))
            val = str(parsed.get("Value", ""))
            return SmsDispatchResult(
                ok=(ret_status == 1 and not val.startswith("-")),
                provider=provider,
                mode="live",
                endpoint=endpoint,
                message_id=val,
                status_code=resp.status,
                status_text=str(parsed.get("StrRetStatus", "ok")),
                request_preview=preview,
                response_preview=parsed,
            )
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return SmsDispatchResult(
            ok=False,
            provider=provider,
            mode="live",
            endpoint=endpoint,
            message_id="",
            status_code=502,
            status_text=f"network_error: {type(exc).__name__}",
            request_preview=preview,
            response_preview={"error": "gateway_unreachable", "code": type(exc).__name__},
        )
