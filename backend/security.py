"""Cryptographic primitives, PII encryption, validation, and output encoding."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
import struct
import time
from urllib.parse import quote
from typing import Any

# Password hashing parameters for scrypt (OWASP memory-hard baseline).
SCRYPT_N = 16384
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_DKLEN = 32

NATIONAL_ID_RE = re.compile(r"^\d{10}$")
MOBILE_RE = re.compile(r"^09\d{9}$")
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
RASA_ID_RE = re.compile(r"^\d{4}-\d{4}-\d{4}-\d{4}$")
SAFE_CODE_RE = re.compile(r"^[A-Za-z0-9_\-:.]{2,80}$")
URL_RE = re.compile(r"^https://[A-Za-z0-9.\-]+(:\d{1,5})?(/[^\s]*)?$")


def derive_subkey(master_key: bytes, purpose: str) -> bytes:
    return hmac.new(master_key, purpose.encode("utf-8"), hashlib.sha256).digest()


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=SCRYPT_DKLEN,
    )
    salt_b64 = base64.urlsafe_b64encode(salt).decode("ascii")
    hash_b64 = base64.urlsafe_b64encode(digest).decode("ascii")
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt_b64}${hash_b64}"


def verify_password(password: str, stored: str) -> bool:
    parts = stored.split("$")
    if len(parts) != 6 or parts[0] != "scrypt":
        return False
    try:
        n = int(parts[1])
        r = int(parts[2])
        p = int(parts[3])
        salt = base64.urlsafe_b64decode(parts[4].encode("ascii"))
        expected = base64.urlsafe_b64decode(parts[5].encode("ascii"))
    except (ValueError, TypeError):
        return False
    actual = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=n,
        r=r,
        p=p,
        dklen=len(expected),
    )
    return hmac.compare_digest(actual, expected)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_opaque_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def generate_otp_code() -> str:
    return f"{secrets.randbelow(900000) + 100000:06d}"


def hmac_hex(secret: bytes, message: str) -> str:
    return hmac.new(secret, message.encode("utf-8"), hashlib.sha256).hexdigest()


def verify_hmac_hex(secret: bytes, message: str, signature: str) -> bool:
    if not signature or not isinstance(signature, str):
        return False
    expected = hmac_hex(secret, message)
    return hmac.compare_digest(expected, signature.strip().lower())


def sign_webhook_payload(secret: bytes, timestamp: str, raw_body: str) -> str:
    return hmac_hex(secret, f"{timestamp}.{raw_body}")


def verify_webhook_signature(
    secret: bytes,
    timestamp_str: str,
    raw_body: str,
    signature: str,
    max_skew_seconds: int = 300,
    now_ts: int | None = None,
) -> tuple[bool, str]:
    if not timestamp_str or not signature:
        return False, "Missing signature or timestamp header"
    try:
        ts = int(timestamp_str)
    except ValueError:
        return False, "Invalid timestamp header"
    current = int(time.time()) if now_ts is None else now_ts
    if abs(current - ts) > max_skew_seconds:
        return False, "Webhook timestamp outside allowed replay window"
    if not verify_hmac_hex(secret, f"{timestamp_str}.{raw_body}", signature):
        return False, "Invalid HMAC signature"
    return True, "ok"


def _keystream(enc_key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < length:
        block = hmac.new(enc_key, nonce + struct.pack(">Q", counter), hashlib.sha256).digest()
        out.extend(block)
        counter += 1
    return bytes(out[:length])


def encrypt_field(master_key: bytes, plaintext: str, context: str = "pii") -> str:
    """Encrypt a field using HMAC-SHA256 CTR stream with Encrypt-then-MAC authentication."""
    if plaintext is None:
        return ""
    enc_key = derive_subkey(master_key, f"enc:{context}")
    mac_key = derive_subkey(master_key, f"mac:{context}")
    data = plaintext.encode("utf-8")
    nonce = secrets.token_bytes(16)
    stream = _keystream(enc_key, nonce, len(data))
    ciphertext = bytes(a ^ b for a, b in zip(data, stream))
    tag = hmac.new(mac_key, nonce + ciphertext, hashlib.sha256).digest()[:16]
    blob = base64.urlsafe_b64encode(nonce + ciphertext + tag).decode("ascii")
    return f"v1:{blob}"


def decrypt_field(master_key: bytes, token: str, context: str = "pii") -> str:
    if not token:
        return ""
    if not token.startswith("v1:"):
        raise ValueError("Unsupported ciphertext format")
    enc_key = derive_subkey(master_key, f"enc:{context}")
    mac_key = derive_subkey(master_key, f"mac:{context}")
    raw = base64.urlsafe_b64decode(token[3:].encode("ascii"))
    if len(raw) < 32:
        raise ValueError("Corrupted ciphertext")
    nonce = raw[:16]
    tag = raw[-16:]
    ciphertext = raw[16:-16]
    expected_tag = hmac.new(mac_key, nonce + ciphertext, hashlib.sha256).digest()[:16]
    if not hmac.compare_digest(tag, expected_tag):
        raise ValueError("Ciphertext integrity verification failed")
    stream = _keystream(enc_key, nonce, len(ciphertext))
    return bytes(a ^ b for a, b in zip(ciphertext, stream)).decode("utf-8")


def blind_index(master_key: bytes, value: str, purpose: str) -> str:
    key = derive_subkey(master_key, f"idx:{purpose}")
    normalized = value.strip().lower()
    return hmac_hex(key, normalized)


def mask_national_id(nat_id: str) -> str:
    if len(nat_id) != 10:
        return "**********"
    return f"{nat_id[:3]}****{nat_id[-3:]}"


def mask_mobile(mobile: str) -> str:
    if len(mobile) < 10:
        return "09*********"
    return f"{mobile[:4]}***{mobile[-4:]}"


def mask_rasa_id(rasa_id: str) -> str:
    parts = rasa_id.split("-")
    if len(parts) == 4:
        return f"{parts[0]}-{parts[1]}-****-{parts[3]}"
    return "****-****-****-****"


def generate_non_pii_rasa_id() -> str:
    """Generate a random 16-digit internal Rasa identifier unrelated to PII."""
    g3 = f"{secrets.randbelow(9000) + 1000:04d}"
    g4 = f"{secrets.randbelow(9000) + 1000:04d}"
    return f"6219-8610-{g3}-{g4}"


def generate_provider_alias(prefix: str) -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    clean_prefix = re.sub(r"[^A-Z0-9]", "", prefix.upper())[:4] or "PRV"
    seg = lambda: "".join(secrets.choice(alphabet) for _ in range(4))
    return f"{clean_prefix}-{seg()}-{seg()}-{seg()}"


def generate_totp_secret() -> str:
    """Generate a cryptographically random 160-bit Base32 TOTP secret."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def build_otpauth_uri(secret_b32: str, account_label: str, issuer: str = "Rasa Credit") -> str:
    """Build RFC 6238 otpauth:// URI compatible with Google Authenticator."""
    label = quote(f"{issuer}:{account_label}", safe="")
    return f"otpauth://totp/{label}?secret={secret_b32}&issuer={quote(issuer, safe='')}&algorithm=SHA1&digits=6&period=30"


def encrypt_totp_secret(master_key: bytes, secret_b32: str) -> str:
    return encrypt_field(master_key, secret_b32, "totp")


def decrypt_totp_secret(master_key: bytes, enc_value: str | None, legacy_plain: str | None = None) -> str:
    if enc_value:
        return decrypt_field(master_key, enc_value, "totp")
    return legacy_plain or ""


def generate_totp(secret_b32: str, interval: int = 30, digits: int = 6, for_time: int | None = None) -> str:
    """Compute RFC 6238 TOTP code using HMAC-SHA1."""
    key = base64.b32decode(secret_b32.upper().replace(" ", ""), casefold=True)
    counter = int((time.time() if for_time is None else for_time) // interval)
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code = (struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF) % (10 ** digits)
    return f"{code:0{digits}d}"


def verify_totp_step(
    secret_b32: str,
    code: str,
    last_step: int = 0,
    window: int = 1,
) -> tuple[bool, int]:
    """Verify RFC 6238 TOTP code with replay rejection (NIST SP 800-63B).

    Returns (is_valid, matched_time_step). Rejects any step <= last_step.
    """
    if not code or not re.fullmatch(r"\d{6}", code.strip()):
        return False, 0
    now_step = int(time.time() // 30)
    candidate = code.strip()
    matched_step = 0
    ok = False
    for delta in range(-window, window + 1):
        step = now_step + delta
        expected = generate_totp(secret_b32, for_time=step * 30)
        if hmac.compare_digest(expected, candidate):
            ok = True
            matched_step = step
    if not ok or matched_step <= int(last_step or 0):
        return False, 0
    return True, matched_step


def verify_totp(secret_b32: str, code: str, window: int = 1) -> bool:
    ok, _ = verify_totp_step(secret_b32, code, last_step=0, window=window)
    return ok


def normalize_digits(text: str) -> str:
    trans = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
    return str(text or "").translate(trans)


def canonical_json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def csv_safe_cell(value: Any) -> str:
    """Prevent spreadsheet formula injection in exported CSV files."""
    s = str(value if value is not None else "")
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + s
    return s


def require_str(payload: dict[str, Any], key: str, min_len: int = 1, max_len: int = 200) -> str:
    val = payload.get(key)
    if not isinstance(val, str):
        raise ValueError(f"Field '{key}' must be a string")
    cleaned = val.strip()
    if len(cleaned) < min_len or len(cleaned) > max_len:
        raise ValueError(f"Field '{key}' length must be between {min_len} and {max_len}")
    return cleaned


def require_positive_int(payload: dict[str, Any], key: str, min_val: int = 1, max_val: int = 10_000_000_000) -> int:
    val = payload.get(key)
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise ValueError(f"Field '{key}' must be a number")
    num = int(val)
    if num != val:
        raise ValueError(f"Field '{key}' must be an integer")
    if num < min_val or num > max_val:
        raise ValueError(f"Field '{key}' must be between {min_val} and {max_val}")
    return num


def require_amount_toman(payload: dict[str, Any], key: str, min_val: int = 1000, max_val: int = 5_000_000_000) -> int:
    """Validate integer amount in Toman (avoids floating-point rounding drift)."""
    return require_positive_int(payload, key, min_val=min_val, max_val=max_val)


def reject_unknown_keys(payload: dict[str, Any], allowed: frozenset[str]) -> None:
    extra = set(payload.keys()) - allowed
    if extra:
        raise ValueError(f"Unexpected fields: {', '.join(sorted(extra))}")
