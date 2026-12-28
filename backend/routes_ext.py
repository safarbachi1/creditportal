"""Extended API routes: registration, password reset, SMS (Kavenegar/Melipayamak), reminders,
notifications, email marketing/SMTP, support responder & tickets, dynamic RBAC, full CRUD, and reports."""

from __future__ import annotations

import csv
import io
import json
import re
import secrets
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from .adapters.email_sender import render_email_template, send_email
from .adapters.sms_gateways import send_sms
from .audit import write_audit
from .auth import AuthError, Principal, require_any_permission, require_permission, revoke_all_principal_sessions, verify_employee_otp
from .config import PERMISSION_CATALOG, Settings
from .db import atomic
from .jalali import JALALI_MONTHS, find_nearest_event, tehran_today_info
from .ledger import LedgerError
from .openapi import build_openapi_spec
from .qr import render_qr_svg
from .security import (
    EMAIL_RE,
    MOBILE_RE,
    NATIONAL_ID_RE,
    URL_RE,
    blind_index,
    build_otpauth_uri,
    csv_safe_cell,
    decrypt_field,
    decrypt_totp_secret,
    encrypt_field,
    encrypt_totp_secret,
    generate_provider_alias,
    generate_totp,
    generate_totp_secret,
    hash_password,
    hash_token,
    mask_mobile,
    mask_national_id,
    normalize_digits,
    reject_unknown_keys,
    require_amount_toman,
    require_positive_int,
    require_str,
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _create_notification(
    conn: sqlite3.Connection,
    *,
    recipient_type: str,
    recipient_id: str,
    title: str,
    body: str,
    category: str = "system",
    severity: str = "info",
    created_by: str = "SYSTEM",
) -> str:
    nid = f"NTF-{uuid.uuid4().hex[:8].upper()}"
    conn.execute(
        """
        INSERT INTO notifications (
            id, recipient_type, recipient_id, title, body, category, severity, created_by, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (nid, recipient_type, recipient_id, title[:120], body[:500], category[:40], severity, created_by[:80], _now_iso()),
    )
    return nid


def _dispatch_sms_event(
    conn: sqlite3.Connection,
    settings: Settings,
    event_key: str,
    receptor: str,
    tokens: list[str],
) -> dict[str, Any]:
    cfg = conn.execute("SELECT * FROM sms_settings WHERE id = 1").fetchone()
    tpl = conn.execute("SELECT * FROM sms_templates WHERE event_key = ?", (event_key,)).fetchone()
    if not cfg or cfg["enabled"] != 1:
        return {"ok": False, "skipped": True, "reason": "sms_disabled"}
    if not tpl or tpl["is_active"] != 1:
        return {"ok": False, "skipped": True, "reason": "template_inactive"}

    api_key = decrypt_field(settings.master_key, cfg["kavenegar_api_key_enc"], "sms") if cfg["kavenegar_api_key_enc"] else ""
    mpy_pwd = decrypt_field(settings.master_key, cfg["melipayamak_password_enc"], "sms") if cfg["melipayamak_password_enc"] else ""
    provider = cfg["active_provider"]
    res = send_sms(
        provider=provider,
        mode=cfg["mode"],
        receptor=receptor,
        tokens=tokens,
        api_key=api_key,
        username=cfg["melipayamak_username"],
        password=mpy_pwd,
        sender_line=cfg["kavenegar_sender"] if provider == "kavenegar" else cfg["melipayamak_sender"],
        kavenegar_template=tpl["kavenegar_template"],
        melipayamak_body_id=tpl["melipayamak_body_id"],
        raw_text=tpl["raw_text"],
        use_pattern=bool(tpl["use_pattern"]),
    )
    conn.execute(
        """
        INSERT INTO sms_logs (
            provider, mode, event_key, recipient_masked, template_ref,
            status, provider_message_id, request_preview_json, response_preview_json, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            res.provider, res.mode, event_key, mask_mobile(receptor),
            tpl["kavenegar_template"] if provider == "kavenegar" else tpl["melipayamak_body_id"],
            "sent" if res.ok else f"failed:{res.status_text}",
            res.message_id,
            json.dumps(res.request_preview, ensure_ascii=False),
            json.dumps(res.response_preview, ensure_ascii=False),
            _now_iso(),
        ),
    )
    return {
        "ok": res.ok,
        "provider": res.provider,
        "mode": res.mode,
        "endpoint": res.endpoint,
        "message_id": res.message_id,
        "status_text": res.status_text,
        "response": res.response_preview,
    }


def _dispatch_email_single(
    conn: sqlite3.Connection,
    settings: Settings,
    to_email: str,
    subject: str,
    html_body: str,
    campaign_id: str | None = None,
) -> dict[str, Any]:
    cfg = conn.execute("SELECT * FROM email_settings WHERE id = 1").fetchone()
    if not cfg or cfg["enabled"] != 1:
        return {"ok": False, "skipped": True, "reason": "email_disabled"}
    pwd = decrypt_field(settings.master_key, cfg["password_enc"], "email") if cfg["password_enc"] else ""
    res = send_email(
        mode=cfg["mode"],
        smtp_host=cfg["smtp_host"],
        smtp_port=int(cfg["smtp_port"]),
        use_tls=bool(cfg["use_tls"]),
        username=cfg["username"],
        password=pwd,
        from_name=cfg["from_name"],
        from_email=cfg["from_email"],
        to_email=to_email,
        subject=subject,
        html_body=html_body,
    )
    masked = to_email[:2] + "***@" + to_email.split("@")[-1] if "@" in to_email else "***"
    conn.execute(
        """
        INSERT INTO email_logs (campaign_id, recipient_masked, subject, mode, status, message_id, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (campaign_id, masked, subject[:200], res.mode, "sent" if res.ok else res.status_text, res.message_id, _now_iso()),
    )
    return {"ok": res.ok, "mode": res.mode, "message_id": res.message_id, "status_text": res.status_text}


def _match_faq(conn: sqlite3.Connection, question_text: str) -> dict[str, Any] | None:
    """Keyword/token scoring over public non-confidential knowledge base entries."""
    norm = normalize_digits(question_text).lower().strip()
    tokens = {t for t in re.split(r"[\s,،.؟?!؛:\-/()]+", norm) if len(t) >= 2}
    if not tokens:
        return None
    rows = conn.execute("SELECT * FROM faq_items WHERE is_active = 1 AND is_public = 1").fetchall()
    best_row = None
    best_score = 0.0
    for r in rows:
        haystack = f"{r['question']} {r['keywords']} {r['category']}".lower()
        kw_tokens = {t for t in re.split(r"[\s,،.؟?!؛:\-/()]+", haystack) if len(t) >= 2}
        if not kw_tokens:
            continue
        overlap = len(tokens & kw_tokens)
        substr_hits = sum(1 for t in tokens if len(t) >= 3 and t in haystack)
        score = overlap * 2.0 + substr_hits * 1.0
        if score > best_score:
            best_score = score
            best_row = r
    if best_row and best_score >= 2.0:
        conn.execute("UPDATE faq_items SET hit_count = hit_count + 1 WHERE id = ?", (best_row["id"],))
        return {
            "id": best_row["id"],
            "category": best_row["category"],
            "question": best_row["question"],
            "answer": best_row["answer"],
            "score": best_score,
        }
    return None


def _build_csv(headers: list[str], rows: list[list[Any]]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(headers)
    for row in rows:
        w.writerow([csv_safe_cell(x) for x in row])
    return buf.getvalue()


def _visible_notifications_for_principal(conn: sqlite3.Connection, principal: Principal) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT n.*,
               CASE WHEN nr.read_at IS NOT NULL THEN 1 ELSE 0 END AS is_read
        FROM notifications n
        LEFT JOIN notification_reads nr
          ON nr.notification_id = n.id
         AND nr.principal_type = ?
         AND nr.principal_id = ?
        WHERE n.recipient_type = 'all'
           OR (n.recipient_type = 'role' AND n.recipient_id = ?)
           OR (n.recipient_type = 'department' AND n.recipient_id = ?)
           OR (n.recipient_type = ? AND n.recipient_id = ?)
        ORDER BY n.created_at DESC
        LIMIT 80
        """,
        (
            principal.principal_type,
            principal.principal_id,
            principal.role,
            principal.department,
            principal.principal_type,
            principal.principal_id,
        ),
    ).fetchall()
    return [{**dict(r), "is_read": bool(r["is_read"])} for r in rows]


def handle_extended_route(
    *,
    conn: sqlite3.Connection,
    settings: Settings,
    method: str,
    path: str,
    query: dict[str, list[str]],
    principal: Principal | None,
    ip: str,
    rid: str,
    read_json: Callable[[], tuple[dict[str, Any], str]],
    send_json: Callable[..., None],
    send_csv: Callable[[str, str], None],
    verify_csrf: Callable[[Principal | None], None],
    check_limit: Callable[[str, int, int], bool],
) -> bool:
    """Return True if request matched an extended route and a response was sent."""

    # =========================================================================
    # OPENAPI 3.0 SPEC, LIVE JALALI CALENDAR/EVENTS/HADITH & MOBILE TOKEN LOGIN
    # =========================================================================
    if method == "GET" and path == "/api/v1/openapi.json":
        send_json(200, build_openapi_spec())
        return True

    if method == "GET" and path == "/api/v1/public/today":
        today = tehran_today_info()
        jm, jd = int(today["jalali_month"]), int(today["jalali_day"])
        events = [dict(r) for r in conn.execute("SELECT * FROM calendar_events WHERE is_active = 1 ORDER BY jalali_month, jalali_day").fetchall()]
        today_events = [
            {**e, "date_label": f"{e['jalali_day']} {JALALI_MONTHS[int(e['jalali_month'])]}"}
            for e in events if int(e["jalali_month"]) == jm and int(e["jalali_day"]) == jd
        ]
        nearest = find_nearest_event(events, jm, jd)
        hadiths = [dict(r) for r in conn.execute("SELECT * FROM hadiths WHERE is_active = 1 ORDER BY id ASC").fetchall()]
        chosen_hadith = hadiths[int(today["day_of_year"]) % len(hadiths)] if hadiths else None
        nearest_payload = None
        if nearest:
            nearest_payload = {
                **nearest,
                "date_label": f"{nearest['jalali_day']} {JALALI_MONTHS[int(nearest['jalali_month'])]}",
            }
        # Sort upcoming events relative to today
        upcoming_sorted = []
        for e in events:
            em, ed = int(e["jalali_month"]), int(e["jalali_day"])
            ev_doy = (em - 1) * 31 + ed if em <= 6 else 186 + (em - 7) * 30 + ed
            cur_doy = (jm - 1) * 31 + jd if jm <= 6 else 186 + (jm - 7) * 30 + jd
            delta = ev_doy - cur_doy
            if delta < 0:
                delta += 365
            upcoming_sorted.append((delta, {**e, "days_until": delta, "date_label": f"{e['jalali_day']} {JALALI_MONTHS[em]}"}))
        upcoming_sorted.sort(key=lambda x: x[0])
        send_json(200, {
            "today": today,
            "today_events": today_events,
            "nearest_event": nearest_payload,
            "hadith": chosen_hadith,
            "hadiths": [{"id": x["id"], "text": x["text"], "source": x["source"]} for x in hadiths],
            "upcoming_events": [item for _, item in upcoming_sorted[:8]],
        })
        return True

    if method == "GET" and path == "/api/v1/public/org-units":
        rows = conn.execute(
            "SELECT id, code, name, unit_type, parent_id, manager_name, sort_order FROM org_units WHERE is_active = 1 ORDER BY sort_order, name"
        ).fetchall()
        send_json(200, {"units": [dict(r) for r in rows]})
        return True

    if method == "POST" and path == "/api/v1/auth/employee/token-login":
        if not check_limit(f"toklogin:{ip}", settings.rate_limit_auth_per_min, 60):
            return True
        body, _ = read_json()
        reject_unknown_keys(body, frozenset({"challenge_id", "otp_code"}))
        ch_id = require_str(body, "challenge_id", 4, 48)
        code = require_str(body, "otp_code", 6, 8)
        user_info, raw_token, _ = verify_employee_otp(conn, settings, ch_id, code, ip, "mobile-app", rid)
        send_json(200, {
            "token_type": "Bearer",
            "access_token": raw_token,
            "expires_in": settings.session_ttl_seconds,
            "user": user_info,
        })
        return True

    # =========================================================================
    # PUBLIC: Self-registration, Forgot/Reset Password, Support Widget & FAQ
    # =========================================================================
    if method == "POST" and path == "/api/v1/auth/employee/register":
        if not check_limit(f"reg:{ip}", settings.rate_limit_register_per_min, 60):
            return True
        body, _ = read_json()
        reject_unknown_keys(body, frozenset({"full_name", "national_id", "mobile", "department", "job_title"}))
        full_name = require_str(body, "full_name", 3, 80)
        nat = normalize_digits(require_str(body, "national_id", 10, 10))
        if not NATIONAL_ID_RE.match(nat):
            raise ValueError("کد ملی باید ۱۰ رقم باشد.")
        mob = normalize_digits(require_str(body, "mobile", 11, 11))
        if not MOBILE_RE.match(mob):
            raise ValueError("شماره موبایل باید با 09 شروع شود و ۱۱ رقم باشد.")
        dept = require_str(body, "department", 2, 60)
        title = require_str(body, "job_title", 2, 60) if "job_title" in body else "کارشناس"

        emp_id = f"EMP-{uuid.uuid4().hex[:6].upper()}"
        now_iso = _now_iso()
        mk = settings.master_key
        with atomic(conn):
            idx = blind_index(mk, nat, "national_id")
            if conn.execute("SELECT id FROM employees WHERE national_id_idx = ?", (idx,)).fetchone():
                raise LedgerError("درخواست یا حساب برای این کد ملی قبلاً ثبت شده است.", 409, "DUPLICATE_NATIONAL_ID")
            pol = conn.execute("SELECT id, max_limit_toman FROM policies ORDER BY max_limit_toman ASC LIMIT 1").fetchone()
            pol_id = pol["id"] if pol else "POL-SILVER"
            limit_toman = pol["max_limit_toman"] if pol else 60_000_000
            conn.execute(
                """
                INSERT INTO employees (
                    id, full_name, national_id_enc, national_id_idx, national_id_masked,
                    mobile_enc, mobile_idx, mobile_masked, department, job_title,
                    status, rasa_id, policy_id, total_limit_toman, valid_until,
                    debt_toman, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', NULL, ?, ?, '1406/12/29', 0, ?, ?)
                """,
                (
                    emp_id, full_name,
                    encrypt_field(mk, nat, "national_id"), idx, mask_national_id(nat),
                    encrypt_field(mk, mob, "mobile"), blind_index(mk, mob, "mobile"), mask_mobile(mob),
                    dept, title, pol_id, limit_toman, now_iso, now_iso,
                ),
            )
            provs = conn.execute("SELECT id FROM providers WHERE status != 'disabled' ORDER BY id").fetchall()
            if provs:
                base = limit_toman // len(provs)
                for i, pr in enumerate(provs):
                    alloc = base + (limit_toman - base * len(provs) if i == 0 else 0)
                    conn.execute(
                        """
                        INSERT INTO employee_provider_shares (
                            employee_id, provider_id, allocated_toman, used_toman, reserved_toman,
                            alias_id, alias_status, updated_at
                        ) VALUES (?, ?, ?, 0, 0, NULL, 'pending', ?)
                        """,
                        (emp_id, pr["id"], alloc, now_iso),
                    )
            _create_notification(
                conn, recipient_type="role", recipient_id="hr",
                title="درخواست عضویت جدید", body=f"درخواست {full_name} ({dept}) با کد {emp_id} ثبت شد.",
                category="employee", severity="info", created_by="SYSTEM",
            )
            write_audit(
                conn, actor_id=emp_id, actor_name=full_name, actor_role="applicant",
                action="employee_self_registered", target_type="employee", target_id=emp_id,
                outcome="success", level="info", ip_address=ip, request_id=rid,
            )
        send_json(201, {"request_id": emp_id, "status": "pending", "message": "درخواست عضویت ثبت و به منابع انسانی ارجاع شد."})
        return True

    if method == "POST" and path == "/api/v1/auth/admin/forgot-password":
        if not check_limit(f"forgot:{ip}", settings.rate_limit_forgot_per_min, 60):
            return True
        body, _ = read_json()
        reject_unknown_keys(body, frozenset({"email"}))
        email = require_str(body, "email", 5, 120).lower()
        if not EMAIL_RE.match(email):
            raise ValueError("فرمت ایمیل نامعتبر است.")
        # Always enforce per-email rate limit and return identical message (prevents user enumeration).
        if not check_limit(f"forgot_email:{hash_token(email)[:16]}", 3, 600):
            return True
        resp: dict[str, Any] = {"ok": True, "message": "در صورت وجود حساب فعال، دستورالعمل بازیابی ارسال می‌شود."}
        with atomic(conn):
            user = conn.execute("SELECT id, full_name, email FROM admin_users WHERE email = ? AND is_active = 1", (email,)).fetchone()
            if user:
                raw_reset = secrets.token_urlsafe(24)
                conn.execute("UPDATE password_reset_tokens SET used = 1 WHERE admin_user_id = ? AND used = 0", (user["id"],))
                conn.execute(
                    """
                    INSERT INTO password_reset_tokens (id, admin_user_id, token_hash, used, expires_at, created_at)
                    VALUES (?, ?, ?, 0, ?, ?)
                    """,
                    (
                        f"RST-{uuid.uuid4().hex[:10]}", user["id"], hash_token(raw_reset),
                        (datetime.now(timezone.utc) + timedelta(minutes=15)).isoformat(), _now_iso(),
                    ),
                )
                _dispatch_email_single(
                    conn, settings, user["email"], "بازیابی رمز عبور پنل مدیریت سازمان",
                    f"<div dir='rtl'>کد بازیابی: <strong>{raw_reset}</strong> (اعتبار: ۱۵ دقیقه)</div>",
                )
                write_audit(
                    conn, actor_id=user["id"], actor_name=user["full_name"], actor_role="admin",
                    action="admin_password_reset_requested", target_type="admin_user", target_id=user["id"],
                    outcome="success", level="security", ip_address=ip, request_id=rid,
                )
                if settings.env in {"development", "test"}:
                    resp["dev_reset_token"] = raw_reset
        send_json(200, resp)
        return True

    if method == "POST" and path == "/api/v1/auth/admin/reset-password":
        if not check_limit(f"reset:{ip}", settings.rate_limit_forgot_per_min, 60):
            return True
        body, _ = read_json()
        reject_unknown_keys(body, frozenset({"token", "new_password"}))
        raw_tok = require_str(body, "token", 12, 128)
        new_pwd = require_str(body, "new_password", 10, 128)
        tok_hash = hash_token(raw_tok)
        with atomic(conn):
            row = conn.execute("SELECT * FROM password_reset_tokens WHERE token_hash = ? AND used = 0", (tok_hash,)).fetchone()
            if not row or datetime.now(timezone.utc) > datetime.fromisoformat(row["expires_at"]):
                raise AuthError("توکن بازیابی نامعتبر یا منقضی شده است.", 400, "INVALID_RESET_TOKEN")
            conn.execute("UPDATE password_reset_tokens SET used = 1 WHERE id = ?", (row["id"],))
            conn.execute(
                "UPDATE admin_users SET password_hash = ?, failed_attempts = 0, locked_until = NULL WHERE id = ?",
                (hash_password(new_pwd), row["admin_user_id"]),
            )
            revoke_all_principal_sessions(conn, "admin", row["admin_user_id"])
            write_audit(
                conn, actor_id=row["admin_user_id"], actor_name="admin", actor_role="admin",
                action="admin_password_reset_completed", target_type="admin_user", target_id=row["admin_user_id"],
                outcome="success", level="security", ip_address=ip, request_id=rid,
            )
        send_json(200, {"ok": True, "message": "رمز عبور تغییر یافت و نشست‌های قبلی ابطال شدند."})
        return True

    if method == "GET" and path == "/api/v1/support/public-config":
        cfg = conn.execute("SELECT * FROM support_settings WHERE id = 1").fetchone()
        faqs = conn.execute(
            "SELECT id, category, question, answer FROM faq_items WHERE is_active = 1 AND is_public = 1 ORDER BY hit_count DESC, id ASC LIMIT 8"
        ).fetchall()
        send_json(200, {
            "settings": dict(cfg) if cfg else {"enabled": 1},
            "quick_faqs": [dict(f) for f in faqs],
        })
        return True

    if method == "POST" and path == "/api/v1/support/chat":
        if not check_limit(f"schat:{ip}", settings.rate_limit_support_chat_per_min, 60):
            return True
        body, _ = read_json()
        reject_unknown_keys(body, frozenset({"message", "faq_id"}))
        cfg = conn.execute("SELECT * FROM support_settings WHERE id = 1").fetchone()
        if cfg and cfg["enabled"] != 1:
            send_json(200, {"matched": False, "answer": "پاسخگوی خودکار غیرفعال است.", "suggest_escalate": True})
            return True
        faq_id = body.get("faq_id")
        if faq_id is not None:
            row = conn.execute("SELECT * FROM faq_items WHERE id = ? AND is_active = 1 AND is_public = 1", (int(faq_id),)).fetchone()
            if row:
                conn.execute("UPDATE faq_items SET hit_count = hit_count + 1 WHERE id = ?", (row["id"],))
                send_json(200, {
                    "matched": True,
                    "faq_id": row["id"],
                    "category": row["category"],
                    "question": row["question"],
                    "answer": row["answer"],
                    "suggest_escalate": False,
                })
                return True
        msg = require_str(body, "message", 2, 400)
        hit = _match_faq(conn, msg)
        if hit:
            send_json(200, {"matched": True, **hit, "suggest_escalate": False})
        else:
            send_json(200, {
                "matched": False,
                "answer": cfg["fallback_message"] if cfg else "درخواست شما قابل ارجاع به کارشناس پشتیبانی است.",
                "suggest_escalate": True,
            })
        return True

    if method == "POST" and path == "/api/v1/support/tickets":
        if not check_limit(f"stkt:{ip}", settings.rate_limit_support_ticket_per_min, 60):
            return True
        body, _ = read_json()
        reject_unknown_keys(body, frozenset({
            "requester_name", "contact_phone", "contact_email", "department",
            "category", "subject", "message", "priority", "transcript",
        }))
        req_name = require_str(body, "requester_name", 2, 80)
        phone = normalize_digits(str(body.get("contact_phone") or "")).strip()[:20]
        email = str(body.get("contact_email") or "").strip()[:120]
        if not phone and not email:
            raise ValueError("وارد کردن شماره تماس یا ایمیل الزامی است.")
        subject = require_str(body, "subject", 3, 140)
        message = require_str(body, "message", 3, 1000)
        priority = body.get("priority", "normal")
        if priority not in {"low", "normal", "high"}:
            priority = "normal"
        tkt_id = f"TKT-{uuid.uuid4().hex[:6].upper()}"
        now_iso = _now_iso()
        with atomic(conn):
            conn.execute(
                """
                INSERT INTO support_tickets (
                    id, source, requester_type, requester_id, requester_name,
                    contact_phone, contact_email, department, category, subject,
                    priority, status, created_at, updated_at
                ) VALUES (?, 'widget', ?, ?, ?, ?, ?, ?, ?, ?, ?, 'open', ?, ?)
                """,
                (
                    tkt_id,
                    principal.principal_type if principal else "guest",
                    principal.principal_id if principal else None,
                    req_name, phone, email,
                    str(body.get("department") or (principal.department if principal else ""))[:60],
                    str(body.get("category") or "general")[:40],
                    subject, priority, now_iso, now_iso,
                ),
            )
            transcript = body.get("transcript")
            if isinstance(transcript, list):
                for item in transcript[:20]:
                    if isinstance(item, dict) and item.get("body"):
                        st = item.get("sender_type", "user")
                        if st not in {"user", "auto", "agent"}:
                            st = "user"
                        conn.execute(
                            "INSERT INTO support_messages (ticket_id, sender_type, sender_name, body, created_at) VALUES (?, ?, ?, ?, ?)",
                            (tkt_id, st, str(item.get("sender_name") or req_name)[:60], str(item["body"])[:600], now_iso),
                        )
            conn.execute(
                "INSERT INTO support_messages (ticket_id, sender_type, sender_name, body, created_at) VALUES (?, 'user', ?, ?, ?)",
                (tkt_id, req_name, message, now_iso),
            )
            _create_notification(
                conn, recipient_type="role", recipient_id="support",
                title=f"تیکت جدید پشتیبانی ({tkt_id})", body=f"{req_name}: {subject}",
                category="support", severity="warning" if priority == "high" else "info",
                created_by="SUPPORT_WIDGET",
            )
            write_audit(
                conn, actor_id=principal.principal_id if principal else "GUEST",
                actor_name=req_name, actor_role=principal.role if principal else "guest",
                action="support_ticket_created", target_type="ticket", target_id=tkt_id,
                outcome="success", level="info", ip_address=ip, request_id=rid,
            )
        send_json(201, {"ticket_id": tkt_id, "status": "open"})
        return True

    # Require authenticated session below for protected routes.
    if (
        not path.startswith("/api/v1/notifications")
        and not path.startswith("/api/v1/sidebar/")
        and not path.startswith("/api/v1/employee/tickets")
        and not path.startswith("/api/v1/admin/")
    ):
        return False
    if principal is None:
        raise AuthError("احراز هویت الزامی است.", 401, "UNAUTHENTICATED")
    if method in {"POST", "PUT", "PATCH", "DELETE"}:
        verify_csrf(principal)

    # =========================================================================
    # EMPLOYEE TICKETS HISTORY & REPLIES (BOLA/IDOR Protected)
    # =========================================================================
    if method == "GET" and path == "/api/v1/employee/tickets":
        require_permission(principal, "employee:self:read")
        tickets = conn.execute(
            "SELECT * FROM support_tickets WHERE requester_type = 'employee' AND requester_id = ? ORDER BY updated_at DESC",
            (principal.principal_id,),
        ).fetchall()
        out = []
        for t in tickets:
            msgs = conn.execute("SELECT sender_type, sender_name, body, created_at FROM support_messages WHERE ticket_id = ? ORDER BY id ASC", (t["id"],)).fetchall()
            out.append({**dict(t), "messages": [dict(m) for m in msgs]})
        send_json(200, {"tickets": out})
        return True

    if method == "POST" and path == "/api/v1/employee/tickets":
        require_permission(principal, "employee:self:dispute:create")
        if not check_limit(f"etkt:{principal.principal_id}", settings.rate_limit_support_ticket_per_min, 60):
            return True
        body, _ = read_json()
        subject = require_str(body, "subject", 3, 140)
        message = require_str(body, "message", 3, 1000)
        category = str(body.get("category") or "general")[:40]
        priority = body.get("priority", "normal")
        if priority not in {"low", "normal", "high"}:
            priority = "normal"
        tkt_id = f"TKT-{uuid.uuid4().hex[:6].upper()}"
        now_iso = _now_iso()
        with atomic(conn):
            emp = conn.execute("SELECT mobile_masked FROM employees WHERE id = ?", (principal.principal_id,)).fetchone()
            conn.execute(
                """
                INSERT INTO support_tickets (
                    id, source, requester_type, requester_id, requester_name,
                    contact_phone, contact_email, department, category, subject,
                    priority, status, created_at, updated_at
                ) VALUES (?, 'portal', 'employee', ?, ?, ?, '', ?, ?, ?, ?, 'open', ?, ?)
                """,
                (tkt_id, principal.principal_id, principal.display_name, emp["mobile_masked"] if emp else "", principal.department, category, subject, priority, now_iso, now_iso),
            )
            conn.execute(
                "INSERT INTO support_messages (ticket_id, sender_type, sender_name, body, created_at) VALUES (?, 'user', ?, ?, ?)",
                (tkt_id, principal.display_name, message, now_iso),
            )
            _create_notification(
                conn, recipient_type="role", recipient_id="support",
                title=f"تیکت جدید ({tkt_id})", body=f"{principal.display_name}: {subject}",
                category="support", severity="warning" if priority == "high" else "info", created_by=principal.display_name,
            )
        send_json(201, {"ticket_id": tkt_id, "status": "open"})
        return True

    m_et_rep = re.fullmatch(r"/api/v1/employee/tickets/([A-Za-z0-9\-]+)/reply", path)
    if method == "POST" and m_et_rep:
        require_permission(principal, "employee:self:dispute:create")
        tid = m_et_rep.group(1)
        body, _ = read_json()
        text = require_str(body, "body", 2, 1000)
        now_iso = _now_iso()
        with atomic(conn):
            tkt = conn.execute("SELECT * FROM support_tickets WHERE id = ?", (tid,)).fetchone()
            if not tkt:
                raise LedgerError("تیکت یافت نشد.", 404, "NOT_FOUND")
            if tkt["requester_type"] != "employee" or tkt["requester_id"] != principal.principal_id:
                raise AuthError("دسترسی به این تیکت مجاز نیست.", 403, "BOLA_FORBIDDEN")
            conn.execute(
                "INSERT INTO support_messages (ticket_id, sender_type, sender_name, body, created_at) VALUES (?, 'user', ?, ?, ?)",
                (tid, principal.display_name, text, now_iso),
            )
            conn.execute("UPDATE support_tickets SET status='open', updated_at=? WHERE id=?", (now_iso, tid))
        send_json(200, {"replied": True})
        return True

    # =========================================================================
    # ADMIN: ORGANIZATIONAL CHART (Dynamic Tree + Site-Wide Department Sync)
    # =========================================================================
    if method == "GET" and path == "/api/v1/admin/org-chart":
        require_any_permission(principal, "org_chart:read", "employees:read")
        rows = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM org_units WHERE is_active = 1 ORDER BY sort_order ASC, name ASC"
            ).fetchall()
        ]
        emp_counts = {
            r["department"]: {
                "count": int(r["cnt"] or 0),
                "limit_toman": int(r["lim"] or 0),
            }
            for r in conn.execute(
                """
                SELECT department, COUNT(*) AS cnt, COALESCE(SUM(total_limit_toman), 0) AS lim
                FROM employees
                WHERE archived_at IS NULL
                GROUP BY department
                """
            ).fetchall()
        }
        admin_counts = {
            r["department"]: int(r["cnt"] or 0)
            for r in conn.execute(
                "SELECT department, COUNT(*) AS cnt FROM admin_users WHERE is_active = 1 GROUP BY department"
            ).fetchall()
        }

        nodes_by_id: dict[str, dict[str, Any]] = {}
        for u in rows:
            st = emp_counts.get(u["name"], {"count": 0, "limit_toman": 0})
            nodes_by_id[u["id"]] = {
                **u,
                "direct_employees": st["count"],
                "direct_admins": admin_counts.get(u["name"], 0),
                "direct_limit_toman": st["limit_toman"],
                "children": [],
            }

        roots: list[dict[str, Any]] = []
        for u in rows:
            node = nodes_by_id[u["id"]]
            pid = u.get("parent_id")
            if pid and pid in nodes_by_id and pid != u["id"]:
                nodes_by_id[pid]["children"].append(node)
            else:
                roots.append(node)

        def _rollup(node: dict[str, Any]) -> tuple[int, int, int]:
            emp_sum = int(node["direct_employees"])
            adm_sum = int(node["direct_admins"])
            lim_sum = int(node["direct_limit_toman"])
            for ch in node["children"]:
                ce, ca, cl = _rollup(ch)
                emp_sum += ce
                adm_sum += ca
                lim_sum += cl
            node["total_employees"] = emp_sum
            node["total_admins"] = adm_sum
            node["total_limit_toman"] = lim_sum
            return emp_sum, adm_sum, lim_sum

        for rt in roots:
            _rollup(rt)

        flat_units = [
            {k: v for k, v in nodes_by_id[u["id"]].items() if k != "children"}
            for u in rows
        ]
        total_emps = conn.execute("SELECT COUNT(*) AS c FROM employees WHERE archived_at IS NULL").fetchone()["c"]
        send_json(200, {
            "units": flat_units,
            "tree": roots,
            "summary": {
                "total_units": len(flat_units),
                "deputies": sum(1 for u in flat_units if u["unit_type"] == "deputy"),
                "departments": sum(1 for u in flat_units if u["unit_type"] in {"directorate", "department", "team"}),
                "total_employees": int(total_emps),
            },
        })
        return True

    if method == "POST" and path == "/api/v1/admin/org-units":
        require_any_permission(principal, "org_chart:manage", "employees:edit")
        body, _ = read_json()
        reject_unknown_keys(body, frozenset({"code", "name", "unit_type", "parent_id", "manager_name", "description", "sort_order"}))
        name = require_str(body, "name", 2, 80)
        code = require_str(body, "code", 2, 24).upper()
        utype = str(body.get("unit_type") or "department")
        if utype not in {"executive", "deputy", "directorate", "department", "team"}:
            raise ValueError("نوع واحد سازمانی نامعتبر است.")
        parent_id = (str(body.get("parent_id") or "").strip()) or None
        if parent_id and not conn.execute("SELECT id FROM org_units WHERE id = ? AND is_active = 1", (parent_id,)).fetchone():
            raise ValueError("واحد بالادستی انتخاب‌شده وجود ندارد.")
        manager_name = str(body.get("manager_name") or "").strip()[:80]
        description = str(body.get("description") or "").strip()[:240]
        sort_order = int(body.get("sort_order") or 10)
        uid = f"ORG-{uuid.uuid4().hex[:6].upper()}"
        now_iso = _now_iso()
        with atomic(conn):
            if conn.execute("SELECT id FROM org_units WHERE name = ? AND is_active = 1", (name,)).fetchone():
                raise LedgerError("واحد سازمانی با این نام قبلاً ثبت شده است.", 409, "DUPLICATE_ORG_UNIT")
            conn.execute(
                """
                INSERT INTO org_units (
                    id, code, name, unit_type, parent_id, manager_name, description, sort_order, is_active, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (uid, code, name, utype, parent_id, manager_name, description, sort_order, now_iso),
            )
            write_audit(
                conn, actor_id=principal.principal_id, actor_name=principal.display_name,
                actor_role=principal.role, action="org_unit_created", target_type="org_unit",
                target_id=uid, outcome="success", level="info", ip_address=ip, request_id=rid,
            )
        send_json(201, {"id": uid, "name": name})
        return True

    m_ou = re.fullmatch(r"/api/v1/admin/org-units/([A-Za-z0-9\-]+)", path)
    if m_ou and method == "PUT":
        require_any_permission(principal, "org_chart:manage", "employees:edit")
        uid = m_ou.group(1)
        body, _ = read_json()
        reject_unknown_keys(body, frozenset({"code", "name", "unit_type", "parent_id", "manager_name", "description", "sort_order"}))
        with atomic(conn):
            cur = conn.execute("SELECT * FROM org_units WHERE id = ? AND is_active = 1", (uid,)).fetchone()
            if not cur:
                raise LedgerError("واحد سازمانی یافت نشد.", 404, "NOT_FOUND")
            old_name = cur["name"]
            new_name = require_str(body, "name", 2, 80) if "name" in body else old_name
            new_code = require_str(body, "code", 2, 24).upper() if "code" in body else cur["code"]
            utype = str(body.get("unit_type", cur["unit_type"]))
            if utype not in {"executive", "deputy", "directorate", "department", "team"}:
                raise ValueError("نوع واحد سازمانی نامعتبر است.")
            parent_id = (str(body.get("parent_id") or "").strip() or None) if "parent_id" in body else cur["parent_id"]
            if parent_id == uid:
                raise ValueError("واحد نمی‌تواند زیرمجموعه خودش باشد.")
            if parent_id:
                # Cycle check walking ancestors
                cursor_pid = parent_id
                seen = {uid}
                while cursor_pid:
                    if cursor_pid in seen:
                        raise ValueError("ساختار درختی دچار حلقه می‌شود.")
                    seen.add(cursor_pid)
                    prow = conn.execute("SELECT parent_id FROM org_units WHERE id = ? AND is_active = 1", (cursor_pid,)).fetchone()
                    if not prow:
                        raise ValueError("واحد بالادستی یافت نشد.")
                    cursor_pid = prow["parent_id"]
            if new_name != old_name and conn.execute("SELECT id FROM org_units WHERE name = ? AND id != ? AND is_active = 1", (new_name, uid)).fetchone():
                raise LedgerError("واحد سازمانی دیگری با این نام وجود دارد.", 409, "DUPLICATE_ORG_UNIT")
            manager_name = str(body.get("manager_name", cur["manager_name"]))[:80]
            description = str(body.get("description", cur["description"]))[:240]
            sort_order = int(body.get("sort_order", cur["sort_order"]))
            conn.execute(
                """
                UPDATE org_units
                SET code=?, name=?, unit_type=?, parent_id=?, manager_name=?, description=?, sort_order=?, updated_at=?
                WHERE id=?
                """,
                (new_code, new_name, utype, parent_id, manager_name, description, sort_order, _now_iso(), uid),
            )
            synced_employees = 0
            synced_admins = 0
            if new_name != old_name:
                synced_employees = conn.execute("UPDATE employees SET department=? WHERE department=?", (new_name, old_name)).rowcount
                synced_admins = conn.execute("UPDATE admin_users SET department=? WHERE department=?", (new_name, old_name)).rowcount
            write_audit(
                conn, actor_id=principal.principal_id, actor_name=principal.display_name,
                actor_role=principal.role, action="org_unit_updated", target_type="org_unit",
                target_id=uid, outcome="success", level="info", ip_address=ip, request_id=rid,
            )
        send_json(200, {"updated": True, "synced_employees": synced_employees, "synced_admins": synced_admins})
        return True

    if m_ou and method == "DELETE":
        require_any_permission(principal, "org_chart:manage", "employees:edit")
        uid = m_ou.group(1)
        with atomic(conn):
            cur = conn.execute("SELECT * FROM org_units WHERE id = ? AND is_active = 1", (uid,)).fetchone()
            if not cur:
                raise LedgerError("واحد سازمانی یافت نشد.", 404, "NOT_FOUND")
            child_cnt = conn.execute("SELECT COUNT(*) AS c FROM org_units WHERE parent_id = ? AND is_active = 1", (uid,)).fetchone()["c"]
            if child_cnt > 0:
                raise LedgerError("ابتدا زیرواحدهای این بخش را منتقل یا حذف کنید.", 409, "ORG_UNIT_HAS_CHILDREN")
            emp_cnt = conn.execute("SELECT COUNT(*) AS c FROM employees WHERE department = ? AND archived_at IS NULL", (cur["name"],)).fetchone()["c"]
            if emp_cnt > 0:
                raise LedgerError("کارکنان فعال به این واحد متصل هستند؛ ابتدا واحد آن‌ها را تغییر دهید.", 409, "ORG_UNIT_HAS_EMPLOYEES")
            conn.execute("UPDATE org_units SET is_active = 0, updated_at = ? WHERE id = ?", (_now_iso(), uid))
            write_audit(
                conn, actor_id=principal.principal_id, actor_name=principal.display_name,
                actor_role=principal.role, action="org_unit_deleted", target_type="org_unit",
                target_id=uid, outcome="success", level="warning", ip_address=ip, request_id=rid,
            )
        send_json(200, {"deleted": True})
        return True

    # =========================================================================
    # ADMIN: CALENDAR EVENTS & HADITH BANK CRUD
    # =========================================================================
    if method == "GET" and path == "/api/v1/admin/calendar":
        require_any_permission(principal, "calendar:manage", "support:manage")
        events = [dict(r) for r in conn.execute("SELECT * FROM calendar_events ORDER BY jalali_month, jalali_day").fetchall()]
        hadiths = [dict(r) for r in conn.execute("SELECT * FROM hadiths ORDER BY id DESC").fetchall()]
        send_json(200, {"events": events, "hadiths": hadiths})
        return True

    if method == "POST" and path == "/api/v1/admin/calendar/events":
        require_any_permission(principal, "calendar:manage", "support:manage")
        body, _ = read_json()
        jm = require_positive_int(body, "jalali_month", 1, 12)
        jd = require_positive_int(body, "jalali_day", 1, 31)
        title = require_str(body, "title", 2, 120)
        etype = body.get("event_type", "national")
        if etype not in {"national", "religious", "organization"}:
            etype = "national"
        conn.execute(
            "INSERT INTO calendar_events (jalali_month, jalali_day, title, event_type, is_holiday, is_active, updated_at) VALUES (?, ?, ?, ?, ?, 1, ?)",
            (jm, jd, title, etype, 1 if body.get("is_holiday") else 0, _now_iso()),
        )
        send_json(201, {"created": True})
        return True

    m_cev = re.fullmatch(r"/api/v1/admin/calendar/events/(\d+)", path)
    if m_cev and method == "DELETE":
        require_any_permission(principal, "calendar:manage", "support:manage")
        conn.execute("DELETE FROM calendar_events WHERE id = ?", (int(m_cev.group(1)),))
        send_json(200, {"deleted": True})
        return True

    if method == "POST" and path == "/api/v1/admin/calendar/hadiths":
        require_any_permission(principal, "calendar:manage", "support:manage")
        body, _ = read_json()
        txt = require_str(body, "text", 4, 400)
        src = require_str(body, "source", 2, 100)
        conn.execute("INSERT INTO hadiths (text, source, is_active, updated_at) VALUES (?, ?, 1, ?)", (txt, src, _now_iso()))
        send_json(201, {"created": True})
        return True

    m_had = re.fullmatch(r"/api/v1/admin/calendar/hadiths/(\d+)", path)
    if m_had and method == "DELETE":
        require_any_permission(principal, "calendar:manage", "support:manage")
        conn.execute("DELETE FROM hadiths WHERE id = ?", (int(m_had.group(1)),))
        send_json(200, {"deleted": True})
        return True

    # =========================================================================
    # IN-APP NOTIFICATIONS (Users & Roles)
    # =========================================================================
    if method == "GET" and path == "/api/v1/notifications":
        items = _visible_notifications_for_principal(conn, principal)
        unread = sum(1 for x in items if not x["is_read"])
        send_json(200, {"notifications": items, "unread_count": unread})
        return True

    if method == "GET" and path == "/api/v1/sidebar/badges":
        tab_items: dict[str, list[str]] = {}
        if principal.principal_type == "admin":
            perms = set(principal.permissions)
            if "employees:read" in perms:
                rows = conn.execute("SELECT id FROM employees WHERE status = 'pending' AND archived_at IS NULL").fetchall()
                if rows:
                    tab_items["employees"] = [f"emp:{r['id']}" for r in rows]
            if "reconciliation:read" in perms:
                rows = conn.execute("SELECT id FROM reconciliations WHERE status IN ('open', 'investigating')").fetchall()
                if rows:
                    tab_items["reconciliation"] = [f"rec:{r['id']}" for r in rows]
            if "support:manage" in perms:
                rows = conn.execute("SELECT id FROM support_tickets WHERE status IN ('open', 'in_progress')").fetchall()
                if rows:
                    tab_items["support_admin"] = [f"tkt:{r['id']}" for r in rows]
            if "payroll:read" in perms:
                rows = conn.execute("SELECT id FROM installments WHERE status = 'upcoming' AND settlement_mode = 'payroll_deduction'").fetchall()
                if rows:
                    tab_items["payroll"] = [f"pay:{r['id']}" for r in rows]
            if "ledger:read" in perms:
                rows = conn.execute("SELECT id FROM transactions WHERE state IN ('RESERVED', 'AUTHORIZED', 'VERIFIED') ORDER BY created_at DESC LIMIT 20").fetchall()
                if rows:
                    tab_items["ledger"] = [f"tx:{r['id']}" for r in rows]
            if "audit:read" in perms:
                rows = conn.execute("SELECT seq FROM audit_logs WHERE level = 'security' ORDER BY seq DESC LIMIT 10").fetchall()
                if rows:
                    tab_items["audit"] = [f"aud:{r['seq']}" for r in rows]
        else:
            emp_id = principal.principal_id
            tk_rows = conn.execute(
                "SELECT id, updated_at FROM support_tickets WHERE requester_type = 'employee' AND requester_id = ? AND status IN ('open', 'in_progress', 'waiting_user')",
                (emp_id,),
            ).fetchall()
            if tk_rows:
                tab_items["tickets"] = [f"etkt:{r['id']}:{r['updated_at'][:19]}" for r in tk_rows]
            tx_rows = conn.execute(
                "SELECT id, state FROM transactions WHERE employee_id = ? ORDER BY created_at DESC LIMIT 10",
                (emp_id,),
            ).fetchall()
            if tx_rows:
                tab_items["transactions"] = [f"etx:{r['id']}:{r['state']}" for r in tx_rows]
            ins_rows = conn.execute(
                "SELECT id FROM installments WHERE employee_id = ? AND status = 'upcoming'",
                (emp_id,),
            ).fetchall()
            if ins_rows:
                tab_items["installments"] = [f"eins:{r['id']}" for r in ins_rows]
            dis_rows = conn.execute(
                "SELECT id FROM reconciliations WHERE employee_id = ? AND status != 'resolved'",
                (emp_id,),
            ).fetchall()
            if dis_rows:
                tab_items["support"] = [f"edis:{r['id']}" for r in dis_rows]
        send_json(200, {"tab_items": tab_items})
        return True

    m_nr = re.fullmatch(r"/api/v1/notifications/([A-Za-z0-9\-]+)/read", path)
    if method == "POST" and m_nr:
        nid = m_nr.group(1)
        conn.execute(
            """
            INSERT OR IGNORE INTO notification_reads (notification_id, principal_type, principal_id, read_at)
            VALUES (?, ?, ?, ?)
            """,
            (nid, principal.principal_type, principal.principal_id, _now_iso()),
        )
        send_json(200, {"ok": True})
        return True

    if method == "POST" and path == "/api/v1/notifications/read-all":
        items = _visible_notifications_for_principal(conn, principal)
        now_iso = _now_iso()
        with atomic(conn):
            for x in items:
                if not x["is_read"]:
                    conn.execute(
                        "INSERT OR IGNORE INTO notification_reads (notification_id, principal_type, principal_id, read_at) VALUES (?, ?, ?, ?)",
                        (x["id"], principal.principal_type, principal.principal_id, now_iso),
                    )
        send_json(200, {"ok": True})
        return True

    if method == "GET" and path == "/api/v1/admin/notifications":
        require_permission(principal, "notifications:manage")
        rows = conn.execute("SELECT * FROM notifications ORDER BY created_at DESC LIMIT 120").fetchall()
        send_json(200, {"notifications": [dict(r) for r in rows]})
        return True

    if method == "POST" and path == "/api/v1/admin/notifications/broadcast":
        require_permission(principal, "notifications:manage")
        if not check_limit(f"notif:{principal.principal_id}", settings.rate_limit_dispatch_per_min, 60):
            return True
        body, _ = read_json()
        reject_unknown_keys(body, frozenset({"recipient_type", "recipient_id", "title", "body", "category", "severity"}))
        rtype = require_str(body, "recipient_type", 2, 20)
        if rtype not in {"all", "role", "department", "employee", "admin"}:
            raise ValueError("نوع گیرنده نامعتبر است.")
        rid_val = "*" if rtype == "all" else require_str(body, "recipient_id", 1, 60)
        title = require_str(body, "title", 2, 120)
        nbody = require_str(body, "body", 2, 500)
        sev = body.get("severity", "info")
        if sev not in {"info", "success", "warning", "danger"}:
            sev = "info"
        with atomic(conn):
            nid = _create_notification(
                conn, recipient_type=rtype, recipient_id=rid_val,
                title=title, body=nbody, category=str(body.get("category") or "announcement")[:40],
                severity=sev, created_by=principal.display_name,
            )
            write_audit(
                conn, actor_id=principal.principal_id, actor_name=principal.display_name,
                actor_role=principal.role, action="notification_broadcast",
                target_type="notification", target_id=nid, outcome="success",
                level="info", ip_address=ip, request_id=rid,
            )
        send_json(201, {"id": nid})
        return True

    m_nd = re.fullmatch(r"/api/v1/admin/notifications/([A-Za-z0-9\-]+)", path)
    if method == "DELETE" and m_nd:
        require_permission(principal, "notifications:manage")
        conn.execute("DELETE FROM notifications WHERE id = ?", (m_nd.group(1),))
        send_json(200, {"deleted": True})
        return True

    # =========================================================================
    # FULL CRUD & EXPORT EXTENSIONS FOR EXISTING MENUS
    # =========================================================================
    if method == "GET" and path == "/api/v1/admin/employees/export":
        require_permission(principal, "employees:read")
        rows = conn.execute(
            "SELECT id, full_name, national_id_masked, mobile_masked, department, job_title, status, rasa_id, policy_id, total_limit_toman, debt_toman, valid_until FROM employees WHERE archived_at IS NULL"
        ).fetchall()
        send_csv("rasa_employees.csv", _build_csv(
            ["ID", "FullName", "NationalID", "Mobile", "Department", "JobTitle", "Status", "RasaID", "Policy", "LimitToman", "DebtToman", "ValidUntil"],
            [list(r) for r in rows],
        ))
        return True

    m_emp_rw = re.fullmatch(r"/api/v1/admin/employees/([A-Za-z0-9\-]+)", path)
    if m_emp_rw and method == "PUT":
        require_permission(principal, "employees:edit")
        emp_id = m_emp_rw.group(1)
        body, _ = read_json()
        reject_unknown_keys(body, frozenset({"full_name", "department", "job_title", "policy_id", "total_limit_toman", "valid_until"}))
        with atomic(conn):
            emp = conn.execute("SELECT * FROM employees WHERE id = ?", (emp_id,)).fetchone()
            if not emp:
                raise LedgerError("کارمند یافت نشد.", 404, "EMPLOYEE_NOT_FOUND")
            full_name = require_str(body, "full_name", 2, 80) if "full_name" in body else emp["full_name"]
            dept = require_str(body, "department", 2, 60) if "department" in body else emp["department"]
            title = require_str(body, "job_title", 2, 60) if "job_title" in body else emp["job_title"]
            pol_id = require_str(body, "policy_id", 2, 32) if "policy_id" in body else emp["policy_id"]
            valid_u = require_str(body, "valid_until", 6, 12) if "valid_until" in body else emp["valid_until"]
            limit_t = require_amount_toman(body, "total_limit_toman", 1_000_000, 1_000_000_000) if "total_limit_toman" in body else emp["total_limit_toman"]
            allocated_sum = conn.execute("SELECT COALESCE(SUM(allocated_toman), 0) AS s FROM employee_provider_shares WHERE employee_id = ?", (emp_id,)).fetchone()["s"]
            if limit_t < allocated_sum:
                raise LedgerError("سقف جدید نمی‌تواند کمتر از مجموع سهمیه‌های تخصیص‌یافته فعلی باشد.", 409, "LIMIT_BELOW_ALLOCATED")
            conn.execute(
                """
                UPDATE employees SET full_name=?, department=?, job_title=?, policy_id=?, total_limit_toman=?, valid_until=?, updated_at=?
                WHERE id=?
                """,
                (full_name, dept, title, pol_id, limit_t, valid_u, _now_iso(), emp_id),
            )
            write_audit(
                conn, actor_id=principal.principal_id, actor_name=principal.display_name,
                actor_role=principal.role, action="employee_edited", target_type="employee",
                target_id=emp_id, outcome="success", level="warning", ip_address=ip, request_id=rid,
            )
        send_json(200, {"updated": True, "id": emp_id})
        return True

    if m_emp_rw and method == "DELETE":
        require_permission(principal, "employees:delete")
        emp_id = m_emp_rw.group(1)
        hard = (query.get("mode", ["archive"])[0] or "archive").lower() == "hard"
        with atomic(conn):
            emp = conn.execute("SELECT * FROM employees WHERE id = ?", (emp_id,)).fetchone()
            if not emp:
                raise LedgerError("کارمند یافت نشد.", 404, "EMPLOYEE_NOT_FOUND")
            if emp["debt_toman"] > 0:
                raise LedgerError("حذف کارمند دارای بدهی تسویه‌نشده مجاز نیست.", 409, "EMPLOYEE_HAS_DEBT")
            used_sum = conn.execute("SELECT COALESCE(SUM(used_toman + reserved_toman), 0) AS s FROM employee_provider_shares WHERE employee_id = ?", (emp_id,)).fetchone()["s"]
            if used_sum > 0:
                raise LedgerError("کارمند دارای اعتبار مصرف‌شده یا رزروشده است.", 409, "EMPLOYEE_HAS_COMMITTED_CREDIT")
            revoke_all_principal_sessions(conn, "employee", emp_id)
            if hard:
                tx_cnt = conn.execute("SELECT COUNT(*) AS c FROM transactions WHERE employee_id = ?", (emp_id,)).fetchone()["c"]
                led_cnt = conn.execute("SELECT COUNT(*) AS c FROM credit_ledger WHERE employee_id = ?", (emp_id,)).fetchone()["c"]
                if tx_cnt > 0 or led_cnt > 0:
                    raise LedgerError(
                        "این کارمند دارای سابقه مالی در دفتر مرکزی است و فقط امکان بایگانی ایمن دارد.",
                        409,
                        "EMPLOYEE_HAS_FINANCIAL_HISTORY",
                    )
                conn.execute("DELETE FROM otp_challenges WHERE employee_id = ?", (emp_id,))
                conn.execute("DELETE FROM employee_provider_shares WHERE employee_id = ?", (emp_id,))
                conn.execute("DELETE FROM employees WHERE id = ?", (emp_id,))
                write_audit(
                    conn, actor_id=principal.principal_id, actor_name=principal.display_name,
                    actor_role=principal.role, action="employee_hard_deleted", target_type="employee",
                    target_id=emp_id, outcome="success", level="security", ip_address=ip, request_id=rid,
                )
                send_json(200, {"deleted": True, "mode": "hard", "id": emp_id})
                return True
            conn.execute("UPDATE employees SET status='exited', archived_at=?, updated_at=? WHERE id=?", (_now_iso(), _now_iso(), emp_id))
            write_audit(
                conn, actor_id=principal.principal_id, actor_name=principal.display_name,
                actor_role=principal.role, action="employee_archived", target_type="employee",
                target_id=emp_id, outcome="success", level="warning", ip_address=ip, request_id=rid,
            )
        send_json(200, {"archived": True, "deleted": True, "mode": "archive", "id": emp_id})
        return True

    m_emp_totp = re.fullmatch(r"/api/v1/admin/employees/([A-Za-z0-9\-]+)/totp", path)
    if m_emp_totp and method == "GET":
        require_any_permission(principal, "totp:manage", "employees:edit")
        emp_id = m_emp_totp.group(1)
        emp = conn.execute("SELECT id, full_name, rasa_id, totp_enabled, totp_secret_enc, totp_updated_at FROM employees WHERE id = ?", (emp_id,)).fetchone()
        if not emp:
            raise LedgerError("کارمند یافت نشد.", 404, "EMPLOYEE_NOT_FOUND")
        enabled = bool(emp["totp_enabled"]) and bool(emp["totp_secret_enc"])
        payload: dict[str, Any] = {
            "employee_id": emp["id"],
            "full_name": emp["full_name"],
            "totp_enabled": enabled,
            "totp_updated_at": emp["totp_updated_at"],
        }
        send_json(200, payload)
        return True

    if m_emp_totp and method == "POST":
        require_any_permission(principal, "totp:manage", "employees:edit")
        emp_id = m_emp_totp.group(1)
        body, _ = read_json()
        reject_unknown_keys(body, frozenset({"action"}))
        op = require_str(body, "action", 4, 16).lower()
        if op not in {"enable", "reset", "disable"}:
            raise ValueError("عملیات نامعتبر است.")
        with atomic(conn):
            emp = conn.execute("SELECT id, full_name, rasa_id, totp_enabled, totp_secret_enc FROM employees WHERE id = ?", (emp_id,)).fetchone()
            if not emp:
                raise LedgerError("کارمند یافت نشد.", 404, "EMPLOYEE_NOT_FOUND")
            now_s = _now_iso()
            if op == "disable":
                conn.execute("UPDATE employees SET totp_enabled=0, totp_secret_enc='', totp_updated_at=?, updated_at=? WHERE id=?", (now_s, now_s, emp_id))
                write_audit(
                    conn, actor_id=principal.principal_id, actor_name=principal.display_name,
                    actor_role=principal.role, action="employee_totp_disabled", target_type="employee",
                    target_id=emp_id, outcome="success", level="security", ip_address=ip, request_id=rid,
                )
                send_json(200, {"employee_id": emp_id, "totp_enabled": False})
                return True
            secret = generate_totp_secret()
            enc = encrypt_totp_secret(settings.master_key, secret)
            conn.execute("UPDATE employees SET totp_enabled=1, totp_secret_enc=?, totp_updated_at=?, updated_at=? WHERE id=?", (enc, now_s, now_s, emp_id))
            write_audit(
                conn, actor_id=principal.principal_id, actor_name=principal.display_name,
                actor_role=principal.role, action=f"employee_totp_{op}", target_type="employee",
                target_id=emp_id, outcome="success", level="security", ip_address=ip, request_id=rid,
            )
            label = emp["rasa_id"] or emp["id"]
            uri = build_otpauth_uri(secret, label, "Rasa Credit")
            out: dict[str, Any] = {
                "employee_id": emp_id,
                "full_name": emp["full_name"],
                "totp_enabled": True,
                "secret_b32": secret,
                "otpauth_uri": uri,
                "qr_svg": render_qr_svg(uri),
            }
            if settings.env in {"development", "test"}:
                out["dev_current_code"] = generate_totp(secret)
            send_json(200, out)
        return True

    if method == "POST" and path == "/api/v1/admin/policies":
        require_permission(principal, "policies:write")
        body, _ = read_json()
        pid = require_str(body, "id", 3, 24).upper()
        name = require_str(body, "name", 2, 80)
        max_lim = require_amount_toman(body, "max_limit_toman", 1_000_000, 2_000_000_000)
        dur = require_positive_int(body, "duration_months", 1, 60)
        legal = require_str(body, "legal_model", 3, 120)
        s_mode = body.get("settlement_mode", "payroll_deduction")
        if s_mode not in {"payroll_deduction", "direct_payment"}:
            raise ValueError("روش تسویه نامعتبر است.")
        rep_inc = 1 if body.get("repayment_increases_limit") else 0
        provs = body.get("allowed_providers") or ["tara", "digipay", "nesiba"]
        with atomic(conn):
            conn.execute(
                """
                INSERT INTO policies (id, name, max_limit_toman, duration_months, legal_model, settlement_mode, repayment_increases_limit, allowed_providers_json, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (pid, name, max_lim, dur, legal, s_mode, rep_inc, json.dumps(provs), _now_iso()),
            )
        send_json(201, {"id": pid})
        return True

    m_pol_del = re.fullmatch(r"/api/v1/admin/policies/([A-Za-z0-9\-_]+)", path)
    if method == "DELETE" and m_pol_del:
        require_permission(principal, "policies:write")
        pol_id = m_pol_del.group(1)
        in_use = conn.execute("SELECT COUNT(*) AS c FROM employees WHERE policy_id = ?", (pol_id,)).fetchone()["c"]
        if in_use > 0:
            raise LedgerError("این سیاست به کارکنان متصل است و قابل حذف نیست.", 409, "POLICY_IN_USE")
        conn.execute("DELETE FROM policies WHERE id = ?", (pol_id,))
        send_json(200, {"deleted": True})
        return True

    m_prov_rw = re.fullmatch(r"/api/v1/admin/providers/([a-z0-9_]+)", path)
    if m_prov_rw and method == "PUT":
        require_permission(principal, "providers:manage")
        pid = m_prov_rw.group(1)
        body, _ = read_json()
        with atomic(conn):
            pr = conn.execute("SELECT * FROM providers WHERE id = ?", (pid,)).fetchone()
            if not pr:
                raise LedgerError("تامین‌کننده یافت نشد.", 404, "PROVIDER_NOT_FOUND")
            base_url = require_str(body, "base_url", 10, 200) if "base_url" in body else pr["base_url"]
            if not URL_RE.match(base_url):
                raise ValueError("آدرس API باید با https:// شروع شود.")
            fee_bps = require_positive_int(body, "fee_bps", 0, 2500) if "fee_bps" in body else pr["fee_bps"]
            status = body.get("status", pr["status"])
            if status not in {"active", "pilot", "disabled"}:
                raise ValueError("وضعیت تامین‌کننده نامعتبر است.")
            auth_scheme = str(body.get("auth_scheme") or pr["auth_scheme"])[:80]
            name = str(body.get("name") or pr["name"])[:80]
            req_deliv = 1 if body.get("requires_delivery_confirm", bool(pr["requires_delivery_confirm"])) else 0
            color_hex = str(body.get("color_hex") or pr["color_hex"]).strip()
            if not re.fullmatch(r"#[0-9a-fA-F]{6}", color_hex):
                color_hex = pr["color_hex"]
            card_subtitle = str(body.get("card_subtitle", pr["card_subtitle"] if "card_subtitle" in pr.keys() else "") or "").strip()[:100]
            card_description = str(body.get("card_description", pr["card_description"] if "card_description" in pr.keys() else "") or "").strip()[:320]
            max_inst = require_positive_int(body, "max_installments", 1, 36) if "max_installments" in body else (
                int(pr["max_installments"]) if "max_installments" in pr.keys() and pr["max_installments"] else 12
            )
            if "card_tags" in body:
                raw_tags = body.get("card_tags")
                if isinstance(raw_tags, list):
                    tags_list = [str(x).strip()[:28] for x in raw_tags if str(x).strip()][:8]
                else:
                    tags_list = [x.strip()[:28] for x in re.split(r"[,،\n]+", str(raw_tags or "")) if x.strip()][:8]
                card_tags_json = json.dumps(tags_list, ensure_ascii=False)
            else:
                card_tags_json = pr["card_tags_json"] if "card_tags_json" in pr.keys() else "[]"
            allowed_cats = {"online", "store", "welfare"}
            if "card_categories" in body:
                raw_cats = body.get("card_categories")
                cats_list = [str(x).strip().lower() for x in (raw_cats if isinstance(raw_cats, list) else []) if str(x).strip().lower() in allowed_cats]
                card_cats_json = json.dumps(list(dict.fromkeys(cats_list)), ensure_ascii=False)
            else:
                card_cats_json = pr["card_categories_json"] if "card_categories_json" in pr.keys() else "[]"
            conn.execute(
                """
                UPDATE providers
                SET name=?, base_url=?, fee_bps=?, status=?, auth_scheme=?, requires_delivery_confirm=?,
                    color_hex=?, card_subtitle=?, card_description=?, card_tags_json=?,
                    card_categories_json=?, max_installments=?
                WHERE id=?
                """,
                (
                    name, base_url, fee_bps, status, auth_scheme, req_deliv,
                    color_hex, card_subtitle, card_description, card_tags_json,
                    card_cats_json, max_inst, pid,
                ),
            )
            write_audit(
                conn, actor_id=principal.principal_id, actor_name=principal.display_name,
                actor_role=principal.role, action="provider_updated", target_type="provider",
                target_id=pid, outcome="success", level="warning", ip_address=ip, request_id=rid,
            )
        send_json(200, {"updated": True})
        return True

    if m_prov_rw and method == "DELETE":
        require_permission(principal, "providers:manage")
        pid = m_prov_rw.group(1)
        tx_cnt = conn.execute("SELECT COUNT(*) AS c FROM transactions WHERE provider_id = ?", (pid,)).fetchone()["c"]
        if tx_cnt > 0:
            conn.execute("UPDATE providers SET status = 'disabled' WHERE id = ?", (pid,))
            send_json(200, {"disabled": True, "reason": "has_transactions"})
        else:
            conn.execute("DELETE FROM employee_provider_shares WHERE provider_id = ?", (pid,))
            conn.execute("DELETE FROM providers WHERE id = ?", (pid,))
            send_json(200, {"deleted": True})
        return True

    if method == "POST" and path == "/api/v1/admin/reconciliations":
        require_permission(principal, "reconciliation:write")
        body, _ = read_json()
        provider_id = require_str(body, "provider_id", 2, 32)
        tx_id = str(body.get("tx_id") or "").strip()[:48] or None
        rasa_amt = require_positive_int(body, "rasa_amount_toman", 0, 5_000_000_000)
        prov_amt = require_positive_int(body, "provider_amount_toman", 0, 5_000_000_000)
        mtype = body.get("mismatch_type", "fee_variance")
        if mtype not in {"fee_variance", "missing_webhook", "refund_delay", "status_drift", "employee_dispute", "matched"}:
            mtype = "fee_variance"
        reason = require_str(body, "reason", 3, 280)
        rec_id = f"REC-{uuid.uuid4().hex[:6].upper()}"
        conn.execute(
            """
            INSERT INTO reconciliations (
                id, recon_date, provider_id, tx_id, employee_id, mismatch_type,
                rasa_amount_toman, provider_amount_toman, diff_toman, reason, status, created_at
            ) VALUES (?, '1405/09/27', ?, ?, NULL, ?, ?, ?, ?, ?, 'open', ?)
            """,
            (rec_id, provider_id, tx_id, mtype, rasa_amt, prov_amt, rasa_amt - prov_amt, reason, _now_iso()),
        )
        send_json(201, {"id": rec_id})
        return True

    m_rec_rw = re.fullmatch(r"/api/v1/admin/reconciliations/([A-Za-z0-9\-]+)", path)
    if m_rec_rw and method == "DELETE":
        require_permission(principal, "reconciliation:write")
        conn.execute("DELETE FROM reconciliations WHERE id = ?", (m_rec_rw.group(1),))
        send_json(200, {"deleted": True})
        return True

    if method == "POST" and path == "/api/v1/admin/financial-appendix":
        require_permission(principal, "financial_appendix:write")
        body, _ = read_json()
        next_id = (conn.execute("SELECT COALESCE(MAX(id), 0) AS m FROM financial_appendix_items").fetchone()["m"]) + 1
        title = require_str(body, "item_title", 2, 120)
        basis = require_str(body, "estimation_basis", 2, 220)
        owner = require_str(body, "owner_unit", 2, 60)
        amt = require_positive_int(body, "estimated_amount_toman", 0, 100_000_000_000) if "estimated_amount_toman" in body else 0
        st = body.get("status", "pending_rfq")
        if st not in {"pending_rfq", "estimated", "approved"}:
            st = "pending_rfq"
        conn.execute(
            """
            INSERT INTO financial_appendix_items (id, item_title, estimation_basis, estimated_amount_toman, status, owner_unit, notes, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (next_id, title, basis, amt, st, owner, str(body.get("notes") or "")[:240], _now_iso()),
        )
        send_json(201, {"id": next_id})
        return True

    m_fa_del = re.fullmatch(r"/api/v1/admin/financial-appendix/(\d+)", path)
    if method == "DELETE" and m_fa_del:
        require_permission(principal, "financial_appendix:write")
        conn.execute("DELETE FROM financial_appendix_items WHERE id = ?", (int(m_fa_del.group(1)),))
        send_json(200, {"deleted": True})
        return True

    if method == "GET" and path == "/api/v1/admin/ledger/export":
        require_permission(principal, "ledger:read")
        rows = conn.execute(
            """
            SELECT l.entry_id, l.created_at, e.full_name, pr.code, l.tx_id, l.action, l.amount_toman, l.share_available_after_toman, l.actor, l.note
            FROM credit_ledger l JOIN employees e ON e.id = l.employee_id JOIN providers pr ON pr.id = l.provider_id
            ORDER BY l.seq DESC
            """
        ).fetchall()
        send_csv("rasa_credit_ledger.csv", _build_csv(
            ["EntryID", "Time", "Employee", "Provider", "TxID", "Action", "AmountToman", "BalanceAfterToman", "Actor", "Note"],
            [list(r) for r in rows],
        ))
        return True

    # =========================================================================
    # SMS GATEWAYS (KAVENEGAR & MELIPAYAMAK) + REMINDERS
    # =========================================================================
    if method == "GET" and path == "/api/v1/admin/sms/settings":
        require_permission(principal, "sms:manage")
        cfg = conn.execute("SELECT * FROM sms_settings WHERE id = 1").fetchone()
        tpls = conn.execute("SELECT * FROM sms_templates ORDER BY id ASC").fetchall()
        send_json(200, {
            "settings": {
                "active_provider": cfg["active_provider"],
                "mode": cfg["mode"],
                "enabled": bool(cfg["enabled"]),
                "kavenegar_api_key_set": bool(cfg["kavenegar_api_key_enc"]),
                "kavenegar_sender": cfg["kavenegar_sender"],
                "melipayamak_username": cfg["melipayamak_username"],
                "melipayamak_password_set": bool(cfg["melipayamak_password_enc"]),
                "melipayamak_sender": cfg["melipayamak_sender"],
                "updated_at": cfg["updated_at"],
            },
            "templates": [{**dict(t), "variables": json.loads(t["variables_json"]), "use_pattern": bool(t["use_pattern"]), "is_active": bool(t["is_active"])} for t in tpls],
        })
        return True

    if method == "PUT" and path == "/api/v1/admin/sms/settings":
        require_permission(principal, "sms:manage")
        body, _ = read_json()
        with atomic(conn):
            cur = conn.execute("SELECT * FROM sms_settings WHERE id = 1").fetchone()
            prov = body.get("active_provider", cur["active_provider"])
            if prov not in {"kavenegar", "melipayamak"}:
                raise ValueError("درگاه پیامک باید kavenegar یا melipayamak باشد.")
            mode = body.get("mode", cur["mode"])
            if mode not in {"sandbox", "live"}:
                raise ValueError("حالت ارسال نامعتبر است.")
            kvn_enc = cur["kavenegar_api_key_enc"]
            if body.get("kavenegar_api_key"):
                kvn_enc = encrypt_field(settings.master_key, str(body["kavenegar_api_key"]).strip(), "sms")
            mpy_enc = cur["melipayamak_password_enc"]
            if body.get("melipayamak_password"):
                mpy_enc = encrypt_field(settings.master_key, str(body["melipayamak_password"]).strip(), "sms")
            conn.execute(
                """
                UPDATE sms_settings SET
                  active_provider=?, mode=?, enabled=?,
                  kavenegar_api_key_enc=?, kavenegar_sender=?,
                  melipayamak_username=?, melipayamak_password_enc=?, melipayamak_sender=?,
                  updated_at=?
                WHERE id = 1
                """,
                (
                    prov, mode, 1 if body.get("enabled", bool(cur["enabled"])) else 0,
                    kvn_enc, str(body.get("kavenegar_sender", cur["kavenegar_sender"]))[:32],
                    str(body.get("melipayamak_username", cur["melipayamak_username"]))[:64],
                    mpy_enc, str(body.get("melipayamak_sender", cur["melipayamak_sender"]))[:32],
                    _now_iso(),
                ),
            )
            write_audit(
                conn, actor_id=principal.principal_id, actor_name=principal.display_name,
                actor_role=principal.role, action="sms_settings_updated",
                target_type="sms_settings", target_id=prov, outcome="success",
                level="warning", ip_address=ip, request_id=rid, metadata={"mode": mode},
            )
        send_json(200, {"updated": True})
        return True

    if method == "POST" and path == "/api/v1/admin/sms/templates":
        require_permission(principal, "sms:manage")
        body, _ = read_json()
        ek = require_str(body, "event_key", 2, 48)
        title = require_str(body, "title", 2, 80)
        conn.execute(
            """
            INSERT INTO sms_templates (event_key, title, kavenegar_template, melipayamak_body_id, raw_text, variables_json, use_pattern, is_active, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ek, title,
                str(body.get("kavenegar_template") or "")[:64],
                str(body.get("melipayamak_body_id") or "")[:32],
                str(body.get("raw_text") or "")[:300],
                json.dumps(body.get("variables") or ["token1"]),
                1 if body.get("use_pattern", True) else 0,
                1 if body.get("is_active", True) else 0,
                _now_iso(),
            ),
        )
        send_json(201, {"created": True, "event_key": ek})
        return True

    m_stpl = re.fullmatch(r"/api/v1/admin/sms/templates/(\d+)", path)
    if m_stpl and method == "PUT":
        require_permission(principal, "sms:manage")
        tid = int(m_stpl.group(1))
        body, _ = read_json()
        cur = conn.execute("SELECT * FROM sms_templates WHERE id = ?", (tid,)).fetchone()
        if not cur:
            raise LedgerError("الگو یافت نشد.", 404, "NOT_FOUND")
        conn.execute(
            """
            UPDATE sms_templates SET title=?, kavenegar_template=?, melipayamak_body_id=?, raw_text=?, use_pattern=?, is_active=?, updated_at=?
            WHERE id=?
            """,
            (
                str(body.get("title", cur["title"]))[:80],
                str(body.get("kavenegar_template", cur["kavenegar_template"]))[:64],
                str(body.get("melipayamak_body_id", cur["melipayamak_body_id"]))[:32],
                str(body.get("raw_text", cur["raw_text"]))[:300],
                1 if body.get("use_pattern", bool(cur["use_pattern"])) else 0,
                1 if body.get("is_active", bool(cur["is_active"])) else 0,
                _now_iso(), tid,
            ),
        )
        send_json(200, {"updated": True})
        return True

    if m_stpl and method == "DELETE":
        require_permission(principal, "sms:manage")
        conn.execute("DELETE FROM sms_templates WHERE id = ?", (int(m_stpl.group(1)),))
        send_json(200, {"deleted": True})
        return True

    if method == "POST" and path == "/api/v1/admin/sms/test":
        require_permission(principal, "sms:manage")
        if not check_limit(f"smst:{principal.principal_id}", settings.rate_limit_dispatch_per_min, 60):
            return True
        body, _ = read_json()
        receptor = normalize_digits(require_str(body, "receptor", 11, 11))
        if not MOBILE_RE.match(receptor):
            raise ValueError("شماره موبایل نامعتبر است.")
        event_key = require_str(body, "event_key", 2, 48)
        tokens = body.get("tokens") or ["482910"]
        if not isinstance(tokens, list):
            raise ValueError("tokens باید آرایه باشد.")
        res = _dispatch_sms_event(conn, settings, event_key, receptor, [str(x) for x in tokens])
        send_json(200 if res.get("ok") else 502, res)
        return True

    if method == "GET" and path == "/api/v1/admin/sms/logs":
        require_permission(principal, "sms:manage")
        rows = conn.execute("SELECT * FROM sms_logs ORDER BY id DESC LIMIT 120").fetchall()
        send_json(200, {"logs": [dict(r) for r in rows]})
        return True

    if method == "GET" and path == "/api/v1/admin/reminders":
        require_permission(principal, "sms:manage")
        rows = conn.execute("SELECT * FROM reminder_rules ORDER BY id ASC").fetchall()
        send_json(200, {"rules": [dict(r) for r in rows]})
        return True

    if method == "POST" and path == "/api/v1/admin/reminders":
        require_permission(principal, "sms:manage")
        body, _ = read_json()
        title = require_str(body, "title", 2, 100)
        ttype = body.get("trigger_type", "installment_due_before")
        if ttype not in {"installment_due_before", "installment_overdue", "credit_expiry", "ticket_sla"}:
            raise ValueError("نوع یادآور نامعتبر است.")
        off = require_positive_int(body, "offset_days", 0, 90)
        conn.execute(
            """
            INSERT INTO reminder_rules (title, trigger_type, offset_days, channel_sms, channel_email, channel_inapp, sms_event_key, is_active, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                title, ttype, off,
                1 if body.get("channel_sms", True) else 0,
                1 if body.get("channel_email", False) else 0,
                1 if body.get("channel_inapp", True) else 0,
                str(body.get("sms_event_key") or "installment_reminder")[:48],
                1 if body.get("is_active", True) else 0, _now_iso(),
            ),
        )
        send_json(201, {"created": True})
        return True

    m_rem = re.fullmatch(r"/api/v1/admin/reminders/(\d+)", path)
    if m_rem and method == "PUT":
        require_permission(principal, "sms:manage")
        rid_num = int(m_rem.group(1))
        body, _ = read_json()
        cur = conn.execute("SELECT * FROM reminder_rules WHERE id = ?", (rid_num,)).fetchone()
        if not cur:
            raise LedgerError("قاعده یادآور یافت نشد.", 404, "NOT_FOUND")
        conn.execute(
            """
            UPDATE reminder_rules SET title=?, offset_days=?, channel_sms=?, channel_email=?, channel_inapp=?, is_active=?, updated_at=?
            WHERE id=?
            """,
            (
                str(body.get("title", cur["title"]))[:100],
                int(body.get("offset_days", cur["offset_days"])),
                1 if body.get("channel_sms", bool(cur["channel_sms"])) else 0,
                1 if body.get("channel_email", bool(cur["channel_email"])) else 0,
                1 if body.get("channel_inapp", bool(cur["channel_inapp"])) else 0,
                1 if body.get("is_active", bool(cur["is_active"])) else 0,
                _now_iso(), rid_num,
            ),
        )
        send_json(200, {"updated": True})
        return True

    if m_rem and method == "DELETE":
        require_permission(principal, "sms:manage")
        conn.execute("DELETE FROM reminder_rules WHERE id = ?", (int(m_rem.group(1)),))
        send_json(200, {"deleted": True})
        return True

    if method == "POST" and path == "/api/v1/admin/reminders/run":
        require_permission(principal, "sms:manage")
        if not check_limit(f"remrun:{principal.principal_id}", settings.rate_limit_dispatch_per_min, 60):
            return True
        now_iso = _now_iso()
        sent_sms = 0
        sent_notif = 0
        with atomic(conn):
            due_insts = conn.execute(
                """
                SELECT i.*, e.full_name, e.mobile_enc, pr.name AS provider_name
                FROM installments i
                JOIN employees e ON e.id = i.employee_id
                JOIN providers pr ON pr.id = i.provider_id
                WHERE i.status = 'upcoming'
                LIMIT 20
                """
            ).fetchall()
            for inst in due_insts:
                mob = decrypt_field(settings.master_key, inst["mobile_enc"], "mobile")
                res = _dispatch_sms_event(conn, settings, "installment_reminder", mob, [
                    inst["provider_name"], str(inst["amount_toman"]), inst["due_date"],
                ])
                if res.get("ok"):
                    sent_sms += 1
                _create_notification(
                    conn, recipient_type="employee", recipient_id=inst["employee_id"],
                    title="یادآور سررسید قسط",
                    body=f"قسط {inst['installment_no']}/{inst['installment_total']} ({inst['provider_name']}) به مبلغ {inst['amount_toman']:,} تومان - سررسید {inst['due_date']}",
                    category="installment", severity="warning", created_by="REMINDER_ENGINE",
                )
                sent_notif += 1
            conn.execute("UPDATE reminder_rules SET last_run_at = ? WHERE is_active = 1", (now_iso,))
            write_audit(
                conn, actor_id=principal.principal_id, actor_name=principal.display_name,
                actor_role=principal.role, action="reminders_dispatched",
                target_type="reminder_engine", target_id="manual_run", outcome="success",
                level="info", ip_address=ip, request_id=rid,
                metadata={"sms_sent": sent_sms, "notifications_created": sent_notif},
            )
        send_json(200, {"sms_sent": sent_sms, "notifications_created": sent_notif})
        return True

    # =========================================================================
    # EMAIL MARKETING & SMTP
    # =========================================================================
    if method == "GET" and path == "/api/v1/admin/email/settings":
        require_permission(principal, "email:manage")
        cfg = conn.execute("SELECT * FROM email_settings WHERE id = 1").fetchone()
        tpls = conn.execute("SELECT * FROM email_templates ORDER BY id ASC").fetchall()
        camps = conn.execute(
            """
            SELECT c.*, t.name AS template_name
            FROM email_campaigns c
            LEFT JOIN email_templates t ON t.id = c.template_id
            ORDER BY c.created_at DESC
            """
        ).fetchall()
        logs = conn.execute("SELECT * FROM email_logs ORDER BY id DESC LIMIT 100").fetchall()
        send_json(200, {
            "settings": {
                "mode": cfg["mode"], "enabled": bool(cfg["enabled"]),
                "smtp_host": cfg["smtp_host"], "smtp_port": cfg["smtp_port"],
                "use_tls": bool(cfg["use_tls"]), "username": cfg["username"],
                "password_set": bool(cfg["password_enc"]),
                "from_name": cfg["from_name"], "from_email": cfg["from_email"],
            },
            "templates": [{**dict(t), "variables": json.loads(t["variables_json"]), "is_active": bool(t["is_active"])} for t in tpls],
            "campaigns": [dict(c) for c in camps],
            "logs": [dict(l) for l in logs],
        })
        return True

    if method == "PUT" and path == "/api/v1/admin/email/settings":
        require_permission(principal, "email:manage")
        body, _ = read_json()
        cur = conn.execute("SELECT * FROM email_settings WHERE id = 1").fetchone()
        pwd_enc = cur["password_enc"]
        if body.get("password"):
            pwd_enc = encrypt_field(settings.master_key, str(body["password"]).strip(), "email")
        mode = body.get("mode", cur["mode"])
        if mode not in {"sandbox", "live"}:
            raise ValueError("حالت ارسال نامعتبر است.")
        conn.execute(
            """
            UPDATE email_settings SET mode=?, enabled=?, smtp_host=?, smtp_port=?, use_tls=?, username=?, password_enc=?, from_name=?, from_email=?, updated_at=?
            WHERE id=1
            """,
            (
                mode, 1 if body.get("enabled", bool(cur["enabled"])) else 0,
                str(body.get("smtp_host", cur["smtp_host"]))[:120],
                int(body.get("smtp_port", cur["smtp_port"])),
                1 if body.get("use_tls", bool(cur["use_tls"])) else 0,
                str(body.get("username", cur["username"]))[:120],
                pwd_enc,
                str(body.get("from_name", cur["from_name"]))[:80],
                str(body.get("from_email", cur["from_email"]))[:120],
                _now_iso(),
            ),
        )
        send_json(200, {"updated": True})
        return True

    if method == "POST" and path == "/api/v1/admin/email/test":
        require_permission(principal, "email:manage")
        if not check_limit(f"emlt:{principal.principal_id}", settings.rate_limit_dispatch_per_min, 60):
            return True
        body, _ = read_json()
        to_email = require_str(body, "to_email", 5, 120)
        if not EMAIL_RE.match(to_email):
            raise ValueError("ایمیل گیرنده نامعتبر است.")
        res = _dispatch_email_single(
            conn, settings, to_email,
            str(body.get("subject") or "آزمون اتصال SMTP سامانه سازمان")[:160],
            "<div dir='rtl'><p>اتصال سرویس ایمیل سامانه سازمان با موفقیت آزمایش شد.</p></div>",
        )
        send_json(200 if res.get("ok") else 502, res)
        return True

    if method == "POST" and path == "/api/v1/admin/email/templates":
        require_permission(principal, "email:manage")
        body, _ = read_json()
        key = require_str(body, "template_key", 2, 48)
        name = require_str(body, "name", 2, 80)
        subj = require_str(body, "subject", 2, 160)
        html = require_str(body, "body_html", 3, 5000)
        conn.execute(
            "INSERT INTO email_templates (template_key, name, subject, body_html, variables_json, is_active, updated_at) VALUES (?, ?, ?, ?, ?, 1, ?)",
            (key, name, subj, html, json.dumps(body.get("variables") or ["name"]), _now_iso()),
        )
        send_json(201, {"created": True})
        return True

    m_etpl = re.fullmatch(r"/api/v1/admin/email/templates/(\d+)", path)
    if m_etpl and method == "PUT":
        require_permission(principal, "email:manage")
        tid = int(m_etpl.group(1))
        body, _ = read_json()
        cur = conn.execute("SELECT * FROM email_templates WHERE id = ?", (tid,)).fetchone()
        if not cur:
            raise LedgerError("قالب یافت نشد.", 404, "NOT_FOUND")
        conn.execute(
            "UPDATE email_templates SET name=?, subject=?, body_html=?, is_active=?, updated_at=? WHERE id=?",
            (
                str(body.get("name", cur["name"]))[:80],
                str(body.get("subject", cur["subject"]))[:160],
                str(body.get("body_html", cur["body_html"]))[:5000],
                1 if body.get("is_active", bool(cur["is_active"])) else 0,
                _now_iso(), tid,
            ),
        )
        send_json(200, {"updated": True})
        return True

    if m_etpl and method == "DELETE":
        require_permission(principal, "email:manage")
        conn.execute("DELETE FROM email_templates WHERE id = ?", (int(m_etpl.group(1)),))
        send_json(200, {"deleted": True})
        return True

    if method == "POST" and path == "/api/v1/admin/email/campaigns":
        require_permission(principal, "email:manage")
        body, _ = read_json()
        name = require_str(body, "name", 2, 120)
        tpl_id = int(body.get("template_id"))
        seg = body.get("segment_type", "all_active")
        if seg not in {"all_active", "department", "policy", "provider"}:
            raise ValueError("گروه هدف نامعتبر است.")
        cid = f"CMP-{uuid.uuid4().hex[:6].upper()}"
        conn.execute(
            """
            INSERT INTO email_campaigns (id, name, template_id, segment_type, segment_value, status, created_by, created_at)
            VALUES (?, ?, ?, ?, ?, 'draft', ?, ?)
            """,
            (cid, name, tpl_id, seg, str(body.get("segment_value") or "")[:60], principal.display_name, _now_iso()),
        )
        send_json(201, {"id": cid})
        return True

    m_camp_send = re.fullmatch(r"/api/v1/admin/email/campaigns/([A-Za-z0-9\-]+)/send", path)
    if m_camp_send and method == "POST":
        require_permission(principal, "email:manage")
        if not check_limit(f"cmp:{principal.principal_id}", settings.rate_limit_dispatch_per_min, 60):
            return True
        cid = m_camp_send.group(1)
        with atomic(conn):
            camp = conn.execute("SELECT * FROM email_campaigns WHERE id = ?", (cid,)).fetchone()
            if not camp:
                raise LedgerError("کمپین یافت نشد.", 404, "NOT_FOUND")
            tpl = conn.execute("SELECT * FROM email_templates WHERE id = ?", (camp["template_id"],)).fetchone()
            if not tpl:
                raise LedgerError("قالب ایمیل یافت نشد.", 404, "TEMPLATE_NOT_FOUND")
            emps = conn.execute("SELECT id, full_name, department, policy_id FROM employees WHERE status = 'active'").fetchall()
            targets = [
                e for e in emps
                if camp["segment_type"] == "all_active"
                or (camp["segment_type"] == "department" and e["department"] == camp["segment_value"])
                or (camp["segment_type"] == "policy" and e["policy_id"] == camp["segment_value"])
                or camp["segment_type"] == "provider"
            ]
            sent_cnt = 0
            fail_cnt = 0
            for e in targets:
                to_addr = f"{e['id'].lower()}@rasa.ir"
                html = render_email_template(tpl["body_html"], {"name": e["full_name"], "period": "دی ۱۴۰۵", "due_date": "1405/10/05", "amount": "2,375,000"})
                r = _dispatch_email_single(conn, settings, to_addr, tpl["subject"], html, campaign_id=cid)
                if r.get("ok"):
                    sent_cnt += 1
                else:
                    fail_cnt += 1
            conn.execute(
                "UPDATE email_campaigns SET status='sent', recipient_count=?, sent_count=?, failed_count=?, sent_at=? WHERE id=?",
                (len(targets), sent_cnt, fail_cnt, _now_iso(), cid),
            )
            write_audit(
                conn, actor_id=principal.principal_id, actor_name=principal.display_name,
                actor_role=principal.role, action="email_campaign_sent", target_type="campaign",
                target_id=cid, outcome="success", level="info", ip_address=ip, request_id=rid,
                metadata={"recipients": len(targets), "sent": sent_cnt},
            )
        send_json(200, {"id": cid, "recipients": len(targets), "sent": sent_cnt, "failed": fail_cnt})
        return True

    m_camp_del = re.fullmatch(r"/api/v1/admin/email/campaigns/([A-Za-z0-9\-]+)", path)
    if m_camp_del and method == "DELETE":
        require_permission(principal, "email:manage")
        conn.execute("DELETE FROM email_campaigns WHERE id = ?", (m_camp_del.group(1),))
        send_json(200, {"deleted": True})
        return True

    # =========================================================================
    # SUPPORT ADMIN (Settings, FAQs CRUD, Tickets & Replies)
    # =========================================================================
    if method == "GET" and path == "/api/v1/admin/support/overview":
        require_permission(principal, "support:manage")
        cfg = conn.execute("SELECT * FROM support_settings WHERE id = 1").fetchone()
        faqs = conn.execute("SELECT * FROM faq_items ORDER BY hit_count DESC, id ASC").fetchall()
        tickets = conn.execute("SELECT * FROM support_tickets ORDER BY updated_at DESC").fetchall()
        t_list = []
        for t in tickets:
            msgs = conn.execute("SELECT * FROM support_messages WHERE ticket_id = ? ORDER BY id ASC", (t["id"],)).fetchall()
            t_list.append({**dict(t), "messages": [dict(m) for m in msgs]})
        send_json(200, {
            "settings": dict(cfg) if cfg else {},
            "faqs": [dict(f) for f in faqs],
            "tickets": t_list,
        })
        return True

    if method == "PUT" and path == "/api/v1/admin/support/settings":
        require_permission(principal, "support:manage")
        body, _ = read_json()
        cur = conn.execute("SELECT * FROM support_settings WHERE id = 1").fetchone()
        conn.execute(
            """
            UPDATE support_settings SET enabled=?, responder_title=?, welcome_message=?, fallback_message=?, working_hours=?, auto_escalate_enabled=?, updated_at=?
            WHERE id = 1
            """,
            (
                1 if body.get("enabled", bool(cur["enabled"])) else 0,
                str(body.get("responder_title", cur["responder_title"]))[:80],
                str(body.get("welcome_message", cur["welcome_message"]))[:240],
                str(body.get("fallback_message", cur["fallback_message"]))[:300],
                str(body.get("working_hours", cur["working_hours"]))[:120],
                1 if body.get("auto_escalate_enabled", bool(cur["auto_escalate_enabled"])) else 0,
                _now_iso(),
            ),
        )
        send_json(200, {"updated": True})
        return True

    if method == "POST" and path == "/api/v1/admin/support/faqs":
        require_permission(principal, "support:manage")
        body, _ = read_json()
        cat = require_str(body, "category", 2, 60)
        q = require_str(body, "question", 4, 240)
        ans = require_str(body, "answer", 4, 1000)
        conn.execute(
            "INSERT INTO faq_items (category, question, keywords, answer, is_public, is_active, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (cat, q, str(body.get("keywords") or "")[:240], ans, 1 if body.get("is_public", True) else 0, 1 if body.get("is_active", True) else 0, _now_iso()),
        )
        send_json(201, {"created": True})
        return True

    m_faq = re.fullmatch(r"/api/v1/admin/support/faqs/(\d+)", path)
    if m_faq and method == "PUT":
        require_permission(principal, "support:manage")
        fid = int(m_faq.group(1))
        body, _ = read_json()
        cur = conn.execute("SELECT * FROM faq_items WHERE id = ?", (fid,)).fetchone()
        if not cur:
            raise LedgerError("پرسش یافت نشد.", 404, "NOT_FOUND")
        conn.execute(
            "UPDATE faq_items SET category=?, question=?, keywords=?, answer=?, is_public=?, is_active=?, updated_at=? WHERE id=?",
            (
                str(body.get("category", cur["category"]))[:60],
                str(body.get("question", cur["question"]))[:240],
                str(body.get("keywords", cur["keywords"]))[:240],
                str(body.get("answer", cur["answer"]))[:1000],
                1 if body.get("is_public", bool(cur["is_public"])) else 0,
                1 if body.get("is_active", bool(cur["is_active"])) else 0,
                _now_iso(), fid,
            ),
        )
        send_json(200, {"updated": True})
        return True

    if m_faq and method == "DELETE":
        require_permission(principal, "support:manage")
        conn.execute("DELETE FROM faq_items WHERE id = ?", (int(m_faq.group(1)),))
        send_json(200, {"deleted": True})
        return True

    m_tkt_rep = re.fullmatch(r"/api/v1/admin/support/tickets/([A-Za-z0-9\-]+)/reply", path)
    if m_tkt_rep and method == "POST":
        require_permission(principal, "support:manage")
        tid = m_tkt_rep.group(1)
        body, _ = read_json()
        reply_text = require_str(body, "body", 2, 1000)
        new_status = body.get("status", "in_progress")
        if new_status not in {"open", "in_progress", "waiting_user", "resolved", "closed"}:
            new_status = "in_progress"
        now_iso = _now_iso()
        with atomic(conn):
            tkt = conn.execute("SELECT * FROM support_tickets WHERE id = ?", (tid,)).fetchone()
            if not tkt:
                raise LedgerError("تیکت یافت نشد.", 404, "NOT_FOUND")
            conn.execute(
                "INSERT INTO support_messages (ticket_id, sender_type, sender_name, body, created_at) VALUES (?, 'agent', ?, ?, ?)",
                (tid, principal.display_name, reply_text, now_iso),
            )
            conn.execute(
                "UPDATE support_tickets SET status=?, assigned_to=?, updated_at=? WHERE id=?",
                (new_status, principal.display_name, now_iso, tid),
            )
            if tkt["requester_type"] == "employee" and tkt["requester_id"]:
                _create_notification(
                    conn, recipient_type="employee", recipient_id=tkt["requester_id"],
                    title=f"پاسخ پشتیبانی ({tid})", body=reply_text[:180],
                    category="support", severity="info", created_by=principal.display_name,
                )
        send_json(200, {"replied": True, "status": new_status})
        return True

    m_tkt_rw = re.fullmatch(r"/api/v1/admin/support/tickets/([A-Za-z0-9\-]+)", path)
    if m_tkt_rw and method == "PUT":
        require_permission(principal, "support:manage")
        tid = m_tkt_rw.group(1)
        body, _ = read_json()
        st = body.get("status", "open")
        if st not in {"open", "in_progress", "waiting_user", "resolved", "closed"}:
            raise ValueError("وضعیت نامعتبر است.")
        conn.execute("UPDATE support_tickets SET status=?, updated_at=? WHERE id=?", (st, _now_iso(), tid))
        send_json(200, {"updated": True})
        return True

    if m_tkt_rw and method == "DELETE":
        require_permission(principal, "support:manage")
        conn.execute("DELETE FROM support_tickets WHERE id = ?", (m_tkt_rw.group(1),))
        send_json(200, {"deleted": True})
        return True

    if method == "GET" and path == "/api/v1/admin/support/tickets/export":
        require_permission(principal, "support:manage")
        rows = conn.execute("SELECT id, requester_name, contact_phone, contact_email, department, subject, priority, status, assigned_to, created_at FROM support_tickets ORDER BY created_at DESC").fetchall()
        send_csv("rasa_support_tickets.csv", _build_csv(
            ["TicketID", "Requester", "Phone", "Email", "Department", "Subject", "Priority", "Status", "AssignedTo", "CreatedAt"],
            [list(r) for r in rows],
        ))
        return True

    # =========================================================================
    # DYNAMIC RBAC ROLES & ADMIN USERS
    # =========================================================================
    if method == "GET" and path == "/api/v1/admin/roles":
        require_permission(principal, "roles:manage")
        roles = conn.execute("SELECT * FROM roles ORDER BY is_system DESC, id ASC").fetchall()
        users = conn.execute("SELECT id, email, full_name, role, department, is_active, totp_enabled, failed_attempts, locked_until, last_login_at FROM admin_users ORDER BY id ASC").fetchall()
        send_json(200, {
            "roles": [{**dict(r), "permissions": json.loads(r["permissions_json"]), "is_system": bool(r["is_system"])} for r in roles],
            "permission_catalog": PERMISSION_CATALOG,
            "users": [{**dict(u), "is_active": bool(u["is_active"]), "totp_enabled": bool(u["totp_enabled"])} for u in users],
        })
        return True

    if method == "POST" and path == "/api/v1/admin/roles":
        require_permission(principal, "roles:manage")
        body, _ = read_json()
        role_id = require_str(body, "id", 2, 32).lower()
        if not re.fullmatch(r"[a-z0-9_]+", role_id):
            raise ValueError("شناسه نقش باید حروف کوچک انگلیسی، عدد یا _ باشد.")
        name = require_str(body, "name", 2, 60)
        perms = body.get("permissions") or []
        valid_keys = {p["key"] for p in PERMISSION_CATALOG}
        clean_perms = sorted({p for p in perms if p in valid_keys})
        conn.execute(
            "INSERT INTO roles (id, name, description, permissions_json, is_system, updated_at) VALUES (?, ?, ?, ?, 0, ?)",
            (role_id, name, str(body.get("description") or "")[:180], json.dumps(clean_perms), _now_iso()),
        )
        write_audit(
            conn, actor_id=principal.principal_id, actor_name=principal.display_name,
            actor_role=principal.role, action="role_created", target_type="role",
            target_id=role_id, outcome="success", level="warning", ip_address=ip, request_id=rid,
        )
        send_json(201, {"id": role_id})
        return True

    m_role = re.fullmatch(r"/api/v1/admin/roles/([a-z0-9_]+)", path)
    if m_role and method == "PUT":
        require_permission(principal, "roles:manage")
        role_id = m_role.group(1)
        body, _ = read_json()
        cur = conn.execute("SELECT * FROM roles WHERE id = ?", (role_id,)).fetchone()
        if not cur:
            raise LedgerError("نقش یافت نشد.", 404, "NOT_FOUND")
        valid_keys = {p["key"] for p in PERMISSION_CATALOG}
        perms = body.get("permissions", json.loads(cur["permissions_json"]))
        clean_perms = sorted({p for p in perms if p in valid_keys})
        if role_id == "superadmin" and "roles:manage" not in clean_perms:
            clean_perms.append("roles:manage")
        conn.execute(
            "UPDATE roles SET name=?, description=?, permissions_json=?, updated_at=? WHERE id=?",
            (str(body.get("name", cur["name"]))[:60], str(body.get("description", cur["description"]))[:180], json.dumps(clean_perms), _now_iso(), role_id),
        )
        write_audit(
            conn, actor_id=principal.principal_id, actor_name=principal.display_name,
            actor_role=principal.role, action="role_permissions_updated", target_type="role",
            target_id=role_id, outcome="success", level="warning", ip_address=ip, request_id=rid,
            metadata={"perm_count": len(clean_perms)},
        )
        send_json(200, {"updated": True, "permissions": clean_perms})
        return True

    if m_role and method == "DELETE":
        require_permission(principal, "roles:manage")
        role_id = m_role.group(1)
        cur = conn.execute("SELECT * FROM roles WHERE id = ?", (role_id,)).fetchone()
        if not cur:
            raise LedgerError("نقش یافت نشد.", 404, "NOT_FOUND")
        if cur["is_system"] == 1:
            raise LedgerError("نقش‌های سیستمی قابل حذف نیستند.", 409, "SYSTEM_ROLE")
        cnt = conn.execute("SELECT COUNT(*) AS c FROM admin_users WHERE role = ?", (role_id,)).fetchone()["c"]
        if cnt > 0:
            raise LedgerError("کاربران متصل به این نقش وجود دارند.", 409, "ROLE_IN_USE")
        conn.execute("DELETE FROM roles WHERE id = ?", (role_id,))
        send_json(200, {"deleted": True})
        return True

    if method == "POST" and path == "/api/v1/admin/users":
        require_permission(principal, "roles:manage")
        body, _ = read_json()
        email = require_str(body, "email", 5, 120).lower()
        if not EMAIL_RE.match(email):
            raise ValueError("ایمیل نامعتبر است.")
        name = require_str(body, "full_name", 2, 80)
        role = require_str(body, "role", 2, 32)
        if not conn.execute("SELECT id FROM roles WHERE id = ?", (role,)).fetchone():
            raise ValueError("نقش انتخاب‌شده وجود ندارد.")
        dept = require_str(body, "department", 2, 60)
        pwd = require_str(body, "password", 10, 128)
        aid = f"ADM-{uuid.uuid4().hex[:6].upper()}"
        totp_sec = generate_totp_secret()
        totp_enc = encrypt_totp_secret(settings.master_key, totp_sec)
        now_s = _now_iso()
        conn.execute(
            "INSERT INTO admin_users (id, email, full_name, role, department, password_hash, totp_secret, totp_secret_enc, totp_enabled, totp_updated_at, is_active, created_at) VALUES (?, ?, ?, ?, ?, ?, '', ?, 1, ?, 1, ?)",
            (aid, email, name, role, dept, hash_password(pwd), totp_enc, now_s, now_s),
        )
        uri = build_otpauth_uri(totp_sec, email, "Rasa Credit")
        write_audit(
            conn, actor_id=principal.principal_id, actor_name=principal.display_name,
            actor_role=principal.role, action="admin_user_created", target_type="admin_user",
            target_id=aid, outcome="success", level="security", ip_address=ip, request_id=rid,
        )
        send_json(201, {
            "id": aid, "email": email, "role": role,
            "totp_enabled": True, "secret_b32": totp_sec, "otpauth_uri": uri, "qr_svg": render_qr_svg(uri),
        })
        return True

    m_au_totp = re.fullmatch(r"/api/v1/admin/users/([A-Za-z0-9\-]+)/totp", path)
    if m_au_totp and method == "POST":
        require_any_permission(principal, "totp:manage", "roles:manage")
        uid = m_au_totp.group(1)
        body, _ = read_json()
        reject_unknown_keys(body, frozenset({"action"}))
        op = require_str(body, "action", 4, 16).lower()
        if op not in {"enable", "reset", "disable"}:
            raise ValueError("عملیات نامعتبر است.")
        with atomic(conn):
            u = conn.execute("SELECT id, email, full_name, role FROM admin_users WHERE id = ?", (uid,)).fetchone()
            if not u:
                raise LedgerError("کاربر یافت نشد.", 404, "NOT_FOUND")
            now_s = _now_iso()
            if op == "disable":
                conn.execute("UPDATE admin_users SET totp_enabled=0, totp_secret='', totp_secret_enc='', totp_updated_at=? WHERE id=?", (now_s, uid))
                write_audit(
                    conn, actor_id=principal.principal_id, actor_name=principal.display_name,
                    actor_role=principal.role, action="admin_totp_disabled", target_type="admin_user",
                    target_id=uid, outcome="success", level="security", ip_address=ip, request_id=rid,
                )
                send_json(200, {"id": uid, "totp_enabled": False})
                return True
            secret = generate_totp_secret()
            enc = encrypt_totp_secret(settings.master_key, secret)
            conn.execute("UPDATE admin_users SET totp_enabled=1, totp_secret='', totp_secret_enc=?, totp_updated_at=? WHERE id=?", (enc, now_s, uid))
            write_audit(
                conn, actor_id=principal.principal_id, actor_name=principal.display_name,
                actor_role=principal.role, action=f"admin_totp_{op}", target_type="admin_user",
                target_id=uid, outcome="success", level="security", ip_address=ip, request_id=rid,
            )
            uri = build_otpauth_uri(secret, u["email"], "Rasa Credit")
            out: dict[str, Any] = {
                "id": uid, "full_name": u["full_name"], "totp_enabled": True,
                "secret_b32": secret, "otpauth_uri": uri, "qr_svg": render_qr_svg(uri),
            }
            if settings.env in {"development", "test"}:
                out["dev_current_code"] = generate_totp(secret)
            send_json(200, out)
        return True

    m_au = re.fullmatch(r"/api/v1/admin/users/([A-Za-z0-9\-]+)", path)
    if m_au and method == "PUT":
        require_permission(principal, "roles:manage")
        uid = m_au.group(1)
        body, _ = read_json()
        cur = conn.execute("SELECT * FROM admin_users WHERE id = ?", (uid,)).fetchone()
        if not cur:
            raise LedgerError("کاربر یافت نشد.", 404, "NOT_FOUND")
        role = str(body.get("role", cur["role"]))
        if not conn.execute("SELECT id FROM roles WHERE id = ?", (role,)).fetchone():
            raise ValueError("نقش نامعتبر است.")
        active = 1 if body.get("is_active", bool(cur["is_active"])) else 0
        conn.execute(
            "UPDATE admin_users SET full_name=?, role=?, department=?, is_active=? WHERE id=?",
            (str(body.get("full_name", cur["full_name"]))[:80], role, str(body.get("department", cur["department"]))[:60], active, uid),
        )
        if active == 0:
            revoke_all_principal_sessions(conn, "admin", uid)
        send_json(200, {"updated": True})
        return True

    if m_au and method == "DELETE":
        require_permission(principal, "roles:manage")
        uid = m_au.group(1)
        if uid == principal.principal_id:
            raise LedgerError("امکان حذف حساب کاربری جاری وجود ندارد.", 409, "SELF_DELETE_BLOCKED")
        conn.execute("UPDATE admin_users SET is_active = 0 WHERE id = ?", (uid,))
        revoke_all_principal_sessions(conn, "admin", uid)
        send_json(200, {"deactivated": True})
        return True

    m_au_un = re.fullmatch(r"/api/v1/admin/users/([A-Za-z0-9\-]+)/unlock", path)
    if m_au_un and method == "POST":
        require_permission(principal, "roles:manage")
        conn.execute("UPDATE admin_users SET failed_attempts = 0, locked_until = NULL WHERE id = ?", (m_au_un.group(1),))
        send_json(200, {"unlocked": True})
        return True

    # =========================================================================
    # COMPREHENSIVE REPORTING CENTER (JSON + CSV)
    # =========================================================================
    m_rep = re.fullmatch(r"/api/v1/admin/reports/([a-z_]+)", path)
    if method == "GET" and m_rep:
        require_permission(principal, "reports:read")
        rkey = m_rep.group(1)
        fmt = (query.get("format", ["json"])[0] or "json").lower()
        prov = (query.get("provider_id", ["all"])[0] or "all").strip()
        status_f = (query.get("status", ["all"])[0] or "all").strip()

        if rkey == "credit_balances":
            rows = conn.execute(
                """
                SELECT e.id, e.full_name, e.department, p.name AS policy_name, e.status,
                       e.total_limit_toman, COALESCE(SUM(s.allocated_toman), 0) AS allocated_toman,
                       COALESCE(SUM(s.used_toman), 0) AS used_toman,
                       COALESCE(SUM(s.reserved_toman), 0) AS reserved_toman, e.debt_toman
                FROM employees e
                JOIN policies p ON p.id = e.policy_id
                LEFT JOIN employee_provider_shares s ON s.employee_id = e.id
                WHERE e.archived_at IS NULL
                GROUP BY e.id ORDER BY e.full_name
                """
            ).fetchall()
            columns = ["شناسه", "نام و نام خانوادگی", "واحد", "سیاست", "وضعیت", "سقف کل", "تخصیص‌یافته", "مصرف", "رزرو", "بدهی"]
            data_rows = [list(r) for r in rows if status_f == "all" or r["status"] == status_f]
            title = "گزارش جامع مصرف و مانده اعتبار"
        elif rkey == "transactions":
            rows = conn.execute(
                """
                SELECT t.id, t.created_at, e.full_name, pr.name, t.merchant_name, t.channel,
                       t.amount_toman, t.fee_toman, t.installment_count, t.state, COALESCE(t.provider_trace_id, '-')
                FROM transactions t JOIN employees e ON e.id = t.employee_id JOIN providers pr ON pr.id = t.provider_id
                ORDER BY t.created_at DESC
                """
            ).fetchall()
            columns = ["شناسه", "زمان", "کارمند", "تامین‌کننده", "پذیرنده", "کانال", "مبلغ", "کارمزد", "اقساط", "وضعیت", "کد رهگیری"]
            data_rows = [list(r) for r in rows if (prov == "all" or r[3].lower().find(prov) >= 0) and (status_f == "all" or r[9] == status_f)]
            title = "گزارش جامع تراکنش‌ها"
        elif rkey == "installments":
            rows = conn.execute(
                """
                SELECT i.id, e.full_name, e.department, pr.name, i.tx_id, i.installment_no || '/' || i.installment_total,
                       i.amount_toman, i.due_date, i.settlement_mode, i.status
                FROM installments i JOIN employees e ON e.id = i.employee_id JOIN providers pr ON pr.id = i.provider_id
                ORDER BY i.due_date ASC
                """
            ).fetchall()
            columns = ["شناسه قسط", "کارمند", "واحد", "تامین‌کننده", "تراکنش", "نوبت", "مبلغ", "سررسید", "شیوه تسویه", "وضعیت"]
            data_rows = [list(r) for r in rows if status_f == "all" or r[9] == status_f]
            title = "گزارش اقساط و کسر از حقوق"
        elif rkey == "reconciliations":
            rows = conn.execute(
                """
                SELECT r.id, r.recon_date, pr.name, COALESCE(r.tx_id, '-'), r.mismatch_type,
                       r.rasa_amount_toman, r.provider_amount_toman, r.diff_toman, r.status, r.reason
                FROM reconciliations r JOIN providers pr ON pr.id = r.provider_id ORDER BY r.created_at DESC
                """
            ).fetchall()
            columns = ["شناسه", "تاریخ", "تامین‌کننده", "تراکنش", "نوع مغایرت", "ثبت سازمان", "گزارش تامین‌کننده", "اختلاف", "وضعیت", "شرح"]
            data_rows = [list(r) for r in rows if status_f == "all" or r[8] == status_f]
            title = "گزارش تطبیق مالی و مغایرت‌ها"
        elif rkey == "communications":
            rows_sms = conn.execute("SELECT 'SMS', provider, mode, event_key, recipient_masked, status, created_at FROM sms_logs ORDER BY id DESC LIMIT 100").fetchall()
            rows_eml = conn.execute("SELECT 'EMAIL', 'smtp', mode, subject, recipient_masked, status, created_at FROM email_logs ORDER BY id DESC LIMIT 100").fetchall()
            columns = ["کانال", "درگاه", "حالت", "موضوع/رویداد", "گیرنده (ماسک)", "وضعیت", "زمان"]
            data_rows = [list(r) for r in list(rows_sms) + list(rows_eml)]
            title = "گزارش ارسال پیامک و ایمیل"
        elif rkey == "support":
            rows = conn.execute(
                "SELECT id, requester_name, department, category, subject, priority, status, COALESCE(assigned_to, '-'), created_at FROM support_tickets ORDER BY created_at DESC"
            ).fetchall()
            columns = ["کد تیکت", "متقاضی", "واحد", "دسته", "موضوع", "اولویت", "وضعیت", "کارشناس", "زمان"]
            data_rows = [list(r) for r in rows if status_f == "all" or r[6] == status_f]
            title = "گزارش تیکت‌ها و پشتیبانی"
        elif rkey == "audit":
            rows = conn.execute(
                "SELECT seq, created_at, actor_name, actor_role, action, target_id, ip_address, outcome, level FROM audit_logs ORDER BY seq DESC LIMIT 200"
            ).fetchall()
            columns = ["ردیف", "زمان", "اقدام‌کننده", "نقش", "عملیات", "هدف", "IP", "نتیجه", "سطح"]
            data_rows = [list(r) for r in rows if status_f == "all" or r[8] == status_f]
            title = "گزارش رویدادهای امنیتی و ممیزی"
        else:
            raise LedgerError("نوع گزارش یافت نشد.", 404, "REPORT_NOT_FOUND")

        if fmt == "csv":
            send_csv(f"rasa_report_{rkey}.csv", _build_csv(columns, data_rows))
        else:
            send_json(200, {"report_key": rkey, "title": title, "columns": columns, "rows": data_rows, "row_count": len(data_rows)})
        return True

    return False
