"""SQLite schema extensions for RBAC roles, SMS (Kavenegar/Melipayamak), reminders, email, notifications, and support."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone

from .config import ROLE_PERMISSIONS

EXTENDED_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS roles (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    permissions_json TEXT NOT NULL,
    is_system INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS password_reset_tokens (
    id TEXT PRIMARY KEY,
    admin_user_id TEXT NOT NULL REFERENCES admin_users(id) ON DELETE CASCADE,
    token_hash TEXT UNIQUE NOT NULL,
    used INTEGER NOT NULL DEFAULT 0,
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sms_settings (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    active_provider TEXT NOT NULL CHECK (active_provider IN ('kavenegar', 'melipayamak')),
    mode TEXT NOT NULL CHECK (mode IN ('sandbox', 'live')),
    enabled INTEGER NOT NULL DEFAULT 1,
    kavenegar_api_key_enc TEXT NOT NULL DEFAULT '',
    kavenegar_sender TEXT NOT NULL DEFAULT '',
    melipayamak_username TEXT NOT NULL DEFAULT '',
    melipayamak_password_enc TEXT NOT NULL DEFAULT '',
    melipayamak_sender TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sms_templates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_key TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL,
    kavenegar_template TEXT NOT NULL DEFAULT '',
    melipayamak_body_id TEXT NOT NULL DEFAULT '',
    raw_text TEXT NOT NULL DEFAULT '',
    variables_json TEXT NOT NULL DEFAULT '[]',
    use_pattern INTEGER NOT NULL DEFAULT 1,
    is_active INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sms_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    provider TEXT NOT NULL,
    mode TEXT NOT NULL,
    event_key TEXT NOT NULL,
    recipient_masked TEXT NOT NULL,
    template_ref TEXT NOT NULL,
    status TEXT NOT NULL,
    provider_message_id TEXT NOT NULL DEFAULT '',
    request_preview_json TEXT NOT NULL DEFAULT '{}',
    response_preview_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reminder_rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    trigger_type TEXT NOT NULL CHECK (trigger_type IN (
        'installment_due_before', 'installment_overdue', 'credit_expiry', 'ticket_sla'
    )),
    offset_days INTEGER NOT NULL DEFAULT 3,
    channel_sms INTEGER NOT NULL DEFAULT 1,
    channel_email INTEGER NOT NULL DEFAULT 0,
    channel_inapp INTEGER NOT NULL DEFAULT 1,
    sms_event_key TEXT NOT NULL DEFAULT 'installment_reminder',
    is_active INTEGER NOT NULL DEFAULT 1,
    last_run_at TEXT,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS notifications (
    id TEXT PRIMARY KEY,
    recipient_type TEXT NOT NULL CHECK (recipient_type IN ('all', 'role', 'department', 'employee', 'admin')),
    recipient_id TEXT NOT NULL DEFAULT '*',
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'system',
    severity TEXT NOT NULL DEFAULT 'info' CHECK (severity IN ('info', 'success', 'warning', 'danger')),
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS notification_reads (
    notification_id TEXT NOT NULL REFERENCES notifications(id) ON DELETE CASCADE,
    principal_type TEXT NOT NULL,
    principal_id TEXT NOT NULL,
    read_at TEXT NOT NULL,
    PRIMARY KEY (notification_id, principal_type, principal_id)
);

CREATE TABLE IF NOT EXISTS email_settings (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    mode TEXT NOT NULL CHECK (mode IN ('sandbox', 'live')),
    enabled INTEGER NOT NULL DEFAULT 1,
    smtp_host TEXT NOT NULL DEFAULT '',
    smtp_port INTEGER NOT NULL DEFAULT 587,
    use_tls INTEGER NOT NULL DEFAULT 1,
    username TEXT NOT NULL DEFAULT '',
    password_enc TEXT NOT NULL DEFAULT '',
    from_name TEXT NOT NULL DEFAULT 'سامانه اعتبار سازمان',
    from_email TEXT NOT NULL DEFAULT 'noreply@rasa.ir',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS email_templates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    template_key TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    subject TEXT NOT NULL,
    body_html TEXT NOT NULL,
    variables_json TEXT NOT NULL DEFAULT '[]',
    is_active INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS email_campaigns (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    template_id INTEGER REFERENCES email_templates(id) ON DELETE SET NULL,
    segment_type TEXT NOT NULL CHECK (segment_type IN ('all_active', 'department', 'policy', 'provider')),
    segment_value TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL CHECK (status IN ('draft', 'scheduled', 'sent')),
    recipient_count INTEGER NOT NULL DEFAULT 0,
    sent_count INTEGER NOT NULL DEFAULT 0,
    failed_count INTEGER NOT NULL DEFAULT 0,
    scheduled_at TEXT,
    sent_at TEXT,
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS email_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id TEXT REFERENCES email_campaigns(id) ON DELETE SET NULL,
    recipient_masked TEXT NOT NULL,
    subject TEXT NOT NULL,
    mode TEXT NOT NULL,
    status TEXT NOT NULL,
    message_id TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS support_settings (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    enabled INTEGER NOT NULL DEFAULT 1,
    responder_title TEXT NOT NULL DEFAULT 'پاسخگوی پشتیبانی سازمان',
    welcome_message TEXT NOT NULL DEFAULT 'موضوع مورد نظر را انتخاب کنید یا پرسش خود را بنویسید.',
    fallback_message TEXT NOT NULL DEFAULT 'پاسخ قطعی برای این پرسش در پایگاه دانش ثبت نشده است. اطلاعات تماس خود را جهت ارجاع به کارشناس وارد کنید.',
    working_hours TEXT NOT NULL DEFAULT 'شنبه تا چهارشنبه ۰۸:۳۰ تا ۱۷:۰۰',
    auto_escalate_enabled INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS faq_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    category TEXT NOT NULL,
    question TEXT NOT NULL,
    keywords TEXT NOT NULL DEFAULT '',
    answer TEXT NOT NULL,
    is_public INTEGER NOT NULL DEFAULT 1,
    is_active INTEGER NOT NULL DEFAULT 1,
    hit_count INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS support_tickets (
    id TEXT PRIMARY KEY,
    source TEXT NOT NULL DEFAULT 'widget',
    requester_type TEXT NOT NULL DEFAULT 'guest',
    requester_id TEXT,
    requester_name TEXT NOT NULL,
    contact_phone TEXT NOT NULL DEFAULT '',
    contact_email TEXT NOT NULL DEFAULT '',
    department TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT 'general',
    subject TEXT NOT NULL,
    priority TEXT NOT NULL DEFAULT 'normal' CHECK (priority IN ('low', 'normal', 'high')),
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'in_progress', 'waiting_user', 'resolved', 'closed')),
    assigned_to TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS support_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id TEXT NOT NULL REFERENCES support_tickets(id) ON DELETE CASCADE,
    sender_type TEXT NOT NULL CHECK (sender_type IN ('user', 'auto', 'agent')),
    sender_name TEXT NOT NULL,
    body TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS calendar_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    jalali_month INTEGER NOT NULL CHECK (jalali_month BETWEEN 1 AND 12),
    jalali_day INTEGER NOT NULL CHECK (jalali_day BETWEEN 1 AND 31),
    title TEXT NOT NULL,
    event_type TEXT NOT NULL DEFAULT 'national' CHECK (event_type IN ('national', 'religious', 'organization')),
    is_holiday INTEGER NOT NULL DEFAULT 0,
    is_active INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS hadiths (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    text TEXT NOT NULL,
    source TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS org_units (
    id TEXT PRIMARY KEY,
    code TEXT UNIQUE NOT NULL,
    name TEXT UNIQUE NOT NULL,
    unit_type TEXT NOT NULL CHECK (unit_type IN ('executive', 'deputy', 'directorate', 'department', 'team')),
    parent_id TEXT REFERENCES org_units(id) ON DELETE RESTRICT,
    manager_name TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    sort_order INTEGER NOT NULL DEFAULT 0,
    is_active INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_notif_created ON notifications(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_sms_logs_created ON sms_logs(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_email_logs_created ON email_logs(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_tickets_status ON support_tickets(status, updated_at DESC);
"""


def apply_extended_schema_and_seed(conn: sqlite3.Connection, master_key: bytes | None = None) -> None:
    from .security import encrypt_totp_secret

    conn.executescript(EXTENDED_SCHEMA_SQL)

    # Ensure employees columns exist for safe soft-deletion & per-user Google Authenticator MFA.
    emp_cols = {r["name"] for r in conn.execute("PRAGMA table_info(employees)").fetchall()}
    if "archived_at" not in emp_cols:
        conn.execute("ALTER TABLE employees ADD COLUMN archived_at TEXT")
    if "totp_enabled" not in emp_cols:
        conn.execute("ALTER TABLE employees ADD COLUMN totp_enabled INTEGER NOT NULL DEFAULT 0")
    if "totp_secret_enc" not in emp_cols:
        conn.execute("ALTER TABLE employees ADD COLUMN totp_secret_enc TEXT NOT NULL DEFAULT ''")
    if "totp_updated_at" not in emp_cols:
        conn.execute("ALTER TABLE employees ADD COLUMN totp_updated_at TEXT")
    if "totp_last_step" not in emp_cols:
        conn.execute("ALTER TABLE employees ADD COLUMN totp_last_step INTEGER NOT NULL DEFAULT 0")
    if "password_hash" not in emp_cols:
        conn.execute("ALTER TABLE employees ADD COLUMN password_hash TEXT NOT NULL DEFAULT ''")

    # Separate login OTP challenges from mobile password-reset OTP challenges.
    otp_cols = {r["name"] for r in conn.execute("PRAGMA table_info(otp_challenges)").fetchall()}
    if "purpose" not in otp_cols:
        conn.execute("ALTER TABLE otp_challenges ADD COLUMN purpose TEXT NOT NULL DEFAULT 'login'")

    # Short-lived single-use challenges for two-step admin login (password -> TOTP).
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS admin_mfa_challenges (
            id TEXT PRIMARY KEY,
            admin_id TEXT NOT NULL REFERENCES admin_users(id) ON DELETE CASCADE,
            attempts INTEGER NOT NULL DEFAULT 0,
            consumed INTEGER NOT NULL DEFAULT 0,
            expires_at TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )

    # Editable landing-card presentation fields for providers (managed from Admin Console).
    prov_cols = {r["name"] for r in conn.execute("PRAGMA table_info(providers)").fetchall()}
    if "card_subtitle" not in prov_cols:
        conn.execute("ALTER TABLE providers ADD COLUMN card_subtitle TEXT NOT NULL DEFAULT ''")
    if "card_description" not in prov_cols:
        conn.execute("ALTER TABLE providers ADD COLUMN card_description TEXT NOT NULL DEFAULT ''")
    if "card_tags_json" not in prov_cols:
        conn.execute("ALTER TABLE providers ADD COLUMN card_tags_json TEXT NOT NULL DEFAULT '[]'")
    if "card_categories_json" not in prov_cols:
        conn.execute("ALTER TABLE providers ADD COLUMN card_categories_json TEXT NOT NULL DEFAULT '[]'")
    if "max_installments" not in prov_cols:
        conn.execute("ALTER TABLE providers ADD COLUMN max_installments INTEGER NOT NULL DEFAULT 12")

    # Populate initial editable card copy once if empty
    default_cards = {
        "digipay": (
            "خرید اقساطی آنلاین و پذیرندگان",
            "اتصال مستقیم به دیجی‌کالا و شبکه فروشگاه‌های آنلاین و حضوری طرف قرارداد با تایید تحویل خودکار.",
            ["دیجی‌کالا", "کالای دیجیتال", "لوازم خانگی"],
            ["online", "store"],
            12,
        ),
        "tara": (
            "بارکد حضوری و خرید آنلاین",
            "خرید سریع از فروشگاه‌های زنجیره‌ای، پوشاک، لوازم خانگی و خدمات درمانی با بارکد یک‌بارمصرف.",
            ["هایپرمارکت", "پوشاک", "درمانی"],
            ["online", "store"],
            10,
        ),
        "nesiba": (
            "کیف اعتبار رفاهی سازمانی",
            "بهره‌مندی از خدمات رفاهی، بیمه تکمیلی، گردشگری و رزرو هتل‌های طرف قرارداد با شناسه مستعار.",
            ["بیمه", "گردشگری", "رفاهی"],
            ["welfare", "online"],
            12,
        ),
    }
    for pid, (sub, desc, tags, cats, max_m) in default_cards.items():
        conn.execute(
            """
            UPDATE providers
            SET card_subtitle = CASE WHEN card_subtitle = '' THEN ? ELSE card_subtitle END,
                card_description = CASE WHEN card_description = '' THEN ? ELSE card_description END,
                card_tags_json = CASE WHEN card_tags_json IN ('', '[]') THEN ? ELSE card_tags_json END,
                card_categories_json = CASE WHEN card_categories_json IN ('', '[]') THEN ? ELSE card_categories_json END,
                max_installments = CASE WHEN max_installments IS NULL OR max_installments <= 0 THEN ? ELSE max_installments END
            WHERE id = ?
            """,
            (sub, desc, json.dumps(tags, ensure_ascii=False), json.dumps(cats, ensure_ascii=False), max_m, pid),
        )

    # Performance composite indexes on hot queries (safe after column migrations).
    conn.executescript("""
        CREATE INDEX IF NOT EXISTS idx_sessions_active
            ON sessions(principal_type, principal_id, revoked_at, expires_at);
        CREATE INDEX IF NOT EXISTS idx_employees_status_arch
            ON employees(archived_at, status);
        CREATE INDEX IF NOT EXISTS idx_inst_emp_due
            ON installments(employee_id, due_date);
        CREATE INDEX IF NOT EXISTS idx_tx_state_created
            ON transactions(state, created_at DESC);
    """)

    # Ensure admin_users encrypted TOTP columns exist and migrate any plaintext secrets.
    adm_cols = {r["name"] for r in conn.execute("PRAGMA table_info(admin_users)").fetchall()}
    if "totp_enabled" not in adm_cols:
        conn.execute("ALTER TABLE admin_users ADD COLUMN totp_enabled INTEGER NOT NULL DEFAULT 1")
    if "totp_secret_enc" not in adm_cols:
        conn.execute("ALTER TABLE admin_users ADD COLUMN totp_secret_enc TEXT NOT NULL DEFAULT ''")
    if "totp_updated_at" not in adm_cols:
        conn.execute("ALTER TABLE admin_users ADD COLUMN totp_updated_at TEXT")
    if "totp_last_step" not in adm_cols:
        conn.execute("ALTER TABLE admin_users ADD COLUMN totp_last_step INTEGER NOT NULL DEFAULT 0")

    # Ensure otp_challenges supports multi-step SMS -> TOTP MFA and 60s SMS fallback.
    ch_cols = {r["name"] for r in conn.execute("PRAGMA table_info(otp_challenges)").fetchall()}
    if "mfa_stage" not in ch_cols:
        conn.execute("ALTER TABLE otp_challenges ADD COLUMN mfa_stage TEXT NOT NULL DEFAULT 'sms'")
    if "sms_verified_at" not in ch_cols:
        conn.execute("ALTER TABLE otp_challenges ADD COLUMN sms_verified_at TEXT")

    # Per-role session timeout policies (default: 10 minutes across all roles).
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS session_policies (
            role TEXT PRIMARY KEY,
            timeout_minutes INTEGER NOT NULL DEFAULT 10 CHECK (timeout_minutes BETWEEN 1 AND 1440),
            updated_at TEXT NOT NULL
        )
        """
    )
    now_sp = datetime.now(timezone.utc).isoformat()
    default_roles = ["employee", "superadmin", "hr", "finance", "it", "support", "auditor"]
    try:
        db_roles = [r["id"] for r in conn.execute("SELECT id FROM roles").fetchall()]
        default_roles = list(dict.fromkeys(default_roles + db_roles))
    except Exception:
        pass
    for rname in default_roles:
        conn.execute(
            "INSERT OR IGNORE INTO session_policies (role, timeout_minutes, updated_at) VALUES (?, 10, ?)",
            (rname, now_sp),
        )

    # UI appearance settings (e.g., selectable login card animation model).
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS ui_settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        "INSERT OR IGNORE INTO ui_settings (key, value, updated_at) VALUES ('login_animation_model', 'glass', ?)",
        (now_sp,),
    )
    conn.execute(
        "INSERT OR IGNORE INTO ui_settings (key, value, updated_at) VALUES ('ui_design_mode', 'classic', ?)",
        (now_sp,),
    )

    # Keep seeded system roles synced with any newly added permission keys.
    for role_id, default_perms in ROLE_PERMISSIONS.items():
        if role_id == "employee":
            continue
        row = conn.execute("SELECT permissions_json, is_system FROM roles WHERE id = ?", (role_id,)).fetchone()
        if row and row["is_system"] == 1:
            current_perms = set(json.loads(row["permissions_json"]))
            merged = sorted(current_perms | set(default_perms))
            if len(merged) != len(current_perms):
                conn.execute(
                    "UPDATE roles SET permissions_json = ?, updated_at = ? WHERE id = ?",
                    (json.dumps(merged), now_sp, role_id),
                )
    conn.commit()

    if master_key:
        now_mig = datetime.now(timezone.utc).isoformat()
        legacy_admins = conn.execute(
            "SELECT id, totp_secret FROM admin_users WHERE (totp_secret_enc = '' OR totp_secret_enc IS NULL) AND totp_secret != ''"
        ).fetchall()
        for row in legacy_admins:
            enc = encrypt_totp_secret(master_key, row["totp_secret"])
            conn.execute(
                "UPDATE admin_users SET totp_secret_enc = ?, totp_secret = '', totp_updated_at = ? WHERE id = ?",
                (enc, now_mig, row["id"]),
            )
        conn.commit()

    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()

    # 1. Seed dynamic roles table
    if conn.execute("SELECT COUNT(*) AS c FROM roles").fetchone()["c"] == 0:
        role_defs = [
            ("superadmin", "مدیر کل سامانه", "دسترسی کامل به تمام ماژول‌ها، تنظیمات و مدیریت نقش‌ها", 1),
            ("hr", "منابع انسانی", "مدیریت چرخه عضویت کارکنان، تایید، تعلیق و پشتیبانی", 1),
            ("finance", "مالی و تطبیق", "مدیریت سقف، دفتر مرکزی، تطبیق، کسر از حقوق و گزارشات", 1),
            ("it", "فناوری اطلاعات و امنیت", "آداپتورهای API، پیامک، ایمیل، نشست‌ها و ممیزی امنیتی", 1),
            ("support", "پشتیبانی کاربران", "رسیدگی به تیکت‌ها، پایگاه دانش و اعلان‌ها", 1),
            ("auditor", "بازرسی و حسابرسی", "دسترسی فقط‌خواندنی به گزارشات، دفتر مرکزی و ممیزی", 1),
        ]
        for rid, name, desc, is_sys in role_defs:
            perms = sorted(ROLE_PERMISSIONS.get(rid, frozenset()))
            conn.execute(
                """
                INSERT INTO roles (id, name, description, permissions_json, is_system, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (rid, name, desc, json.dumps(perms), is_sys, now_iso),
            )

    # 2. Seed SMS settings & templates (Kavenegar + Melipayamak)
    if conn.execute("SELECT COUNT(*) AS c FROM sms_settings").fetchone()["c"] == 0:
        conn.execute(
            """
            INSERT INTO sms_settings (
                id, active_provider, mode, enabled,
                kavenegar_api_key_enc, kavenegar_sender,
                melipayamak_username, melipayamak_password_enc, melipayamak_sender, updated_at
            ) VALUES (1, 'kavenegar', 'sandbox', 1, '', '10004346', '', '', '50004001', ?)
            """,
            (now_iso,),
        )

    if conn.execute("SELECT COUNT(*) AS c FROM sms_templates").fetchone()["c"] == 0:
        sms_tpls = [
            ("otp_login", "کد یکبار مصرف ورود", "rasa-otp", "104512", "کد ورود به سامانه اعتبار سازمان: {token1}", ["code"]),
            ("purchase_reserved", "رزرو اعتبار خرید", "rasa-reserve", "104513", "مبلغ {token1} تومان نزد {token2} رزرو شد. کد: {token3}", ["amount", "provider", "tx_id"]),
            ("purchase_verified", "تایید نهایی خرید", "rasa-verify", "104514", "خرید مبلغ {token1} تومان نزد {token2} تایید شد. رهگیری: {token3}", ["amount", "provider", "trace_id"]),
            ("installment_reminder", "یادآور سررسید قسط", "rasa-installment", "104515", "یادآور سررسید قسط {token1} به مبلغ {token2} تومان در تاریخ {token3}", ["provider", "amount", "due_date"]),
            ("credit_suspended", "تعلیق اعتبار سازمانی", "rasa-suspend", "104516", "اعتبار سازمانی شما در تاریخ {token1} تعلیق شد.", ["date"]),
            ("password_reset", "لینک بازیابی رمز عبور", "rasa-reset", "104517", "کد بازیابی رمز عبور پنل مدیریت سازمان: {token1}", ["code"]),
            ("ticket_reply", "پاسخ کارشناس پشتیبانی", "rasa-ticket", "104518", "پاسخ جدید برای تیکت {token1} ثبت شد.", ["ticket_id"]),
        ]
        for ek, title, kvn, mpy, raw, vars_list in sms_tpls:
            conn.execute(
                """
                INSERT INTO sms_templates (
                    event_key, title, kavenegar_template, melipayamak_body_id,
                    raw_text, variables_json, use_pattern, is_active, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, 1, 1, ?)
                """,
                (ek, title, kvn, mpy, raw, json.dumps(vars_list), now_iso),
            )

    # 3. Seed Reminder Rules
    if conn.execute("SELECT COUNT(*) AS c FROM reminder_rules").fetchone()["c"] == 0:
        rules = [
            ("یادآور ۳ روز پیش از سررسید قسط", "installment_due_before", 3, 1, 1, 1, "installment_reminder", 1),
            ("یادآور روز سررسید قسط", "installment_due_before", 0, 1, 0, 1, "installment_reminder", 1),
            ("هشدار قسط معوق (۷ روز تاخیر)", "installment_overdue", 7, 1, 1, 1, "installment_reminder", 1),
            ("هشدار انقضای اعتبار (۳۰ روز مانده)", "credit_expiry", 30, 0, 1, 1, "installment_reminder", 1),
        ]
        for title, ttype, off, cs, ce, ci, ek, act in rules:
            conn.execute(
                """
                INSERT INTO reminder_rules (
                    title, trigger_type, offset_days, channel_sms, channel_email,
                    channel_inapp, sms_event_key, is_active, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (title, ttype, off, cs, ce, ci, ek, act, now_iso),
            )

    # 4. Seed initial Notifications
    if conn.execute("SELECT COUNT(*) AS c FROM notifications").fetchone()["c"] == 0:
        notifs = [
            ("NTF-1001", "all", "*", "به‌روزرسانی چرخه تسویه دیجی‌پی", "ثبت مرحله اعلام تحویل (deliver) برای تراکنش‌های اعتباری دیجی‌پی فعال است.", "provider", "info", "SYSTEM", (now - timedelta(days=2)).isoformat()),
            ("NTF-1002", "role", "finance", "مغایرت باز مالی نیازمند بررسی", "مورد REC-301 مربوط به اختلاف کارمزد در کارتابل تطبیق مالی ثبت شده است.", "reconciliation", "warning", "SYSTEM", (now - timedelta(hours=10)).isoformat()),
            ("NTF-1003", "role", "hr", "کارمند در انتظار احراز عضویت", "درخواست عضویت EMP-1003 در صف بررسی منابع انسانی قرار دارد.", "employee", "info", "SYSTEM", (now - timedelta(hours=6)).isoformat()),
            ("NTF-1004", "employee", "EMP-1001", "یادآور سررسید قسط آتی", "سررسید اقساط دوره ۱۴۰۵/۱۰/۰۵ به مبلغ ۲,۳۷۵,۰۰۰ تومان نزدیک است.", "installment", "warning", "SYSTEM", (now - timedelta(hours=3)).isoformat()),
        ]
        conn.executemany(
            """
            INSERT INTO notifications (
                id, recipient_type, recipient_id, title, body, category, severity, created_by, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            notifs,
        )

    # 5. Seed Email Settings, Templates & Campaigns
    if conn.execute("SELECT COUNT(*) AS c FROM email_settings").fetchone()["c"] == 0:
        conn.execute(
            """
            INSERT INTO email_settings (
                id, mode, enabled, smtp_host, smtp_port, use_tls,
                username, password_enc, from_name, from_email, updated_at
            ) VALUES (1, 'sandbox', 1, 'smtp.rasa.ir', 587, 1, '', '', 'سامانه اعتبار سازمان', 'noreply@rasa.ir', ?)
            """,
            (now_iso,),
        )

    if conn.execute("SELECT COUNT(*) AS c FROM email_templates").fetchone()["c"] == 0:
        tpls = [
            ("installment_due", "اطلاع‌رسانی سررسید قسط", "یادآور سررسید قسط اعتبار سازمانی",
             "<div dir='rtl' style='font-family:Tahoma,sans-serif;line-height:1.8'><h3>{{name}} گرامی</h3><p>مبلغ قسط سررسیدشده شما در تاریخ <strong>{{due_date}}</strong> برابر با <strong>{{amount}}</strong> تومان است.</p><p>واحد مالی سازمان</p></div>",
             ["name", "due_date", "amount"]),
            ("provider_announcement", "اطلاعیه فعال‌سازی تامین‌کننده", "اطلاعیه خدمات اعتباری جدید سازمان",
             "<div dir='rtl' style='font-family:Tahoma,sans-serif;line-height:1.8'><h3>{{name}} گرامی</h3><p>تامین‌کننده جدید در سامانه اعتبار سازمانی فعال شد. برای مشاهده سهمیه و شناسه مستعار وارد درگاه شوید.</p></div>",
             ["name"]),
            ("monthly_summary", "گزارش ماهانه اعتبار رفاهی", "خلاصه وضعیت اعتبار سازمانی دوره {{period}}",
             "<div dir='rtl' style='font-family:Tahoma,sans-serif;line-height:1.8'><h3>{{name}} گرامی</h3><p>خلاصه مصرف و مانده اعتبار شما در دوره <strong>{{period}}</strong> از طریق پنل کارمند در دسترس است.</p></div>",
             ["name", "period"]),
        ]
        for key, name, subj, body_html, vlist in tpls:
            conn.execute(
                """
                INSERT INTO email_templates (
                    template_key, name, subject, body_html, variables_json, is_active, updated_at
                ) VALUES (?, ?, ?, ?, ?, 1, ?)
                """,
                (key, name, subj, body_html, json.dumps(vlist), now_iso),
            )

    if conn.execute("SELECT COUNT(*) AS c FROM email_campaigns").fetchone()["c"] == 0:
        tpl_row = conn.execute("SELECT id FROM email_templates WHERE template_key = 'provider_announcement'").fetchone()
        tpl_id = tpl_row["id"] if tpl_row else None
        conn.execute(
            """
            INSERT INTO email_campaigns (
                id, name, template_id, segment_type, segment_value, status,
                recipient_count, sent_count, failed_count, sent_at, created_by, created_at
            ) VALUES ('CMP-1001', 'اطلاع‌رسانی اتصال درگاه دیجی‌پی', ?, 'all_active', '', 'sent', 4, 4, 0, ?, 'm.rad@rasa.ir', ?)
            """,
            (tpl_id, (now - timedelta(days=4)).isoformat(), (now - timedelta(days=5)).isoformat()),
        )

    # 6. Seed Support Settings, FAQs & Sample Escalated Ticket
    if conn.execute("SELECT COUNT(*) AS c FROM support_settings").fetchone()["c"] == 0:
        conn.execute(
            """
            INSERT INTO support_settings (
                id, enabled, responder_title, welcome_message, fallback_message,
                working_hours, auto_escalate_enabled, updated_at
            ) VALUES (
                1, 1, 'پشتیبانی سازمان',
                'پرسش خود را از گزینه‌های زیر انتخاب کنید یا عبارت مورد نظر را ارسال نمایید.',
                'پاسخ قطعی برای این مورد در پایگاه دانش ثبت نشده است. فرم ارجاع را تکمیل کنید تا کارشناس بررسی نماید.',
                'شنبه تا چهارشنبه ۰۸:۳۰ تا ۱۷:۰۰', 1, ?
            )
            """,
            (now_iso,),
        )

    if conn.execute("SELECT COUNT(*) AS c FROM faq_items").fetchone()["c"] == 0:
        faqs = [
            ("ورود و امنیت", "آیا شناسه ۱۶ رقمی سازمان به تنهایی برای ورود کافی است؟", "شناسه 16 رقمی ورود رمز عبور otp",
             "خیر. شناسه ۱۶ رقمی صرفاً شناسه داخلی کارمند در درگاه سازمان است. ورود تنها با تایید رمز یکبار مصرف (OTP) یا ورود یکپارچه سازمانی (SSO) انجام می‌شود.", 1, 1, 18),
            ("تامین‌کنندگان", "نحوه خرید از دیجی‌پی و تارا چگونه است؟", "دیجی پی تارا خرید بارکد تیکت deliver verify",
             "در پنل کارکنان از بخش تامین‌کنندگان و خرید، مبلغ و اقساط را ثبت کنید. برای دیجی‌پی جریان ticket → verify → deliver و برای تارا جریان token/barcode → verify اجرا می‌شود.", 1, 1, 24),
            ("اقساط و تسویه", "آیا با پرداخت قسط، سقف اعتبار مجدداً افزایش می‌یابد؟", "قسط بازپرداخت سقف اعتبار افزایش تسویه کسر از حقوق",
             "طبق سیاست فعلی سازمان، بازپرداخت قسط از مانده بدهی کسر می‌شود و به‌صورت خودکار باعث افزایش سقف اعتبار قابل استفاده در همان دوره نمی‌گردد.", 1, 1, 31),
            ("مرجوعی و لغو", "اعتبار خریدهای لغوشده یا مرجوعی چه زمانی آزاد می‌شود؟", "مرجوعی لغو آزادسازی refund reverse",
             "پس از دریافت رویداد معتبر امضاشده (Webhook) از تامین‌کننده، اعتبار به‌صورت خودکار در دفتر مرکزی آزاد می‌شود. در صورت تاخیر بیش از ۲۴ ساعت، تیکت مغایرت ثبت کنید.", 1, 1, 15),
            ("حریم خصوصی", "چه اطلاعاتی در اختیار تامین‌کننده قرار می‌گیرد؟", "حریم خصوصی اطلاعات هویتی کد ملی موبایل شناسه مستعار pii",
             "کد ملی و موبایل به‌صورت رمزنگاری‌شده در سازمان نگهداری می‌شوند. در استعلام‌های سرور به سرور، صرفاً شناسه مستعار اختصاصی و مانده سهمیه منتقل می‌شود.", 1, 1, 12),
            ("خروج از سازمان", "در صورت خروج از سازمان چه تغییری روی حساب اعمال می‌شود؟", "خروج تعلیق ابطال نشست تسویه",
             "با ثبت خروج توسط منابع انسانی، تمامی شناسه‌های مستعار در تامین‌کنندگان فوراً باطل و نشست‌های فعال کارمند در سرور قطع می‌شوند.", 1, 1, 9),
        ]
        for cat, q, kw, ans, pub, act, hits in faqs:
            conn.execute(
                """
                INSERT INTO faq_items (category, question, keywords, answer, is_public, is_active, hit_count, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (cat, q, kw, ans, pub, act, hits, now_iso),
            )

    if conn.execute("SELECT COUNT(*) AS c FROM support_tickets").fetchone()["c"] == 0:
        conn.execute(
            """
            INSERT INTO support_tickets (
                id, source, requester_type, requester_id, requester_name,
                contact_phone, contact_email, department, category, subject,
                priority, status, assigned_to, created_at, updated_at
            ) VALUES (
                'TKT-2001', 'widget', 'employee', 'EMP-1001', 'امیرحسین رضایی',
                '0912***6789', 'a.rezaei@rasa.ir', 'فناوری و محصول', 'refund',
                'پیگیری زمان آزادسازی مرجوعی خرید تارا', 'normal', 'open', 'n.sharifi@rasa.ir', ?, ?
            )
            """,
            ((now - timedelta(hours=4)).isoformat(), (now - timedelta(hours=3)).isoformat()),
        )
        conn.execute(
            """
            INSERT INTO support_messages (ticket_id, sender_type, sender_name, body, created_at)
            VALUES ('TKT-2001', 'user', 'امیرحسین رضایی', 'تراکنش TX-90451 در فروشگاه مرجوع شده، زمان تایید وب‌هوک را بررسی کنید.', ?)
            """,
            ((now - timedelta(hours=4)).isoformat(),),
        )

    # 7. Seed Iranian Jalali Calendar Events (full annual set + ensure key occasions exist)
    existing_events = conn.execute("SELECT COUNT(*) AS c FROM calendar_events").fetchone()["c"]
    if existing_events < 20:
        events = [
            (1, 1, "آغاز نوروز", "national", 1),
            (1, 2, "عید نوروز", "national", 1),
            (1, 3, "عید نوروز", "national", 1),
            (1, 4, "عید نوروز", "national", 1),
            (1, 12, "روز جمهوری اسلامی ایران", "national", 1),
            (1, 13, "روز طبیعت", "national", 1),
            (1, 25, "روز بزرگداشت عطار نیشابوری", "national", 0),
            (2, 1, "روز بزرگداشت سعدی", "national", 0),
            (2, 11, "روز جهانی کار و کارگر", "national", 0),
            (2, 12, "روز معلم", "national", 0),
            (2, 25, "روز بزرگداشت فردوسی و زبان فارسی", "national", 0),
            (3, 3, "سالروز آزادسازی خرمشهر", "national", 0),
            (3, 14, "رحلت حضرت امام خمینی (ره)", "national", 1),
            (3, 15, "قیام ۱۵ خرداد", "national", 1),
            (4, 7, "روز قوه قضاییه", "national", 0),
            (4, 14, "روز قلم", "national", 0),
            (5, 17, "روز خبرنگار", "national", 0),
            (6, 1, "روز پزشک", "national", 0),
            (6, 4, "روز کارمند", "organization", 0),
            (6, 5, "روز داروساز", "national", 0),
            (7, 1, "آغاز فصل پاییز", "national", 0),
            (7, 13, "روز نیروی انتظامی", "national", 0),
            (7, 20, "روز بزرگداشت حافظ", "national", 0),
            (8, 24, "روز کتاب و کتاب‌خوانی", "national", 0),
            (9, 15, "روز حسابدار", "organization", 0),
            (9, 16, "روز دانشجو", "national", 0),
            (9, 25, "روز پژوهش", "national", 0),
            (9, 30, "شب یلدا", "national", 0),
            (10, 6, "روز دفاتر اسناد رسمی", "national", 0),
            (10, 20, "روز ایمنی و سلامت محیط کار", "organization", 0),
            (11, 5, "جشن سده", "national", 0),
            (11, 12, "آغاز دهه فجر", "national", 0),
            (11, 22, "پیروزی انقلاب اسلامی ایران", "national", 1),
            (12, 5, "روز مهندس", "organization", 0),
            (12, 15, "روز درختکاری", "national", 0),
            (12, 29, "روز ملی شدن صنعت نفت ایران", "national", 1),
        ]
        for em, ed, title, etype, hol in events:
            exists = conn.execute(
                "SELECT id FROM calendar_events WHERE jalali_month = ? AND jalali_day = ? AND title = ?",
                (em, ed, title),
            ).fetchone()
            if not exists:
                conn.execute(
                    "INSERT INTO calendar_events (jalali_month, jalali_day, title, event_type, is_holiday, is_active, updated_at) VALUES (?, ?, ?, ?, ?, 1, ?)",
                    (em, ed, title, etype, hol, now_iso),
                )

    # 8. Seed Hadith Bank
    if conn.execute("SELECT COUNT(*) AS c FROM hadiths").fetchone()["c"] == 0:
        hadiths = [
            ("ارزش هر انسان به اندازه همت اوست.", "امام علی (ع)"),
            ("برترین صدقه، گره‌گشایی از کار انسان‌هاست.", "پیامبر اکرم (ص)"),
            ("درستکاری و امانت‌داری مایه آرامش و برکت در کار است.", "امام صادق (ع)"),
            ("نظم در کارها نیمی از موفقیت است.", "امام علی (ع)"),
            ("با مردم چنان رفتار کنید که دوست دارید با شما رفتار شود.", "امام علی (ع)"),
            ("مشورت با افراد آگاه، انسان را از خطا دور می‌سازد.", "امام علی (ع)"),
            ("پرهیز از اسراف و میانه‌روی، کلید پایداری اقتصادی است.", "امام رضا (ع)"),
            ("خوش‌خلقی و احترام متقابل، پیوندهای اجتماعی را استوار می‌کند.", "پیامبر اکرم (ص)"),
        ]
        for h_txt, h_src in hadiths:
            conn.execute(
                "INSERT INTO hadiths (text, source, is_active, updated_at) VALUES (?, ?, 1, ?)",
                (h_txt, h_src, now_iso),
            )

    # 9. Seed Organizational Chart (matches seeded employees/admin departments)
    if conn.execute("SELECT COUNT(*) AS c FROM org_units").fetchone()["c"] == 0:
        org_rows = [
            ("ORG-CEO", "CEO", "مدیریت ارشد", "executive", None, "مریم راد", "مدیریت عالی و راهبری سازمان", 1),
            ("ORG-HR", "DEP-HR", "معاونت منابع انسانی و توسعه", "deputy", "ORG-CEO", "نیلوفر شریفی", "توسعه سرمایه انسانی و رفاه کارکنان", 2),
            ("ORG-FIN", "DEP-FIN", "معاونت مالی و اقتصادی", "deputy", "ORG-CEO", "سارا محمدی", "مدیریت منابع مالی، بودجه و تسویه", 3),
            ("ORG-TECH", "DEP-TECH", "معاونت فناوری و محصول", "deputy", "ORG-CEO", "امیرحسین رضایی", "توسعه سامانه‌ها و زیرساخت", 4),
            ("ORG-OPS", "DEP-OPS", "معاونت عملیات و بازرگانی", "deputy", "ORG-CEO", "حسین جعفری", "عملیات، پشتیبانی و فروش سازمانی", 5),
            ("ORG-U-HR", "UNIT-HR", "منابع انسانی", "department", "ORG-HR", "نیلوفر شریفی", "جذب، احراز عضویت و امور پرسنلی", 1),
            ("ORG-U-FINACC", "UNIT-FIN", "مالی و حسابداری", "department", "ORG-FIN", "سارا محمدی", "حسابداری، تسویه و تطبیق مالی", 1),
            ("ORG-U-AUDIT", "UNIT-AUD", "بازرسی و حسابرسی", "department", "ORG-CEO", "حسین جعفری", "نظارت داخلی و ممیزی عملیات", 6),
            ("ORG-U-TECH", "UNIT-TECH", "فناوری و محصول", "department", "ORG-TECH", "امیرحسین رضایی", "تولید و نگهداری نرم‌افزار", 1),
            ("ORG-U-INFRA", "UNIT-INFRA", "زیرساخت و عملیات", "department", "ORG-TECH", "فرهاد نوری", "شبکه، سرور و امنیت زیرساخت", 2),
            ("ORG-U-OPS", "UNIT-OPS", "عملیات و پشتیبانی", "department", "ORG-OPS", "مهدی کریمی", "پشتیبانی کاربران و خدمات روزانه", 1),
            ("ORG-U-SALES", "UNIT-SALES", "فروش سازمانی", "department", "ORG-OPS", "پویا حیدری", "توسعه پذیرندگان و قراردادها", 2),
        ]
        conn.executemany(
            """
            INSERT INTO org_units (
                id, code, name, unit_type, parent_id, manager_name, description, sort_order, is_active, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
            """,
            [(*r, now_iso) for r in org_rows],
        )
