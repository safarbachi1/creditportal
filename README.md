# سامانه یکپارچه مدیریت اعتبار و خدمات رفاهی رسا

پیاده‌سازی کامل درگاه‌ها، هسته مرکزی اعتبار (دفتر کل غیرقابل‌تغییر)، آداپتورهای تامین‌کنندگان (**تارا، دیجی‌پی و نسیبا**) و کنترل‌های امنیتی سطح کد و زیرساخت مطابق چارچوب **OWASP ASVS 5.0 (L2/L3)** و مدل تهدید **STRIDE**.

## ساختار پروژه

- `backend/` — سرویس API بدون وابستگی خارجی (Python 3.13 + SQLite WAL + Triggerهای محافظت از زنجیره ممیزی و دفتر مرکزی)
  - `config.py` — تنظیمات محیطی، ماتریس مجوزهای RBAC و ماشین حالت تراکنش/کارمند/تطبیق
  - `security.py` — `scrypt`، `RFC 6238 TOTP`، رمزنگاری Encrypt-then-MAC فیلدهای PII، Blind Index، امضای `HMAC-SHA256` و خنثی‌سازی فرمول CSV
  - `auth.py` — احراز هویت OTP کارمند، ورود رمز + MFA مدیران، نشست `HttpOnly/SameSite=Strict` و ابطال سمت سرور
  - `ledger.py` — کنترل اتمیک سقف، رزرو، قطعیت، عودت، بازپرداخت و `Idempotency-Key`
  - `audit.py` — دفتر ممیزی Append-Only با زنجیره هش `SHA-256` و راستی‌آزمایی تمامیت
  - `adapters/` — آداپتورهای مستقل `digipay.py`، `tara.py` و `nesiba.py`
  - `server.py` — سرور HTTP مقاوم‌سازی‌شده با هدرهای امنیتی، CSP، CSRF و Rate Limiter
- `frontend/` — رابط کاربری RTL فارسی (CSS اختصاصی بدون وابستگی به Play CDN و کاملاً سازگار با CSP)
- `infra/` — `nginx.conf` (فقط 443)، `docker-compose.yml` (تفکیک شبکه)، `Dockerfile` غیرریشه و `.env.example`
- `docs/` — `ARCHITECTURE.md` و `SECURITY_MATRIX.md`
- `tests/` — آزمون‌های خودکار امنیت، RBAC، BOLA/IDOR، ماشین حالت، HMAC/Replay، Idempotency و چرخه تامین‌کنندگان

## اجرا در محیط محلی

```powershell
python run.py
```

آدرس دسترسی: `http://127.0.0.1:8080`

## اجرای آزمون‌های امنیتی و یکپارچه‌سازی

```powershell
python -m unittest discover -s tests -v
```

## حساب‌های نمونه محیط توسعه (`RASA_ENV=development`)

- **مدیر کل (`superadmin`)**: `m.rad@rasa.ir` / `RasaAdmin!2026#` (کد TOTP زنده در صفحه ورود محیط توسعه نمایش داده می‌شود)
- **منابع انسانی (`hr`)**: `n.sharifi@rasa.ir` / `RasaHR!2026#`
- **مالی و تطبیق (`finance`)**: `s.mohammadi@rasa.ir` / `RasaFin!2026#`
- **فناوری و امنیت (`it`)**: `a.rezaei@rasa.ir` / `RasaIT!2026#`
- **حسابرسی (`auditor`)**: `h.jafari@rasa.ir` / `RasaAudit!2026#`
- **کارمند فعال نمونه**: `6219-8610-4428-9104` (امیرحسین رضایی — کد OTP در محیط توسعه نمایش داده می‌شود)
