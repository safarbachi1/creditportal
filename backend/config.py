"""Environment-driven configuration and fail-closed secret loading."""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
FRONTEND_DIR = BASE_DIR / "frontend"


def _load_or_create_dev_secret(name: str, env_name: str, env_mode: str) -> bytes:
    raw = os.environ.get(env_name, "").strip()
    if raw:
        return raw.encode("utf-8")
    if env_mode == "production":
        raise RuntimeError(f"Missing required environment secret: {env_name}")
    secret_dir = Path("/tmp/rasa_keys") if os.environ.get("VERCEL") else DATA_DIR
    secret_dir.mkdir(parents=True, exist_ok=True)
    secret_file = secret_dir / f".{name}.key"
    if secret_file.exists():
        content = secret_file.read_bytes().strip()
        if len(content) >= 32:
            return content
    generated = secrets.token_hex(32).encode("utf-8")
    secret_file.write_bytes(generated)
    try:
        os.chmod(secret_file, 0o600)
    except OSError:
        pass
    return generated


@dataclass(frozen=True)
class Settings:
    env: str
    host: str
    port: int
    db_path: Path
    master_key: bytes
    webhook_secret: bytes
    csrf_secret: bytes
    session_ttl_seconds: int = 600
    session_idle_seconds: int = 600
    otp_ttl_seconds: int = 120
    otp_max_attempts: int = 3
    login_max_failures: int = 5
    lockout_seconds: int = 300
    webhook_skew_seconds: int = 300
    rate_limit_default_per_min: int = 180
    rate_limit_auth_per_min: int = 20
    rate_limit_register_per_min: int = 5
    rate_limit_forgot_per_min: int = 5
    rate_limit_support_chat_per_min: int = 30
    rate_limit_support_ticket_per_min: int = 6
    rate_limit_dispatch_per_min: int = 10
    rate_limit_provider_per_min: int = 60
    max_body_bytes: int = 256 * 1024
    cookie_name: str = "rasa_sid"
    csrf_cookie_name: str = "rasa_csrf"


def load_settings(db_path_override: str | Path | None = None) -> Settings:
    env_mode = os.environ.get("RASA_ENV", "development").strip().lower()
    if env_mode not in {"development", "staging", "production", "test"}:
        raise ValueError(f"Invalid RASA_ENV: {env_mode}")

    host = os.environ.get("RASA_HOST", "127.0.0.1").strip()
    port = int(os.environ.get("RASA_PORT", "8080"))

    if db_path_override is not None:
        db_path = Path(db_path_override)
    else:
        db_env = os.environ.get("RASA_DB_PATH", "").strip()
        if db_env:
            db_path = Path(db_env)
        elif os.environ.get("VERCEL"):
            db_path = Path("/tmp/rasa_credit.db")
        else:
            db_path = DATA_DIR / "rasa_credit.db"

    db_path.parent.mkdir(parents=True, exist_ok=True)

    return Settings(
        env=env_mode,
        host=host,
        port=port,
        db_path=db_path,
        master_key=_load_or_create_dev_secret("master", "RASA_MASTER_KEY", env_mode),
        webhook_secret=_load_or_create_dev_secret("webhook", "RASA_WEBHOOK_SECRET", env_mode),
        csrf_secret=_load_or_create_dev_secret("csrf", "RASA_CSRF_SECRET", env_mode),
    )


# Full permission catalog (grouped for RBAC management UI).
PERMISSION_CATALOG: list[dict[str, str]] = [
    {"key": "dashboard:read", "group": "داشبورد", "label": "مشاهده داشبورد و شاخص‌ها"},
    {"key": "employees:read", "group": "کارکنان", "label": "مشاهده فهرست کارکنان"},
    {"key": "org_chart:read", "group": "چارت سازمانی", "label": "مشاهده چارت سازمانی و تعداد پرسنل"},
    {"key": "org_chart:manage", "group": "چارت سازمانی", "label": "افزودن، ویرایش و حذف واحدهای سازمانی"},
    {"key": "employees:create", "group": "کارکنان", "label": "ثبت کارمند جدید"},
    {"key": "employees:edit", "group": "کارکنان", "label": "ویرایش مشخصات و سقف کارمند"},
    {"key": "employees:delete", "group": "کارکنان", "label": "حذف/بایگانی کارمند بدون بدهی"},
    {"key": "employees:approve", "group": "کارکنان", "label": "تایید عضویت و صدور شناسه"},
    {"key": "employees:allocate", "group": "کارکنان", "label": "تنظیم سهمیه‌بندی اعتبار"},
    {"key": "employees:suspend", "group": "کارکنان", "label": "تعلیق اعتبار"},
    {"key": "employees:reactivate", "group": "کارکنان", "label": "فعال‌سازی مجدد"},
    {"key": "employees:exit", "group": "کارکنان", "label": "خروج از سازمان و ابطال نشست‌ها"},
    {"key": "policies:read", "group": "سیاست‌ها", "label": "مشاهده سیاست‌های اعتبار"},
    {"key": "policies:write", "group": "سیاست‌ها", "label": "ایجاد، ویرایش و حذف سیاست‌ها"},
    {"key": "ledger:read", "group": "دفتر مرکزی", "label": "مشاهده و خروجی دفتر مرکزی"},
    {"key": "providers:read", "group": "تامین‌کنندگان", "label": "مشاهده تامین‌کنندگان و آداپتورها"},
    {"key": "providers:manage", "group": "تامین‌کنندگان", "label": "افزودن، ویرایش و غیرفعال‌سازی تامین‌کننده"},
    {"key": "reconciliation:read", "group": "تطبیق مالی", "label": "مشاهده مغایرت‌ها"},
    {"key": "reconciliation:write", "group": "تطبیق مالی", "label": "ثبت، ویرایش، بستن و حذف مغایرت"},
    {"key": "reconciliation:export", "group": "تطبیق مالی", "label": "خروجی CSV تطبیق"},
    {"key": "payroll:read", "group": "کسر از حقوق", "label": "مشاهده اقساط کسر از حقوق"},
    {"key": "payroll:settle", "group": "کسر از حقوق", "label": "تسویه گروهی اقساط"},
    {"key": "payroll:export", "group": "کسر از حقوق", "label": "خروجی CSV کسر از حقوق"},
    {"key": "financial_appendix:read", "group": "بودجه و پیوست مالی", "label": "مشاهده اقلام مالی"},
    {"key": "financial_appendix:write", "group": "بودجه و پیوست مالی", "label": "ایجاد، ویرایش و حذف اقلام مالی"},
    {"key": "reports:read", "group": "گزارشات", "label": "مشاهده و دریافت خروجی گزارشات جامع"},
    {"key": "notifications:manage", "group": "اعلان و پیامک", "label": "ارسال اعلان گروهی"},
    {"key": "sms:manage", "group": "اعلان و پیامک", "label": "تنظیمات کاوه‌نگار/ملی‌پیامک، الگوها و یادآورها"},
    {"key": "email:manage", "group": "ایمیل", "label": "تنظیمات SMTP، قالب‌ها و کمپین‌های ایمیل"},
    {"key": "support:manage", "group": "پشتیبانی", "label": "مدیریت تیکت‌ها، پایگاه دانش و تنظیمات پاسخگو"},
    {"key": "calendar:manage", "group": "تقویم و محتوا", "label": "مدیریت تقویم شمسی، مناسبت‌ها و بانک احادیث"},
    {"key": "roles:manage", "group": "نقش‌ها و کاربران", "label": "مدیریت نقش‌ها، مجوزها و حساب‌های مدیریتی"},
    {"key": "totp:manage", "group": "امنیت و ممیزی", "label": "فعال‌سازی و بازتولید Google Authenticator کاربران"},
    {"key": "audit:read", "group": "امنیت و ممیزی", "label": "مشاهده دفتر ممیزی"},
    {"key": "audit:verify", "group": "امنیت و ممیزی", "label": "راستی‌آزمایی زنجیره SHA-256"},
    {"key": "security:read", "group": "امنیت و ممیزی", "label": "مشاهده ماتریس STRIDE/ASVS"},
    {"key": "sessions:read", "group": "امنیت و ممیزی", "label": "مشاهده نشست‌های فعال"},
    {"key": "sessions:revoke", "group": "امنیت و ممیزی", "label": "ابطال نشست‌ها (تکی، کاربر و گروهی)"},
    {"key": "sessions:policy", "group": "امنیت و ممیزی", "label": "تنظیم مهلت انقضای نشست گروه‌ها و نقش‌ها"},
    {"key": "ui:manage", "group": "تنظیمات ظاهری", "label": "انتخاب مدل انیمیشن ورود و تنظیمات نمایشی"},
]

ALL_ADMIN_PERMS: frozenset[str] = frozenset(p["key"] for p in PERMISSION_CATALOG)

# Default roles seeded into DB (`roles` table is the live source of truth).
ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "employee": frozenset({
        "employee:self:read",
        "employee:self:purchase",
        "employee:self:alias:rotate",
        "employee:self:dispute:create",
        "employee:self:sessions:manage",
    }),
    "hr": frozenset({
        "dashboard:read",
        "employees:read", "employees:create", "employees:edit", "employees:approve",
        "employees:suspend", "employees:reactivate", "employees:exit",
        "org_chart:read", "org_chart:manage",
        "policies:read", "reports:read", "support:manage", "notifications:manage",
    }),
    "finance": frozenset({
        "dashboard:read",
        "employees:read", "employees:allocate",
        "policies:read", "policies:write",
        "ledger:read",
        "reconciliation:read", "reconciliation:write", "reconciliation:export",
        "payroll:read", "payroll:settle", "payroll:export",
        "financial_appendix:read", "financial_appendix:write",
        "providers:read", "reports:read",
    }),
    "it": frozenset({
        "dashboard:read",
        "providers:read", "providers:manage",
        "sms:manage", "email:manage", "notifications:manage",
        "audit:read", "audit:verify", "security:read",
        "sessions:read", "sessions:revoke", "sessions:policy", "totp:manage", "ui:manage", "reports:read",
    }),
    "support": frozenset({
        "dashboard:read",
        "support:manage", "calendar:manage", "notifications:manage", "employees:read", "org_chart:read", "reports:read",
    }),
    "auditor": frozenset({
        "dashboard:read", "employees:read", "org_chart:read", "policies:read", "ledger:read",
        "providers:read", "reconciliation:read", "payroll:read",
        "financial_appendix:read", "reports:read",
        "audit:read", "audit:verify", "security:read",
    }),
    "superadmin": ALL_ADMIN_PERMS,
}

# Strict transaction state machine transitions.
ALLOWED_TX_TRANSITIONS: dict[str, frozenset[str]] = {
    "INITIATED": frozenset({"RESERVED", "FAILED", "CANCELLED"}),
    "RESERVED": frozenset({"AUTHORIZED", "RELEASED", "FAILED", "EXPIRED"}),
    "AUTHORIZED": frozenset({"VERIFIED", "RELEASED", "REVERSED", "FAILED"}),
    "VERIFIED": frozenset({"DELIVERED", "REVERSED", "REFUNDED"}),
    "DELIVERED": frozenset({"REFUNDED"}),
    "RELEASED": frozenset(),
    "REVERSED": frozenset(),
    "REFUNDED": frozenset(),
    "FAILED": frozenset(),
    "CANCELLED": frozenset(),
    "EXPIRED": frozenset(),
}

# Employee credit lifecycle transitions.
ALLOWED_EMPLOYEE_TRANSITIONS: dict[str, frozenset[str]] = {
    "pending": frozenset({"active", "exited"}),
    "active": frozenset({"suspended", "exited"}),
    "suspended": frozenset({"active", "exited"}),
    "exited": frozenset(),
}

# Reconciliation workflow transitions.
ALLOWED_RECON_TRANSITIONS: dict[str, frozenset[str]] = {
    "open": frozenset({"investigating", "resolved"}),
    "investigating": frozenset({"resolved", "open"}),
    "resolved": frozenset(),
}
