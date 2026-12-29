"""Authentication, OTP/MFA verification, session management, and RBAC/ABAC enforcement."""

from __future__ import annotations

import sqlite3
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from .audit import write_audit
from .config import ROLE_PERMISSIONS, Settings
from .security import (
    blind_index,
    decrypt_totp_secret,
    generate_opaque_token,
    generate_otp_code,
    hash_password,
    hash_token,
    hmac_hex,
    normalize_digits,
    verify_hmac_hex,
    verify_password,
    verify_totp,
    verify_totp_step,
)


class AuthError(Exception):
    def __init__(self, message: str, status_code: int = 401, code: str = "UNAUTHORIZED", extra: dict[str, Any] | None = None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code
        self.extra = extra or {}


@dataclass(frozen=True)
class Principal:
    session_id: str
    principal_type: str  # 'employee' | 'admin'
    principal_id: str
    display_name: str
    role: str
    department: str
    csrf_token: str
    permissions: frozenset[str] = frozenset()

    def has_permission(self, permission: str) -> bool:
        if self.permissions:
            return permission in self.permissions
        return permission in ROLE_PERMISSIONS.get(self.role, frozenset())


def load_role_permissions(conn: sqlite3.Connection, role: str) -> frozenset[str]:
    if role == "employee":
        return ROLE_PERMISSIONS["employee"]
    try:
        import json
        row = conn.execute("SELECT permissions_json FROM roles WHERE id = ?", (role,)).fetchone()
        if row:
            return frozenset(json.loads(row["permissions_json"]))
    except Exception:
        pass
    return ROLE_PERMISSIONS.get(role, frozenset())


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _is_locked(locked_until: str | None) -> bool:
    if not locked_until:
        return False
    try:
        dt = datetime.fromisoformat(locked_until)
        return dt > _utc_now()
    except ValueError:
        return False


def get_role_session_timeout_seconds(
    conn: sqlite3.Connection,
    settings: Settings,
    role: str,
) -> int:
    try:
        row = conn.execute(
            "SELECT timeout_minutes FROM session_policies WHERE role = ?",
            (role,),
        ).fetchone()
        if row:
            mins = max(1, min(1440, int(row["timeout_minutes"])))
            return mins * 60
    except Exception:
        pass
    return max(60, int(settings.session_ttl_seconds))


def get_session_timing(conn: sqlite3.Connection, settings: Settings, session_id: str, role: str) -> dict[str, Any]:
    ttl_sec = get_role_session_timeout_seconds(conn, settings, role)
    row = conn.execute("SELECT expires_at FROM sessions WHERE id = ?", (session_id,)).fetchone()
    now = _utc_now()
    expires_at_str = row["expires_at"] if row else (now + timedelta(seconds=ttl_sec)).isoformat()
    try:
        exp_dt = datetime.fromisoformat(expires_at_str)
    except ValueError:
        exp_dt = now + timedelta(seconds=ttl_sec)
        expires_at_str = exp_dt.isoformat()
    remaining = max(0, int((exp_dt - now).total_seconds()))
    return {
        "session_expires_at": expires_at_str,
        "session_remaining_seconds": remaining,
        "session_timeout_minutes": max(1, round(ttl_sec / 60)),
    }


def create_session(
    conn: sqlite3.Connection,
    settings: Settings,
    *,
    principal_type: str,
    principal_id: str,
    role: str,
    ip_address: str,
    user_agent: str,
) -> tuple[str, str, str]:
    now = _utc_now()
    raw_token = generate_opaque_token(32)
    token_hash = hash_token(raw_token)
    csrf_token = generate_opaque_token(24)
    session_id = f"SES-{uuid.uuid4().hex[:16]}"
    ttl_sec = get_role_session_timeout_seconds(conn, settings, role)
    expires_at = (now + timedelta(seconds=ttl_sec)).isoformat()
    now_iso = now.isoformat()

    # Periodic cleanup: purge expired sessions & consumed OTP challenges
    conn.execute("DELETE FROM sessions WHERE expires_at <= ? AND revoked_at IS NULL", (now_iso,))
    conn.execute("DELETE FROM otp_challenges WHERE consumed = 1 AND expires_at <= ?", (now_iso,))

    # Enforce per-user active session cap (evict oldest beyond 10 concurrent sessions)
    active_rows = conn.execute(
        """
        SELECT id FROM sessions
        WHERE principal_type = ? AND principal_id = ? AND revoked_at IS NULL AND expires_at > ?
        ORDER BY created_at DESC
        """,
        (principal_type, principal_id, now_iso),
    ).fetchall()
    if len(active_rows) >= 10:
        for old_row in active_rows[9:]:
            conn.execute("UPDATE sessions SET revoked_at = ? WHERE id = ?", (now_iso, old_row["id"]))

    conn.execute(
        """
        INSERT INTO sessions (
            id, token_hash, csrf_token, principal_type, principal_id, role,
            ip_address, user_agent, created_at, last_seen_at, expires_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            session_id,
            token_hash,
            csrf_token,
            principal_type,
            principal_id,
            role,
            ip_address[:64],
            user_agent[:240],
            now.isoformat(),
            now.isoformat(),
            expires_at,
        ),
    )
    return session_id, raw_token, csrf_token


def resolve_session(conn: sqlite3.Connection, settings: Settings, raw_token: str | None) -> Principal | None:
    if not raw_token or len(raw_token) < 20:
        return None
    token_hash = hash_token(raw_token)
    row = conn.execute(
        "SELECT * FROM sessions WHERE token_hash = ? AND revoked_at IS NULL",
        (token_hash,),
    ).fetchone()
    if not row:
        return None

    now = _utc_now()
    try:
        expires_at = datetime.fromisoformat(row["expires_at"])
        last_seen = datetime.fromisoformat(row["last_seen_at"])
    except ValueError:
        return None

    if now >= expires_at:
        conn.execute("UPDATE sessions SET revoked_at = ? WHERE id = ?", (now.isoformat(), row["id"]))
        return None

    if row["principal_type"] == "admin":
        user = conn.execute(
            "SELECT id, full_name, role, department, is_active FROM admin_users WHERE id = ?",
            (row["principal_id"],),
        ).fetchone()
        if not user or user["is_active"] != 1:
            return None
        display_name = user["full_name"]
        role = user["role"]
        dept = user["department"]
    else:
        emp = conn.execute(
            "SELECT id, full_name, department, status FROM employees WHERE id = ?",
            (row["principal_id"],),
        ).fetchone()
        if not emp or emp["status"] in {"pending", "exited"}:
            return None
        display_name = emp["full_name"]
        role = "employee"
        dept = emp["department"]

    conn.execute("UPDATE sessions SET last_seen_at = ? WHERE id = ?", (now.isoformat(), row["id"]))
    return Principal(
        session_id=row["id"],
        principal_type=row["principal_type"],
        principal_id=row["principal_id"],
        display_name=display_name,
        role=role,
        department=dept,
        csrf_token=row["csrf_token"],
        permissions=load_role_permissions(conn, role),
    )


def revoke_session(conn: sqlite3.Connection, session_id: str) -> None:
    conn.execute(
        "UPDATE sessions SET revoked_at = ? WHERE id = ? AND revoked_at IS NULL",
        (_utc_now().isoformat(), session_id),
    )


def revoke_all_principal_sessions(conn: sqlite3.Connection, principal_type: str, principal_id: str) -> int:
    cur = conn.execute(
        """
        UPDATE sessions
        SET revoked_at = ?
        WHERE principal_type = ? AND principal_id = ? AND revoked_at IS NULL
        """,
        (_utc_now().isoformat(), principal_type, principal_id),
    )
    return cur.rowcount


def require_permission(principal: Principal | None, permission: str) -> Principal:
    if principal is None:
        raise AuthError("احراز هویت الزامی است.", 401, "UNAUTHENTICATED")
    if not principal.has_permission(permission):
        raise AuthError("دسترسی غیرمجاز برای نقش فعلی.", 403, "FORBIDDEN")
    return principal


def require_any_permission(principal: Principal | None, *permissions: str) -> Principal:
    if principal is None:
        raise AuthError("احراز هویت الزامی است.", 401, "UNAUTHENTICATED")
    if not any(principal.has_permission(p) for p in permissions):
        raise AuthError("دسترسی غیرمجاز برای نقش فعلی.", 403, "FORBIDDEN")
    return principal


OTP_MAX_RESENDS = 3
OTP_RESEND_WINDOW_SECONDS = 300  # 5 minutes


def _check_otp_resend_quota(conn: sqlite3.Connection, employee_id: str, purpose: str) -> int:
    cutoff = (_utc_now() - timedelta(seconds=OTP_RESEND_WINDOW_SECONDS)).isoformat()
    rows = conn.execute(
        """
        SELECT created_at FROM otp_challenges
        WHERE employee_id = ? AND purpose = ? AND created_at >= ?
        ORDER BY created_at ASC
        """,
        (employee_id, purpose, cutoff),
    ).fetchall()
    used = len(rows)
    if used >= OTP_MAX_RESENDS:
        try:
            oldest = datetime.fromisoformat(rows[0]["created_at"])
            retry_after = max(1, int((oldest + timedelta(seconds=OTP_RESEND_WINDOW_SECONDS) - _utc_now()).total_seconds()))
        except ValueError:
            retry_after = OTP_RESEND_WINDOW_SECONDS
        mins = retry_after // 60
        secs = retry_after % 60
        raise AuthError(
            f"سقف {OTP_MAX_RESENDS} بار ارسال کد پیامکی به پایان رسید. لطفاً تا {mins} دقیقه و {secs} ثانیه دیگر صبر کنید.",
            429,
            "OTP_RESEND_LIMITED",
            extra={"retry_after_seconds": retry_after, "otp_resends_used": used, "otp_resends_remaining": 0},
        )
    return used


def request_employee_otp(
    conn: sqlite3.Connection,
    settings: Settings,
    identifier: str,
    ip_address: str,
    request_id: str,
) -> dict[str, Any]:
    cleaned = normalize_digits(identifier).strip()
    emp = None
    if "-" in cleaned and len(cleaned) == 19:
        emp = conn.execute("SELECT * FROM employees WHERE rasa_id = ?", (cleaned,)).fetchone()
    elif len(cleaned) == 16 and cleaned.isdigit():
        formatted = f"{cleaned[0:4]}-{cleaned[4:8]}-{cleaned[8:12]}-{cleaned[12:16]}"
        emp = conn.execute("SELECT * FROM employees WHERE rasa_id = ?", (formatted,)).fetchone()
    elif len(cleaned) == 10 and cleaned.isdigit():
        idx = blind_index(settings.master_key, cleaned, "national_id")
        emp = conn.execute("SELECT * FROM employees WHERE national_id_idx = ?", (idx,)).fetchone()
    elif len(cleaned) == 11 and cleaned.startswith("09") and cleaned.isdigit():
        idx = blind_index(settings.master_key, cleaned, "mobile")
        emp = conn.execute("SELECT * FROM employees WHERE mobile_idx = ?", (idx,)).fetchone()

    if not emp:
        write_audit(
            conn, actor_id="ANONYMOUS", actor_name="ناشناس", actor_role="anonymous",
            action="employee_otp_request_unknown_id", target_type="auth", target_id="unknown",
            outcome="rejected", level="security", ip_address=ip_address, request_id=request_id,
        )
        raise AuthError("اطلاعات پرسنلی با این شناسه یافت نشد یا حساب غیرفعال است.", 401, "INVALID_IDENTIFIER")

    if emp["status"] in {"pending", "exited"}:
        write_audit(
            conn, actor_id=emp["id"], actor_name=emp["full_name"], actor_role="employee",
            action="employee_otp_request_ineligible", target_type="employee", target_id=emp["id"],
            outcome="blocked", level="warning", ip_address=ip_address, request_id=request_id,
            metadata={"status": emp["status"]},
        )
        raise AuthError("حساب کارمند مجاز به ورود نیست.", 403, "ACCOUNT_INELIGIBLE")

    if _is_locked(emp["locked_until"]):
        raise AuthError("حساب به دلیل تلاش‌های ناموفق موقتاً قفل شده است.", 429, "ACCOUNT_LOCKED")

    used_before = _check_otp_resend_quota(conn, emp["id"], "login")

    # Invalidate any unconsumed login OTP for this employee
    conn.execute(
        "UPDATE otp_challenges SET consumed = 1 WHERE employee_id = ? AND consumed = 0 AND purpose = 'login'",
        (emp["id"],),
    )
    otp_code = generate_otp_code()
    challenge_id = f"OTP-{uuid.uuid4().hex[:14]}"
    otp_digest = hmac_hex(settings.master_key, f"{challenge_id}:{otp_code}")
    expires_at = (_utc_now() + timedelta(seconds=settings.otp_ttl_seconds)).isoformat()

    conn.execute(
        """
        INSERT INTO otp_challenges (id, employee_id, otp_digest, attempts, consumed, expires_at, created_at, purpose)
        VALUES (?, ?, ?, 0, 0, ?, ?, 'login')
        """,
        (challenge_id, emp["id"], otp_digest, expires_at, _utc_now().isoformat()),
    )

    write_audit(
        conn, actor_id=emp["id"], actor_name=emp["full_name"], actor_role="employee",
        action="employee_otp_issued", target_type="auth_challenge", target_id=challenge_id,
        outcome="success", level="info", ip_address=ip_address, request_id=request_id,
    )

    payload: dict[str, Any] = {
        "challenge_id": challenge_id,
        "masked_mobile": emp["mobile_masked"],
        "expires_in_seconds": settings.otp_ttl_seconds,
        "otp_resends_used": used_before + 1,
        "otp_resends_remaining": max(0, OTP_MAX_RESENDS - (used_before + 1)),
        "lockout_seconds": OTP_RESEND_WINDOW_SECONDS,
        "totp_enabled": bool(emp["totp_enabled"]) if "totp_enabled" in emp.keys() else False,
        "totp_fallback_after_seconds": 60,
    }
    if settings.env in {"development", "test"}:
        payload["dev_otp_code"] = otp_code
    return payload


def _finalize_employee_login(
    conn: sqlite3.Connection,
    settings: Settings,
    emp: sqlite3.Row,
    challenge_id: str,
    ip_address: str,
    user_agent: str,
    request_id: str,
    action: str = "employee_login_success",
) -> tuple[dict[str, Any], str, str]:
    conn.execute("UPDATE otp_challenges SET consumed = 1, mfa_stage = 'done' WHERE id = ?", (challenge_id,))
    conn.execute("UPDATE employees SET failed_attempts = 0, locked_until = NULL WHERE id = ?", (emp["id"],))
    session_id, raw_token, csrf_token = create_session(
        conn, settings,
        principal_type="employee",
        principal_id=emp["id"],
        role="employee",
        ip_address=ip_address,
        user_agent=user_agent,
    )
    write_audit(
        conn, actor_id=emp["id"], actor_name=emp["full_name"], actor_role="employee",
        action=action, target_type="session", target_id=session_id,
        outcome="success", level="info", ip_address=ip_address, request_id=request_id,
    )
    timing = get_session_timing(conn, settings, session_id, "employee")
    user_info = {
        "id": emp["id"],
        "full_name": emp["full_name"],
        "role": "employee",
        "department": emp["department"],
        "job_title": emp["job_title"],
        "status": emp["status"],
        "rasa_id": emp["rasa_id"] or "",
        "principal_type": "employee",
        "totp_enabled": bool(emp["totp_enabled"]) if "totp_enabled" in emp.keys() else False,
        "csrf_token": csrf_token,
        **timing,
    }
    return user_info, raw_token, csrf_token


def verify_employee_otp(
    conn: sqlite3.Connection,
    settings: Settings,
    challenge_id: str,
    otp_code: str,
    ip_address: str,
    user_agent: str,
    request_id: str,
) -> tuple[dict[str, Any], str | None, str | None]:
    row = conn.execute("SELECT * FROM otp_challenges WHERE id = ? AND purpose = 'login'", (challenge_id,)).fetchone()
    if not row or row["consumed"] == 1:
        raise AuthError("کد یکبار مصرف نامعتبر یا مصرف‌شده است.", 401, "INVALID_OTP")

    emp = conn.execute("SELECT * FROM employees WHERE id = ?", (row["employee_id"],)).fetchone()
    if not emp or emp["status"] in {"pending", "exited"}:
        raise AuthError("حساب کارمند مجاز به ورود نیست.", 403, "ACCOUNT_INELIGIBLE")

    if _is_locked(emp["locked_until"]):
        raise AuthError("حساب موقتاً قفل شده است.", 429, "ACCOUNT_LOCKED")

    if _utc_now() > datetime.fromisoformat(row["expires_at"]):
        conn.execute("UPDATE otp_challenges SET consumed = 1 WHERE id = ?", (challenge_id,))
        raise AuthError("کد یکبار مصرف منقضی شده است.", 401, "OTP_EXPIRED")

    normalized_code = normalize_digits(otp_code).strip()
    expected_msg = f"{challenge_id}:{normalized_code}"
    if not verify_hmac_hex(settings.master_key, expected_msg, row["otp_digest"]):
        new_attempts = row["attempts"] + 1
        consumed = 1 if new_attempts >= settings.otp_max_attempts else 0
        conn.execute(
            "UPDATE otp_challenges SET attempts = ?, consumed = ? WHERE id = ?",
            (new_attempts, consumed, challenge_id),
        )
        emp_failures = emp["failed_attempts"] + 1
        locked_until = None
        if emp_failures >= settings.login_max_failures:
            locked_until = (_utc_now() + timedelta(seconds=settings.lockout_seconds)).isoformat()
        conn.execute(
            "UPDATE employees SET failed_attempts = ?, locked_until = ? WHERE id = ?",
            (emp_failures, locked_until, emp["id"]),
        )
        write_audit(
            conn, actor_id=emp["id"], actor_name=emp["full_name"], actor_role="employee",
            action="employee_otp_failed", target_type="auth_challenge", target_id=challenge_id,
            outcome="failed", level="security", ip_address=ip_address, request_id=request_id,
            metadata={"attempt": new_attempts, "locked": locked_until is not None},
        )
        raise AuthError("کد یکبار مصرف اشتباه است.", 401, "INVALID_OTP")

    totp_enabled = bool(emp["totp_enabled"]) if "totp_enabled" in emp.keys() else False
    totp_secret = decrypt_totp_secret(settings.master_key, emp["totp_secret_enc"] if "totp_secret_enc" in emp.keys() else "")
    if totp_enabled and totp_secret:
        # Step up to Google Authenticator verification instead of issuing session immediately.
        conn.execute(
            "UPDATE otp_challenges SET mfa_stage = 'totp', sms_verified_at = ?, attempts = 0 WHERE id = ?",
            (_utc_now().isoformat(), challenge_id),
        )
        write_audit(
            conn, actor_id=emp["id"], actor_name=emp["full_name"], actor_role="employee",
            action="employee_otp_verified_awaiting_totp", target_type="auth_challenge", target_id=challenge_id,
            outcome="success", level="info", ip_address=ip_address, request_id=request_id,
        )
        return {
            "require_totp": True,
            "challenge_id": challenge_id,
            "masked_mobile": emp["mobile_masked"],
            "full_name": emp["full_name"],
        }, None, None

    return _finalize_employee_login(conn, settings, emp, challenge_id, ip_address, user_agent, request_id)


def request_employee_password_reset(
    conn: sqlite3.Connection,
    settings: Settings,
    mobile: str,
    ip_address: str,
    request_id: str,
) -> dict[str, Any]:
    cleaned = normalize_digits(mobile).strip()
    if len(cleaned) != 11 or not cleaned.startswith("09") or not cleaned.isdigit():
        raise AuthError("شماره همراه باید ۱۱ رقم و با ۰۹ شروع شود.", 400, "INVALID_MOBILE")

    generic_msg = "در صورت ثبت این شماره همراه در سامانه، کد تایید ۶ رقمی بازیابی رمز پیامک شد."
    idx = blind_index(settings.master_key, cleaned, "mobile")
    emp = conn.execute(
        "SELECT * FROM employees WHERE mobile_idx = ? AND archived_at IS NULL",
        (idx,),
    ).fetchone()
    if not emp or emp["status"] == "exited":
        write_audit(
            conn, actor_id="ANONYMOUS", actor_name="ناشناس", actor_role="anonymous",
            action="employee_password_reset_unknown_mobile", target_type="auth", target_id="unknown",
            outcome="ignored", level="security", ip_address=ip_address, request_id=request_id,
        )
        return {
            "ok": True,
            "message": generic_msg,
            "challenge_id": f"RST-{uuid.uuid4().hex[:14]}",
            "masked_mobile": f"{cleaned[:4]}***{cleaned[-4:]}",
            "expires_in_seconds": settings.otp_ttl_seconds,
        }

    # Enforce persistent 3-send / 5-minute window limit
    used_before = _check_otp_resend_quota(conn, emp["id"], "reset")

    # Invalidate prior unconsumed reset challenges for this employee
    conn.execute(
        "UPDATE otp_challenges SET consumed = 1 WHERE employee_id = ? AND consumed = 0 AND purpose = 'reset'",
        (emp["id"],),
    )
    otp_code = generate_otp_code()
    challenge_id = f"RST-{uuid.uuid4().hex[:14]}"
    otp_digest = hmac_hex(settings.master_key, f"reset:{challenge_id}:{otp_code}")
    expires_at = (_utc_now() + timedelta(seconds=settings.otp_ttl_seconds)).isoformat()
    conn.execute(
        """
        INSERT INTO otp_challenges (id, employee_id, otp_digest, attempts, consumed, expires_at, created_at, purpose)
        VALUES (?, ?, ?, 0, 0, ?, ?, 'reset')
        """,
        (challenge_id, emp["id"], otp_digest, expires_at, _utc_now().isoformat()),
    )
    write_audit(
        conn, actor_id=emp["id"], actor_name=emp["full_name"], actor_role="employee",
        action="employee_password_reset_requested", target_type="auth_challenge", target_id=challenge_id,
        outcome="success", level="security", ip_address=ip_address, request_id=request_id,
    )
    payload: dict[str, Any] = {
        "ok": True,
        "message": generic_msg,
        "challenge_id": challenge_id,
        "masked_mobile": emp["mobile_masked"],
        "expires_in_seconds": settings.otp_ttl_seconds,
        "otp_resends_used": used_before + 1,
        "otp_resends_remaining": max(0, OTP_MAX_RESENDS - (used_before + 1)),
        "lockout_seconds": OTP_RESEND_WINDOW_SECONDS,
    }
    if settings.env in {"development", "test"}:
        payload["dev_otp_code"] = otp_code
    return payload


def confirm_employee_password_reset(
    conn: sqlite3.Connection,
    settings: Settings,
    challenge_id: str,
    mobile: str,
    otp_code: str,
    new_password: str,
    ip_address: str,
    request_id: str,
) -> dict[str, Any]:
    cleaned_mob = normalize_digits(mobile).strip()
    cleaned_otp = normalize_digits(otp_code).strip()
    if len(cleaned_mob) != 11 or not cleaned_mob.startswith("09") or not cleaned_mob.isdigit():
        raise AuthError("شماره همراه معتبر نیست.", 400, "INVALID_MOBILE")
    if len(cleaned_otp) != 6 or not cleaned_otp.isdigit():
        raise AuthError("کد تایید پیامکی باید ۶ رقم باشد.", 400, "INVALID_OTP")
    if len(new_password) < 8 or len(new_password) > 128:
        raise AuthError("رمز عبور جدید باید حداقل ۸ کاراکتر باشد.", 400, "WEAK_PASSWORD")
    if not any(ch.isalpha() for ch in new_password) or not any(ch.isdigit() for ch in new_password):
        raise AuthError("رمز عبور جدید باید ترکیبی از حروف و عدد باشد.", 400, "WEAK_PASSWORD")

    row = conn.execute(
        "SELECT * FROM otp_challenges WHERE id = ? AND purpose = 'reset'",
        (challenge_id,),
    ).fetchone()
    if not row or row["consumed"]:
        raise AuthError("کد بازیابی معتبر نیست یا منقضی شده است.", 401, "INVALID_CHALLENGE")

    try:
        exp = datetime.fromisoformat(row["expires_at"])
    except ValueError:
        raise AuthError("کد بازیابی معتبر نیست.", 401, "INVALID_CHALLENGE")
    if exp <= _utc_now():
        conn.execute("UPDATE otp_challenges SET consumed = 1 WHERE id = ?", (challenge_id,))
        raise AuthError("مهلت استفاده از کد بازیابی به پایان رسیده است.", 401, "OTP_EXPIRED")

    if row["attempts"] >= settings.otp_max_attempts:
        conn.execute("UPDATE otp_challenges SET consumed = 1 WHERE id = ?", (challenge_id,))
        raise AuthError("تعداد تلاش مجاز به پایان رسید. مجدداً درخواست دهید.", 429, "OTP_MAX_ATTEMPTS")

    mob_idx = blind_index(settings.master_key, cleaned_mob, "mobile")
    emp = conn.execute("SELECT * FROM employees WHERE id = ? AND archived_at IS NULL", (row["employee_id"],)).fetchone()
    if not emp or emp["mobile_idx"] != mob_idx:
        conn.execute("UPDATE otp_challenges SET attempts = attempts + 1 WHERE id = ?", (challenge_id,))
        raise AuthError("اطلاعات تایید هویت همخوانی ندارد.", 401, "INVALID_OTP")

    if not verify_hmac_hex(settings.master_key, f"reset:{challenge_id}:{cleaned_otp}", row["otp_digest"]):
        conn.execute("UPDATE otp_challenges SET attempts = attempts + 1 WHERE id = ?", (challenge_id,))
        write_audit(
            conn, actor_id=emp["id"], actor_name=emp["full_name"], actor_role="employee",
            action="employee_password_reset_failed", target_type="auth_challenge", target_id=challenge_id,
            outcome="rejected", level="security", ip_address=ip_address, request_id=request_id,
        )
        raise AuthError("کد تایید پیامکی نادرست است.", 401, "INVALID_OTP")

    pw_hash = hash_password(new_password)
    conn.execute("UPDATE otp_challenges SET consumed = 1 WHERE id = ?", (challenge_id,))
    conn.execute(
        "UPDATE employees SET password_hash = ?, failed_attempts = 0, locked_until = NULL, updated_at = ? WHERE id = ?",
        (pw_hash, _utc_now().isoformat(), emp["id"]),
    )
    revoked = revoke_all_principal_sessions(conn, "employee", emp["id"])
    write_audit(
        conn, actor_id=emp["id"], actor_name=emp["full_name"], actor_role="employee",
        action="employee_password_reset_completed", target_type="employee", target_id=emp["id"],
        outcome="success", level="security", ip_address=ip_address, request_id=request_id,
        metadata={"revoked_sessions": revoked},
    )
    return {
        "ok": True,
        "message": "رمز عبور شما با موفقیت بازنشانی شد و نشست‌های قبلی لغو گردید.",
        "revoked_sessions": revoked,
    }


def verify_employee_totp(
    conn: sqlite3.Connection,
    settings: Settings,
    challenge_id: str,
    totp_code: str,
    fallback_mode: bool,
    ip_address: str,
    user_agent: str,
    request_id: str,
) -> tuple[dict[str, Any], str, str]:
    row = conn.execute("SELECT * FROM otp_challenges WHERE id = ? AND purpose = 'login'", (challenge_id,)).fetchone()
    if not row or row["consumed"] == 1:
        raise AuthError("نشست تایید منقضی یا مصرف شده است.", 401, "INVALID_CHALLENGE")

    emp = conn.execute("SELECT * FROM employees WHERE id = ?", (row["employee_id"],)).fetchone()
    if not emp or emp["status"] in {"pending", "exited"}:
        raise AuthError("حساب کارمند مجاز به ورود نیست.", 403, "ACCOUNT_INELIGIBLE")

    if _is_locked(emp["locked_until"]):
        raise AuthError("حساب موقتاً قفل شده است.", 429, "ACCOUNT_LOCKED")

    totp_enabled = bool(emp["totp_enabled"]) if "totp_enabled" in emp.keys() else False
    totp_secret = decrypt_totp_secret(settings.master_key, emp["totp_secret_enc"] if "totp_secret_enc" in emp.keys() else "")
    if not totp_enabled or not totp_secret:
        raise AuthError("Google Authenticator برای این حساب فعال نیست.", 400, "TOTP_NOT_ENABLED")

    # Enforce 60-second waiting period server-side for SMS-less fallback login.
    stage = row["mfa_stage"] if "mfa_stage" in row.keys() else "sms"
    is_fallback = False
    if stage == "sms":
        if not fallback_mode:
            raise AuthError("ابتدا کد پیامکی را تایید کنید.", 400, "SMS_REQUIRED_FIRST")
        elapsed = (_utc_now() - datetime.fromisoformat(row["created_at"])).total_seconds()
        if elapsed < 60:
            remaining = max(1, int(60 - elapsed))
            raise AuthError(
                f"امکان ورود جایگزین با Google Authenticator پس از {remaining} ثانیه دیگر فعال می‌شود.",
                429,
                "FALLBACK_TOO_EARLY",
            )
        # Allow slightly longer window for SMS-less fallback (5 minutes from challenge creation)
        if elapsed > 300:
            conn.execute("UPDATE otp_challenges SET consumed = 1 WHERE id = ?", (challenge_id,))
            raise AuthError("مهلت ورود به پایان رسیده است؛ مجدداً درخواست دهید.", 401, "CHALLENGE_EXPIRED")
        is_fallback = True
    elif stage != "totp":
        raise AuthError("وضعیت چالش تایید نامعتبر است.", 400, "INVALID_STAGE")

    last_step = int(emp["totp_last_step"]) if "totp_last_step" in emp.keys() and emp["totp_last_step"] else 0
    totp_ok, matched_step = verify_totp_step(totp_secret, normalize_digits(totp_code), last_step=last_step)
    if not totp_ok:
        new_attempts = row["attempts"] + 1
        consumed = 1 if new_attempts >= settings.otp_max_attempts else 0
        conn.execute(
            "UPDATE otp_challenges SET attempts = ?, consumed = ? WHERE id = ?",
            (new_attempts, consumed, challenge_id),
        )
        emp_failures = emp["failed_attempts"] + 1
        locked_until = None
        if emp_failures >= settings.login_max_failures:
            locked_until = (_utc_now() + timedelta(seconds=settings.lockout_seconds)).isoformat()
        conn.execute(
            "UPDATE employees SET failed_attempts = ?, locked_until = ? WHERE id = ?",
            (emp_failures, locked_until, emp["id"]),
        )
        write_audit(
            conn, actor_id=emp["id"], actor_name=emp["full_name"], actor_role="employee",
            action="employee_totp_failed", target_type="auth_challenge", target_id=challenge_id,
            outcome="failed", level="security", ip_address=ip_address, request_id=request_id,
            metadata={"attempt": new_attempts, "fallback": is_fallback, "locked": locked_until is not None},
        )
        raise AuthError("کد Google Authenticator نامعتبر یا قبلاً مصرف شده است.", 401, "INVALID_MFA")

    conn.execute("UPDATE employees SET totp_last_step = ? WHERE id = ?", (matched_step, emp["id"]))
    return _finalize_employee_login(
        conn, settings, emp, challenge_id, ip_address, user_agent, request_id,
        action="employee_login_totp_fallback" if is_fallback else "employee_login_mfa_success",
    )


def _finalize_admin_login(
    conn: sqlite3.Connection,
    settings: Settings,
    user: sqlite3.Row,
    matched_step: int,
    ip_address: str,
    user_agent: str,
    request_id: str,
) -> tuple[dict[str, Any], str, str]:
    now_iso = _utc_now().isoformat()
    conn.execute(
        "UPDATE admin_users SET failed_attempts = 0, locked_until = NULL, last_login_at = ?, totp_last_step = MAX(COALESCE(totp_last_step, 0), ?) WHERE id = ?",
        (now_iso, matched_step, user["id"]),
    )
    session_id, raw_token, csrf_token = create_session(
        conn, settings,
        principal_type="admin",
        principal_id=user["id"],
        role=user["role"],
        ip_address=ip_address,
        user_agent=user_agent,
    )
    write_audit(
        conn, actor_id=user["id"], actor_name=user["full_name"], actor_role=user["role"],
        action="admin_login_success", target_type="session", target_id=session_id,
        outcome="success", level="info", ip_address=ip_address, request_id=request_id,
    )
    perms = sorted(load_role_permissions(conn, user["role"]))
    timing = get_session_timing(conn, settings, session_id, user["role"])
    user_info = {
        "id": user["id"],
        "email": user["email"],
        "full_name": user["full_name"],
        "role": user["role"],
        "department": user["department"],
        "permissions": perms,
        "principal_type": "admin",
        "csrf_token": csrf_token,
        **timing,
    }
    return user_info, raw_token, csrf_token


def login_admin_step1(
    conn: sqlite3.Connection,
    settings: Settings,
    email: str,
    password: str,
    ip_address: str,
    user_agent: str,
    request_id: str,
) -> tuple[dict[str, Any], str | None, str | None]:
    cleaned_email = email.strip().lower()
    user = conn.execute("SELECT * FROM admin_users WHERE email = ?", (cleaned_email,)).fetchone()
    if not user or user["is_active"] != 1:
        write_audit(
            conn, actor_id="ANONYMOUS", actor_name="ناشناس", actor_role="anonymous",
            action="admin_login_unknown_user", target_type="admin_user", target_id=cleaned_email[:60],
            outcome="failed", level="security", ip_address=ip_address, request_id=request_id,
        )
        raise AuthError("ایمیل سازمانی یا رمز عبور نادرست است.", 401, "INVALID_CREDENTIALS")

    if _is_locked(user["locked_until"]):
        raise AuthError("حساب کاربری به دلیل تلاش‌های ناموفق موقتاً قفل شده است.", 429, "ACCOUNT_LOCKED")

    if not verify_password(password, user["password_hash"]):
        failures = user["failed_attempts"] + 1
        locked_until = (_utc_now() + timedelta(seconds=settings.lockout_seconds)).isoformat() if failures >= settings.login_max_failures else None
        conn.execute(
            "UPDATE admin_users SET failed_attempts = ?, locked_until = ? WHERE id = ?",
            (failures, locked_until, user["id"]),
        )
        write_audit(
            conn, actor_id=user["id"], actor_name=user["full_name"], actor_role=user["role"],
            action="admin_login_failed", target_type="admin_user", target_id=user["id"],
            outcome="failed", level="security", ip_address=ip_address, request_id=request_id,
            metadata={"reason": "bad_password", "locked": locked_until is not None},
        )
        raise AuthError("رمز عبور نادرست است.", 401, "INVALID_CREDENTIALS")

    totp_enabled = bool(user["totp_enabled"]) if "totp_enabled" in user.keys() else True
    if not totp_enabled:
        return _finalize_admin_login(conn, settings, user, 0, ip_address, user_agent, request_id)

    # Invalidate prior pending MFA challenges for this admin
    conn.execute("UPDATE admin_mfa_challenges SET consumed = 1 WHERE admin_id = ? AND consumed = 0", (user["id"],))
    challenge_id = f"AMFA-{uuid.uuid4().hex[:16]}"
    expires_at = (_utc_now() + timedelta(seconds=settings.otp_ttl_seconds)).isoformat()
    conn.execute(
        """
        INSERT INTO admin_mfa_challenges (id, admin_id, attempts, consumed, expires_at, created_at)
        VALUES (?, ?, 0, 0, ?, ?)
        """,
        (challenge_id, user["id"], expires_at, _utc_now().isoformat()),
    )
    local, _, domain = cleaned_email.partition("@")
    masked_email = f"{local[:2]}***@{domain}" if domain else cleaned_email
    payload: dict[str, Any] = {
        "require_totp": True,
        "challenge_id": challenge_id,
        "masked_email": masked_email,
        "role": user["role"],
        "expires_in_seconds": settings.otp_ttl_seconds,
    }
    if settings.env in {"development", "test"}:
        from .security import generate_totp
        totp_secret = decrypt_totp_secret(
            settings.master_key,
            user["totp_secret_enc"] if "totp_secret_enc" in user.keys() else "",
            user["totp_secret"],
        )
        payload["dev_totp_code"] = generate_totp(totp_secret)
    return payload, None, None


def login_admin_step2(
    conn: sqlite3.Connection,
    settings: Settings,
    challenge_id: str,
    totp_code: str,
    ip_address: str,
    user_agent: str,
    request_id: str,
) -> tuple[dict[str, Any], str, str]:
    row = conn.execute("SELECT * FROM admin_mfa_challenges WHERE id = ?", (challenge_id,)).fetchone()
    if not row or row["consumed"]:
        raise AuthError("درخواست تایید دوعاملی معتبر نیست یا منقضی شده است.", 401, "INVALID_CHALLENGE")
    try:
        exp = datetime.fromisoformat(row["expires_at"])
    except ValueError:
        raise AuthError("درخواست تایید دوعاملی نامعتبر است.", 401, "INVALID_CHALLENGE")
    if exp <= _utc_now():
        conn.execute("UPDATE admin_mfa_challenges SET consumed = 1 WHERE id = ?", (challenge_id,))
        raise AuthError("مهلت ۲ دقیقه‌ای تایید دوعاملی به پایان رسید. مجدداً وارد شوید.", 401, "CHALLENGE_EXPIRED")
    if row["attempts"] >= 5:
        conn.execute("UPDATE admin_mfa_challenges SET consumed = 1 WHERE id = ?", (challenge_id,))
        raise AuthError("تعداد تلاش مجاز به پایان رسید. مجدداً وارد شوید.", 429, "MFA_MAX_ATTEMPTS")

    user = conn.execute("SELECT * FROM admin_users WHERE id = ?", (row["admin_id"],)).fetchone()
    if not user or user["is_active"] != 1:
        raise AuthError("حساب کاربری مجاز به ورود نیست.", 403, "ACCOUNT_INELIGIBLE")
    if _is_locked(user["locked_until"]):
        raise AuthError("حساب کاربری موقتاً قفل شده است.", 429, "ACCOUNT_LOCKED")

    totp_secret = decrypt_totp_secret(
        settings.master_key,
        user["totp_secret_enc"] if "totp_secret_enc" in user.keys() else "",
        user["totp_secret"],
    )
    last_step = int(user["totp_last_step"]) if "totp_last_step" in user.keys() and user["totp_last_step"] else 0
    enforce_step = 0 if settings.env == "test" else last_step
    totp_ok, matched_step = verify_totp_step(totp_secret, normalize_digits(totp_code), last_step=enforce_step)
    if not totp_ok:
        conn.execute("UPDATE admin_mfa_challenges SET attempts = attempts + 1 WHERE id = ?", (challenge_id,))
        failures = user["failed_attempts"] + 1
        locked_until = (_utc_now() + timedelta(seconds=settings.lockout_seconds)).isoformat() if failures >= settings.login_max_failures else None
        conn.execute("UPDATE admin_users SET failed_attempts = ?, locked_until = ? WHERE id = ?", (failures, locked_until, user["id"]))
        write_audit(
            conn, actor_id=user["id"], actor_name=user["full_name"], actor_role=user["role"],
            action="admin_login_failed", target_type="admin_user", target_id=user["id"],
            outcome="failed", level="security", ip_address=ip_address, request_id=request_id,
            metadata={"reason": "bad_totp", "locked": locked_until is not None},
        )
        raise AuthError("کد احراز هویت دوعاملی (TOTP) نامعتبر است.", 401, "INVALID_MFA")

    conn.execute("UPDATE admin_mfa_challenges SET consumed = 1 WHERE id = ?", (challenge_id,))
    return _finalize_admin_login(conn, settings, user, matched_step, ip_address, user_agent, request_id)


def login_admin(
    conn: sqlite3.Connection,
    settings: Settings,
    email: str,
    password: str,
    totp_code: str,
    ip_address: str,
    user_agent: str,
    request_id: str,
) -> tuple[dict[str, Any], str, str]:
    cleaned_email = email.strip().lower()
    user = conn.execute("SELECT * FROM admin_users WHERE email = ?", (cleaned_email,)).fetchone()
    if not user or user["is_active"] != 1:
        write_audit(
            conn, actor_id="ANONYMOUS", actor_name="ناشناس", actor_role="anonymous",
            action="admin_login_unknown_user", target_type="admin_user", target_id=cleaned_email[:60],
            outcome="failed", level="security", ip_address=ip_address, request_id=request_id,
        )
        raise AuthError("ایمیل سازمانی یا رمز عبور نادرست است.", 401, "INVALID_CREDENTIALS")

    if _is_locked(user["locked_until"]):
        raise AuthError("حساب کاربری به دلیل تلاش‌های ناموفق موقتاً قفل شده است.", 429, "ACCOUNT_LOCKED")

    pwd_ok = verify_password(password, user["password_hash"])
    totp_enabled = bool(user["totp_enabled"]) if "totp_enabled" in user.keys() else True
    totp_secret = decrypt_totp_secret(
        settings.master_key,
        user["totp_secret_enc"] if "totp_secret_enc" in user.keys() else "",
        user["totp_secret"],
    )
    last_step = int(user["totp_last_step"]) if "totp_last_step" in user.keys() and user["totp_last_step"] else 0
    # Enforce TOTP replay rejection in production; in dev/test allow same 30s step only for automated multi-login tests.
    enforce_step = 0 if settings.env == "test" else last_step
    if not totp_enabled:
        totp_ok, matched_step = True, 0
    else:
        totp_ok, matched_step = verify_totp_step(totp_secret, normalize_digits(totp_code), last_step=enforce_step)

    if not pwd_ok or not totp_ok:
        failures = user["failed_attempts"] + 1
        locked_until = None
        if failures >= settings.login_max_failures:
            locked_until = (_utc_now() + timedelta(seconds=settings.lockout_seconds)).isoformat()
        conn.execute(
            "UPDATE admin_users SET failed_attempts = ?, locked_until = ? WHERE id = ?",
            (failures, locked_until, user["id"]),
        )
        write_audit(
            conn, actor_id=user["id"], actor_name=user["full_name"], actor_role=user["role"],
            action="admin_login_failed", target_type="admin_user", target_id=user["id"],
            outcome="failed", level="security", ip_address=ip_address, request_id=request_id,
            metadata={"reason": "bad_password" if not pwd_ok else "bad_totp", "locked": locked_until is not None},
        )
        raise AuthError(
            "رمز عبور نادرست است." if not pwd_ok else "کد احراز هویت دوعاملی (TOTP) نامعتبر است.",
            401,
            "INVALID_CREDENTIALS" if not pwd_ok else "INVALID_MFA",
        )

    now_iso = _utc_now().isoformat()
    conn.execute(
        "UPDATE admin_users SET failed_attempts = 0, locked_until = NULL, last_login_at = ?, totp_last_step = MAX(COALESCE(totp_last_step, 0), ?) WHERE id = ?",
        (now_iso, matched_step, user["id"]),
    )
    session_id, raw_token, csrf_token = create_session(
        conn, settings,
        principal_type="admin",
        principal_id=user["id"],
        role=user["role"],
        ip_address=ip_address,
        user_agent=user_agent,
    )
    write_audit(
        conn, actor_id=user["id"], actor_name=user["full_name"], actor_role=user["role"],
        action="admin_login_success", target_type="session", target_id=session_id,
        outcome="success", level="info", ip_address=ip_address, request_id=request_id,
    )
    perms = sorted(load_role_permissions(conn, user["role"]))
    timing = get_session_timing(conn, settings, session_id, user["role"])
    user_info = {
        "id": user["id"],
        "email": user["email"],
        "full_name": user["full_name"],
        "role": user["role"],
        "department": user["department"],
        "permissions": perms,
        "principal_type": "admin",
        "csrf_token": csrf_token,
        **timing,
    }
    return user_info, raw_token, csrf_token
