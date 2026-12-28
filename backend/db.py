"""SQLite database schema, ACID transaction helpers, immutability triggers, and seed data."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Iterator

from .audit import write_audit
from .config import Settings
from .security import (
    blind_index,
    encrypt_field,
    generate_provider_alias,
    hash_password,
)

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;
PRAGMA synchronous = FULL;

CREATE TABLE IF NOT EXISTS admin_users (
    id TEXT PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    full_name TEXT NOT NULL,
    role TEXT NOT NULL,
    department TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    totp_secret TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1,
    failed_attempts INTEGER NOT NULL DEFAULT 0,
    locked_until TEXT,
    last_login_at TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS policies (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    max_limit_toman INTEGER NOT NULL CHECK (max_limit_toman > 0),
    duration_months INTEGER NOT NULL CHECK (duration_months BETWEEN 1 AND 60),
    legal_model TEXT NOT NULL,
    settlement_mode TEXT NOT NULL CHECK (settlement_mode IN ('payroll_deduction', 'direct_payment')),
    repayment_increases_limit INTEGER NOT NULL DEFAULT 0 CHECK (repayment_increases_limit IN (0, 1)),
    allowed_providers_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS providers (
    id TEXT PRIMARY KEY,
    code TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    integration_pattern TEXT NOT NULL,
    contract_model TEXT NOT NULL,
    auth_scheme TEXT NOT NULL,
    base_url TEXT NOT NULL,
    webhook_url TEXT NOT NULL,
    callback_url TEXT NOT NULL,
    fee_bps INTEGER NOT NULL CHECK (fee_bps >= 0 AND fee_bps <= 2500),
    requires_delivery_confirm INTEGER NOT NULL DEFAULT 0 CHECK (requires_delivery_confirm IN (0, 1)),
    status TEXT NOT NULL CHECK (status IN ('active', 'pilot', 'disabled')),
    uptime_pct TEXT NOT NULL,
    avg_latency_ms INTEGER NOT NULL,
    color_hex TEXT NOT NULL,
    stores_summary TEXT NOT NULL,
    description TEXT NOT NULL,
    merchandise_groups_json TEXT NOT NULL,
    endpoints_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS employees (
    id TEXT PRIMARY KEY,
    full_name TEXT NOT NULL,
    national_id_enc TEXT NOT NULL,
    national_id_idx TEXT UNIQUE NOT NULL,
    national_id_masked TEXT NOT NULL,
    mobile_enc TEXT NOT NULL,
    mobile_idx TEXT NOT NULL,
    mobile_masked TEXT NOT NULL,
    department TEXT NOT NULL,
    job_title TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('pending', 'active', 'suspended', 'exited')),
    rasa_id TEXT UNIQUE,
    policy_id TEXT NOT NULL REFERENCES policies(id),
    total_limit_toman INTEGER NOT NULL CHECK (total_limit_toman >= 0),
    valid_until TEXT NOT NULL,
    debt_toman INTEGER NOT NULL DEFAULT 0 CHECK (debt_toman >= 0),
    failed_attempts INTEGER NOT NULL DEFAULT 0,
    locked_until TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS employee_provider_shares (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id TEXT NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    provider_id TEXT NOT NULL REFERENCES providers(id),
    allocated_toman INTEGER NOT NULL DEFAULT 0 CHECK (allocated_toman >= 0),
    used_toman INTEGER NOT NULL DEFAULT 0 CHECK (used_toman >= 0),
    reserved_toman INTEGER NOT NULL DEFAULT 0 CHECK (reserved_toman >= 0),
    alias_id TEXT,
    alias_status TEXT NOT NULL DEFAULT 'active' CHECK (alias_status IN ('active', 'revoked', 'pending')),
    alias_issued_at TEXT,
    updated_at TEXT NOT NULL,
    UNIQUE(employee_id, provider_id),
    CHECK (allocated_toman >= used_toman + reserved_toman)
);

CREATE TABLE IF NOT EXISTS transactions (
    id TEXT PRIMARY KEY,
    employee_id TEXT NOT NULL REFERENCES employees(id),
    provider_id TEXT NOT NULL REFERENCES providers(id),
    provider_alias_id TEXT NOT NULL,
    merchant_name TEXT NOT NULL,
    merchandise_group TEXT NOT NULL DEFAULT 'general',
    amount_toman INTEGER NOT NULL CHECK (amount_toman > 0),
    fee_toman INTEGER NOT NULL DEFAULT 0 CHECK (fee_toman >= 0),
    installment_count INTEGER NOT NULL CHECK (installment_count BETWEEN 1 AND 36),
    channel TEXT NOT NULL CHECK (channel IN ('online_gateway', 'in_store_barcode', 'corporate_wallet')),
    state TEXT NOT NULL CHECK (state IN (
        'INITIATED', 'RESERVED', 'AUTHORIZED', 'VERIFIED',
        'DELIVERED', 'RELEASED', 'REVERSED', 'REFUNDED',
        'FAILED', 'CANCELLED', 'EXPIRED'
    )),
    provider_ticket TEXT,
    provider_trace_id TEXT,
    delivery_invoice_no TEXT,
    delivered_at TEXT,
    idempotency_key TEXT UNIQUE NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS transaction_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    transaction_id TEXT NOT NULL REFERENCES transactions(id) ON DELETE CASCADE,
    step_name TEXT NOT NULL,
    from_state TEXT,
    to_state TEXT NOT NULL,
    actor TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS credit_ledger (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    entry_id TEXT UNIQUE NOT NULL,
    employee_id TEXT NOT NULL REFERENCES employees(id),
    provider_id TEXT NOT NULL REFERENCES providers(id),
    tx_id TEXT REFERENCES transactions(id),
    action TEXT NOT NULL CHECK (action IN (
        'ALLOCATE', 'REALLOCATE', 'RESERVE', 'CAPTURE',
        'RELEASE', 'REFUND', 'REVERSE', 'REPAYMENT', 'ADJUSTMENT'
    )),
    amount_toman INTEGER NOT NULL CHECK (amount_toman >= 0),
    share_available_after_toman INTEGER NOT NULL CHECK (share_available_after_toman >= 0),
    idempotency_key TEXT,
    actor TEXT NOT NULL,
    note TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TRIGGER IF NOT EXISTS trg_ledger_no_update
BEFORE UPDATE ON credit_ledger
BEGIN
    SELECT RAISE(ABORT, 'credit_ledger is append-only');
END;

CREATE TRIGGER IF NOT EXISTS trg_ledger_no_delete
BEFORE DELETE ON credit_ledger
BEGIN
    SELECT RAISE(ABORT, 'credit_ledger is append-only');
END;

CREATE TABLE IF NOT EXISTS installments (
    id TEXT PRIMARY KEY,
    employee_id TEXT NOT NULL REFERENCES employees(id),
    provider_id TEXT NOT NULL REFERENCES providers(id),
    tx_id TEXT NOT NULL REFERENCES transactions(id),
    installment_no INTEGER NOT NULL,
    installment_total INTEGER NOT NULL,
    amount_toman INTEGER NOT NULL CHECK (amount_toman > 0),
    due_date TEXT NOT NULL,
    settlement_mode TEXT NOT NULL CHECK (settlement_mode IN ('payroll_deduction', 'direct_payment')),
    status TEXT NOT NULL CHECK (status IN ('upcoming', 'paid', 'overdue')),
    paid_at TEXT,
    payroll_batch_id TEXT
);

CREATE TABLE IF NOT EXISTS payroll_batches (
    id TEXT PRIMARY KEY,
    period_label TEXT NOT NULL,
    total_amount_toman INTEGER NOT NULL CHECK (total_amount_toman >= 0),
    installment_count INTEGER NOT NULL CHECK (installment_count >= 0),
    status TEXT NOT NULL CHECK (status IN ('draft', 'settled')),
    settled_by TEXT,
    settled_at TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reconciliations (
    id TEXT PRIMARY KEY,
    recon_date TEXT NOT NULL,
    provider_id TEXT NOT NULL REFERENCES providers(id),
    tx_id TEXT,
    employee_id TEXT REFERENCES employees(id),
    mismatch_type TEXT NOT NULL CHECK (mismatch_type IN (
        'fee_variance', 'missing_webhook', 'refund_delay', 'status_drift', 'employee_dispute', 'matched'
    )),
    rasa_amount_toman INTEGER NOT NULL,
    provider_amount_toman INTEGER NOT NULL,
    diff_toman INTEGER NOT NULL,
    reason TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('open', 'investigating', 'resolved')),
    resolution_note TEXT,
    resolved_by TEXT,
    resolved_at TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS financial_appendix_items (
    id INTEGER PRIMARY KEY,
    item_title TEXT NOT NULL,
    estimation_basis TEXT NOT NULL,
    estimated_amount_toman INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK (status IN ('pending_rfq', 'estimated', 'approved')),
    owner_unit TEXT NOT NULL,
    notes TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS idempotency_keys (
    idempotency_key TEXT PRIMARY KEY,
    scope TEXT NOT NULL,
    payload_hash TEXT NOT NULL,
    response_code INTEGER NOT NULL,
    response_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS otp_challenges (
    id TEXT PRIMARY KEY,
    employee_id TEXT NOT NULL REFERENCES employees(id),
    otp_digest TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    consumed INTEGER NOT NULL DEFAULT 0,
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    token_hash TEXT UNIQUE NOT NULL,
    csrf_token TEXT NOT NULL,
    principal_type TEXT NOT NULL CHECK (principal_type IN ('employee', 'admin')),
    principal_id TEXT NOT NULL,
    role TEXT NOT NULL,
    ip_address TEXT NOT NULL,
    user_agent TEXT NOT NULL,
    created_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    revoked_at TEXT
);

CREATE TABLE IF NOT EXISTS audit_logs (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    actor_name TEXT NOT NULL,
    actor_role TEXT NOT NULL,
    action TEXT NOT NULL,
    target_type TEXT NOT NULL,
    target_id TEXT NOT NULL,
    outcome TEXT NOT NULL,
    level TEXT NOT NULL CHECK (level IN ('info', 'warning', 'security', 'error')),
    ip_address TEXT NOT NULL,
    request_id TEXT NOT NULL,
    metadata_json TEXT NOT NULL,
    prev_hash TEXT NOT NULL,
    entry_hash TEXT NOT NULL
);

CREATE TRIGGER IF NOT EXISTS trg_audit_no_update
BEFORE UPDATE ON audit_logs
BEGIN
    SELECT RAISE(ABORT, 'audit_logs is append-only');
END;

CREATE TRIGGER IF NOT EXISTS trg_audit_no_delete
BEFORE DELETE ON audit_logs
BEGIN
    SELECT RAISE(ABORT, 'audit_logs is append-only');
END;

CREATE TABLE IF NOT EXISTS security_controls (
    id TEXT PRIMARY KEY,
    stride_category TEXT NOT NULL,
    domain TEXT NOT NULL,
    control_name TEXT NOT NULL,
    asvs_ref TEXT NOT NULL,
    implementation_ref TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('implemented', 'configured_infra', 'scheduled')),
    verified_by_test INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_tx_employee ON transactions(employee_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_tx_provider ON transactions(provider_id, state);
CREATE INDEX IF NOT EXISTS idx_ledger_emp ON credit_ledger(employee_id, seq DESC);
CREATE INDEX IF NOT EXISTS idx_inst_emp ON installments(employee_id, status);
CREATE INDEX IF NOT EXISTS idx_sessions_principal ON sessions(principal_type, principal_id, revoked_at);
CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_logs(seq DESC);
"""


def connect(settings: Settings) -> sqlite3.Connection:
    conn = sqlite3.connect(str(settings.db_path), timeout=15.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


@contextmanager
def atomic(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except Exception:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")


def init_db(settings: Settings) -> None:
    from .db_ext import apply_extended_schema_and_seed

    conn = connect(settings)
    try:
        conn.executescript(SCHEMA_SQL)
        seeded = conn.execute("SELECT COUNT(*) AS c FROM admin_users").fetchone()["c"]
        if seeded == 0:
            _seed_data(conn, settings)
        apply_extended_schema_and_seed(conn, settings.master_key)
    finally:
        conn.close()


def _seed_data(conn: sqlite3.Connection, settings: Settings) -> None:
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()
    mk = settings.master_key

    with atomic(conn):
        # 1. Policies (from Word document p.4-5)
        policies = [
            (
                "POL-EXEC",
                "سطح مدیران ارشد",
                150_000_000,
                12,
                "اعتبار سازمانی با تعهد اصلی سازمان",
                "payroll_deduction",
                0,
                json.dumps(["tara", "digipay", "nesiba"]),
                now_iso,
            ),
            (
                "POL-GOLD",
                "سطح کارشناسان ارشد و سرپرستان",
                100_000_000,
                10,
                "اعتبار سازمانی با تعهد اصلی سازمان",
                "payroll_deduction",
                0,
                json.dumps(["tara", "digipay", "nesiba"]),
                now_iso,
            ),
            (
                "POL-SILVER",
                "سطح کارشناسان پایه",
                60_000_000,
                10,
                "تسهیلات به نام کارمند با ضمانت سازمان",
                "direct_payment",
                0,
                json.dumps(["tara", "digipay", "nesiba"]),
                now_iso,
            ),
        ]
        conn.executemany(
            """
            INSERT INTO policies (
                id, name, max_limit_toman, duration_months, legal_model,
                settlement_mode, repayment_increases_limit, allowed_providers_json, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            policies,
        )

        # 2. Providers (real Iranian BNPL / corporate credit integration patterns)
        providers = [
            (
                "tara",
                "TARA-IR",
                "تارا (Tara)",
                "token_barcode_verify_reverse",
                "اعتبار سازمانی با تعهد اصلی سازمان",
                "OAuth2 Bearer + HMAC-SHA256",
                "https://api.tara360.ir/api/v1",
                "https://panel.rasa.ir/api/v1/webhooks/tara",
                "https://portal.rasa.ir/callback/tara",
                120,
                0,
                "active",
                "99.94%",
                142,
                "#4f46e5",
                "بیش از ۱۲,۰۰۰ پذیرنده حضوری و آنلاین (فروشگاه‌های زنجیره‌ای، دیجیتال، سلامت)",
                "اتصال مبتنی بر جریان دسترسی OAuth2، دریافت گروه کالایی (clubGroups)، صدور توکن خرید آنلاین یا بارکد حضوری، تایید نهایی (verify)، رهگیری (trace) و برگشت تراکنش (reverse).",
                json.dumps([
                    {"code": "GROCERY", "label": "سوپرمارکت و کالاهای اساسی"},
                    {"code": "DIGITAL", "label": "کالای دیجیتال و لوازم الکترونیک"},
                    {"code": "HEALTH", "label": "درمان، داروخانه و دندانپزشکی"},
                    {"code": "APPAREL", "label": "پوشاک و ورزشی"},
                ], ensure_ascii=False),
                json.dumps([
                    "POST /access/token",
                    "GET /api/clubGroups",
                    "POST /purchase",
                    "POST /purchase/verify",
                    "POST /purchase/trace",
                    "POST /purchase/reverse",
                ]),
                now_iso,
            ),
            (
                "digipay",
                "DGP-IR",
                "دیجی‌پی (DigiPay)",
                "oauth_ticket_verify_deliver_refund",
                "اعتبار خرید اقساطی سازمانی (BNPL/CPG)",
                "OAuth2 Password + Basic Client + JWT",
                "https://api.mydigipay.com/digipay/api",
                "https://panel.rasa.ir/api/v1/webhooks/digipay",
                "https://portal.rasa.ir/callback/digipay",
                140,
                1,
                "active",
                "99.91%",
                165,
                "#0284c7",
                "دیجی‌کالا و شبکه پذیرندگان BPG/CPG دیجی‌پی",
                "اتصال منطبق بر درگاه یکپارچه دیجی‌پی (UPG): احراز هویت oauth/token، صدور تیکت خرید tickets/business?type=11، بازگشت callback، تایید purchases/verify?type=5، اعلام تحویل الزامی purchases/deliver و بازگشت وجه refunds.",
                json.dumps([
                    {"code": "DIGIKALA", "label": "بازارگاه دیجی‌کالا"},
                    {"code": "ELECTRONICS", "label": "تجهیزات اداری و دیجیتال"},
                    {"code": "HOME", "label": "لوازم خانگی"},
                    {"code": "TRAVEL", "label": "بلیت و خدمات سفر"},
                ], ensure_ascii=False),
                json.dumps([
                    "POST /oauth/token",
                    "POST /tickets/business?type=11",
                    "POST /purchases/verify?type=5",
                    "POST /purchases/deliver?type=5",
                    "POST /refunds",
                    "GET /refunds/inquiry",
                ]),
                now_iso,
            ),
            (
                "nesiba",
                "NSB-IR",
                "نسیبا (Nesiba)",
                "alias_reserve_confirm_release",
                "اعتبار سازمانی با تسویه کسر از حقوق",
                "mTLS + HMAC-SHA256 + Idempotency-Key",
                "https://gw.nesiba.ir/api/v1",
                "https://panel.rasa.ir/api/v1/webhooks/nesiba",
                "https://portal.rasa.ir/callback/nesiba",
                150,
                0,
                "active",
                "99.83%",
                188,
                "#0d9488",
                "بیش از ۷,۵۰۰ فروشگاه طرف قرارداد، بیمه و خدمات رفاهی",
                "اتصال مستقیم کیف اعتباری سازمانی بر مبنای شناسه مستعار ایزوله: استعلام مجاز بودن و مانده (verify-alias)، رزرو پیش از خرید (reserve)، قطعیت تراکنش (confirm) و آزادسازی مشروط (release).",
                json.dumps([
                    {"code": "WELFARE", "label": "خدمات رفاهی و گردشگری"},
                    {"code": "INSURANCE", "label": "بیمه تکمیلی و ثالث"},
                    {"code": "HEALTH", "label": "مراکز درمانی"},
                    {"code": "GENERAL", "label": "فروشگاه‌های طرف قرارداد"},
                ], ensure_ascii=False),
                json.dumps([
                    "POST /verify-alias",
                    "POST /reserve",
                    "POST /confirm",
                    "POST /release",
                ]),
                now_iso,
            ),
        ]
        conn.executemany(
            """
            INSERT INTO providers (
                id, code, name, integration_pattern, contract_model, auth_scheme,
                base_url, webhook_url, callback_url, fee_bps, requires_delivery_confirm,
                status, uptime_pct, avg_latency_ms, color_hex, stores_summary,
                description, merchandise_groups_json, endpoints_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            providers,
        )

        # 3. Admin users (RFC 6238 Base32 TOTP secrets; scrypt-hashed passwords)
        admins = [
            ("ADM-01", "m.rad@rasa.ir", "مریم راد", "superadmin", "مدیریت ارشد", "RasaAdmin!2026#", "JBSWY3DPEHPK3PXP"),
            ("ADM-02", "n.sharifi@rasa.ir", "نیلوفر شریفی", "hr", "منابع انسانی", "RasaHR!2026#", "KRSXG5CTMVRXEZLU"),
            ("ADM-03", "s.mohammadi@rasa.ir", "سارا محمدی", "finance", "مالی و تطبیق", "RasaFin!2026#", "MFRGGZDFMZTWQ2LK"),
            ("ADM-04", "a.rezaei@rasa.ir", "امیرحسین رضایی", "it", "فناوری اطلاعات و امنیت", "RasaIT!2026#", "NB2HI4DTHIXS653P"),
            ("ADM-05", "h.jafari@rasa.ir", "حسین جعفری", "auditor", "بازرسی و حسابرسی", "RasaAudit!2026#", "ORUGS4ZANFZSAYJA"),
        ]
        for aid, email, name, role, dept, pwd, totp_secret in admins:
            conn.execute(
                """
                INSERT INTO admin_users (
                    id, email, full_name, role, department,
                    password_hash, totp_secret, is_active, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (aid, email, name, role, dept, hash_password(pwd), totp_secret, now_iso),
            )

        # 4. Employees (national_id and mobile encrypted at rest + blind index)
        emp_defs = [
            ("EMP-1001", "امیرحسین رضایی", "0018452910", "09123456789", "فناوری و محصول", "مهندس ارشد نرم‌افزار", "active", "6219-8610-4428-9104", "POL-GOLD", 100_000_000, "1406/09/30", 30_000_000,
             {"tara": (45_000_000, 12_000_000, 0, "TRS-89F4-2A1C-7701"), "digipay": (30_000_000, 10_000_000, 0, "DGP-31C7-94M2-6014"), "nesiba": (25_000_000, 8_000_000, 0, "NSB-44K9-8812-3B0E")}),
            ("EMP-1002", "سارا محمدی", "0021938475", "09127654321", "مالی و حسابداری", "کارشناس ارشد مالی", "active", "6219-8610-7731-5520", "POL-GOLD", 100_000_000, "1406/09/30", 43_000_000,
             {"tara": (40_000_000, 20_000_000, 4_000_000, "TRS-51B2-9901-4C82"), "digipay": (35_000_000, 15_000_000, 0, "DGP-77V3-21K8-4490"), "nesiba": (25_000_000, 8_000_000, 0, "NSB-19M4-3320-9A11")}),
            ("EMP-1003", "مهدی کریمی", "0076543219", "09351112233", "عملیات و پشتیبانی", "سرپرست عملیات", "pending", None, "POL-SILVER", 60_000_000, "1406/06/31", 0,
             {"tara": (25_000_000, 0, 0, None), "digipay": (20_000_000, 0, 0, None), "nesiba": (15_000_000, 0, 0, None)}),
            ("EMP-1004", "نیلوفر شریفی", "0089123456", "09198765432", "منابع انسانی", "مدیر جذب و توسعه", "active", "6219-8610-1190-6438", "POL-EXEC", 150_000_000, "1406/12/29", 64_000_000,
             {"tara": (60_000_000, 29_000_000, 0, "TRS-72Q8-1144-6E29"), "digipay": (55_000_000, 20_000_000, 0, "DGP-88R5-19L2-7731"), "nesiba": (35_000_000, 15_000_000, 3_000_000, "NSB-88P1-6672-0F44")}),
            ("EMP-1005", "پویا حیدری", "0065478912", "09129988776", "فروش سازمانی", "کارشناس فروش", "suspended", "6219-8610-3304-8821", "POL-SILVER", 60_000_000, "1405/09/15", 26_000_000,
             {"tara": (25_000_000, 18_000_000, 0, "TRS-REVOKED-0001"), "digipay": (20_000_000, 8_000_000, 0, "DGP-REVOKED-0002"), "nesiba": (15_000_000, 0, 0, "NSB-REVOKED-0003")}),
            ("EMP-1006", "فرهاد نوری", "0043219876", "09124455667", "زیرساخت و عملیات", "مهندس شبکه", "active", "6219-8610-5592-1208", "POL-SILVER", 60_000_000, "1406/10/30", 12_000_000,
             {"tara": (30_000_000, 7_000_000, 0, "TRS-41D2-8834-5C10"), "digipay": (15_000_000, 5_000_000, 0, "DGP-52E9-4410-1B98"), "nesiba": (15_000_000, 0, 0, "NSB-63F7-2201-9M44")}),
        ]

        for (eid, name, nat, mob, dept, title, status, rasa_id, pol_id, limit_t, valid_u, debt, shares) in emp_defs:
            conn.execute(
                """
                INSERT INTO employees (
                    id, full_name, national_id_enc, national_id_idx, national_id_masked,
                    mobile_enc, mobile_idx, mobile_masked, department, job_title,
                    status, rasa_id, policy_id, total_limit_toman, valid_until,
                    debt_toman, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    eid, name,
                    encrypt_field(mk, nat, "national_id"),
                    blind_index(mk, nat, "national_id"),
                    f"{nat[:3]}****{nat[-3:]}",
                    encrypt_field(mk, mob, "mobile"),
                    blind_index(mk, mob, "mobile"),
                    f"{mob[:4]}***{mob[-4:]}",
                    dept, title, status, rasa_id, pol_id, limit_t, valid_u, debt,
                    now_iso, now_iso,
                ),
            )
            for pid, (alloc, used, resv, alias) in shares.items():
                a_status = "pending" if status == "pending" else ("revoked" if status == "suspended" else "active")
                conn.execute(
                    """
                    INSERT INTO employee_provider_shares (
                        employee_id, provider_id, allocated_toman, used_toman, reserved_toman,
                        alias_id, alias_status, alias_issued_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (eid, pid, alloc, used, resv, alias, a_status, now_iso if alias else None, now_iso),
                )

        # 5. Historical transactions (with real DigiPay / Tara / Nesiba states)
        tx_rows = [
            ("TX-90482", "EMP-1001", "tara", "TRS-89F4-2A1C-7701", "فروشگاه زنجیره‌ای افق کوروش", "GROCERY", 4_500_000, 54_000, 4, "in_store_barcode", "VERIFIED", "TARA-TK-44812", "TRC-881204", None, None, "IDEMP-SEED-90482", (now - timedelta(days=3)).isoformat()),
            ("TX-90479", "EMP-1001", "tara", "TRS-89F4-2A1C-7701", "مرکز فروش تجهیزات دیجیتال", "DIGITAL", 7_500_000, 90_000, 6, "online_gateway", "VERIFIED", "TARA-TK-44791", "TRC-880912", None, None, "IDEMP-SEED-90479", (now - timedelta(days=9)).isoformat()),
            ("TX-90471", "EMP-1001", "digipay", "DGP-31C7-94M2-6014", "دیجی‌کالا (لوازم الکترونیک)", "DIGIKALA", 10_000_000, 140_000, 4, "online_gateway", "DELIVERED", "DGP-TKT-78210", "RRN-554190", "INV-2026-90471", (now - timedelta(days=12)).isoformat(), "IDEMP-SEED-90471", (now - timedelta(days=14)).isoformat()),
            ("TX-90465", "EMP-1001", "nesiba", "NSB-44K9-8812-3B0E", "کلینیک دندانپزشکی پارسیان", "HEALTH", 8_000_000, 120_000, 4, "corporate_wallet", "VERIFIED", "NSB-RES-31002", "NSB-CNF-31002", None, None, "IDEMP-SEED-90465", (now - timedelta(days=17)).isoformat()),
            ("TX-90451", "EMP-1001", "tara", "TRS-89F4-2A1C-7701", "فروشگاه پوشاک ورزشی", "APPAREL", 3_200_000, 0, 4, "online_gateway", "REFUNDED", "TARA-TK-44201", "TRC-879010", None, None, "IDEMP-SEED-90451", (now - timedelta(days=24)).isoformat()),
            ("TX-90490", "EMP-1002", "tara", "TRS-51B2-9901-4C82", "فروشگاه لوازم خانگی", "GENERAL", 4_000_000, 48_000, 6, "online_gateway", "RESERVED", "TARA-TK-44900", None, None, None, "IDEMP-SEED-90490", (now - timedelta(hours=5)).isoformat()),
            ("TX-90488", "EMP-1004", "nesiba", "NSB-88P1-6672-0F44", "دفتر خدمات بیمه و سفر", "WELFARE", 3_000_000, 45_000, 4, "corporate_wallet", "RESERVED", "NSB-RES-31990", None, None, None, "IDEMP-SEED-90488", (now - timedelta(hours=2)).isoformat()),
            ("TX-90480", "EMP-1004", "digipay", "DGP-88R5-19L2-7731", "دیجی‌کالا (تجهیزات اداری)", "ELECTRONICS", 20_000_000, 280_000, 6, "online_gateway", "DELIVERED", "DGP-TKT-78911", "RRN-559811", "INV-2026-90480", (now - timedelta(days=6)).isoformat(), "IDEMP-SEED-90480", (now - timedelta(days=8)).isoformat()),
        ]
        for row in tx_rows:
            conn.execute(
                """
                INSERT INTO transactions (
                    id, employee_id, provider_id, provider_alias_id, merchant_name,
                    merchandise_group, amount_toman, fee_toman, installment_count, channel,
                    state, provider_ticket, provider_trace_id, delivery_invoice_no,
                    delivered_at, idempotency_key, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (*row, row[-1]),
            )
            conn.execute(
                """
                INSERT INTO transaction_events (
                    transaction_id, step_name, from_state, to_state, actor, payload_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    row[0],
                    "seed_state",
                    "INITIATED",
                    row[10],
                    f"provider:{row[2]}",
                    json.dumps({"ticket": row[11], "trace": row[12]}, ensure_ascii=False),
                    row[-1],
                ),
            )

        # 6. Credit ledger seed entries
        ledger_rows = [
            ("LDG-8835", "EMP-1001", "tara", None, "ALLOCATE", 45_000_000, 45_000_000, "IDEMP-AL-1001-T", "finance:s.mohammadi", "تخصیص سهمیه اولیه تارا", (now - timedelta(days=30)).isoformat()),
            ("LDG-8836", "EMP-1001", "digipay", None, "ALLOCATE", 30_000_000, 30_000_000, "IDEMP-AL-1001-D", "finance:s.mohammadi", "تخصیص سهمیه اولیه دیجی‌پی", (now - timedelta(days=30)).isoformat()),
            ("LDG-8837", "EMP-1001", "nesiba", None, "ALLOCATE", 25_000_000, 25_000_000, "IDEMP-AL-1001-N", "finance:s.mohammadi", "تخصیص سهمیه اولیه نسیبا", (now - timedelta(days=30)).isoformat()),
            ("LDG-8838", "EMP-1001", "tara", "TX-90451", "REFUND", 3_200_000, 45_000_000, "IDEMP-RF-90451", "webhook:tara", "آزادسازی اعتبار پس از تایید مرجوعی تارا", (now - timedelta(days=23)).isoformat()),
            ("LDG-8839", "EMP-1001", "nesiba", "TX-90465", "CAPTURE", 8_000_000, 17_000_000, "IDEMP-CP-90465", "webhook:nesiba", "ثبت قطعی خرید نسیبا", (now - timedelta(days=17)).isoformat()),
            ("LDG-8840", "EMP-1001", "digipay", "TX-90471", "CAPTURE", 10_000_000, 20_000_000, "IDEMP-CP-90471", "webhook:digipay", "تایید خرید دیجی‌پی (verify + deliver)", (now - timedelta(days=14)).isoformat()),
            ("LDG-8841", "EMP-1001", "tara", "TX-90479", "CAPTURE", 7_500_000, 37_500_000, "IDEMP-CP-90479", "webhook:tara", "تایید وب‌هوک خرید آنلاین تارا", (now - timedelta(days=9)).isoformat()),
            ("LDG-8842", "EMP-1001", "tara", "TX-90482", "CAPTURE", 4_500_000, 33_000_000, "IDEMP-CP-90482", "webhook:tara", "تایید خرید بارکد حضوری تارا", (now - timedelta(days=3)).isoformat()),
            ("LDG-8843", "EMP-1002", "tara", "TX-90490", "RESERVE", 4_000_000, 16_000_000, "IDEMP-RS-90490", "api:tara", "رزرو پیش از تایید نهایی خرید", (now - timedelta(hours=5)).isoformat()),
            ("LDG-8844", "EMP-1004", "nesiba", "TX-90488", "RESERVE", 3_000_000, 17_000_000, "IDEMP-RS-90488", "api:nesiba", "رزرو موقت کیف اعتباری نسیبا", (now - timedelta(hours=2)).isoformat()),
        ]
        conn.executemany(
            """
            INSERT INTO credit_ledger (
                entry_id, employee_id, provider_id, tx_id, action, amount_toman,
                share_available_after_toman, idempotency_key, actor, note, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            ledger_rows,
        )

        # 7. Installments
        inst_rows = [
            ("INS-501", "EMP-1001", "tara", "TX-90479", 1, 6, 1_250_000, "1405/10/05", "payroll_deduction", "upcoming", None, None),
            ("INS-502", "EMP-1001", "tara", "TX-90482", 1, 4, 1_125_000, "1405/10/05", "payroll_deduction", "upcoming", None, None),
            ("INS-503", "EMP-1001", "digipay", "TX-90471", 1, 4, 2_500_000, "1405/09/15", "payroll_deduction", "paid", (now - timedelta(days=10)).isoformat(), "PAY-1405-09"),
            ("INS-504", "EMP-1001", "digipay", "TX-90471", 2, 4, 2_500_000, "1405/10/15", "payroll_deduction", "upcoming", None, None),
            ("INS-505", "EMP-1001", "nesiba", "TX-90465", 1, 4, 2_000_000, "1405/09/20", "payroll_deduction", "paid", (now - timedelta(days=6)).isoformat(), "PAY-1405-09"),
            ("INS-506", "EMP-1001", "nesiba", "TX-90465", 2, 4, 2_000_000, "1405/10/20", "payroll_deduction", "upcoming", None, None),
            ("INS-507", "EMP-1004", "digipay", "TX-90480", 1, 6, 3_333_334, "1405/10/10", "payroll_deduction", "upcoming", None, None),
        ]
        conn.executemany(
            """
            INSERT INTO installments (
                id, employee_id, provider_id, tx_id, installment_no, installment_total,
                amount_toman, due_date, settlement_mode, status, paid_at, payroll_batch_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            inst_rows,
        )

        # 8. Historical payroll batch
        conn.execute(
            """
            INSERT INTO payroll_batches (
                id, period_label, total_amount_toman, installment_count,
                status, settled_by, settled_at, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            ("PAY-1405-09", "آذر ۱۴۰۵", 4_500_000, 2, "settled", "s.mohammadi@rasa.ir", (now - timedelta(days=6)).isoformat(), (now - timedelta(days=7)).isoformat()),
        )

        # 9. Reconciliations
        recon_rows = [
            ("REC-301", "1405/09/26", "digipay", "TX-90471", "EMP-1001", "fee_variance", 10_000_000, 10_140_000, -140_000, "ثبت کارمزد ۱.۴٪ در گزارش روزانه دیجی‌پی به صورت سطر جداگانه", "open", None, None, None, now_iso),
            ("REC-302", "1405/09/25", "nesiba", "TX-90488", "EMP-1004", "missing_webhook", 3_000_000, 0, 3_000_000, "عدم دریافت وب‌هوک confirm پس از انقضای تایم‌اوت اولیه", "investigating", None, None, None, now_iso),
            ("REC-303", "1405/09/20", "tara", "TX-90451", "EMP-1001", "matched", 3_200_000, 3_200_000, 0, "تطبیق کامل مرجوعی تارا و آزادسازی در دفتر مرکزی", "resolved", "بسته شده پس از استعلام trace", "s.mohammadi@rasa.ir", (now - timedelta(days=5)).isoformat(), (now - timedelta(days=7)).isoformat()),
        ]
        conn.executemany(
            """
            INSERT INTO reconciliations (
                id, recon_date, provider_id, tx_id, employee_id, mismatch_type,
                rasa_amount_toman, provider_amount_toman, diff_toman, reason,
                status, resolution_note, resolved_by, resolved_at, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            recon_rows,
        )

        # 10. Financial appendix (page 9 of Word document)
        appendix_rows = [
            (1, "طراحی و توسعه سامانه سازمان", "پنل‌ها، هسته اعتبار، دفتر مرکزی، گزارش‌ها و زیرساخت امنیت", 0, "pending_rfq", "فناوری اطلاعات", "نیاز به تایید محدوده فنی فاز یک", now_iso),
            (2, "اتصال هر تامین‌کننده (API)", "هزینه راه‌اندازی، مستندات، آزمون و پشتیبانی اتصال تارا، دیجی‌پی و نسیبا", 0, "pending_rfq", "فناوری اطلاعات", "برآورد مجزا برای هر آداپتور", now_iso),
            (3, "هزینه ثابت سرویس", "هزینه ماهانه یا سالانه، هزینه هر حساب فعال یا حداقل تعهد", 0, "pending_rfq", "مالی و بازرگانی", "وابسته به تعداد کاربران پایلوت", now_iso),
            (4, "کارمزد تراکنش", "درصد یا مبلغ ثابت به ازای خرید، بازپرداخت یا عملیات خاص", 0, "estimated", "مالی و بازرگانی", "محدوده مرجع: ۱.۲٪ تا ۱.۵٪ در مذاکره اولیه", now_iso),
            (5, "هزینه تامین مالی", "نرخ، کارمزد، دوره تنفس و شرایط تسویه", 0, "pending_rfq", "مالی و خزانه‌داری", "وابسته به مدل قرارداد بانکی/تامین‌کننده", now_iso),
            (6, "ضمانت و تعهد مالی", "نوع ضمانت (سفته/چک/ضمانت‌نامه)، مبلغ، مدت و شرایط آزادسازی", 0, "pending_rfq", "حقوقی و مالی", "منوط به مصوبه هیئت مدیره", now_iso),
            (7, "پشتیبانی و نگهداری", "پشتیبانی فنی، پایش، پشتیبان‌گیری و به‌روزرسانی امنیتی", 0, "pending_rfq", "فناوری اطلاعات", "بر مبنای SLA عملیاتی", now_iso),
            (8, "هزینه‌های حقوقی و عملیاتی", "قرارداد، تطبیق مقررات، رسیدگی به مغایرت و مدیریت بازپرداخت", 0, "pending_rfq", "حقوقی و منابع انسانی", "تدوین آیین‌نامه کسر از حقوق و خروج پرسنل", now_iso),
        ]
        conn.executemany(
            """
            INSERT INTO financial_appendix_items (
                id, item_title, estimation_basis, estimated_amount_toman,
                status, owner_unit, notes, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            appendix_rows,
        )

        # 11. STRIDE + ASVS Security Controls Matrix (from 3rd attachment)
        controls = [
            ("SEC-01", "Spoofing", "Authentication", "OTP + Non-PII 16-digit ID gate for employees", "ASVS V2.1 / V2.8", "backend/auth.py", "implemented", 1),
            ("SEC-02", "Spoofing", "Authentication", "scrypt KDF + RFC 6238 TOTP MFA for admins", "ASVS V2.4 / V2.7", "backend/security.py", "implemented", 1),
            ("SEC-03", "Spoofing", "Session Management", "Hashed opaque session token, HttpOnly, SameSite=Strict, real revocation", "ASVS V3.2 / V3.3", "backend/auth.py", "implemented", 1),
            ("SEC-04", "Tampering", "Credit Integrity", "Atomic SQLite BEGIN IMMEDIATE + CHECK constraints on shares & ledger", "ASVS V4.2 / V11.1", "backend/ledger.py", "implemented", 1),
            ("SEC-05", "Tampering", "State Machine", "Strict TX & employee lifecycle state transition guards", "ASVS V11.1", "backend/config.py", "implemented", 1),
            ("SEC-06", "Tampering", "Idempotency", "Idempotency-Key deduplication with payload SHA-256 hash check", "ASVS V11.1 / V13.2", "backend/ledger.py", "implemented", 1),
            ("SEC-07", "Repudiation", "Audit Logging", "Append-only SQLite trigger + SHA-256 hash-chained audit_logs", "ASVS V7.1 / V7.3", "backend/audit.py", "implemented", 1),
            ("SEC-08", "Information Disclosure", "PII Protection", "Encrypt-then-MAC field encryption + blind index + zero-PII provider inquiry", "ASVS V6.2 / V8.3", "backend/security.py", "implemented", 1),
            ("SEC-09", "Information Disclosure", "IDOR / BOLA", "Ownership & role permission check on every record endpoint", "ASVS V4.1 / V4.2", "backend/server.py", "implemented", 1),
            ("SEC-10", "Information Disclosure", "Output Safety", "CSP, X-Frame-Options DENY, nosniff, CSV formula neutralization, DOM escaping", "ASVS V5.3 / V14.4", "frontend/js/utils.js", "implemented", 1),
            ("SEC-11", "Denial of Service", "Rate Limiting", "Per-IP sliding window limiters on auth, provider, and API routes", "ASVS V11.1.4 / V13.1", "backend/server.py", "implemented", 1),
            ("SEC-12", "Elevation of Privilege", "RBAC + SoD", "Deny-by-default RBAC separating HR, Finance, IT, Auditor, Superadmin", "ASVS V4.1", "backend/config.py", "implemented", 1),
            ("SEC-13", "Tampering", "Webhook Integrity", "HMAC-SHA256 signature + ±300s timestamp replay guard", "ASVS V13.2", "backend/security.py", "implemented", 1),
            ("SEC-14", "Network & Deploy", "Infrastructure", "Nginx TLS 1.2/1.3, 443-only, segmented Docker networks, non-root container", "ASVS V9.1 / V14.1", "infra/docker-compose.yml", "configured_infra", 0),
        ]
        conn.executemany(
            """
            INSERT INTO security_controls (
                id, stride_category, domain, control_name, asvs_ref,
                implementation_ref, status, verified_by_test
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            controls,
        )

        # 12. Initial genesis audit entries
        write_audit(
            conn,
            actor_id="SYSTEM",
            actor_name="هسته مرکزی سازمان",
            actor_role="system",
            action="bootstrap_schema_and_policies",
            target_type="system",
            target_id="rasa-core-v1",
            outcome="success",
            level="info",
            ip_address="127.0.0.1",
            request_id="BOOT-0001",
            metadata={"providers": ["tara", "digipay", "nesiba"], "policies": 3},
        )
        write_audit(
            conn,
            actor_id="ADM-02",
            actor_name="نیلوفر شریفی",
            actor_role="hr",
            action="employee_suspended_and_aliases_revoked",
            target_type="employee",
            target_id="EMP-1005",
            outcome="success",
            level="warning",
            ip_address="10.24.19.11",
            request_id="REQ-INIT-02",
            metadata={"reason": "offboarding_review"},
        )
        write_audit(
            conn,
            actor_id="GATEWAY",
            actor_name="درگاه API سازمان",
            actor_role="system",
            action="duplicate_idempotency_key_blocked",
            target_type="provider_request",
            target_id="IDEMP-SEED-90482",
            outcome="blocked",
            level="security",
            ip_address="185.44.12.9",
            request_id="REQ-INIT-03",
            metadata={"provider": "tara"},
        )
