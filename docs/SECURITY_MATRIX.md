# ماتریس امنیت و کنترل‌ها (STRIDE + OWASP ASVS 5.0 L2/L3)

این ماتریس نگاشت کامل تهدیدهای مدل STRIDE و کنترل‌های استاندارد OWASP ASVS 5.0 را به کد واقعی سامانه رسا نشان می‌دهد.

| کد | دسته STRIDE | حوزه | کنترل پیاده‌سازی‌شده | مرجع ASVS | مسیر کد / زیرساخت | آزمون خودکار |
|---|---|---|---|---|---|---|
| SEC-01 | Spoofing | احراز هویت کارمند | ورود دومرحله‌ای با شناسه ۱۶ رقمی غیرهویتی + OTP ۶ رقمی هش‌شده (HMAC-SHA256، TTL 120s، حداکثر ۳ تلاش، یکبارمصرف) | V2.1 / V2.8 | `backend/auth.py` | `test_employee_otp_flow_and_reuse_block` |
| SEC-02 | Spoofing | احراز هویت مدیران | هش رمز عبور با `scrypt` + MFA اجباری `RFC 6238 TOTP` + قفل موقت پس از ۵ تلاش ناموفق | V2.4 / V2.7 | `backend/security.py`, `backend/auth.py` | `test_admin_login_mfa_and_bad_totp` |
| SEC-03 | Spoofing | مدیریت نشست | توکن کدر CSPRNG، ذخیره هش SHA-256 در DB، کوکی `HttpOnly; SameSite=Strict`، تایم‌اوت Idle و Absolute، ابطال واقعی سمت سرور | V3.2 / V3.3 | `backend/auth.py`, `backend/server.py` | `test_session_revocation_on_logout_and_exit` |
| SEC-04 | Tampering | یکپارچگی اعتبار | تراکنش اتمیک `BEGIN IMMEDIATE` + قیدهای `CHECK (allocated >= used + reserved)` در سطح پایگاه داده | V4.2 / V11.1 | `backend/db.py`, `backend/ledger.py` | `test_credit_ceiling_and_allocation_guards` |
| SEC-05 | Tampering | ماشین حالت | گارد اجباری گذار وضعیت برای تراکنش‌ها (`RESERVED -> AUTHORIZED -> VERIFIED -> DELIVERED / REFUNDED`) و وضعیت کارکنان | V11.1 | `backend/config.py`, `backend/ledger.py` | `test_illegal_state_transitions_rejected` |
| SEC-06 | Tampering | ضد تکرار (Idempotency) | جدول `idempotency_keys` با مقایسه هش SHA-256 بدنه (تکرار عیناً مسدود یا بازپخش امن؛ تغییر بدنه = `422`) | V11.1 / V13.2 | `backend/ledger.py` | `test_provider_inquiry_idempotency_and_zero_pii` |
| SEC-07 | Repudiation | ممیزی غیرقابل‌تغییر | تریگرهای `BEFORE UPDATE/DELETE` روی `audit_logs` و `credit_ledger` + زنجیره هش `SHA-256` و سرویس راستی‌آزمایی | V7.1 / V7.3 | `backend/audit.py`, `backend/db.py` | `test_audit_hash_chain_integrity` |
| SEC-08 | Disclosure | حفاظت PII | رمزنگاری Encrypt-then-MAC برای `national_id` و `mobile` + نمایه کور (Blind Index) + عدم ارسال PII در استعلام تامین‌کننده | V6.2 / V8.3 | `backend/security.py`, `backend/server.py` | `test_provider_inquiry_idempotency_and_zero_pii` |
| SEC-09 | Disclosure | BOLA / IDOR | کنترل مالکیت رکورد و نقش در تمامی مسیرهای `/employees/:id/*` و `/transactions/:id` | V4.1 / V4.2 | `backend/server.py` | `test_bola_idor_protection` |
| SEC-10 | Disclosure | XSS / CSRF / CSV | فراردهی خروجی DOM، حذف رویدادهای inline، `CSP`، `X-Frame-Options: DENY`، `nosniff`، `X-CSRF-Token`، خنثی‌سازی فرمول CSV | V5.3 / V14.4 | `frontend/js/utils.js`, `backend/server.py` | `test_security_headers_and_csrf_enforced` |
| SEC-11 | DoS | محدودسازی نرخ و حجم | محدودکننده نرخ Sliding-Window به تفکیک IP و مسیر + سقف بدنه درخواست `256KB` | V11.1.4 / V13.1 | `backend/server.py` | `test_oversized_and_invalid_json_rejected` |
| SEC-12 | Elevation | RBAC + تفکیک وظایف | ماتریس مجوز Deny-by-Default برای `employee`, `hr`, `finance`, `it`, `auditor`, `superadmin` | V4.1 | `backend/config.py`, `backend/auth.py` | `test_rbac_separation_of_duties` |
| SEC-13 | Tampering | امنیت وب‌هوک | امضای `HMAC-SHA256` + مقایسه زمان‌ثابت + پنجره زمانی ضد Replay (`±300s`) | V13.2 | `backend/security.py`, `backend/server.py` | `test_webhook_hmac_and_replay_protection` |
| SEC-14 | Infrastructure | شبکه و استقرار | `Nginx` فقط پورت `443` با TLS 1.2/1.3، تفکیک شبکه‌های `dmz_net`/`app_net`/`data_net`/`mgmt_net`، کانتینر غیرریشه و Read-Only | V9.1 / V14.1 | `infra/nginx.conf`, `infra/docker-compose.yml` | پیکربندی‌شده |
