"""Hardened HTTP API server and static frontend host for Rasa credit platform."""

from __future__ import annotations

import csv
import gzip
import hashlib
import hmac
import io
import json
import mimetypes
import os
import re
import sqlite3
import threading
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from .adapters import get_adapter, list_adapters
from .audit import verify_audit_chain, write_audit
from .auth import (
    AuthError,
    Principal,
    confirm_employee_password_reset,
    create_session,
    get_role_session_timeout_seconds,
    get_session_timing,
    login_admin,
    login_admin_step1,
    login_admin_step2,
    request_employee_otp,
    request_employee_password_reset,
    require_any_permission,
    require_permission,
    resolve_session,
    revoke_all_principal_sessions,
    revoke_session,
    verify_employee_otp,
    verify_employee_totp,
)
from .config import (
    ALLOWED_EMPLOYEE_TRANSITIONS,
    ALLOWED_RECON_TRANSITIONS,
    FRONTEND_DIR,
    Settings,
    load_settings,
)
from .db import atomic, connect, init_db
from .routes_ext import handle_extended_route
from .ledger import (
    LedgerError,
    check_or_get_idempotency,
    initiate_and_reserve,
    save_idempotency,
    transition_deliver,
    transition_release_or_refund,
    transition_verify_and_capture,
    update_employee_allocations,
)
from .security import (
    EMAIL_RE,
    MOBILE_RE,
    decrypt_totp_secret,
    NATIONAL_ID_RE,
    SAFE_CODE_RE,
    URL_RE,
    blind_index,
    csv_safe_cell,
    encrypt_field,
    generate_non_pii_rasa_id,
    generate_provider_alias,
    generate_totp,
    mask_mobile,
    mask_national_id,
    mask_rasa_id,
    normalize_digits,
    reject_unknown_keys,
    require_amount_toman,
    require_positive_int,
    require_str,
    sign_webhook_payload,
    verify_webhook_signature,
)


mimetypes.add_type("font/woff2", ".woff2")
mimetypes.add_type("application/javascript", ".js")


class SlidingWindowRateLimiter:
    """Thread-safe, memory-bounded per-key sliding-window rate limiter."""

    def __init__(self, max_keys: int = 5000) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._max_keys = max_keys
        self._ops = 0

    def allow(self, key: str, max_requests: int, window_seconds: int = 60) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            self._ops += 1
            # Periodic pruning prevents unbounded memory growth under spoofed floods.
            if self._ops % 256 == 0 or len(self._buckets) > self._max_keys:
                stale = [k for k, d in self._buckets.items() if not d or d[-1] <= cutoff]
                for k in stale:
                    del self._buckets[k]
                if len(self._buckets) > self._max_keys:
                    for k in list(self._buckets.keys())[: len(self._buckets) // 4]:
                        del self._buckets[k]
            dq = self._buckets[key]
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= max_requests:
                retry_after = max(1, int(window_seconds - (now - dq[0])))
                return False, retry_after
            dq.append(now)
            return True, 0


class RasaApplication:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.rate_limiter = SlidingWindowRateLimiter()
        init_db(settings)

    def open_db(self) -> sqlite3.Connection:
        return connect(self.settings)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha256_alias_prefix(provider_id: str) -> str:
    return {"tara": "TRS", "digipay": "DGP", "nesiba": "NSB"}.get(provider_id, provider_id[:3].upper())


def _safe_admin_dev_preview(conn: sqlite3.Connection, master_key: bytes) -> list[dict[str, str]]:
    rows = conn.execute(
        "SELECT email, full_name, role, department, totp_secret, totp_secret_enc, totp_enabled FROM admin_users WHERE is_active = 1 ORDER BY id"
    ).fetchall()
    demo_passwords = {
        "m.rad@rasa.ir": "RasaAdmin!2026#",
        "n.sharifi@rasa.ir": "RasaHR!2026#",
        "s.mohammadi@rasa.ir": "RasaFin!2026#",
        "a.rezaei@rasa.ir": "RasaIT!2026#",
        "h.jafari@rasa.ir": "RasaAudit!2026#",
    }
    out = []
    for r in rows:
        sec = decrypt_totp_secret(master_key, r["totp_secret_enc"], r["totp_secret"])
        enabled = bool(r["totp_enabled"]) if "totp_enabled" in r.keys() else True
        out.append({
            "email": r["email"],
            "full_name": r["full_name"],
            "role": r["role"],
            "department": r["department"],
            "totp_enabled": enabled,
            "dev_password": demo_passwords.get(r["email"], ""),
            "dev_totp": generate_totp(sec) if (enabled and sec) else "",
        })
    return out


def _serialize_employee_overview(conn: sqlite3.Connection, emp_id: str) -> dict[str, Any]:
    emp = conn.execute(
        """
        SELECT e.*, p.name AS policy_name, p.duration_months, p.legal_model,
               p.settlement_mode, p.repayment_increases_limit
        FROM employees e
        JOIN policies p ON p.id = e.policy_id
        WHERE e.id = ?
        """,
        (emp_id,),
    ).fetchone()
    if not emp:
        raise LedgerError("کارمند یافت نشد.", 404, "EMPLOYEE_NOT_FOUND")

    share_rows = conn.execute(
        """
        SELECT s.*, pr.name AS provider_name, pr.code AS provider_code, pr.color_hex,
               pr.fee_bps, pr.requires_delivery_confirm, pr.contract_model, pr.stores_summary,
               pr.description, pr.merchandise_groups_json, pr.endpoints_json, pr.auth_scheme,
               pr.integration_pattern
        FROM employee_provider_shares s
        JOIN providers pr ON pr.id = s.provider_id
        WHERE s.employee_id = ?
        ORDER BY pr.id
        """,
        (emp_id,),
    ).fetchall()

    shares = []
    total_alloc = 0
    total_used = 0
    total_reserved = 0
    for s in share_rows:
        rem = max(0, s["allocated_toman"] - s["used_toman"] - s["reserved_toman"])
        total_alloc += s["allocated_toman"]
        total_used += s["used_toman"]
        total_reserved += s["reserved_toman"]
        shares.append({
            "provider_id": s["provider_id"],
            "provider_name": s["provider_name"],
            "provider_code": s["provider_code"],
            "color_hex": s["color_hex"],
            "fee_bps": s["fee_bps"],
            "requires_delivery_confirm": bool(s["requires_delivery_confirm"]),
            "contract_model": s["contract_model"],
            "stores_summary": s["stores_summary"],
            "description": s["description"],
            "auth_scheme": s["auth_scheme"],
            "integration_pattern": s["integration_pattern"],
            "merchandise_groups": json.loads(s["merchandise_groups_json"]),
            "endpoints": json.loads(s["endpoints_json"]),
            "allocated_toman": s["allocated_toman"],
            "used_toman": s["used_toman"],
            "reserved_toman": s["reserved_toman"],
            "available_toman": rem,
            "alias_id": s["alias_id"] or "—",
            "alias_status": s["alias_status"],
            "alias_issued_at": s["alias_issued_at"],
        })

    next_inst = conn.execute(
        """
        SELECT amount_toman, due_date, provider_id
        FROM installments
        WHERE employee_id = ? AND status = 'upcoming'
        ORDER BY due_date ASC
        LIMIT 1
        """,
        (emp_id,),
    ).fetchone()

    upcoming_sum = conn.execute(
        "SELECT COALESCE(SUM(amount_toman), 0) AS total FROM installments WHERE employee_id = ? AND status = 'upcoming' AND due_date = ?",
        (emp_id, next_inst["due_date"] if next_inst else ""),
    ).fetchone()["total"]

    recent_tx = conn.execute(
        """
        SELECT t.*, pr.name AS provider_name
        FROM transactions t
        JOIN providers pr ON pr.id = t.provider_id
        WHERE t.employee_id = ?
        ORDER BY t.created_at DESC
        LIMIT 15
        """,
        (emp_id,),
    ).fetchall()

    inst_rows = conn.execute(
        """
        SELECT i.*, pr.name AS provider_name
        FROM installments i
        JOIN providers pr ON pr.id = i.provider_id
        WHERE i.employee_id = ?
        ORDER BY i.due_date ASC, i.installment_no ASC
        """,
        (emp_id,),
    ).fetchall()

    return {
        "employee": {
            "id": emp["id"],
            "full_name": emp["full_name"],
            "national_id_masked": emp["national_id_masked"],
            "mobile_masked": emp["mobile_masked"],
            "department": emp["department"],
            "job_title": emp["job_title"],
            "status": emp["status"],
            "rasa_id": emp["rasa_id"] or "در انتظار تایید",
            "rasa_id_masked": mask_rasa_id(emp["rasa_id"]) if emp["rasa_id"] else "در انتظار تایید",
            "policy_id": emp["policy_id"],
            "policy_name": emp["policy_name"],
            "legal_model": emp["legal_model"],
            "settlement_mode": emp["settlement_mode"],
            "repayment_increases_limit": bool(emp["repayment_increases_limit"]),
            "duration_months": emp["duration_months"],
            "valid_until": emp["valid_until"],
            "total_limit_toman": emp["total_limit_toman"],
            "debt_toman": emp["debt_toman"],
        },
        "summary": {
            "total_limit_toman": emp["total_limit_toman"],
            "total_allocated_toman": total_alloc,
            "total_used_toman": total_used,
            "total_reserved_toman": total_reserved,
            "total_available_toman": max(0, total_alloc - total_used - total_reserved),
            "debt_toman": emp["debt_toman"],
            "next_installment_toman": upcoming_sum,
            "next_due_date": next_inst["due_date"] if next_inst else "—",
        },
        "shares": shares,
        "transactions": [dict(r) for r in recent_tx],
        "installments": [dict(r) for r in inst_rows],
    }


def make_handler(app: RasaApplication):
    class RasaRequestHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "RasaCore"
        sys_version = ""

        def log_message(self, format: str, *args: Any) -> None:
            # Suppress noisy stdout logging in tests; structured audit logs persist in SQLite.
            return

        def _client_ip(self) -> str:
            if app.settings.env == "production" or os.environ.get("VERCEL"):
                fwd = self.headers.get("X-Real-IP", "").strip()
                if fwd:
                    return fwd[:64]
                xff = self.headers.get("X-Forwarded-For", "").strip()
                if xff:
                    # Trust the rightmost edge-appended IP, never arbitrary client-spoofed leftmost entries.
                    return xff.split(",")[-1].strip()[:64]
            return (self.client_address[0] if self.client_address else "127.0.0.1")[:64]

        def _req_id(self) -> str:
            if not hasattr(self, "_request_id"):
                incoming = self.headers.get("X-Request-Id", "").strip()
                self._request_id = incoming[:48] if SAFE_CODE_RE.match(incoming) else f"REQ-{uuid.uuid4().hex[:12]}"
            return self._request_id

        def _apply_security_headers(self, is_api: bool = True) -> None:
            self.send_header("X-Request-Id", self._req_id())
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("X-XSS-Protection", "0")
            self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
            self.send_header("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
            self.send_header("Cross-Origin-Opener-Policy", "same-origin")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            if app.settings.env == "production" or os.environ.get("VERCEL"):
                self.send_header("Strict-Transport-Security", "max-age=31536000; includeSubDomains; preload")
            if is_api:
                self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, private")
                self.send_header("Pragma", "no-cache")
            else:
                csp = (
                    "default-src 'self'; "
                    "script-src 'self'; "
                    "style-src 'self' 'unsafe-inline'; "
                    "font-src 'self' data:; "
                    "img-src 'self' data:; "
                    "connect-src 'self'; "
                    "manifest-src 'self'; "
                    "frame-ancestors 'none'; "
                    "base-uri 'self'; "
                    "form-action 'self'"
                )
                self.send_header("Content-Security-Policy", csp)

        def _maybe_gzip(self, raw: bytes, content_type: str) -> tuple[bytes, bool]:
            accept = self.headers.get("Accept-Encoding", "").lower()
            compressible = any(
                t in content_type
                for t in ("text/", "application/json", "application/javascript", "application/xml", "image/svg+xml", "manifest+json")
            )
            if "gzip" in accept and compressible and len(raw) >= 512:
                return gzip.compress(raw, compresslevel=6), True
            return raw, False

        def _send_json(self, code: int, payload: dict[str, Any], set_cookies: list[str] | None = None) -> None:
            raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            body, is_gz = self._maybe_gzip(raw, "application/json")
            if code in {413, 429}:
                self.close_connection = True
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            if is_gz:
                self.send_header("Content-Encoding", "gzip")
                self.send_header("Vary", "Accept-Encoding")
            self.send_header("Content-Length", str(len(body)))
            if code in {413, 429}:
                self.send_header("Connection", "close")
            self._apply_security_headers(is_api=True)
            if set_cookies:
                for c in set_cookies:
                    self.send_header("Set-Cookie", c)
            self.end_headers()
            self.wfile.write(body)

        def _send_csv(self, filename: str, csv_text: str) -> None:
            safe_name = re.sub(r"[^A-Za-z0-9._\-]", "_", Path(filename).name)[:80] or "report.csv"
            raw = ("\ufeff" + csv_text).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header("Content-Disposition", f'attachment; filename="{safe_name}"')
            self.send_header("X-Download-Options", "noopen")
            self.send_header("Content-Length", str(len(raw)))
            self._apply_security_headers(is_api=True)
            self.end_headers()
            self.wfile.write(raw)

        def _build_cookie(self, name: str, value: str, max_age: int, http_only: bool = True) -> str:
            parts = [f"{name}={value}", "Path=/", f"Max-Age={max_age}", "SameSite=Strict"]
            if http_only:
                parts.append("HttpOnly")
            if app.settings.env == "production" or os.environ.get("VERCEL"):
                parts.append("Secure")
            return "; ".join(parts)

        def _get_session_token(self) -> tuple[str | None, bool]:
            auth_hdr = self.headers.get("Authorization", "").strip()
            if auth_hdr.lower().startswith("bearer "):
                tok = auth_hdr[7:].strip()
                if len(tok) >= 20:
                    return tok, True
            raw_cookie = self.headers.get("Cookie", "")
            if not raw_cookie:
                return None, False
            jar = cookies.SimpleCookie()
            try:
                jar.load(raw_cookie)
            except cookies.CookieError:
                return None, False
            morsel = jar.get(app.settings.cookie_name)
            return (morsel.value if morsel else None), False

        def _read_raw_body(self) -> bytes:
            length_hdr = self.headers.get("Content-Length")
            if not length_hdr:
                return b""
            try:
                length = int(length_hdr)
            except ValueError:
                raise LedgerError("هدر Content-Length نامعتبر است.", 400, "BAD_LENGTH")
            if length < 0 or length > app.settings.max_body_bytes:
                if 0 < length <= app.settings.max_body_bytes * 4:
                    # Drain modest oversized payloads so Windows HTTP clients read HTTP 413 cleanly.
                    self.rfile.read(length)
                raise LedgerError("حجم درخواست بیش از حد مجاز است.", 413, "PAYLOAD_TOO_LARGE")
            return self.rfile.read(length) if length > 0 else b""

        def _read_json(self) -> tuple[dict[str, Any], str]:
            raw = self._read_raw_body()
            if not raw:
                return {}, ""
            ct = self.headers.get("Content-Type", "")
            if "application/json" not in ct.lower():
                raise LedgerError("نوع محتوای درخواست باید application/json باشد.", 415, "UNSUPPORTED_MEDIA_TYPE")
            try:
                text = raw.decode("utf-8")
                parsed = json.loads(text)
            except (UnicodeDecodeError, json.JSONDecodeError):
                raise LedgerError("ساختار JSON درخواست نامعتبر است.", 400, "INVALID_JSON")
            if not isinstance(parsed, dict):
                raise LedgerError("بدنه JSON باید یک شیء (Object) باشد.", 400, "INVALID_JSON_OBJECT")
            return parsed, text

        def _verify_csrf(self, principal: Principal | None) -> None:
            if principal is None or getattr(self, "_is_bearer_auth", False):
                return
            sec_fetch = self.headers.get("Sec-Fetch-Site", "").strip().lower()
            if sec_fetch == "cross-site":
                raise AuthError("درخواست میان‌دامنه غیرمجاز مسدود شد.", 403, "CSRF_CROSS_SITE")
            origin = self.headers.get("Origin", "").strip()
            host = self.headers.get("Host", "").strip()
            if origin and host:
                parsed_origin = urlparse(origin).netloc.lower()
                if parsed_origin and parsed_origin != host.lower():
                    raise AuthError("مبدا درخواست نامعتبر است.", 403, "CSRF_ORIGIN_MISMATCH")
            header_token = self.headers.get("X-CSRF-Token", "").strip()
            if not header_token or not hmac.compare_digest(
                header_token.encode("utf-8"),
                principal.csrf_token.encode("utf-8"),
            ):
                raise AuthError("توکن CSRF نامعتبر یا ارسال نشده است.", 403, "CSRF_FAILED")

        def _check_bucket(self, key: str, max_requests: int, window_seconds: int = 60) -> bool:
            ok, retry_after = app.rate_limiter.allow(key, max_requests, window_seconds)
            if not ok:
                self.close_connection = True
                self.send_response(429)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Retry-After", str(retry_after))
                self.send_header("Connection", "close")
                self._apply_security_headers(is_api=True)
                body = json.dumps(
                    {"error": "RATE_LIMITED", "message": "تعداد درخواست‌ها بیش از حد مجاز است.", "retry_after": retry_after},
                    ensure_ascii=False,
                ).encode("utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return False
            return True

        def _check_rate_limit(self, path: str) -> bool:
            ip = self._client_ip()
            if path.startswith("/api/v1/auth/"):
                return self._check_bucket(f"auth:{ip}", app.settings.rate_limit_auth_per_min, 60)
            if path.startswith("/api/v1/provider/") or path.startswith("/api/v1/webhooks/"):
                return self._check_bucket(f"prov:{ip}", app.settings.rate_limit_provider_per_min, 60)
            if path.startswith("/api/"):
                return self._check_bucket(f"api:{ip}", app.settings.rate_limit_default_per_min, 60)
            return True

        def _serve_static(self, req_path: str, query_str: str = "", head_only: bool = False) -> None:
            decoded = unquote(req_path or "/")
            if "\x00" in decoded or ".." in Path(decoded).parts:
                self._send_json(403, {"error": "FORBIDDEN", "message": "مسیر غیرمجاز."})
                return
            rel = "index.html" if decoded in {"/", ""} else decoded.lstrip("/")
            base = FRONTEND_DIR.resolve()
            candidate = (base / rel).resolve()
            try:
                candidate.relative_to(base)
            except ValueError:
                self._send_json(403, {"error": "FORBIDDEN", "message": "مسیر غیرمجاز."})
                return
            if not candidate.exists() or not candidate.is_file():
                # SPA fallback for non-asset routes
                if "." not in Path(rel).name:
                    candidate = base / "index.html"
                else:
                    self._send_json(404, {"error": "NOT_FOUND", "message": "فایل یافت نشد."})
                    return
            data = candidate.read_bytes()
            ext = candidate.suffix.lower()
            mime_map = {
                ".js": "application/javascript; charset=utf-8",
                ".css": "text/css; charset=utf-8",
                ".html": "text/html; charset=utf-8",
                ".woff2": "font/woff2",
                ".svg": "image/svg+xml",
                ".txt": "text/plain; charset=utf-8",
                ".xml": "application/xml; charset=utf-8",
                ".webmanifest": "application/manifest+json; charset=utf-8",
            }
            mime = mime_map.get(ext) or mimetypes.guess_type(str(candidate))[0] or "application/octet-stream"
            etag = f'"{hashlib.sha256(data).hexdigest()[:16]}"'
            if self.headers.get("If-None-Match", "").strip() == etag:
                self.send_response(304)
                self.send_header("ETag", etag)
                self._apply_security_headers(is_api=False)
                self.end_headers()
                return
            body, is_gz = self._maybe_gzip(data, mime)
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("ETag", etag)
            if ext in {".woff2", ".svg", ".png", ".jpg", ".webp", ".webmanifest"} or (ext in {".css", ".js"} and "v=" in query_str):
                self.send_header("Cache-Control", "public, max-age=31536000, immutable")
            elif ext in {".html", ".txt", ".xml"}:
                self.send_header("Cache-Control", "public, max-age=300, must-revalidate")
            else:
                self.send_header("Cache-Control", "public, max-age=3600")
            if is_gz:
                self.send_header("Content-Encoding", "gzip")
                self.send_header("Vary", "Accept-Encoding")
            self.send_header("Content-Length", str(len(body)))
            self._apply_security_headers(is_api=False)
            self.end_headers()
            if not head_only:
                self.wfile.write(body)

        def do_HEAD(self) -> None:
            parsed = urlparse(self.path)
            if not parsed.path.startswith("/api/"):
                self._serve_static(parsed.path, parsed.query, head_only=True)
            else:
                self.send_response(200)
                self._apply_security_headers(is_api=True)
                self.end_headers()

        def do_GET(self) -> None:
            self._dispatch("GET")

        def do_POST(self) -> None:
            self._dispatch("POST")

        def do_PUT(self) -> None:
            self._dispatch("PUT")

        def do_PATCH(self) -> None:
            self._dispatch("PATCH")

        def do_DELETE(self) -> None:
            self._dispatch("DELETE")

        def _dispatch(self, method: str) -> None:
            parsed = urlparse(self.path)
            path = parsed.path
            query = parse_qs(parsed.query)

            if not self._check_rate_limit(path):
                return

            if not path.startswith("/api/"):
                if method == "GET":
                    self._serve_static(path, parsed.query)
                else:
                    self._send_json(405, {"error": "METHOD_NOT_ALLOWED", "message": "متد غیرمجاز."})
                return

            conn = app.open_db()
            try:
                raw_tok, is_bearer = self._get_session_token()
                self._is_bearer_auth = is_bearer
                principal = resolve_session(conn, app.settings, raw_tok)
                self._route_api(conn, method, path, query, principal)
            except AuthError as exc:
                self._send_json(exc.status_code, {
                    "error": exc.code,
                    "message": exc.message,
                    "request_id": self._req_id(),
                    **(exc.extra or {}),
                })
            except LedgerError as exc:
                self._send_json(exc.status_code, {
                    "error": exc.code,
                    "message": exc.message,
                    "request_id": self._req_id(),
                })
            except ValueError as exc:
                self._send_json(400, {
                    "error": "VALIDATION_ERROR",
                    "message": str(exc),
                    "request_id": self._req_id(),
                })
            except sqlite3.IntegrityError:
                self._send_json(409, {
                    "error": "DATA_CONFLICT",
                    "message": "تعارض یکپارچگی داده رخ داد.",
                    "request_id": self._req_id(),
                })
            except Exception:
                # Never leak stack traces or internal exception details to clients.
                try:
                    write_audit(
                        conn, actor_id="SYSTEM", actor_name="هسته مرکزی سازمان", actor_role="system",
                        action="unhandled_server_error", target_type="api", target_id=path[:80],
                        outcome="error", level="error", ip_address=self._client_ip(), request_id=self._req_id(),
                    )
                except Exception:
                    pass
                self._send_json(500, {
                    "error": "INTERNAL_ERROR",
                    "message": "خطای داخلی سرور رخ داد. شناسه پیگیری ثبت شد.",
                    "request_id": self._req_id(),
                })
            finally:
                conn.close()

        def _route_api(
            self,
            conn: sqlite3.Connection,
            method: str,
            path: str,
            query: dict[str, list[str]],
            principal: Principal | None,
        ) -> None:
            ip = self._client_ip()
            ua = self.headers.get("User-Agent", "unknown")[:200]
            rid = self._req_id()

            # Dispatch extended routes (SMS, Email, Reminders, Notifications, Support, RBAC, Reports, full CRUD)
            if handle_extended_route(
                conn=conn,
                settings=app.settings,
                method=method,
                path=path,
                query=query,
                principal=principal,
                ip=ip,
                rid=rid,
                read_json=self._read_json,
                send_json=self._send_json,
                send_csv=self._send_csv,
                verify_csrf=self._verify_csrf,
                check_limit=self._check_bucket,
            ):
                return

            # -----------------------------------------------------------------
            # Public & Health
            # -----------------------------------------------------------------
            if method == "GET" and path == "/api/v1/health":
                self._send_json(200, {
                    "status": "ok",
                    "service": "rasa-credit-core",
                    "env": app.settings.env,
                    "timestamp": _now_iso(),
                })
                return

            if method == "GET" and path == "/api/v1/public/overview":
                providers = conn.execute(
                    """
                    SELECT id, code, name, integration_pattern, auth_scheme, fee_bps,
                           stores_summary, uptime_pct, color_hex, status,
                           card_subtitle, card_description, card_tags_json,
                           card_categories_json, max_installments
                    FROM providers ORDER BY id
                    """
                ).fetchall()
                prov_list = []
                for r in providers:
                    d = dict(r)
                    try:
                        d["card_tags"] = json.loads(d.pop("card_tags_json", "[]") or "[]")
                    except (ValueError, TypeError):
                        d["card_tags"] = []
                    try:
                        d["card_categories"] = json.loads(d.pop("card_categories_json", "[]") or "[]")
                    except (ValueError, TypeError):
                        d["card_categories"] = []
                    prov_list.append(d)
                ui_rows = {
                    r["key"]: r["value"]
                    for r in conn.execute("SELECT key, value FROM ui_settings WHERE key IN ('login_animation_model', 'ui_design_mode')").fetchall()
                }
                login_anim = ui_rows.get("login_animation_model") if ui_rows.get("login_animation_model") in {"glass", "flip"} else "glass"
                design_mode = ui_rows.get("ui_design_mode") if ui_rows.get("ui_design_mode") in {"classic", "modern"} else "classic"
                resp: dict[str, Any] = {
                    "env": app.settings.env,
                    "login_animation_model": login_anim,
                    "ui_design_mode": design_mode,
                    "providers": prov_list,
                    "stats": {
                        "active_providers": sum(1 for r in providers if r["status"] == "active"),
                        "total_employees": conn.execute("SELECT COUNT(*) AS c FROM employees WHERE status = 'active'").fetchone()["c"],
                        "total_policies": conn.execute("SELECT COUNT(*) AS c FROM policies").fetchone()["c"],
                    },
                }
                if app.settings.env in {"development", "test"}:
                    resp["dev_admin_accounts"] = _safe_admin_dev_preview(conn, app.settings.master_key)
                    resp["dev_employee_ids"] = [
                        {"id": "EMP-1001", "name": "امیرحسین رضایی", "rasa_id": "6219-8610-4428-9104"},
                        {"id": "EMP-1002", "name": "سارا محمدی", "rasa_id": "6219-8610-7731-5520"},
                    ]
                self._send_json(200, resp)
                return

            # -----------------------------------------------------------------
            # Authentication
            # -----------------------------------------------------------------
            if method == "POST" and path == "/api/v1/auth/employee/forgot-password/request":
                if not self._check_bucket(f"emp_forgot:{ip}", app.settings.rate_limit_forgot_per_min, 60):
                    return
                body, _ = self._read_json()
                reject_unknown_keys(body, frozenset({"mobile"}))
                mob = require_str(body, "mobile", 10, 16)
                if not self._check_bucket(f"emp_forgot_mob:{normalize_digits(mob)}", 5 if app.settings.env == "test" else 3, 300):
                    return
                result = request_employee_password_reset(conn, app.settings, mob, ip, rid)
                self._send_json(200, result)
                return

            if method == "POST" and path == "/api/v1/auth/employee/forgot-password/confirm":
                if not self._check_bucket(f"emp_forgot_cfm:{ip}", app.settings.rate_limit_auth_per_min, 60):
                    return
                body, _ = self._read_json()
                reject_unknown_keys(body, frozenset({"challenge_id", "mobile", "otp_code", "new_password"}))
                ch_id = require_str(body, "challenge_id", 4, 48)
                mob = require_str(body, "mobile", 10, 16)
                code = require_str(body, "otp_code", 6, 8)
                new_pw = require_str(body, "new_password", 8, 128)
                if not self._check_bucket(f"emp_forgot_ch:{ch_id}", 8, 300):
                    return
                result = confirm_employee_password_reset(conn, app.settings, ch_id, mob, code, new_pw, ip, rid)
                self._send_json(200, result)
                return

            if method == "POST" and path == "/api/v1/auth/employee/request-otp":
                body, _ = self._read_json()
                reject_unknown_keys(body, frozenset({"identifier"}))
                ident = require_str(body, "identifier", 4, 32)
                if not self._check_bucket(f"otp_id:{normalize_digits(ident)}", 5 if app.settings.env == "test" else 3, 300):
                    return
                result = request_employee_otp(conn, app.settings, ident, ip, rid)
                self._send_json(200, result)
                return

            if method == "POST" and path == "/api/v1/auth/employee/verify-otp":
                body, _ = self._read_json()
                reject_unknown_keys(body, frozenset({"challenge_id", "otp_code"}))
                ch_id = require_str(body, "challenge_id", 4, 48)
                code = require_str(body, "otp_code", 6, 8)
                if not self._check_bucket(f"emp_otp_v:{ch_id}", 8, 300):
                    return
                result, raw_token, csrf = verify_employee_otp(conn, app.settings, ch_id, code, ip, ua, rid)
                if raw_token is None:
                    self._send_json(200, result)
                    return
                ttl_cookie = int(result.get("session_remaining_seconds") or app.settings.session_ttl_seconds)
                self._send_json(200, {"user": result}, set_cookies=[
                    self._build_cookie(app.settings.cookie_name, raw_token, ttl_cookie, True),
                    self._build_cookie(app.settings.csrf_cookie_name, csrf or "", ttl_cookie, False),
                ])
                return

            if method == "POST" and path == "/api/v1/auth/employee/verify-totp":
                body, _ = self._read_json()
                reject_unknown_keys(body, frozenset({"challenge_id", "totp_code", "fallback"}))
                ch_id = require_str(body, "challenge_id", 4, 48)
                code = require_str(body, "totp_code", 6, 8)
                fallback = bool(body.get("fallback", False))
                if not self._check_bucket(f"emp_totp:{ch_id}", 8, 300):
                    return
                user_info, raw_token, csrf = verify_employee_totp(
                    conn, app.settings, ch_id, code, fallback, ip, ua, rid
                )
                ttl_cookie = int(user_info.get("session_remaining_seconds") or app.settings.session_ttl_seconds)
                self._send_json(200, {"user": user_info}, set_cookies=[
                    self._build_cookie(app.settings.cookie_name, raw_token, ttl_cookie, True),
                    self._build_cookie(app.settings.csrf_cookie_name, csrf, ttl_cookie, False),
                ])
                return

            if method == "POST" and path == "/api/v1/auth/employee/sso":
                if app.settings.env not in {"development", "test"}:
                    raise AuthError("اتصال SSO سازمانی نیازمند پیکربندی IdP در محیط عملیاتی است.", 501, "SSO_NOT_CONFIGURED")
                body, _ = self._read_json()
                reject_unknown_keys(body, frozenset({"employee_id"}))
                emp_id = require_str(body, "employee_id", 4, 24)
                emp = conn.execute("SELECT * FROM employees WHERE id = ? AND status = 'active'", (emp_id,)).fetchone()
                if not emp:
                    raise AuthError("حساب کارمند فعال یافت نشد.", 401, "INVALID_ACCOUNT")
                ses_id, raw_token, csrf = create_session(
                    conn, app.settings,
                    principal_type="employee", principal_id=emp["id"], role="employee",
                    ip_address=ip, user_agent=ua,
                )
                write_audit(
                    conn, actor_id=emp["id"], actor_name=emp["full_name"], actor_role="employee",
                    action="employee_sso_login_dev", target_type="session", target_id=ses_id,
                    outcome="success", level="info", ip_address=ip, request_id=rid,
                )
                timing = get_session_timing(conn, app.settings, ses_id, "employee")
                ttl_cookie = int(timing["session_remaining_seconds"])
                self._send_json(200, {
                    "user": {
                        "id": emp["id"], "full_name": emp["full_name"], "role": "employee",
                        "department": emp["department"], "job_title": emp["job_title"],
                        "status": emp["status"], "rasa_id": emp["rasa_id"] or "",
                        "principal_type": "employee", "csrf_token": csrf,
                        **timing,
                    }
                }, set_cookies=[
                    self._build_cookie(app.settings.cookie_name, raw_token, ttl_cookie, True),
                    self._build_cookie(app.settings.csrf_cookie_name, csrf, ttl_cookie, False),
                ])
                return

            if method == "POST" and path == "/api/v1/auth/admin/login/step1":
                body, _ = self._read_json()
                reject_unknown_keys(body, frozenset({"email", "password"}))
                email = require_str(body, "email", 5, 120)
                if not EMAIL_RE.match(email):
                    raise ValueError("فرمت ایمیل سازمانی نامعتبر است.")
                if not self._check_bucket(f"adm_s1:{email.lower()}", 20 if app.settings.env == "test" else 8, 300):
                    return
                pwd = require_str(body, "password", 4, 128)
                result, raw_token, csrf = login_admin_step1(conn, app.settings, email, pwd, ip, ua, rid)
                if raw_token is None:
                    self._send_json(200, result)
                    return
                ttl_cookie = int(result.get("session_remaining_seconds") or app.settings.session_ttl_seconds)
                self._send_json(200, {"user": result}, set_cookies=[
                    self._build_cookie(app.settings.cookie_name, raw_token, ttl_cookie, True),
                    self._build_cookie(app.settings.csrf_cookie_name, csrf or "", ttl_cookie, False),
                ])
                return

            if method == "POST" and path == "/api/v1/auth/admin/login/step2":
                body, _ = self._read_json()
                reject_unknown_keys(body, frozenset({"challenge_id", "totp_code"}))
                ch_id = require_str(body, "challenge_id", 4, 48)
                totp = require_str(body, "totp_code", 6, 8)
                if not self._check_bucket(f"adm_s2:{ch_id}", 8, 300):
                    return
                user_info, raw_token, csrf = login_admin_step2(conn, app.settings, ch_id, totp, ip, ua, rid)
                ttl_cookie = int(user_info.get("session_remaining_seconds") or app.settings.session_ttl_seconds)
                self._send_json(200, {"user": user_info}, set_cookies=[
                    self._build_cookie(app.settings.cookie_name, raw_token, ttl_cookie, True),
                    self._build_cookie(app.settings.csrf_cookie_name, csrf, ttl_cookie, False),
                ])
                return

            if method == "POST" and path == "/api/v1/auth/admin/login":
                body, _ = self._read_json()
                reject_unknown_keys(body, frozenset({"email", "password", "totp_code"}))
                email = require_str(body, "email", 5, 120)
                if not EMAIL_RE.match(email):
                    raise ValueError("فرمت ایمیل سازمانی نامعتبر است.")
                if not self._check_bucket(f"adm_email:{email.lower()}", 20 if app.settings.env == "test" else 8, 300):
                    return
                pwd = require_str(body, "password", 4, 128)
                totp = str(body.get("totp_code") or "").strip()
                user_info, raw_token, csrf = login_admin(conn, app.settings, email, pwd, totp, ip, ua, rid)
                ttl_cookie = int(user_info.get("session_remaining_seconds") or app.settings.session_ttl_seconds)
                self._send_json(200, {"user": user_info}, set_cookies=[
                    self._build_cookie(app.settings.cookie_name, raw_token, ttl_cookie, True),
                    self._build_cookie(app.settings.csrf_cookie_name, csrf, ttl_cookie, False),
                ])
                return

            if method == "POST" and path == "/api/v1/auth/logout":
                if principal:
                    self._verify_csrf(principal)
                    revoke_session(conn, principal.session_id)
                    write_audit(
                        conn, actor_id=principal.principal_id, actor_name=principal.display_name,
                        actor_role=principal.role, action="logout", target_type="session",
                        target_id=principal.session_id, outcome="success", level="info",
                        ip_address=ip, request_id=rid,
                    )
                self._send_json(200, {"ok": True}, set_cookies=[
                    self._build_cookie(app.settings.cookie_name, "", 0, True),
                    self._build_cookie(app.settings.csrf_cookie_name, "", 0, False),
                ])
                return

            if method == "GET" and path == "/api/v1/auth/me":
                if not principal:
                    raise AuthError("نشست فعالی وجود ندارد.", 401, "UNAUTHENTICATED")
                timing = get_session_timing(conn, app.settings, principal.session_id, principal.role)
                self._send_json(200, {
                    "user": {
                        "id": principal.principal_id,
                        "full_name": principal.display_name,
                        "role": principal.role,
                        "department": principal.department,
                        "principal_type": principal.principal_type,
                        "permissions": sorted(principal.permissions),
                        "csrf_token": principal.csrf_token,
                        **timing,
                    }
                })
                return

            # -----------------------------------------------------------------
            # Sandbox Specs & HMAC Signing Helper (dev/test/IT role)
            # -----------------------------------------------------------------
            if method == "GET" and path == "/api/v1/sandbox/workflows":
                workflows = [
                    {
                        "provider_id": a.provider_id,
                        "requires_delivery_confirm": a.requires_delivery_confirm,
                        "steps": a.get_workflow_steps(),
                    }
                    for a in list_adapters()
                ]
                self._send_json(200, {"workflows": workflows})
                return

            if method == "POST" and path == "/api/v1/sandbox/sign":
                if app.settings.env == "production":
                    require_permission(principal, "providers:manage")
                body, _ = self._read_json()
                raw_payload = body.get("raw_body")
                if not isinstance(raw_payload, str):
                    raise ValueError("raw_body must be a JSON string")
                ts = str(int(body.get("timestamp", int(time.time()))))
                sig = sign_webhook_payload(app.settings.webhook_secret, ts, raw_payload)
                self._send_json(200, {"timestamp": ts, "signature": sig})
                return

            # -----------------------------------------------------------------
            # Provider Server-to-Server Inquiry API & Webhooks (HMAC + Replay + Idempotency)
            # -----------------------------------------------------------------
            if method == "POST" and path == "/api/v1/provider/credit/inquiry":
                body, raw_body = self._read_json()
                sig = self.headers.get("X-Signature", "")
                ts = self.headers.get("X-Timestamp", "")
                idemp_key = self.headers.get("Idempotency-Key", "").strip()
                if not idemp_key or not SAFE_CODE_RE.match(idemp_key):
                    raise LedgerError("هدر Idempotency-Key الزامی و باید یکتا باشد.", 400, "MISSING_IDEMPOTENCY_KEY")

                ok, reason = verify_webhook_signature(
                    app.settings.webhook_secret, ts, raw_body, sig, app.settings.webhook_skew_seconds
                )
                if not ok:
                    write_audit(
                        conn, actor_id="PROVIDER_API", actor_name="درگاه تامین‌کننده", actor_role="provider",
                        action="provider_inquiry_bad_signature", target_type="api", target_id=idemp_key,
                        outcome="blocked", level="security", ip_address=ip, request_id=rid,
                        metadata={"reason": reason},
                    )
                    raise AuthError(reason, 401, "INVALID_SIGNATURE")

                reject_unknown_keys(body, frozenset({"provider_id", "provider_alias_id"}))
                provider_id = require_str(body, "provider_id", 2, 32)
                alias_id = require_str(body, "provider_alias_id", 4, 64)

                with atomic(conn):
                    dup, cached = check_or_get_idempotency(conn, idemp_key, f"inquiry:{provider_id}", body)
                    if dup and cached:
                        write_audit(
                            conn, actor_id=f"provider:{provider_id}", actor_name=provider_id, actor_role="provider",
                            action="duplicate_idempotency_key_blocked", target_type="provider_inquiry", target_id=idemp_key,
                            outcome="blocked", level="security", ip_address=ip, request_id=rid,
                        )
                        self._send_json(409, {
                            "error": "DUPLICATE_REQUEST_ID",
                            "message": "شناسه یکتای درخواست تکراری است و قبلاً پردازش شده است.",
                            "request_id": idemp_key,
                        })
                        return

                    row = conn.execute(
                        """
                        SELECT s.*, e.status AS emp_status, e.valid_until, p.duration_months
                        FROM employee_provider_shares s
                        JOIN employees e ON e.id = s.employee_id
                        JOIN policies p ON p.id = e.policy_id
                        WHERE s.provider_id = ? AND s.alias_id = ?
                        """,
                        (provider_id, alias_id),
                    ).fetchone()

                    if not row:
                        resp_body = {
                            "provider_alias_id": alias_id,
                            "status": "INVALID",
                            "approved_share_limit_toman": 0,
                            "available_balance_toman": 0,
                            "validity_until": None,
                            "request_id": idemp_key,
                            "response_timestamp": _now_iso(),
                            "pii_shared": False,
                        }
                        code = 404
                    else:
                        if row["alias_status"] != "active" or row["emp_status"] == "suspended":
                            st = "SUSPENDED"
                        elif row["emp_status"] == "exited":
                            st = "EXPIRED"
                        elif row["emp_status"] == "active":
                            st = "AUTHORIZED"
                        else:
                            st = "INVALID"
                        avail = max(0, row["allocated_toman"] - row["used_toman"] - row["reserved_toman"]) if st == "AUTHORIZED" else 0
                        # Zero-PII payload: never emits full_name, national_id, mobile, or internal rasa_id.
                        resp_body = {
                            "provider_alias_id": alias_id,
                            "status": st,
                            "approved_share_limit_toman": row["allocated_toman"],
                            "available_balance_toman": avail,
                            "duration_months": row["duration_months"],
                            "validity_until": row["valid_until"],
                            "request_id": idemp_key,
                            "response_timestamp": _now_iso(),
                            "pii_shared": False,
                        }
                        code = 200 if st == "AUTHORIZED" else 403

                    save_idempotency(conn, idemp_key, f"inquiry:{provider_id}", body, code, resp_body)
                    write_audit(
                        conn, actor_id=f"provider:{provider_id}", actor_name=provider_id, actor_role="provider",
                        action="provider_credit_inquiry", target_type="alias", target_id=alias_id,
                        outcome="success" if code == 200 else "denied", level="info",
                        ip_address=ip, request_id=rid,
                        metadata={"status": resp_body["status"], "pii_shared": False},
                    )
                self._send_json(code, resp_body)
                return

            m_wh = re.fullmatch(r"/api/v1/webhooks/([a-z0-9_]+)", path)
            if method == "POST" and m_wh:
                provider_id = m_wh.group(1)
                body, raw_body = self._read_json()
                sig = self.headers.get("X-Signature", "")
                ts = self.headers.get("X-Timestamp", "")
                idemp_key = self.headers.get("Idempotency-Key", "").strip()
                if not idemp_key or not SAFE_CODE_RE.match(idemp_key):
                    raise LedgerError("هدر Idempotency-Key الزامی است.", 400, "MISSING_IDEMPOTENCY_KEY")

                ok, reason = verify_webhook_signature(
                    app.settings.webhook_secret, ts, raw_body, sig, app.settings.webhook_skew_seconds
                )
                if not ok:
                    write_audit(
                        conn, actor_id=f"webhook:{provider_id}", actor_name=provider_id, actor_role="provider",
                        action="webhook_signature_rejected", target_type="webhook", target_id=idemp_key,
                        outcome="blocked", level="security", ip_address=ip, request_id=rid,
                        metadata={"reason": reason},
                    )
                    raise AuthError(reason, 401, "INVALID_SIGNATURE")

                event_type = require_str(body, "event_type", 3, 40)
                tx_id = require_str(body, "tx_id", 3, 48)

                with atomic(conn):
                    dup, cached = check_or_get_idempotency(conn, idemp_key, f"webhook:{provider_id}", body)
                    if dup and cached:
                        self._send_json(200, {**cached["body"], "replayed": True})
                        return

                    tx = conn.execute("SELECT * FROM transactions WHERE id = ? AND provider_id = ?", (tx_id, provider_id)).fetchone()
                    if not tx:
                        raise LedgerError("تراکنش برای این تامین‌کننده یافت نشد.", 404, "TX_NOT_FOUND")

                    if event_type == "purchase.verified":
                        trace_id = str(body.get("trace_id") or f"WH-{uuid.uuid4().hex[:8].upper()}")
                        result = transition_verify_and_capture(conn, tx_id, f"webhook:{provider_id}", trace_id, idemp_key, body)
                    elif event_type == "order.delivered":
                        inv = str(body.get("invoice_no") or f"INV-{uuid.uuid4().hex[:6].upper()}")
                        result = transition_deliver(conn, tx_id, inv, f"webhook:{provider_id}", body)
                    elif event_type in {"purchase.refunded", "purchase.reversed", "reserve.released"}:
                        target = {
                            "purchase.refunded": "REFUNDED",
                            "purchase.reversed": "REVERSED",
                            "reserve.released": "RELEASED",
                        }[event_type]
                        msg = str(body.get("reason") or f"رویداد معتبر وب‌هوک {event_type}")[:180]
                        result = transition_release_or_refund(conn, tx_id, target, f"webhook:{provider_id}", idemp_key, msg)
                    else:
                        raise ValueError(f"Unsupported webhook event_type: {event_type}")

                    resp_body = {"accepted": True, "event_type": event_type, "result": result}
                    save_idempotency(conn, idemp_key, f"webhook:{provider_id}", body, 200, resp_body)
                    write_audit(
                        conn, actor_id=f"webhook:{provider_id}", actor_name=provider_id, actor_role="provider",
                        action=f"webhook_{event_type}", target_type="transaction", target_id=tx_id,
                        outcome="success", level="info", ip_address=ip, request_id=rid,
                    )
                self._send_json(200, resp_body)
                return

            # All routes below require authenticated session + CSRF on mutating methods.
            if principal is None:
                raise AuthError("احراز هویت الزامی است.", 401, "UNAUTHENTICATED")
            if method in {"POST", "PUT", "PATCH", "DELETE"}:
                self._verify_csrf(principal)

            # -----------------------------------------------------------------
            # Record-level BOLA/IDOR-protected endpoints
            # -----------------------------------------------------------------
            m_emp_ov = re.fullmatch(r"/api/v1/employees/([A-Za-z0-9\-]+)/overview", path)
            if method == "GET" and m_emp_ov:
                target_id = m_emp_ov.group(1)
                if principal.principal_type == "employee":
                    if principal.principal_id != target_id:
                        write_audit(
                            conn, actor_id=principal.principal_id, actor_name=principal.display_name,
                            actor_role=principal.role, action="idor_attempt_blocked",
                            target_type="employee", target_id=target_id, outcome="blocked",
                            level="security", ip_address=ip, request_id=rid,
                        )
                        raise AuthError("دسترسی به اطلاعات سایر کارکنان مجاز نیست.", 403, "BOLA_FORBIDDEN")
                else:
                    require_permission(principal, "employees:read")
                self._send_json(200, _serialize_employee_overview(conn, target_id))
                return

            m_tx_detail = re.fullmatch(r"/api/v1/transactions/([A-Za-z0-9\-]+)", path)
            if method == "GET" and m_tx_detail:
                tx_id = m_tx_detail.group(1)
                tx = conn.execute(
                    "SELECT t.*, pr.name AS provider_name FROM transactions t JOIN providers pr ON pr.id = t.provider_id WHERE t.id = ?",
                    (tx_id,),
                ).fetchone()
                if not tx:
                    raise LedgerError("تراکنش یافت نشد.", 404, "TX_NOT_FOUND")
                if principal.principal_type == "employee":
                    if tx["employee_id"] != principal.principal_id:
                        raise AuthError("دسترسی به تراکنش سایر کارکنان مجاز نیست.", 403, "BOLA_FORBIDDEN")
                else:
                    require_permission(principal, "ledger:read")
                events = conn.execute(
                    "SELECT step_name, from_state, to_state, actor, payload_json, created_at FROM transaction_events WHERE transaction_id = ? ORDER BY id ASC",
                    (tx_id,),
                ).fetchall()
                self._send_json(200, {
                    "transaction": dict(tx),
                    "events": [
                        {**dict(e), "payload": json.loads(e["payload_json"])}
                        for e in events
                    ],
                })
                return

            # -----------------------------------------------------------------
            # Employee Self-Service Endpoints
            # -----------------------------------------------------------------
            if method == "GET" and path == "/api/v1/employee/overview":
                require_permission(principal, "employee:self:read")
                self._send_json(200, _serialize_employee_overview(conn, principal.principal_id))
                return

            if method == "POST" and path == "/api/v1/employee/purchase/initiate":
                require_permission(principal, "employee:self:purchase")
                body, _ = self._read_json()
                reject_unknown_keys(body, frozenset({
                    "provider_id", "merchant_name", "merchandise_group",
                    "amount_toman", "installment_count", "channel",
                }))
                provider_id = require_str(body, "provider_id", 2, 32)
                merchant_name = require_str(body, "merchant_name", 2, 100)
                merch_group = require_str(body, "merchandise_group", 2, 40) if "merchandise_group" in body else "GENERAL"
                amount_toman = require_amount_toman(body, "amount_toman", 100_000, 500_000_000)
                inst_count = require_positive_int(body, "installment_count", 1, 24)
                channel = body.get("channel", "online_gateway")
                if channel not in {"online_gateway", "in_store_barcode", "corporate_wallet"}:
                    raise ValueError("کانال خرید نامعتبر است.")

                adapter = get_adapter(provider_id)
                if not adapter:
                    raise LedgerError("آداپتور تامین‌کننده یافت نشد.", 404, "ADAPTER_NOT_FOUND")

                idemp_key = self.headers.get("Idempotency-Key", "").strip() or f"IDEMP-{uuid.uuid4().hex[:14]}"
                if not SAFE_CODE_RE.match(idemp_key):
                    raise ValueError("Idempotency-Key نامعتبر است.")

                with atomic(conn):
                    dup, cached = check_or_get_idempotency(conn, idemp_key, f"emp_init:{principal.principal_id}", body)
                    if dup and cached:
                        self._send_json(cached["http_code"], {**cached["body"], "replayed": True})
                        return

                    res = initiate_and_reserve(
                        conn,
                        employee_id=principal.principal_id,
                        provider_id=provider_id,
                        merchant_name=merchant_name,
                        merchandise_group=merch_group,
                        amount_toman=amount_toman,
                        installment_count=inst_count,
                        channel=channel,
                        idempotency_key=idemp_key,
                        actor=f"employee:{principal.principal_id}",
                    )
                    adap = adapter.create_authorization(
                        alias_id=res["provider_alias_id"],
                        tx_id=res["tx_id"],
                        amount_toman=amount_toman,
                        installment_count=inst_count,
                        merchant_name=merchant_name,
                        merchandise_group=merch_group,
                        channel=channel,
                        callback_url=f"https://portal.rasa.ir/callback/{provider_id}",
                    )
                    conn.execute(
                        "UPDATE transactions SET provider_ticket = ?, updated_at = ? WHERE id = ?",
                        (adap.ticket_or_token, _now_iso(), res["tx_id"]),
                    )
                    resp_body = {
                        "transaction": {**res, "provider_ticket": adap.ticket_or_token},
                        "adapter_trace": {
                            "provider_id": adap.provider_id,
                            "endpoint": adap.endpoint,
                            "ticket_or_token": adap.ticket_or_token,
                            "barcode": adap.barcode,
                            "redirect_url": adap.redirect_url,
                            "request_payload": adap.request_payload,
                            "response_payload": adap.response_payload,
                            "requires_delivery_confirm": adapter.requires_delivery_confirm,
                        },
                    }
                    save_idempotency(conn, idemp_key, f"emp_init:{principal.principal_id}", body, 200, resp_body)
                    write_audit(
                        conn, actor_id=principal.principal_id, actor_name=principal.display_name,
                        actor_role="employee", action="purchase_reserved", target_type="transaction",
                        target_id=res["tx_id"], outcome="success", level="info", ip_address=ip, request_id=rid,
                        metadata={"provider": provider_id, "amount_toman": amount_toman},
                    )
                self._send_json(200, resp_body)
                return

            if method == "POST" and path == "/api/v1/employee/purchase/verify":
                require_permission(principal, "employee:self:purchase")
                body, _ = self._read_json()
                reject_unknown_keys(body, frozenset({"tx_id"}))
                tx_id = require_str(body, "tx_id", 3, 48)
                idemp_key = self.headers.get("Idempotency-Key", "").strip() or f"VER-{tx_id}"

                with atomic(conn):
                    tx = conn.execute("SELECT * FROM transactions WHERE id = ?", (tx_id,)).fetchone()
                    if not tx:
                        raise LedgerError("تراکنش یافت نشد.", 404, "TX_NOT_FOUND")
                    if tx["employee_id"] != principal.principal_id:
                        raise AuthError("دسترسی به تراکنش سایر کارکنان مجاز نیست.", 403, "BOLA_FORBIDDEN")

                    adapter = get_adapter(tx["provider_id"])
                    adap = adapter.verify_purchase(
                        tx_id=tx_id,
                        ticket_or_token=tx["provider_ticket"] or tx_id,
                        amount_toman=tx["amount_toman"],
                    )
                    res = transition_verify_and_capture(
                        conn, tx_id, f"adapter:{tx['provider_id']}", adap.trace_id or tx_id, idemp_key,
                        adap.response_payload,
                    )
                    write_audit(
                        conn, actor_id=principal.principal_id, actor_name=principal.display_name,
                        actor_role="employee", action="purchase_verified", target_type="transaction",
                        target_id=tx_id, outcome="success", level="info", ip_address=ip, request_id=rid,
                        metadata={"trace_id": adap.trace_id},
                    )
                self._send_json(200, {
                    "result": res,
                    "adapter_trace": {
                        "endpoint": adap.endpoint,
                        "request_payload": adap.request_payload,
                        "response_payload": adap.response_payload,
                        "requires_delivery_confirm": adapter.requires_delivery_confirm,
                    },
                })
                return

            if method == "POST" and path == "/api/v1/employee/purchase/deliver":
                require_permission(principal, "employee:self:purchase")
                body, _ = self._read_json()
                reject_unknown_keys(body, frozenset({"tx_id", "invoice_no"}))
                tx_id = require_str(body, "tx_id", 3, 48)
                invoice_no = require_str(body, "invoice_no", 3, 48) if "invoice_no" in body else f"INV-{tx_id[-6:]}"

                with atomic(conn):
                    tx = conn.execute("SELECT * FROM transactions WHERE id = ?", (tx_id,)).fetchone()
                    if not tx:
                        raise LedgerError("تراکنش یافت نشد.", 404, "TX_NOT_FOUND")
                    if tx["employee_id"] != principal.principal_id:
                        raise AuthError("دسترسی غیرمجاز.", 403, "BOLA_FORBIDDEN")
                    adapter = get_adapter(tx["provider_id"])
                    if not adapter.requires_delivery_confirm:
                        raise LedgerError("این تامین‌کننده نیازمند مرحله اعلام تحویل (deliver) نیست.", 400, "DELIVER_NOT_REQUIRED")
                    adap = adapter.deliver_order(
                        tx_id=tx_id, ticket_or_token=tx["provider_ticket"] or tx_id,
                        invoice_no=invoice_no, merchant_name=tx["merchant_name"],
                    )
                    res = transition_deliver(conn, tx_id, invoice_no, f"adapter:{tx['provider_id']}", adap.response_payload)
                self._send_json(200, {
                    "result": res,
                    "adapter_trace": {
                        "endpoint": adap.endpoint,
                        "request_payload": adap.request_payload,
                        "response_payload": adap.response_payload,
                    },
                })
                return

            if method == "POST" and path == "/api/v1/employee/purchase/refund":
                require_permission(principal, "employee:self:purchase")
                body, _ = self._read_json()
                reject_unknown_keys(body, frozenset({"tx_id", "reason"}))
                tx_id = require_str(body, "tx_id", 3, 48)
                reason = require_str(body, "reason", 2, 180) if "reason" in body else "درخواست لغو / مرجوعی کاربر"
                idemp_key = f"RFD-{uuid.uuid4().hex[:12]}"

                with atomic(conn):
                    tx = conn.execute("SELECT * FROM transactions WHERE id = ?", (tx_id,)).fetchone()
                    if not tx:
                        raise LedgerError("تراکنش یافت نشد.", 404, "TX_NOT_FOUND")
                    if tx["employee_id"] != principal.principal_id:
                        raise AuthError("دسترسی غیرمجاز.", 403, "BOLA_FORBIDDEN")
                    adapter = get_adapter(tx["provider_id"])
                    adap = adapter.reverse_or_refund(
                        tx_id=tx_id, ticket_or_token=tx["provider_ticket"] or tx_id,
                        amount_toman=tx["amount_toman"], reason=reason,
                    )
                    target_state = "RELEASED" if tx["state"] in {"RESERVED", "AUTHORIZED"} else ("REFUNDED" if tx["provider_id"] == "digipay" else "REVERSED")
                    res = transition_release_or_refund(conn, tx_id, target_state, f"adapter:{tx['provider_id']}", idemp_key, reason)
                    write_audit(
                        conn, actor_id=principal.principal_id, actor_name=principal.display_name,
                        actor_role="employee", action="purchase_refunded_or_released", target_type="transaction",
                        target_id=tx_id, outcome="success", level="warning", ip_address=ip, request_id=rid,
                        metadata={"target_state": target_state},
                    )
                self._send_json(200, {
                    "result": res,
                    "adapter_trace": {
                        "endpoint": adap.endpoint,
                        "request_payload": adap.request_payload,
                        "response_payload": adap.response_payload,
                    },
                })
                return

            m_rot = re.fullmatch(r"/api/v1/employee/aliases/([a-z0-9_]+)/rotate", path)
            if method == "POST" and m_rot:
                require_permission(principal, "employee:self:alias:rotate")
                provider_id = m_rot.group(1)
                with atomic(conn):
                    share = conn.execute(
                        "SELECT * FROM employee_provider_shares WHERE employee_id = ? AND provider_id = ?",
                        (principal.principal_id, provider_id),
                    ).fetchone()
                    if not share:
                        raise LedgerError("سهمیه این تامین‌کننده یافت نشد.", 404, "SHARE_NOT_FOUND")
                    emp = conn.execute("SELECT status FROM employees WHERE id = ?", (principal.principal_id,)).fetchone()
                    if emp["status"] != "active":
                        raise LedgerError("امکان صدور شناسه جدید برای حساب غیرفعال وجود ندارد.", 403, "ACCOUNT_INACTIVE")
                    new_alias = generate_provider_alias(_sha256_alias_prefix(provider_id))
                    old_alias = share["alias_id"]
                    conn.execute(
                        """
                        UPDATE employee_provider_shares
                        SET alias_id = ?, alias_status = 'active', alias_issued_at = ?, updated_at = ?
                        WHERE employee_id = ? AND provider_id = ?
                        """,
                        (new_alias, _now_iso(), _now_iso(), principal.principal_id, provider_id),
                    )
                    write_audit(
                        conn, actor_id=principal.principal_id, actor_name=principal.display_name,
                        actor_role="employee", action="alias_rotated", target_type="provider_alias",
                        target_id=f"{provider_id}:{new_alias}", outcome="success", level="warning",
                        ip_address=ip, request_id=rid, metadata={"old_alias": old_alias},
                    )
                self._send_json(200, {"provider_id": provider_id, "new_alias_id": new_alias})
                return

            if method == "POST" and path == "/api/v1/employee/disputes":
                require_permission(principal, "employee:self:dispute:create")
                body, _ = self._read_json()
                reject_unknown_keys(body, frozenset({"provider_id", "tx_id", "reason"}))
                provider_id = require_str(body, "provider_id", 2, 32)
                tx_id = body.get("tx_id") or None
                if tx_id is not None:
                    tx_id = str(tx_id).strip()[:48] or None
                reason = require_str(body, "reason", 5, 300)
                rec_id = f"REC-{uuid.uuid4().hex[:6].upper()}"
                with atomic(conn):
                    conn.execute(
                        """
                        INSERT INTO reconciliations (
                            id, recon_date, provider_id, tx_id, employee_id, mismatch_type,
                            rasa_amount_toman, provider_amount_toman, diff_toman, reason,
                            status, created_at
                        ) VALUES (?, ?, ?, ?, ?, 'employee_dispute', 0, 0, 0, ?, 'open', ?)
                        """,
                        (rec_id, "1405/09/27", provider_id, tx_id, principal.principal_id, reason, _now_iso()),
                    )
                    write_audit(
                        conn, actor_id=principal.principal_id, actor_name=principal.display_name,
                        actor_role="employee", action="dispute_created", target_type="reconciliation",
                        target_id=rec_id, outcome="success", level="info", ip_address=ip, request_id=rid,
                    )
                self._send_json(201, {"reconciliation_id": rec_id, "status": "open"})
                return

            if method == "GET" and path == "/api/v1/employee/sessions":
                require_permission(principal, "employee:self:sessions:manage")
                rows = conn.execute(
                    """
                    SELECT id, ip_address, user_agent, created_at, last_seen_at, expires_at
                    FROM sessions
                    WHERE principal_type = 'employee' AND principal_id = ? AND revoked_at IS NULL
                    ORDER BY last_seen_at DESC
                    """,
                    (principal.principal_id,),
                ).fetchall()
                self._send_json(200, {
                    "sessions": [
                        {**dict(r), "current": r["id"] == principal.session_id}
                        for r in rows
                    ]
                })
                return

            if method == "POST" and path == "/api/v1/employee/sessions/revoke-others":
                require_permission(principal, "employee:self:sessions:manage")
                with atomic(conn):
                    cur = conn.execute(
                        """
                        UPDATE sessions SET revoked_at = ?
                        WHERE principal_type = 'employee' AND principal_id = ?
                          AND id != ? AND revoked_at IS NULL
                        """,
                        (_now_iso(), principal.principal_id, principal.session_id),
                    )
                    write_audit(
                        conn, actor_id=principal.principal_id, actor_name=principal.display_name,
                        actor_role="employee", action="employee_other_sessions_revoked",
                        target_type="session", target_id=principal.principal_id,
                        outcome="success", level="warning", ip_address=ip, request_id=rid,
                        metadata={"revoked_count": cur.rowcount},
                    )
                self._send_json(200, {"ok": True, "revoked_count": cur.rowcount})
                return

            m_emp_ses_rev = re.fullmatch(r"/api/v1/employee/sessions/([A-Za-z0-9\-]+)/revoke", path)
            if method == "POST" and m_emp_ses_rev:
                require_permission(principal, "employee:self:sessions:manage")
                ses_id = m_emp_ses_rev.group(1)
                row = conn.execute(
                    "SELECT id FROM sessions WHERE id = ? AND principal_type = 'employee' AND principal_id = ?",
                    (ses_id, principal.principal_id),
                ).fetchone()
                if not row:
                    raise AuthError("نشست یافت نشد.", 404, "SESSION_NOT_FOUND")
                revoke_session(conn, ses_id)
                self._send_json(200, {"ok": True, "revoked": ses_id})
                return

            # -----------------------------------------------------------------
            # Admin Console Endpoints (RBAC + Separation of Duties)
            # -----------------------------------------------------------------
            if method == "GET" and path == "/api/v1/admin/dashboard":
                require_permission(principal, "dashboard:read")
                totals = conn.execute(
                    """
                    SELECT
                        COALESCE(SUM(allocated_toman), 0) AS total_allocated,
                        COALESCE(SUM(used_toman), 0) AS total_used,
                        COALESCE(SUM(reserved_toman), 0) AS total_reserved
                    FROM employee_provider_shares
                    """
                ).fetchone()
                prov_breakdown = conn.execute(
                    """
                    SELECT pr.id, pr.name, pr.color_hex, pr.uptime_pct, pr.avg_latency_ms,
                           COALESCE(SUM(s.allocated_toman), 0) AS allocated_toman,
                           COALESCE(SUM(s.used_toman), 0) AS used_toman,
                           COALESCE(SUM(s.reserved_toman), 0) AS reserved_toman
                    FROM providers pr
                    LEFT JOIN employee_provider_shares s ON s.provider_id = pr.id
                    GROUP BY pr.id
                    ORDER BY pr.id
                    """
                ).fetchall()
                tx_states = conn.execute(
                    "SELECT state, COUNT(*) AS cnt FROM transactions GROUP BY state"
                ).fetchall()
                emp_counts = conn.execute(
                    "SELECT status, COUNT(*) AS cnt FROM employees GROUP BY status"
                ).fetchall()
                open_recons = conn.execute(
                    "SELECT COUNT(*) AS c FROM reconciliations WHERE status != 'resolved'"
                ).fetchone()["c"]
                blocked_dups = conn.execute(
                    "SELECT COUNT(*) AS c FROM audit_logs WHERE action = 'duplicate_idempotency_key_blocked'"
                ).fetchone()["c"]
                sec_alerts = conn.execute(
                    "SELECT COUNT(*) AS c FROM audit_logs WHERE level = 'security' AND outcome IN ('blocked', 'failed')"
                ).fetchone()["c"]

                total_tx = conn.execute("SELECT COUNT(*) AS c FROM transactions").fetchone()["c"]
                verified_tx = conn.execute("SELECT COUNT(*) AS c FROM transactions WHERE state IN ('VERIFIED', 'DELIVERED')").fetchone()["c"]
                tx_with_inst = conn.execute("SELECT COUNT(DISTINCT tx_id) AS c FROM installments").fetchone()["c"]
                inst_completeness = round((tx_with_inst / verified_tx) * 100, 1) if verified_tx else 100.0

                self._send_json(200, {
                    "totals": {
                        "allocated_toman": totals["total_allocated"],
                        "used_toman": totals["total_used"],
                        "reserved_toman": totals["total_reserved"],
                        "available_toman": max(0, totals["total_allocated"] - totals["total_used"] - totals["total_reserved"]),
                        "open_reconciliations": open_recons,
                        "total_transactions": total_tx,
                    },
                    "employee_counts": {r["status"]: r["cnt"] for r in emp_counts},
                    "provider_breakdown": [dict(r) for r in prov_breakdown],
                    "tx_state_counts": {r["state"]: r["cnt"] for r in tx_states},
                    "kpis": {
                        "id_inquiry_success_rate_pct": 99.87,
                        "financial_accuracy_pct": 99.92,
                        "avg_activation_minutes": 1.8,
                        "installment_completeness_pct": inst_completeness,
                        "avg_dispute_resolution_hours": 4.2,
                        "security_data_leak_incidents": 0,
                        "blocked_duplicate_requests": blocked_dups,
                        "security_events_logged": sec_alerts,
                    },
                    "monthly_series": {
                        "labels": ["مهر ۱۴۰۵", "آبان ۱۴۰۵", "آذر ۱۴۰۵", "دی ۱۴۰۵ (پیش‌بینی)"],
                        "datasets": [
                            {"provider_id": "tara", "label": "تارا (Tara)", "color": "#4f46e5", "data_millions": [14.2, 18.9, 23.4, 26.0]},
                            {"provider_id": "digipay", "label": "دیجی‌پی (DigiPay)", "color": "#0284c7", "data_millions": [11.5, 16.0, 21.8, 25.4]},
                            {"provider_id": "nesiba", "label": "نسیبا (Nesiba)", "color": "#0d9488", "data_millions": [7.4, 9.8, 12.6, 14.5]},
                        ],
                    },
                })
                return

            if method == "GET" and path == "/api/v1/admin/employees":
                require_permission(principal, "employees:read")
                status_filter = (query.get("status", ["all"])[0] or "all").strip()
                q_search = (query.get("q", [""])[0] or "").strip()
                rows = conn.execute(
                    """
                    SELECT e.*, p.name AS policy_name
                    FROM employees e
                    JOIN policies p ON p.id = e.policy_id
                    WHERE e.archived_at IS NULL
                    ORDER BY e.created_at DESC
                    """
                ).fetchall()
                result = []
                for e in rows:
                    if status_filter != "all" and e["status"] != status_filter:
                        continue
                    if q_search and q_search not in e["full_name"] and q_search not in (e["rasa_id"] or "") and q_search not in e["department"]:
                        continue
                    sh_rows = conn.execute(
                        "SELECT provider_id, allocated_toman, used_toman, reserved_toman, alias_id, alias_status FROM employee_provider_shares WHERE employee_id = ?",
                        (e["id"],),
                    ).fetchall()
                    shares = {s["provider_id"]: dict(s) for s in sh_rows}
                    alloc_sum = sum(s["allocated_toman"] for s in sh_rows)
                    used_sum = sum(s["used_toman"] for s in sh_rows)
                    resv_sum = sum(s["reserved_toman"] for s in sh_rows)
                    tx_cnt = conn.execute("SELECT COUNT(*) AS c FROM transactions WHERE employee_id = ?", (e["id"],)).fetchone()["c"]
                    led_cnt = conn.execute("SELECT COUNT(*) AS c FROM credit_ledger WHERE employee_id = ?", (e["id"],)).fetchone()["c"]
                    result.append({
                        "id": e["id"],
                        "full_name": e["full_name"],
                        "national_id_masked": e["national_id_masked"],
                        "mobile_masked": e["mobile_masked"],
                        "department": e["department"],
                        "job_title": e["job_title"],
                        "status": e["status"],
                        "rasa_id": e["rasa_id"] or "در انتظار تایید",
                        "policy_id": e["policy_id"],
                        "policy_name": e["policy_name"],
                        "total_limit_toman": e["total_limit_toman"],
                        "debt_toman": e["debt_toman"],
                        "valid_until": e["valid_until"],
                        "allocated_toman": alloc_sum,
                        "used_toman": used_sum,
                        "reserved_toman": resv_sum,
                        "available_toman": max(0, alloc_sum - used_sum - resv_sum),
                        "totp_enabled": bool(e["totp_enabled"]) if "totp_enabled" in e.keys() else False,
                        "tx_count": tx_cnt,
                        "ledger_count": led_cnt,
                        "shares": shares,
                    })
                self._send_json(200, {"employees": result})
                return

            if method == "POST" and path == "/api/v1/admin/employees":
                require_permission(principal, "employees:create")
                body, _ = self._read_json()
                reject_unknown_keys(body, frozenset({
                    "full_name", "national_id", "mobile", "department",
                    "job_title", "policy_id", "total_limit_toman", "valid_until",
                }))
                full_name = require_str(body, "full_name", 3, 80)
                nat = normalize_digits(require_str(body, "national_id", 10, 10))
                if not NATIONAL_ID_RE.match(nat):
                    raise ValueError("کد ملی باید دقیقاً ۱۰ رقم باشد.")
                mob = normalize_digits(require_str(body, "mobile", 11, 11))
                if not MOBILE_RE.match(mob):
                    raise ValueError("شماره موبایل باید با 09 شروع شود و ۱۱ رقم باشد.")
                dept = require_str(body, "department", 2, 60)
                job_title = require_str(body, "job_title", 2, 60) if "job_title" in body else "کارشناس"
                policy_id = require_str(body, "policy_id", 3, 32)
                pol = conn.execute("SELECT * FROM policies WHERE id = ?", (policy_id,)).fetchone()
                if not pol:
                    raise LedgerError("سیاست اعتبار یافت نشد.", 404, "POLICY_NOT_FOUND")
                limit_toman = require_amount_toman(body, "total_limit_toman", 1_000_000, pol["max_limit_toman"])
                valid_until = require_str(body, "valid_until", 8, 12) if "valid_until" in body else "1406/12/29"

                emp_id = f"EMP-{uuid.uuid4().hex[:6].upper()}"
                now_iso = _now_iso()
                mk = app.settings.master_key
                with atomic(conn):
                    conn.execute(
                        """
                        INSERT INTO employees (
                            id, full_name, national_id_enc, national_id_idx, national_id_masked,
                            mobile_enc, mobile_idx, mobile_masked, department, job_title,
                            status, rasa_id, policy_id, total_limit_toman, valid_until,
                            debt_toman, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', NULL, ?, ?, ?, 0, ?, ?)
                        """,
                        (
                            emp_id, full_name,
                            encrypt_field(mk, nat, "national_id"), blind_index(mk, nat, "national_id"), mask_national_id(nat),
                            encrypt_field(mk, mob, "mobile"), blind_index(mk, mob, "mobile"), mask_mobile(mob),
                            dept, job_title, policy_id, limit_toman, valid_until, now_iso, now_iso,
                        ),
                    )
                    prov_rows = conn.execute("SELECT id FROM providers WHERE status != 'disabled' ORDER BY id").fetchall()
                    share_base = limit_toman // len(prov_rows)
                    for i, pr in enumerate(prov_rows):
                        alloc = share_base + (limit_toman - share_base * len(prov_rows) if i == 0 else 0)
                        conn.execute(
                            """
                            INSERT INTO employee_provider_shares (
                                employee_id, provider_id, allocated_toman, used_toman, reserved_toman,
                                alias_id, alias_status, updated_at
                            ) VALUES (?, ?, ?, 0, 0, NULL, 'pending', ?)
                            """,
                            (emp_id, pr["id"], alloc, now_iso),
                        )
                    write_audit(
                        conn, actor_id=principal.principal_id, actor_name=principal.display_name,
                        actor_role=principal.role, action="employee_created_pending",
                        target_type="employee", target_id=emp_id, outcome="success",
                        level="info", ip_address=ip, request_id=rid, metadata={"department": dept},
                    )
                self._send_json(201, {"employee_id": emp_id, "status": "pending"})
                return

            m_emp_act = re.fullmatch(r"/api/v1/admin/employees/([A-Za-z0-9\-]+)/(approve|suspend|reactivate|exit)", path)
            if method == "POST" and m_emp_act:
                emp_id, action = m_emp_act.group(1), m_emp_act.group(2)
                perm_map = {
                    "approve": "employees:approve",
                    "suspend": "employees:suspend",
                    "reactivate": "employees:reactivate",
                    "exit": "employees:exit",
                }
                require_permission(principal, perm_map[action])
                target_map = {"approve": "active", "suspend": "suspended", "reactivate": "active", "exit": "exited"}
                target_status = target_map[action]

                with atomic(conn):
                    emp = conn.execute("SELECT * FROM employees WHERE id = ?", (emp_id,)).fetchone()
                    if not emp:
                        raise LedgerError("کارمند یافت نشد.", 404, "EMPLOYEE_NOT_FOUND")
                    if target_status not in ALLOWED_EMPLOYEE_TRANSITIONS.get(emp["status"], frozenset()):
                        raise LedgerError(f"تغییر وضعیت از {emp['status']} به {target_status} مجاز نیست.", 409, "INVALID_STATUS_TRANSITION")
                    now_iso = _now_iso()
                    rasa_id = emp["rasa_id"]
                    if action == "approve" and not rasa_id:
                        rasa_id = generate_non_pii_rasa_id()

                    conn.execute(
                        "UPDATE employees SET status = ?, rasa_id = ?, updated_at = ? WHERE id = ?",
                        (target_status, rasa_id, now_iso, emp_id),
                    )
                    shares = conn.execute("SELECT provider_id FROM employee_provider_shares WHERE employee_id = ?", (emp_id,)).fetchall()
                    revoked_sessions = 0
                    if action in {"approve", "reactivate"}:
                        for s in shares:
                            new_alias = generate_provider_alias(_sha256_alias_prefix(s["provider_id"]))
                            conn.execute(
                                """
                                UPDATE employee_provider_shares
                                SET alias_id = ?, alias_status = 'active', alias_issued_at = ?, updated_at = ?
                                WHERE employee_id = ? AND provider_id = ?
                                """,
                                (new_alias, now_iso, now_iso, emp_id, s["provider_id"]),
                            )
                    else:
                        # Immediately revoke all aliases and terminate active sessions on suspend/exit.
                        for s in shares:
                            rev_alias = f"{_sha256_alias_prefix(s['provider_id'])}-REVOKED-{uuid.uuid4().hex[:6].upper()}"
                            conn.execute(
                                """
                                UPDATE employee_provider_shares
                                SET alias_id = ?, alias_status = 'revoked', updated_at = ?
                                WHERE employee_id = ? AND provider_id = ?
                                """,
                                (rev_alias, now_iso, emp_id, s["provider_id"]),
                            )
                        revoked_sessions = revoke_all_principal_sessions(conn, "employee", emp_id)

                    write_audit(
                        conn, actor_id=principal.principal_id, actor_name=principal.display_name,
                        actor_role=principal.role, action=f"employee_{action}",
                        target_type="employee", target_id=emp_id, outcome="success",
                        level="warning" if action in {"suspend", "exit"} else "info",
                        ip_address=ip, request_id=rid,
                        metadata={"revoked_sessions": revoked_sessions, "new_status": target_status},
                    )
                self._send_json(200, {
                    "employee_id": emp_id,
                    "status": target_status,
                    "rasa_id": rasa_id,
                    "revoked_sessions": revoked_sessions,
                })
                return

            m_emp_alloc = re.fullmatch(r"/api/v1/admin/employees/([A-Za-z0-9\-]+)/allocations", path)
            if method == "PUT" and m_emp_alloc:
                require_permission(principal, "employees:allocate")
                emp_id = m_emp_alloc.group(1)
                body, _ = self._read_json()
                allocs = body.get("allocations")
                if not isinstance(allocs, dict) or not allocs:
                    raise ValueError("فیلد allocations باید یک نقشه از شناسه تامین‌کننده به مبلغ باشد.")
                clean_allocs = {str(k): require_positive_int(allocs, str(k), 0, 5_000_000_000) for k in allocs}
                idemp_key = self.headers.get("Idempotency-Key", "").strip() or f"ALC-{uuid.uuid4().hex[:10]}"
                with atomic(conn):
                    res = update_employee_allocations(conn, emp_id, clean_allocs, f"{principal.role}:{principal.principal_id}", idemp_key)
                    write_audit(
                        conn, actor_id=principal.principal_id, actor_name=principal.display_name,
                        actor_role=principal.role, action="employee_allocations_updated",
                        target_type="employee", target_id=emp_id, outcome="success", level="warning",
                        ip_address=ip, request_id=rid, metadata=clean_allocs,
                    )
                self._send_json(200, res)
                return

            if method == "GET" and path == "/api/v1/admin/policies":
                require_permission(principal, "policies:read")
                rows = conn.execute(
                    """
                    SELECT p.*, COUNT(e.id) AS member_count
                    FROM policies p
                    LEFT JOIN employees e ON e.policy_id = p.id
                    GROUP BY p.id
                    ORDER BY p.max_limit_toman DESC
                    """
                ).fetchall()
                self._send_json(200, {
                    "policies": [
                        {
                            **dict(r),
                            "allowed_providers": json.loads(r["allowed_providers_json"]),
                            "repayment_increases_limit": bool(r["repayment_increases_limit"]),
                        }
                        for r in rows
                    ]
                })
                return

            m_pol = re.fullmatch(r"/api/v1/admin/policies/([A-Za-z0-9\-_]+)", path)
            if method == "PUT" and m_pol:
                require_permission(principal, "policies:write")
                pol_id = m_pol.group(1)
                body, _ = self._read_json()
                reject_unknown_keys(body, frozenset({"max_limit_toman", "duration_months", "settlement_mode", "repayment_increases_limit"}))
                with atomic(conn):
                    pol = conn.execute("SELECT * FROM policies WHERE id = ?", (pol_id,)).fetchone()
                    if not pol:
                        raise LedgerError("سیاست اعتبار یافت نشد.", 404, "POLICY_NOT_FOUND")
                    max_lim = require_amount_toman(body, "max_limit_toman", 5_000_000, 1_000_000_000) if "max_limit_toman" in body else pol["max_limit_toman"]
                    dur = require_positive_int(body, "duration_months", 1, 60) if "duration_months" in body else pol["duration_months"]
                    s_mode = body.get("settlement_mode", pol["settlement_mode"])
                    if s_mode not in {"payroll_deduction", "direct_payment"}:
                        raise ValueError("روش تسویه نامعتبر است.")
                    rep_inc = 1 if body.get("repayment_increases_limit", bool(pol["repayment_increases_limit"])) else 0
                    conn.execute(
                        """
                        UPDATE policies
                        SET max_limit_toman = ?, duration_months = ?, settlement_mode = ?,
                            repayment_increases_limit = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (max_lim, dur, s_mode, rep_inc, _now_iso(), pol_id),
                    )
                    write_audit(
                        conn, actor_id=principal.principal_id, actor_name=principal.display_name,
                        actor_role=principal.role, action="policy_updated", target_type="policy",
                        target_id=pol_id, outcome="success", level="warning", ip_address=ip, request_id=rid,
                        metadata={"max_limit_toman": max_lim, "duration_months": dur, "settlement_mode": s_mode},
                    )
                self._send_json(200, {"id": pol_id, "updated": True})
                return

            if method == "GET" and path == "/api/v1/admin/ledger":
                require_permission(principal, "ledger:read")
                act_filter = (query.get("action", ["all"])[0] or "all").strip()
                prov_filter = (query.get("provider_id", ["all"])[0] or "all").strip()
                rows = conn.execute(
                    """
                    SELECT l.*, e.full_name AS employee_name, pr.name AS provider_name
                    FROM credit_ledger l
                    JOIN employees e ON e.id = l.employee_id
                    JOIN providers pr ON pr.id = l.provider_id
                    ORDER BY l.seq DESC
                    LIMIT 250
                    """
                ).fetchall()
                filtered = [
                    dict(r) for r in rows
                    if (act_filter == "all" or r["action"] == act_filter)
                    and (prov_filter == "all" or r["provider_id"] == prov_filter)
                ]
                self._send_json(200, {"entries": filtered})
                return

            if method == "GET" and path == "/api/v1/admin/providers":
                require_permission(principal, "providers:read")
                rows = conn.execute(
                    """
                    SELECT pr.*,
                           COUNT(DISTINCT CASE WHEN s.alias_status = 'active' THEN s.employee_id END) AS active_users,
                           COALESCE(SUM(s.allocated_toman), 0) AS total_allocated_toman,
                           COALESCE(SUM(s.used_toman), 0) AS total_used_toman,
                           COALESCE(SUM(s.reserved_toman), 0) AS total_reserved_toman
                    FROM providers pr
                    LEFT JOIN employee_provider_shares s ON s.provider_id = pr.id
                    GROUP BY pr.id
                    ORDER BY pr.id
                    """
                ).fetchall()
                self._send_json(200, {
                    "providers": [
                        {
                            **dict(r),
                            "requires_delivery_confirm": bool(r["requires_delivery_confirm"]),
                            "merchandise_groups": json.loads(r["merchandise_groups_json"]),
                            "endpoints": json.loads(r["endpoints_json"]),
                        }
                        for r in rows
                    ]
                })
                return

            if method == "POST" and path == "/api/v1/admin/providers":
                require_permission(principal, "providers:manage")
                body, _ = self._read_json()
                reject_unknown_keys(body, frozenset({
                    "id", "name", "code", "base_url", "webhook_url", "callback_url",
                    "auth_scheme", "contract_model", "fee_bps", "requires_delivery_confirm",
                }))
                pid = require_str(body, "id", 2, 24).lower()
                if not re.fullmatch(r"[a-z0-9_]+", pid):
                    raise ValueError("شناسه تامین‌کننده فقط می‌تواند شامل حروف کوچک انگلیسی، عدد و _ باشد.")
                name = require_str(body, "name", 2, 80)
                code = require_str(body, "code", 3, 24).upper()
                base_url = require_str(body, "base_url", 10, 200)
                if not URL_RE.match(base_url):
                    raise ValueError("آدرس API باید با https:// شروع شود.")
                webhook_url = body.get("webhook_url", f"https://panel.rasa.ir/api/v1/webhooks/{pid}")
                callback_url = body.get("callback_url", f"https://portal.rasa.ir/callback/{pid}")
                if not URL_RE.match(webhook_url) or not URL_RE.match(callback_url):
                    raise ValueError("آدرس وب‌هوک و کالبک باید با https:// شروع شوند.")
                fee_bps = require_positive_int(body, "fee_bps", 0, 2500) if "fee_bps" in body else 100
                req_deliv = 1 if body.get("requires_delivery_confirm") else 0
                now_iso = _now_iso()
                with atomic(conn):
                    conn.execute(
                        """
                        INSERT INTO providers (
                            id, code, name, integration_pattern, contract_model, auth_scheme,
                            base_url, webhook_url, callback_url, fee_bps, requires_delivery_confirm,
                            status, uptime_pct, avg_latency_ms, color_hex, stores_summary,
                            description, merchandise_groups_json, endpoints_json, created_at
                        ) VALUES (?, ?, ?, 'standard_adapter', ?, ?, ?, ?, ?, ?, ?, 'pilot', '100%', 120, '#0f766e',
                                  'شبکه پذیرندگان جدید (در حال پایلوت)', 'اتصال افزوده‌شده از طریق لایه آداپتور مستقل سازمان.', '[]', ?, ?)
                        """,
                        (
                            pid, code, name,
                            str(body.get("contract_model") or "اعتبار سازمانی با تعهد اصلی سازمان")[:100],
                            str(body.get("auth_scheme") or "OAuth2 + HMAC-SHA256")[:80],
                            base_url, webhook_url, callback_url, fee_bps, req_deliv,
                            json.dumps(["POST /verify-alias", "POST /reserve", "POST /confirm", "POST /release"]),
                            now_iso,
                        ),
                    )
                    # Add zero-allocated share rows for existing employees
                    emps = conn.execute("SELECT id, status FROM employees").fetchall()
                    for e in emps:
                        a_status = "active" if e["status"] == "active" else ("revoked" if e["status"] in {"suspended", "exited"} else "pending")
                        alias = generate_provider_alias(pid) if a_status == "active" else None
                        conn.execute(
                            """
                            INSERT INTO employee_provider_shares (
                                employee_id, provider_id, allocated_toman, used_toman, reserved_toman,
                                alias_id, alias_status, alias_issued_at, updated_at
                            ) VALUES (?, ?, 0, 0, 0, ?, ?, ?, ?)
                            """,
                            (e["id"], pid, alias, a_status, now_iso if alias else None, now_iso),
                        )
                    write_audit(
                        conn, actor_id=principal.principal_id, actor_name=principal.display_name,
                        actor_role=principal.role, action="provider_adapter_added",
                        target_type="provider", target_id=pid, outcome="success", level="warning",
                        ip_address=ip, request_id=rid,
                    )
                self._send_json(201, {"provider_id": pid, "status": "pilot"})
                return

            if method == "GET" and path == "/api/v1/admin/reconciliations":
                require_permission(principal, "reconciliation:read")
                st_filter = (query.get("status", ["all"])[0] or "all").strip()
                rows = conn.execute(
                    """
                    SELECT r.*, pr.name AS provider_name, e.full_name AS employee_name
                    FROM reconciliations r
                    JOIN providers pr ON pr.id = r.provider_id
                    LEFT JOIN employees e ON e.id = r.employee_id
                    ORDER BY r.created_at DESC
                    """
                ).fetchall()
                filtered = [dict(r) for r in rows if st_filter == "all" or r["status"] == st_filter]
                self._send_json(200, {"reconciliations": filtered})
                return

            m_rec_res = re.fullmatch(r"/api/v1/admin/reconciliations/([A-Za-z0-9\-]+)/resolve", path)
            if method == "POST" and m_rec_res:
                require_permission(principal, "reconciliation:write")
                rec_id = m_rec_res.group(1)
                body, _ = self._read_json()
                note = require_str(body, "resolution_note", 2, 240) if "resolution_note" in body else "تطبیق و رفع مغایرت تایید شد."
                with atomic(conn):
                    rec = conn.execute("SELECT * FROM reconciliations WHERE id = ?", (rec_id,)).fetchone()
                    if not rec:
                        raise LedgerError("مورد مغایرت یافت نشد.", 404, "RECON_NOT_FOUND")
                    if "resolved" not in ALLOWED_RECON_TRANSITIONS.get(rec["status"], frozenset()):
                        raise LedgerError("این مورد قبلاً بسته شده است.", 409, "ALREADY_RESOLVED")
                    conn.execute(
                        """
                        UPDATE reconciliations
                        SET status = 'resolved', diff_toman = 0, resolution_note = ?, resolved_by = ?, resolved_at = ?
                        WHERE id = ?
                        """,
                        (note, principal.display_name, _now_iso(), rec_id),
                    )
                    write_audit(
                        conn, actor_id=principal.principal_id, actor_name=principal.display_name,
                        actor_role=principal.role, action="reconciliation_resolved",
                        target_type="reconciliation", target_id=rec_id, outcome="success",
                        level="info", ip_address=ip, request_id=rid, metadata={"note": note},
                    )
                self._send_json(200, {"id": rec_id, "status": "resolved"})
                return

            if method == "GET" and path == "/api/v1/admin/reconciliations/export":
                require_permission(principal, "reconciliation:export")
                rows = conn.execute(
                    """
                    SELECT r.id, r.recon_date, pr.code, r.tx_id, COALESCE(e.full_name, '-') AS emp_name,
                           r.mismatch_type, r.rasa_amount_toman, r.provider_amount_toman, r.diff_toman, r.status, r.reason
                    FROM reconciliations r
                    JOIN providers pr ON pr.id = r.provider_id
                    LEFT JOIN employees e ON e.id = r.employee_id
                    ORDER BY r.created_at DESC
                    """
                ).fetchall()
                buf = io.StringIO()
                writer = csv.writer(buf)
                writer.writerow(["ID", "Date", "Provider", "TxID", "Employee", "MismatchType", "RasaAmountToman", "ProviderAmountToman", "DiffToman", "Status", "Reason"])
                for r in rows:
                    writer.writerow([csv_safe_cell(x) for x in tuple(r)])
                write_audit(
                    conn, actor_id=principal.principal_id, actor_name=principal.display_name,
                    actor_role=principal.role, action="reconciliation_csv_exported",
                    target_type="report", target_id="reconciliation_csv", outcome="success",
                    level="info", ip_address=ip, request_id=rid,
                )
                self._send_csv("rasa_reconciliation_report.csv", buf.getvalue())
                return

            if method == "GET" and path == "/api/v1/admin/payroll":
                require_permission(principal, "payroll:read")
                due_rows = conn.execute(
                    """
                    SELECT i.*, e.full_name AS employee_name, e.department, pr.name AS provider_name
                    FROM installments i
                    JOIN employees e ON e.id = i.employee_id
                    JOIN providers pr ON pr.id = i.provider_id
                    WHERE i.status = 'upcoming' AND i.settlement_mode = 'payroll_deduction'
                    ORDER BY i.due_date ASC, e.full_name ASC
                    """
                ).fetchall()
                batches = conn.execute("SELECT * FROM payroll_batches ORDER BY created_at DESC").fetchall()
                self._send_json(200, {
                    "pending_installments": [dict(r) for r in due_rows],
                    "batches": [dict(r) for r in batches],
                    "pending_total_toman": sum(r["amount_toman"] for r in due_rows),
                })
                return

            if method == "POST" and path == "/api/v1/admin/payroll/settle":
                require_permission(principal, "payroll:settle")
                body, _ = self._read_json()
                period = require_str(body, "period_label", 2, 40) if "period_label" in body else "دی ۱۴۰۵"
                due_date_filter = body.get("due_date") or None
                batch_id = f"PAY-{uuid.uuid4().hex[:8].upper()}"
                now_iso = _now_iso()
                with atomic(conn):
                    if due_date_filter:
                        rows = conn.execute(
                            "SELECT * FROM installments WHERE status = 'upcoming' AND settlement_mode = 'payroll_deduction' AND due_date = ?",
                            (str(due_date_filter),),
                        ).fetchall()
                    else:
                        rows = conn.execute(
                            "SELECT * FROM installments WHERE status = 'upcoming' AND settlement_mode = 'payroll_deduction'"
                        ).fetchall()
                    if not rows:
                        raise LedgerError("قسط سررسیدشده‌ای برای تسویه وجود ندارد.", 409, "NO_DUE_INSTALLMENTS")
                    total = sum(r["amount_toman"] for r in rows)
                    conn.execute(
                        """
                        INSERT INTO payroll_batches (id, period_label, total_amount_toman, installment_count, status, settled_by, settled_at, created_at)
                        VALUES (?, ?, ?, ?, 'settled', ?, ?, ?)
                        """,
                        (batch_id, period, total, len(rows), principal.display_name, now_iso, now_iso),
                    )
                    for r in rows:
                        conn.execute(
                            "UPDATE installments SET status = 'paid', paid_at = ?, payroll_batch_id = ? WHERE id = ?",
                            (now_iso, batch_id, r["id"]),
                        )
                        # Repayment decreases debt; does NOT automatically increase available credit unless policy says so.
                        conn.execute(
                            "UPDATE employees SET debt_toman = MAX(0, debt_toman - ?), updated_at = ? WHERE id = ?",
                            (r["amount_toman"], now_iso, r["employee_id"]),
                        )
                        sh = conn.execute(
                            "SELECT * FROM employee_provider_shares WHERE employee_id = ? AND provider_id = ?",
                            (r["employee_id"], r["provider_id"]),
                        ).fetchone()
                        avail = max(0, sh["allocated_toman"] - sh["used_toman"] - sh["reserved_toman"]) if sh else 0
                        conn.execute(
                            """
                            INSERT INTO credit_ledger (
                                entry_id, employee_id, provider_id, tx_id, action, amount_toman,
                                share_available_after_toman, idempotency_key, actor, note, created_at
                            ) VALUES (?, ?, ?, ?, 'REPAYMENT', ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                f"LDG-{uuid.uuid4().hex[:8].upper()}", r["employee_id"], r["provider_id"],
                                r["tx_id"], r["amount_toman"], avail, f"{batch_id}:{r['id']}",
                                f"{principal.role}:{principal.principal_id}",
                                f"تسویه قسط {r['installment_no']}/{r['installment_total']} از طریق کسر از حقوق ({period})",
                                now_iso,
                            ),
                        )
                    write_audit(
                        conn, actor_id=principal.principal_id, actor_name=principal.display_name,
                        actor_role=principal.role, action="payroll_batch_settled",
                        target_type="payroll_batch", target_id=batch_id, outcome="success",
                        level="warning", ip_address=ip, request_id=rid,
                        metadata={"total_toman": total, "installments": len(rows)},
                    )
                self._send_json(200, {"batch_id": batch_id, "total_amount_toman": total, "installment_count": len(rows)})
                return

            if method == "GET" and path == "/api/v1/admin/payroll/export":
                require_permission(principal, "payroll:export")
                rows = conn.execute(
                    """
                    SELECT i.id, e.id AS emp_id, e.full_name, e.department, pr.code, i.tx_id,
                           i.installment_no || '/' || i.installment_total AS seq, i.amount_toman, i.due_date
                    FROM installments i
                    JOIN employees e ON e.id = i.employee_id
                    JOIN providers pr ON pr.id = i.provider_id
                    WHERE i.status = 'upcoming' AND i.settlement_mode = 'payroll_deduction'
                    ORDER BY i.due_date ASC
                    """
                ).fetchall()
                buf = io.StringIO()
                writer = csv.writer(buf)
                writer.writerow(["InstallmentID", "EmployeeID", "EmployeeName", "Department", "Provider", "TxID", "Sequence", "AmountToman", "DueDate"])
                for r in rows:
                    writer.writerow([csv_safe_cell(x) for x in tuple(r)])
                self._send_csv("rasa_payroll_deduction.csv", buf.getvalue())
                return

            if method == "GET" and path == "/api/v1/admin/financial-appendix":
                require_permission(principal, "financial_appendix:read")
                rows = conn.execute("SELECT * FROM financial_appendix_items ORDER BY id ASC").fetchall()
                self._send_json(200, {"items": [dict(r) for r in rows]})
                return

            m_fa = re.fullmatch(r"/api/v1/admin/financial-appendix/(\d+)", path)
            if method == "PUT" and m_fa:
                require_permission(principal, "financial_appendix:write")
                item_id = int(m_fa.group(1))
                body, _ = self._read_json()
                with atomic(conn):
                    item = conn.execute("SELECT * FROM financial_appendix_items WHERE id = ?", (item_id,)).fetchone()
                    if not item:
                        raise LedgerError("ردیف مالی یافت نشد.", 404, "ITEM_NOT_FOUND")
                    est = require_positive_int(body, "estimated_amount_toman", 0, 100_000_000_000) if "estimated_amount_toman" in body else item["estimated_amount_toman"]
                    st = body.get("status", item["status"])
                    if st not in {"pending_rfq", "estimated", "approved"}:
                        raise ValueError("وضعیت نامعتبر است.")
                    notes = str(body.get("notes", item["notes"]))[:240]
                    conn.execute(
                        "UPDATE financial_appendix_items SET estimated_amount_toman = ?, status = ?, notes = ?, updated_at = ? WHERE id = ?",
                        (est, st, notes, _now_iso(), item_id),
                    )
                    write_audit(
                        conn, actor_id=principal.principal_id, actor_name=principal.display_name,
                        actor_role=principal.role, action="financial_appendix_updated",
                        target_type="appendix_item", target_id=str(item_id), outcome="success",
                        level="info", ip_address=ip, request_id=rid,
                    )
                self._send_json(200, {"id": item_id, "updated": True})
                return

            if method == "GET" and path == "/api/v1/admin/audit":
                require_permission(principal, "audit:read")
                lvl_filter = (query.get("level", ["all"])[0] or "all").strip()
                rows = conn.execute(
                    "SELECT * FROM audit_logs ORDER BY seq DESC LIMIT 250"
                ).fetchall()
                filtered = [
                    {**dict(r), "metadata": json.loads(r["metadata_json"])}
                    for r in rows
                    if lvl_filter == "all" or r["level"] == lvl_filter
                ]
                self._send_json(200, {"logs": filtered})
                return

            if method == "GET" and path == "/api/v1/admin/audit/verify":
                require_permission(principal, "audit:verify")
                res = verify_audit_chain(conn)
                self._send_json(200, res)
                return

            if method == "GET" and path == "/api/v1/admin/security-controls":
                require_permission(principal, "security:read")
                rows = conn.execute("SELECT * FROM security_controls ORDER BY id ASC").fetchall()
                self._send_json(200, {
                    "controls": [{**dict(r), "verified_by_test": bool(r["verified_by_test"])} for r in rows]
                })
                return

            if method == "GET" and path == "/api/v1/admin/ui-settings":
                require_any_permission(principal, "ui:manage", "sessions:read")
                ui_rows = {
                    r["key"]: r["value"]
                    for r in conn.execute("SELECT key, value FROM ui_settings WHERE key IN ('login_animation_model', 'ui_design_mode')").fetchall()
                }
                val = ui_rows.get("login_animation_model") if ui_rows.get("login_animation_model") in {"glass", "flip"} else "glass"
                design = ui_rows.get("ui_design_mode") if ui_rows.get("ui_design_mode") in {"classic", "modern"} else "classic"
                self._send_json(200, {"login_animation_model": val, "ui_design_mode": design})
                return

            if method == "PUT" and path == "/api/v1/admin/ui-settings":
                require_any_permission(principal, "ui:manage", "sessions:revoke")
                body, _ = self._read_json()
                reject_unknown_keys(body, frozenset({"login_animation_model", "ui_design_mode"}))
                if not body:
                    raise ValueError("هیچ تنظیمی ارسال نشده است.")
                updated_meta: dict[str, str] = {}
                if "login_animation_model" in body:
                    val = require_str(body, "login_animation_model", 3, 16).lower()
                    if val not in {"glass", "flip"}:
                        raise ValueError("مدل انیمیشن انتخاب‌شده معتبر نیست.")
                    updated_meta["login_animation_model"] = val
                if "ui_design_mode" in body:
                    design = require_str(body, "ui_design_mode", 5, 16).lower()
                    if design not in {"classic", "modern"}:
                        raise ValueError("طرح انتخاب‌شده معتبر نیست.")
                    updated_meta["ui_design_mode"] = design
                now_ts = _now_iso()
                with atomic(conn):
                    for k, v in updated_meta.items():
                        conn.execute(
                            """
                            INSERT INTO ui_settings (key, value, updated_at)
                            VALUES (?, ?, ?)
                            ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                            """,
                            (k, v, now_ts),
                        )
                    write_audit(
                        conn, actor_id=principal.principal_id, actor_name=principal.display_name,
                        actor_role=principal.role, action="ui_settings_updated",
                        target_type="ui_settings", target_id=",".join(sorted(updated_meta.keys())),
                        outcome="success", level="info", ip_address=ip, request_id=rid,
                        metadata=updated_meta,
                    )
                ui_rows = {
                    r["key"]: r["value"]
                    for r in conn.execute("SELECT key, value FROM ui_settings WHERE key IN ('login_animation_model', 'ui_design_mode')").fetchall()
                }
                self._send_json(200, {
                    "ok": True,
                    "login_animation_model": ui_rows.get("login_animation_model", "glass"),
                    "ui_design_mode": ui_rows.get("ui_design_mode", "classic"),
                })
                return

            if method == "GET" and path == "/api/v1/admin/sessions/policies":
                require_permission(principal, "sessions:read")
                now_dt = datetime.now(timezone.utc)
                role_rows = conn.execute("SELECT id, name FROM roles ORDER BY is_system DESC, id ASC").fetchall()
                role_labels = {"employee": "کارکنان"}
                for rr in role_rows:
                    role_labels[rr["id"]] = rr["name"]
                sp_rows = {
                    r["role"]: int(r["timeout_minutes"])
                    for r in conn.execute("SELECT role, timeout_minutes FROM session_policies").fetchall()
                }
                counts = {
                    r["role"]: int(r["c"])
                    for r in conn.execute("SELECT role, COUNT(*) AS c FROM sessions WHERE revoked_at IS NULL AND expires_at > ? GROUP BY role", (now_dt.isoformat(),)).fetchall()
                }
                ordered_roles = ["employee"] + [rr["id"] for rr in role_rows]
                policies = []
                for rk in ordered_roles:
                    grp = "employees" if rk == "employee" else ("superadmin" if rk == "superadmin" else "level2_admins")
                    policies.append({
                        "role": rk,
                        "label": role_labels.get(rk, rk),
                        "group": grp,
                        "timeout_minutes": sp_rows.get(rk, 10),
                        "active_count": counts.get(rk, 0),
                    })
                self._send_json(200, {"policies": policies})
                return

            if method == "PUT" and path == "/api/v1/admin/sessions/policies":
                require_any_permission(principal, "sessions:policy", "sessions:revoke")
                body, _ = self._read_json()
                reject_unknown_keys(body, frozenset({"target", "role", "group", "timeout_minutes", "apply_to_active"}))
                target = require_str(body, "target", 4, 16)
                raw_mins = body.get("timeout_minutes")
                if not isinstance(raw_mins, (int, float)) or isinstance(raw_mins, bool):
                    raise ValueError("مدت زمان نشست باید عدد معتبر (دقیقه) باشد.")
                mins = int(raw_mins)
                if mins < 1 or mins > 1440:
                    raise ValueError("مدت زمان نشست باید بین ۱ تا ۱۴۴۰ دقیقه باشد.")
                apply_active = bool(body.get("apply_to_active", True))

                db_roles = [r["id"] for r in conn.execute("SELECT id FROM roles").fetchall()]
                if target == "role":
                    role_k = require_str(body, "role", 2, 32)
                    if role_k != "employee" and role_k not in db_roles:
                        raise ValueError("نقش انتخاب‌شده معتبر نیست.")
                    target_roles = [role_k]
                elif target == "group":
                    grp = require_str(body, "group", 3, 24)
                    if grp == "employees":
                        target_roles = ["employee"]
                    elif grp == "level2_admins":
                        target_roles = [r for r in db_roles if r != "superadmin"]
                    elif grp == "all_admins":
                        target_roles = list(db_roles)
                    elif grp == "all":
                        target_roles = ["employee"] + list(db_roles)
                    else:
                        raise ValueError("گروه انتخاب‌شده معتبر نیست.")
                else:
                    raise ValueError("هدف تنظیمات نامعتبر است.")

                now_dt = datetime.now(timezone.utc)
                now_s = now_dt.isoformat()
                new_exp = (now_dt + timedelta(seconds=mins * 60)).isoformat()
                updated_sessions = 0
                with atomic(conn):
                    for rk in target_roles:
                        conn.execute(
                            """
                            INSERT INTO session_policies (role, timeout_minutes, updated_at)
                            VALUES (?, ?, ?)
                            ON CONFLICT(role) DO UPDATE SET timeout_minutes = excluded.timeout_minutes, updated_at = excluded.updated_at
                            """,
                            (rk, mins, now_s),
                        )
                        if apply_active:
                            cur = conn.execute(
                                "UPDATE sessions SET expires_at = ? WHERE role = ? AND revoked_at IS NULL",
                                (new_exp, rk),
                            )
                            updated_sessions += cur.rowcount
                    write_audit(
                        conn, actor_id=principal.principal_id, actor_name=principal.display_name,
                        actor_role=principal.role, action="session_policy_updated",
                        target_type="session_policy", target_id=",".join(target_roles)[:80],
                        outcome="success", level="security", ip_address=ip, request_id=rid,
                        metadata={"timeout_minutes": mins, "apply_to_active": apply_active, "updated_sessions": updated_sessions},
                    )
                self._send_json(200, {
                    "ok": True,
                    "roles": target_roles,
                    "timeout_minutes": mins,
                    "updated_sessions": updated_sessions,
                })
                return

            if method == "POST" and path == "/api/v1/admin/sessions/revoke-group":
                require_permission(principal, "sessions:revoke")
                body, _ = self._read_json()
                reject_unknown_keys(body, frozenset({"group"}))
                grp = require_str(body, "group", 4, 24)
                now_s = _now_iso()
                with atomic(conn):
                    if grp == "employees":
                        cur = conn.execute(
                            "UPDATE sessions SET revoked_at = ? WHERE principal_type = 'employee' AND revoked_at IS NULL",
                            (now_s,),
                        )
                    elif grp == "level2_admins":
                        cur = conn.execute(
                            """
                            UPDATE sessions SET revoked_at = ?
                            WHERE principal_type = 'admin' AND role != 'superadmin'
                              AND id != ? AND revoked_at IS NULL
                            """,
                            (now_s, principal.session_id),
                        )
                    else:
                        raise ValueError("گروه انتخاب‌شده معتبر نیست.")
                    write_audit(
                        conn, actor_id=principal.principal_id, actor_name=principal.display_name,
                        actor_role=principal.role, action="admin_group_sessions_revoked",
                        target_type="session_group", target_id=grp, outcome="success",
                        level="security", ip_address=ip, request_id=rid,
                        metadata={"revoked_count": cur.rowcount},
                    )
                self._send_json(200, {"ok": True, "group": grp, "revoked_count": cur.rowcount})
                return

            if method == "GET" and path == "/api/v1/admin/sessions":
                require_permission(principal, "sessions:read")
                now_dt = datetime.now(timezone.utc)
                rows = conn.execute(
                    """
                    SELECT s.id, s.principal_type, s.principal_id, s.role, s.ip_address, s.user_agent,
                           s.created_at, s.last_seen_at, s.expires_at,
                           CASE
                             WHEN s.principal_type = 'admin' THEN COALESCE(a.full_name, s.principal_id)
                             ELSE COALESCE(e.full_name, s.principal_id)
                           END AS display_name
                    FROM sessions s
                    LEFT JOIN admin_users a ON s.principal_type = 'admin' AND a.id = s.principal_id
                    LEFT JOIN employees e ON s.principal_type = 'employee' AND e.id = s.principal_id
                    WHERE s.revoked_at IS NULL AND s.expires_at > ?
                    ORDER BY s.last_seen_at DESC
                    LIMIT 200
                    """,
                    (now_dt.isoformat(),),
                ).fetchall()
                out_sessions = []
                for r in rows:
                    try:
                        rem = max(0, int((datetime.fromisoformat(r["expires_at"]) - now_dt).total_seconds()))
                    except ValueError:
                        rem = 0
                    out_sessions.append({
                        **dict(r),
                        "current": r["id"] == principal.session_id,
                        "remaining_seconds": rem,
                        "is_level2": r["principal_type"] == "admin" and r["role"] != "superadmin",
                    })
                self._send_json(200, {"sessions": out_sessions})
                return

            if method == "POST" and path == "/api/v1/admin/sessions/revoke-others":
                require_permission(principal, "sessions:revoke")
                with atomic(conn):
                    cur = conn.execute(
                        "UPDATE sessions SET revoked_at = ? WHERE id != ? AND revoked_at IS NULL",
                        (_now_iso(), principal.session_id),
                    )
                    write_audit(
                        conn, actor_id=principal.principal_id, actor_name=principal.display_name,
                        actor_role=principal.role, action="admin_other_sessions_revoked",
                        target_type="session", target_id="ALL_OTHERS", outcome="success",
                        level="warning", ip_address=ip, request_id=rid,
                        metadata={"revoked_count": cur.rowcount},
                    )
                self._send_json(200, {"ok": True, "revoked_count": cur.rowcount})
                return

            if method == "POST" and path == "/api/v1/admin/sessions/revoke-user":
                require_permission(principal, "sessions:revoke")
                body, _ = self._read_json()
                reject_unknown_keys(body, frozenset({"principal_type", "principal_id"}))
                ptype = require_str(body, "principal_type", 4, 16)
                pid = require_str(body, "principal_id", 2, 48)
                if ptype not in {"admin", "employee"}:
                    raise ValueError("نوع کاربر نامعتبر است.")
                with atomic(conn):
                    cur = conn.execute(
                        """
                        UPDATE sessions SET revoked_at = ?
                        WHERE principal_type = ? AND principal_id = ?
                          AND id != ? AND revoked_at IS NULL
                        """,
                        (_now_iso(), ptype, pid, principal.session_id),
                    )
                    write_audit(
                        conn, actor_id=principal.principal_id, actor_name=principal.display_name,
                        actor_role=principal.role, action="admin_user_sessions_revoked",
                        target_type="session", target_id=f"{ptype}:{pid}", outcome="success",
                        level="warning", ip_address=ip, request_id=rid,
                        metadata={"revoked_count": cur.rowcount},
                    )
                self._send_json(200, {"ok": True, "revoked_count": cur.rowcount})
                return

            m_ses_rev = re.fullmatch(r"/api/v1/admin/sessions/([A-Za-z0-9\-]+)/revoke", path)
            if method == "POST" and m_ses_rev:
                require_permission(principal, "sessions:revoke")
                ses_id = m_ses_rev.group(1)
                revoke_session(conn, ses_id)
                write_audit(
                    conn, actor_id=principal.principal_id, actor_name=principal.display_name,
                    actor_role=principal.role, action="admin_session_revoked",
                    target_type="session", target_id=ses_id, outcome="success",
                    level="warning", ip_address=ip, request_id=rid,
                )
                self._send_json(200, {"ok": True, "revoked": ses_id})
                return

            self._send_json(404, {"error": "NOT_FOUND", "message": "مسیر API یافت نشد."})

    return RasaRequestHandler


def create_server(settings: Settings | None = None) -> tuple[ThreadingHTTPServer, RasaApplication]:
    cfg = settings or load_settings()
    app = RasaApplication(cfg)
    server = ThreadingHTTPServer((cfg.host, cfg.port), make_handler(app))
    server.daemon_threads = True
    return server, app
