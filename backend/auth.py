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
    generate_opaque_token,
    generate_otp_code,
    hash_token,
    hmac_hex,
    normalize_digits,
    verify_hmac_hex,
    verify_password,
    verify_totp,
)


class AuthError(Exception):
    def __init__(self, message: str, status_code: int = 401, code: str = "UNAUTHORIZED"):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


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
    expires_at = (now + timedelta(seconds=settings.session_ttl_seconds)).isoformat()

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

    if now >= expires_at or (now - last_seen).total_seconds() > settings.session_idle_seconds:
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

    # Invalidate any unconsumed OTP for this employee
    conn.execute(
        "UPDATE otp_challenges SET consumed = 1 WHERE employee_id = ? AND consumed = 0",
        (emp["id"],),
    )
    otp_code = generate_otp_code()
    challenge_id = f"OTP-{uuid.uuid4().hex[:14]}"
    otp_digest = hmac_hex(settings.master_key, f"{challenge_id}:{otp_code}")
    expires_at = (_utc_now() + timedelta(seconds=settings.otp_ttl_seconds)).isoformat()

    conn.execute(
        """
        INSERT INTO otp_challenges (id, employee_id, otp_digest, attempts, consumed, expires_at, created_at)
        VALUES (?, ?, ?, 0, 0, ?, ?)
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
    }
    if settings.env in {"development", "test"}:
        payload["dev_otp_code"] = otp_code
    return payload


def verify_employee_otp(
    conn: sqlite3.Connection,
    settings: Settings,
    challenge_id: str,
    otp_code: str,
    ip_address: str,
    user_agent: str,
    request_id: str,
) -> tuple[dict[str, Any], str, str]:
    row = conn.execute("SELECT * FROM otp_challenges WHERE id = ?", (challenge_id,)).fetchone()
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

    conn.execute("UPDATE otp_challenges SET consumed = 1 WHERE id = ?", (challenge_id,))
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
        action="employee_login_success", target_type="session", target_id=session_id,
        outcome="success", level="info", ip_address=ip_address, request_id=request_id,
    )
    user_info = {
        "id": emp["id"],
        "full_name": emp["full_name"],
        "role": "employee",
        "department": emp["department"],
        "job_title": emp["job_title"],
        "status": emp["status"],
        "principal_type": "employee",
        "csrf_token": csrf_token,
    }
    return user_info, raw_token, csrf_token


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
    totp_ok = verify_totp(user["totp_secret"], normalize_digits(totp_code))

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
        "UPDATE admin_users SET failed_attempts = 0, locked_until = NULL, last_login_at = ? WHERE id = ?",
        (now_iso, user["id"]),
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
    user_info = {
        "id": user["id"],
        "email": user["email"],
        "full_name": user["full_name"],
        "role": user["role"],
        "department": user["department"],
        "permissions": perms,
        "principal_type": "admin",
        "csrf_token": csrf_token,
    }
    return user_info, raw_token, csrf_token
