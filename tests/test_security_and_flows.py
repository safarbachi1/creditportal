"""End-to-end automated security, RBAC, BOLA, ledger, and provider flow tests."""

from __future__ import annotations

import http.client
import json
import sqlite3
import tempfile
import threading
import time
import unittest
from http import cookies
from pathlib import Path

from backend.audit import verify_audit_chain
from backend.config import load_settings
from backend.security import decrypt_totp_secret, generate_totp, sign_webhook_payload
from backend.server import create_server


class TestClient:
    def __init__(self, host: str, port: int) -> None:
        self.host = host
        self.port = port
        self.cookies: dict[str, str] = {}
        self.csrf_token: str = ""

    def request(
        self,
        method: str,
        path: str,
        body: dict | str | None = None,
        headers: dict[str, str] | None = None,
        include_csrf: bool = True,
    ) -> tuple[int, dict, dict[str, str]]:
        hdrs: dict[str, str] = {}
        if self.cookies:
            hdrs["Cookie"] = "; ".join(f"{k}={v}" for k, v in self.cookies.items())
        if include_csrf and self.csrf_token and method in {"POST", "PUT", "PATCH", "DELETE"}:
            hdrs["X-CSRF-Token"] = self.csrf_token
        raw: bytes | None = None
        if body is not None:
            if isinstance(body, str):
                raw = body.encode("utf-8")
            else:
                raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
            hdrs["Content-Type"] = "application/json"
        if headers:
            hdrs.update(headers)

        conn = http.client.HTTPConnection(self.host, self.port, timeout=10)
        try:
            conn.request(method, path, body=raw, headers=hdrs)
            resp = conn.getresponse()
            resp_raw = resp.read()
            resp_headers = {k.lower(): v for k, v in resp.getheaders()}
            for k, v in resp.getheaders():
                if k.lower() == "set-cookie":
                    jar = cookies.SimpleCookie()
                    jar.load(v)
                    for name, morsel in jar.items():
                        if morsel["max-age"] == "0":
                            self.cookies.pop(name, None)
                        else:
                            self.cookies[name] = morsel.value
            try:
                data = json.loads(resp_raw.decode("utf-8")) if resp_raw else {}
            except Exception:
                data = {"raw": resp_raw.decode("utf-8", errors="replace")}
            return resp.status, data, resp_headers
        finally:
            conn.close()


class RasaSecurityAndFlowsTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "test_rasa.db"
        self.settings = load_settings(db_path_override=self.db_path)
        # Override to test mode with higher auth rate limit for multi-role tests
        object.__setattr__(self.settings, "env", "test")
        object.__setattr__(self.settings, "port", 0)
        object.__setattr__(self.settings, "rate_limit_auth_per_min", 200)
        object.__setattr__(self.settings, "rate_limit_provider_per_min", 200)
        object.__setattr__(self.settings, "rate_limit_default_per_min", 500)

        self.server, self.app = create_server(self.settings)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self._tmp.cleanup()

    def _login_employee(self, rasa_id: str) -> TestClient:
        c = TestClient("127.0.0.1", self.port)
        st, data, _ = c.request("POST", "/api/v1/auth/employee/request-otp", {"identifier": rasa_id})
        self.assertEqual(st, 200, data)
        st2, data2, _ = c.request("POST", "/api/v1/auth/employee/verify-otp", {
            "challenge_id": data["challenge_id"],
            "otp_code": data["dev_otp_code"],
        })
        self.assertEqual(st2, 200, data2)
        c.csrf_token = data2["user"]["csrf_token"]
        return c

    def _login_admin(self, email: str, password: str) -> TestClient:
        conn = self.app.open_db()
        row = conn.execute(
            "SELECT totp_secret, totp_secret_enc FROM admin_users WHERE email = ?",
            (email,),
        ).fetchone()
        conn.close()
        self.assertEqual(row["totp_secret"], "")
        self.assertTrue(row["totp_secret_enc"].startswith("v1:"))
        secret = decrypt_totp_secret(self.app.settings.master_key, row["totp_secret_enc"])
        totp = generate_totp(secret)
        c = TestClient("127.0.0.1", self.port)
        st, data, _ = c.request("POST", "/api/v1/auth/admin/login", {
            "email": email,
            "password": password,
            "totp_code": totp,
        })
        self.assertEqual(st, 200, data)
        c.csrf_token = data["user"]["csrf_token"]
        return c

    def test_security_headers_and_csrf_enforced(self) -> None:
        c = TestClient("127.0.0.1", self.port)
        st, _, hdrs = c.request("GET", "/")
        self.assertEqual(st, 200)
        self.assertEqual(hdrs.get("x-content-type-options"), "nosniff")
        self.assertEqual(hdrs.get("x-frame-options"), "DENY")
        self.assertIn("default-src 'self'", hdrs.get("content-security-policy", ""))

        st_api, _, api_hdrs = c.request("GET", "/api/v1/health")
        self.assertEqual(st_api, 200)
        self.assertIn("no-store", api_hdrs.get("cache-control", ""))

        # Unauthenticated private route -> 401
        st_unauth, _, _ = c.request("GET", "/api/v1/employee/overview")
        self.assertEqual(st_unauth, 401)

        # Missing CSRF token on state-changing call -> 403
        emp = self._login_employee("6219-8610-4428-9104")
        st_csrf, data_csrf, _ = emp.request(
            "POST", "/api/v1/employee/aliases/tara/rotate", {}, include_csrf=False
        )
        self.assertEqual(st_csrf, 403)
        self.assertEqual(data_csrf["error"], "CSRF_FAILED")

    def test_employee_otp_flow_and_reuse_block(self) -> None:
        c = TestClient("127.0.0.1", self.port)
        st, data, _ = c.request("POST", "/api/v1/auth/employee/request-otp", {"identifier": "6219-8610-4428-9104"})
        self.assertEqual(st, 200)
        otp = data["dev_otp_code"]
        cid = data["challenge_id"]

        # Valid OTP succeeds
        st_ok, _, _ = c.request("POST", "/api/v1/auth/employee/verify-otp", {"challenge_id": cid, "otp_code": otp})
        self.assertEqual(st_ok, 200)

        # Reuse of consumed OTP must fail
        st_reuse, _, _ = c.request("POST", "/api/v1/auth/employee/verify-otp", {"challenge_id": cid, "otp_code": otp})
        self.assertEqual(st_reuse, 401)

        # Pending employee cannot log in
        st_pend, _, _ = c.request("POST", "/api/v1/auth/employee/request-otp", {"identifier": "0076543219"})
        self.assertEqual(st_pend, 403)

    def test_admin_login_mfa_and_bad_totp(self) -> None:
        c = TestClient("127.0.0.1", self.port)
        st_bad, data_bad, _ = c.request("POST", "/api/v1/auth/admin/login", {
            "email": "m.rad@rasa.ir",
            "password": "RasaAdmin!2026#",
            "totp_code": "000000",
        })
        self.assertEqual(st_bad, 401)
        self.assertEqual(data_bad["error"], "INVALID_MFA")

        admin = self._login_admin("m.rad@rasa.ir", "RasaAdmin!2026#")
        st_dash, dash, _ = admin.request("GET", "/api/v1/admin/dashboard")
        self.assertEqual(st_dash, 200)
        self.assertIn("totals", dash)

    def test_bola_idor_protection(self) -> None:
        emp1 = self._login_employee("6219-8610-4428-9104")  # EMP-1001
        st_own, _, _ = emp1.request("GET", "/api/v1/employees/EMP-1001/overview")
        self.assertEqual(st_own, 200)

        # Accessing EMP-1002 record must be blocked (403)
        st_other, data_other, _ = emp1.request("GET", "/api/v1/employees/EMP-1002/overview")
        self.assertEqual(st_other, 403)
        self.assertEqual(data_other["error"], "BOLA_FORBIDDEN")

        # Accessing EMP-1002 transaction must be blocked (403)
        st_tx, _, _ = emp1.request("GET", "/api/v1/transactions/TX-90490")
        self.assertEqual(st_tx, 403)

    def test_rbac_separation_of_duties(self) -> None:
        hr = self._login_admin("n.sharifi@rasa.ir", "RasaHR!2026#")
        st_rec, _, _ = hr.request("POST", "/api/v1/admin/reconciliations/REC-301/resolve", {"resolution_note": "x"})
        self.assertEqual(st_rec, 403)
        st_ledger, _, _ = hr.request("GET", "/api/v1/admin/ledger")
        self.assertEqual(st_ledger, 403)

        auditor = self._login_admin("h.jafari@rasa.ir", "RasaAudit!2026#")
        st_read, _, _ = auditor.request("GET", "/api/v1/admin/audit")
        self.assertEqual(st_read, 200)
        st_write, _, _ = auditor.request("POST", "/api/v1/admin/employees/EMP-1001/suspend", {})
        self.assertEqual(st_write, 403)

        finance = self._login_admin("s.mohammadi@rasa.ir", "RasaFin!2026#")
        st_add_prov, _, _ = finance.request("POST", "/api/v1/admin/providers", {
            "id": "xprov", "code": "XPR", "name": "test", "base_url": "https://api.example.com/v1"
        })
        self.assertEqual(st_add_prov, 403)

    def test_digipay_tara_nesiba_lifecycles_and_state_machine(self) -> None:
        emp = self._login_employee("6219-8610-4428-9104")

        # 1. DigiPay: initiate -> verify -> deliver -> refund
        st_i, d_init, _ = emp.request(
            "POST", "/api/v1/employee/purchase/initiate",
            {
                "provider_id": "digipay",
                "merchant_name": "دیجی‌کالا",
                "merchandise_group": "DIGIKALA",
                "amount_toman": 2_000_000,
                "installment_count": 4,
                "channel": "online_gateway",
            },
            headers={"Idempotency-Key": "TEST-DGP-001"},
        )
        self.assertEqual(st_i, 200, d_init)
        dgp_tx = d_init["transaction"]["tx_id"]
        self.assertEqual(d_init["adapter_trace"]["endpoint"], "POST /digipay/api/tickets/business?type=11")
        self.assertEqual(d_init["adapter_trace"]["request_payload"]["amount"], 20_000_000)  # Rials

        # Cannot deliver before verify
        st_bad_deliv, _, _ = emp.request("POST", "/api/v1/employee/purchase/deliver", {"tx_id": dgp_tx})
        self.assertEqual(st_bad_deliv, 409)

        st_v, d_ver, _ = emp.request("POST", "/api/v1/employee/purchase/verify", {"tx_id": dgp_tx})
        self.assertEqual(st_v, 200, d_ver)
        self.assertEqual(d_ver["result"]["state"], "VERIFIED")

        st_dl, d_dl, _ = emp.request("POST", "/api/v1/employee/purchase/deliver", {"tx_id": dgp_tx, "invoice_no": "INV-9988"})
        self.assertEqual(st_dl, 200, d_dl)
        self.assertEqual(d_dl["result"]["state"], "DELIVERED")

        # Cannot verify again after DELIVERED
        st_reverify, _, _ = emp.request("POST", "/api/v1/employee/purchase/verify", {"tx_id": dgp_tx})
        self.assertEqual(st_reverify, 409)

        st_rf, d_rf, _ = emp.request("POST", "/api/v1/employee/purchase/refund", {"tx_id": dgp_tx, "reason": "مرجوعی کالا"})
        self.assertEqual(st_rf, 200, d_rf)
        self.assertEqual(d_rf["result"]["state"], "REFUNDED")

        # 2. Tara: barcode flow -> verify -> reverse
        st_t, t_init, _ = emp.request(
            "POST", "/api/v1/employee/purchase/initiate",
            {
                "provider_id": "tara",
                "merchant_name": "فروشگاه زنجیره‌ای",
                "merchandise_group": "GROCERY",
                "amount_toman": 1_500_000,
                "installment_count": 4,
                "channel": "in_store_barcode",
            },
            headers={"Idempotency-Key": "TEST-TARA-001"},
        )
        self.assertEqual(st_t, 200, t_init)
        self.assertIsNotNone(t_init["adapter_trace"]["barcode"])
        tara_tx = t_init["transaction"]["tx_id"]

        st_tv, _, _ = emp.request("POST", "/api/v1/employee/purchase/verify", {"tx_id": tara_tx})
        self.assertEqual(st_tv, 200)
        st_td, _, _ = emp.request("POST", "/api/v1/employee/purchase/deliver", {"tx_id": tara_tx})
        self.assertEqual(st_td, 400)  # Tara does not require deliver step
        st_tr, d_tr, _ = emp.request("POST", "/api/v1/employee/purchase/refund", {"tx_id": tara_tx})
        self.assertEqual(st_tr, 200)
        self.assertEqual(d_tr["result"]["state"], "REVERSED")

    def test_credit_ceiling_and_allocation_guards(self) -> None:
        fin = self._login_admin("s.mohammadi@rasa.ir", "RasaFin!2026#")
        # Sum exceeds EMP-1001 limit (100M)
        st_over, data_over, _ = fin.request("PUT", "/api/v1/admin/employees/EMP-1001/allocations", {
            "allocations": {"tara": 50_000_000, "digipay": 40_000_000, "nesiba": 30_000_000}
        })
        self.assertEqual(st_over, 409)
        self.assertEqual(data_over["error"], "TOTAL_LIMIT_EXCEEDED")

        # Below committed used amount on tara (12M)
        st_low, data_low, _ = fin.request("PUT", "/api/v1/admin/employees/EMP-1001/allocations", {
            "allocations": {"tara": 5_000_000}
        })
        self.assertEqual(st_low, 409)
        self.assertEqual(data_low["error"], "ALLOCATION_BELOW_COMMITTED")

        # Purchase exceeding remaining quota
        emp = self._login_employee("6219-8610-4428-9104")
        st_exc, data_exc, _ = emp.request("POST", "/api/v1/employee/purchase/initiate", {
            "provider_id": "nesiba",
            "merchant_name": "تست سقف",
            "amount_toman": 20_000_000,  # available is 17M
            "installment_count": 4,
            "channel": "corporate_wallet",
        })
        self.assertEqual(st_exc, 409)
        self.assertEqual(data_exc["error"], "INSUFFICIENT_CREDIT")

    def test_provider_inquiry_idempotency_and_zero_pii(self) -> None:
        c = TestClient("127.0.0.1", self.port)
        body = json.dumps({"provider_id": "tara", "provider_alias_id": "TRS-89F4-2A1C-7701"})
        ts = str(int(time.time()))
        sig = sign_webhook_payload(self.settings.webhook_secret, ts, body)
        hdrs = {
            "Content-Type": "application/json",
            "X-Signature": sig,
            "X-Timestamp": ts,
            "Idempotency-Key": "INQ-TEST-100",
        }
        st1, d1, _ = c.request("POST", "/api/v1/provider/credit/inquiry", body, headers=hdrs)
        self.assertEqual(st1, 200, d1)
        self.assertEqual(d1["status"], "AUTHORIZED")
        self.assertFalse(d1["pii_shared"])
        for forbidden_key in ("full_name", "national_id", "mobile", "rasa_id"):
            self.assertNotIn(forbidden_key, d1)

        # Exact duplicate idempotency key must be blocked (409)
        st2, d2, _ = c.request("POST", "/api/v1/provider/credit/inquiry", body, headers=hdrs)
        self.assertEqual(st2, 409)
        self.assertEqual(d2["error"], "DUPLICATE_REQUEST_ID")

    def test_webhook_hmac_and_replay_protection(self) -> None:
        c = TestClient("127.0.0.1", self.port)
        body = json.dumps({"event_type": "purchase.verified", "tx_id": "TX-90490", "trace_id": "WH-TRC-1"})

        # Bad signature rejected
        ts_now = str(int(time.time()))
        st_bad, _, _ = c.request("POST", "/api/v1/webhooks/tara", body, headers={
            "Content-Type": "application/json",
            "X-Signature": "a" * 64,
            "X-Timestamp": ts_now,
            "Idempotency-Key": "WH-BAD-1",
        })
        self.assertEqual(st_bad, 401)

        # Stale timestamp rejected
        ts_old = str(int(time.time()) - 900)
        sig_old = sign_webhook_payload(self.settings.webhook_secret, ts_old, body)
        st_old, _, _ = c.request("POST", "/api/v1/webhooks/tara", body, headers={
            "Content-Type": "application/json",
            "X-Signature": sig_old,
            "X-Timestamp": ts_old,
            "Idempotency-Key": "WH-OLD-1",
        })
        self.assertEqual(st_old, 401)

        # Valid webhook succeeds and transitions TX-90490 RESERVED -> VERIFIED
        sig_ok = sign_webhook_payload(self.settings.webhook_secret, ts_now, body)
        st_ok, d_ok, _ = c.request("POST", "/api/v1/webhooks/tara", body, headers={
            "Content-Type": "application/json",
            "X-Signature": sig_ok,
            "X-Timestamp": ts_now,
            "Idempotency-Key": "WH-OK-1",
        })
        self.assertEqual(st_ok, 200, d_ok)
        self.assertEqual(d_ok["result"]["state"], "VERIFIED")

    def test_session_revocation_on_logout_and_exit(self) -> None:
        emp = self._login_employee("6219-8610-7731-5520")  # EMP-1002
        hr = self._login_admin("n.sharifi@rasa.ir", "RasaHR!2026#")

        st_exit, d_exit, _ = hr.request("POST", "/api/v1/admin/employees/EMP-1002/exit", {})
        self.assertEqual(st_exit, 200, d_exit)
        self.assertGreaterEqual(d_exit["revoked_sessions"], 1)

        # Employee's existing session must now be rejected (401)
        st_after, _, _ = emp.request("GET", "/api/v1/employee/overview")
        self.assertEqual(st_after, 401)

        # Logout revokes HR session
        st_lo, _, _ = hr.request("POST", "/api/v1/auth/logout", {})
        self.assertEqual(st_lo, 200)
        st_hr_after, _, _ = hr.request("GET", "/api/v1/admin/employees")
        self.assertEqual(st_hr_after, 401)

    def test_audit_hash_chain_integrity_and_immutability_trigger(self) -> None:
        it_admin = self._login_admin("a.rezaei@rasa.ir", "RasaIT!2026#")
        st, ver, _ = it_admin.request("GET", "/api/v1/admin/audit/verify")
        self.assertEqual(st, 200)
        self.assertTrue(ver["valid"])
        self.assertGreater(ver["checked_entries"], 0)

        # Direct UPDATE/DELETE on audit_logs and credit_ledger must fail via DB triggers
        conn = self.app.open_db()
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute("UPDATE audit_logs SET action = 'tampered' WHERE seq = 1")
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute("DELETE FROM audit_logs WHERE seq = 1")
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute("UPDATE credit_ledger SET amount_toman = 1 WHERE seq = 1")
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute("DELETE FROM credit_ledger WHERE seq = 1")
            self.assertTrue(verify_audit_chain(conn)["valid"])
        finally:
            conn.close()

    def test_oversized_and_invalid_json_rejected(self) -> None:
        c = TestClient("127.0.0.1", self.port)
        st_bad, _, _ = c.request(
            "POST", "/api/v1/auth/employee/request-otp", "{bad json",
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(st_bad, 400)

        st_big, _, _ = c.request(
            "POST", "/api/v1/auth/employee/request-otp", "x" * (300 * 1024),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(st_big, 413)

    def test_sms_kavenegar_melipayamak_and_reminders(self) -> None:
        it = self._login_admin("a.rezaei@rasa.ir", "RasaIT!2026#")
        st_get, data, _ = it.request("GET", "/api/v1/admin/sms/settings")
        self.assertEqual(st_get, 200)
        self.assertGreaterEqual(len(data["templates"]), 5)

        # Kavenegar sandbox test
        st_kvn, res_kvn, _ = it.request("POST", "/api/v1/admin/sms/test", {
            "receptor": "09123456789", "event_key": "otp_login", "tokens": ["741258"],
        })
        self.assertEqual(st_kvn, 200, res_kvn)
        self.assertEqual(res_kvn["provider"], "kavenegar")
        self.assertIn("verify/lookup.json", res_kvn["endpoint"])

        # Switch to Melipayamak and test BaseServiceNumber
        st_put, _, _ = it.request("PUT", "/api/v1/admin/sms/settings", {
            "active_provider": "melipayamak", "mode": "sandbox", "melipayamak_username": "rasa_user",
        })
        self.assertEqual(st_put, 200)
        st_mpy, res_mpy, _ = it.request("POST", "/api/v1/admin/sms/test", {
            "receptor": "09123456789", "event_key": "installment_reminder", "tokens": ["تارا", "2000000", "1405/10/05"],
        })
        self.assertEqual(st_mpy, 200, res_mpy)
        self.assertEqual(res_mpy["provider"], "melipayamak")
        self.assertIn("BaseServiceNumber", res_mpy["endpoint"])

        # Run reminders batch
        st_rem, res_rem, _ = it.request("POST", "/api/v1/admin/reminders/run", {})
        self.assertEqual(st_rem, 200, res_rem)
        self.assertGreater(res_rem["notifications_created"], 0)

    def test_email_campaigns_and_notifications(self) -> None:
        it = self._login_admin("a.rezaei@rasa.ir", "RasaIT!2026#")
        st_e, e_data, _ = it.request("GET", "/api/v1/admin/email/settings")
        self.assertEqual(st_e, 200)
        tpl_id = e_data["templates"][0]["id"]

        st_c, c_data, _ = it.request("POST", "/api/v1/admin/email/campaigns", {
            "name": "اطلاعیه تست", "template_id": tpl_id, "segment_type": "all_active",
        })
        self.assertEqual(st_c, 201, c_data)
        st_s, s_data, _ = it.request("POST", f"/api/v1/admin/email/campaigns/{c_data['id']}/send", {})
        self.assertEqual(st_s, 200, s_data)
        self.assertGreater(s_data["sent"], 0)

        # Broadcast notification and verify employee reads it
        st_b, _, _ = it.request("POST", "/api/v1/admin/notifications/broadcast", {
            "recipient_type": "all", "recipient_id": "*", "title": "اعلان عمومی", "body": "متن تست", "severity": "info",
        })
        self.assertEqual(st_b, 201)
        emp = self._login_employee("6219-8610-4428-9104")
        st_n, n_data, _ = emp.request("GET", "/api/v1/notifications")
        self.assertEqual(st_n, 200)
        self.assertGreater(n_data["unread_count"], 0)

    def test_support_chat_escalation_and_admin_reply(self) -> None:
        guest = TestClient("127.0.0.1", self.port)
        st_cfg, cfg, _ = guest.request("GET", "/api/v1/support/public-config")
        self.assertEqual(st_cfg, 200)
        self.assertGreater(len(cfg["quick_faqs"]), 0)

        st_chat, ch, _ = guest.request("POST", "/api/v1/support/chat", {"message": "آیا شناسه 16 رقمی برای ورود کافی است"})
        self.assertEqual(st_chat, 200)
        self.assertTrue(ch["matched"])

        st_tkt, tkt, _ = guest.request("POST", "/api/v1/support/tickets", {
            "requester_name": "کاربر تست", "contact_phone": "09121112233",
            "subject": "بررسی وضعیت", "message": "جزئیات درخواست", "priority": "high",
        })
        self.assertEqual(st_tkt, 201, tkt)

        sup = self._login_admin("m.rad@rasa.ir", "RasaAdmin!2026#")
        st_rep, _, _ = sup.request("POST", f"/api/v1/admin/support/tickets/{tkt['ticket_id']}/reply", {
            "status": "resolved", "body": "درخواست بررسی و بسته شد.",
        })
        self.assertEqual(st_rep, 200)

    def test_dynamic_rbac_reports_and_password_reset(self) -> None:
        sa = self._login_admin("m.rad@rasa.ir", "RasaAdmin!2026#")
        # Create custom role
        st_r, _, _ = sa.request("POST", "/api/v1/admin/roles", {
            "id": "reports_viewer", "name": "بیننده گزارشات", "permissions": ["dashboard:read", "reports:read"],
        })
        self.assertEqual(st_r, 201)
        st_rep, rep, _ = sa.request("GET", "/api/v1/admin/reports/credit_balances")
        self.assertEqual(st_rep, 200)
        self.assertGreater(rep["row_count"], 0)
        st_csv, _, hdrs = sa.request("GET", "/api/v1/admin/reports/transactions?format=csv")
        self.assertEqual(st_csv, 200)
        self.assertIn("text/csv", hdrs.get("content-type", ""))

        # Forgot password returns identical ok message for unknown email (no enumeration)
        anon = TestClient("127.0.0.1", self.port)
        st_u, d_u, _ = anon.request("POST", "/api/v1/auth/admin/forgot-password", {"email": "nobody@example.com"})
        self.assertEqual(st_u, 200)
        st_k, d_k, _ = anon.request("POST", "/api/v1/auth/admin/forgot-password", {"email": "h.jafari@rasa.ir"})
        self.assertEqual(st_k, 200)
        self.assertEqual(d_u["message"], d_k["message"])
        # Reset password revokes existing sessions
        st_rst, _, _ = anon.request("POST", "/api/v1/auth/admin/reset-password", {
            "token": d_k["dev_reset_token"], "new_password": "NewStrongPassword!99",
        })
        self.assertEqual(st_rst, 200)

    def test_self_registration_and_crud_lifecycle(self) -> None:
        anon = TestClient("127.0.0.1", self.port)
        st_reg, d_reg, _ = anon.request("POST", "/api/v1/auth/employee/register", {
            "full_name": "رضا ناصری", "national_id": "0099887766", "mobile": "09128889900", "department": "فروش",
        })
        self.assertEqual(st_reg, 201, d_reg)
        # Rate limit check: 6th rapid registration from same IP must return 429
        codes = []
        for i in range(6):
            st_i, _, _ = anon.request("POST", "/api/v1/auth/employee/register", {
                "full_name": f"کاربر {i}", "national_id": f"00554433{10+i}", "mobile": f"091200011{10+i}", "department": "فروش",
            })
            codes.append(st_i)
        self.assertIn(429, codes)

        sa = self._login_admin("m.rad@rasa.ir", "RasaAdmin!2026#")
        st_edit, _, _ = sa.request("PUT", f"/api/v1/admin/employees/{d_reg['request_id']}", {"department": "مارکتینگ"})
        self.assertEqual(st_edit, 200)
        st_del, _, _ = sa.request("DELETE", f"/api/v1/admin/employees/{d_reg['request_id']}")
        self.assertEqual(st_del, 200)

    def test_jalali_today_openapi_mobile_bearer_tickets_and_calendar(self) -> None:
        anon = TestClient("127.0.0.1", self.port)
        st_td, td, _ = anon.request("GET", "/api/v1/public/today")
        self.assertEqual(st_td, 200, td)
        self.assertIn("jalali_label", td["today"])
        self.assertIsNotNone(td["hadith"])
        self.assertIsNotNone(td["nearest_event"])

        st_oa, oa, _ = anon.request("GET", "/api/v1/openapi.json")
        self.assertEqual(st_oa, 200)
        self.assertEqual(oa["openapi"], "3.0.3")
        self.assertIn("/employee/tickets", oa["paths"])

        # Mobile Bearer token login flow (no cookie required)
        _, otp_d, _ = anon.request("POST", "/api/v1/auth/employee/request-otp", {"identifier": "6219-8610-4428-9104"})
        st_tok, tok_d, _ = anon.request("POST", "/api/v1/auth/employee/token-login", {
            "challenge_id": otp_d["challenge_id"], "otp_code": otp_d["dev_otp_code"],
        })
        self.assertEqual(st_tok, 200, tok_d)
        bearer = {"Authorization": f"Bearer {tok_d['access_token']}"}
        mob = TestClient("127.0.0.1", self.port)
        st_ov, _, _ = mob.request("GET", "/api/v1/employee/overview", headers=bearer)
        self.assertEqual(st_ov, 200)

        # Employee ticket creation, list, reply + BOLA isolation
        st_tk, tk_d, _ = mob.request("POST", "/api/v1/employee/tickets", {
            "subject": "بررسی سقف", "category": "credit", "priority": "normal", "message": "جزئیات سقف اعتبار",
        }, headers=bearer)
        self.assertEqual(st_tk, 201, tk_d)
        st_tl, tl_d, _ = mob.request("GET", "/api/v1/employee/tickets", headers=bearer)
        self.assertEqual(st_tl, 200)
        self.assertTrue(any(t["id"] == tk_d["ticket_id"] for t in tl_d["tickets"]))

        # Another employee cannot reply to EMP-1001 ticket
        emp2 = self._login_employee("6219-8610-7731-5520")
        st_bola, _, _ = emp2.request("POST", f"/api/v1/employee/tickets/{tk_d['ticket_id']}/reply", {"body": "نفوذ"})
        self.assertEqual(st_bola, 403)

        # Admin calendar & hadith CRUD
        sa = self._login_admin("m.rad@rasa.ir", "RasaAdmin!2026#")
        st_ce, _, _ = sa.request("POST", "/api/v1/admin/calendar/events", {
            "jalali_month": 10, "jalali_day": 15, "title": "همایش داخلی رسا", "event_type": "organization",
        })
        self.assertEqual(st_ce, 201)
        st_hd, _, _ = sa.request("POST", "/api/v1/admin/calendar/hadiths", {
            "text": "برترین دانش آن است که سودمند باشد.", "source": "امام علی (ع)",
        })
        self.assertEqual(st_hd, 201)

    def test_org_chart_crud_and_department_sync(self) -> None:
        anon = TestClient("127.0.0.1", self.port)
        st_pub, pub_u, _ = anon.request("GET", "/api/v1/public/org-units")
        self.assertEqual(st_pub, 200, pub_u)
        self.assertGreaterEqual(len(pub_u["units"]), 10)

        sa = self._login_admin("m.rad@rasa.ir", "RasaAdmin!2026#")
        st_ch, ch, _ = sa.request("GET", "/api/v1/admin/org-chart")
        self.assertEqual(st_ch, 200, ch)
        self.assertGreaterEqual(len(ch["tree"]), 1)
        self.assertGreaterEqual(ch["summary"]["total_employees"], 1)

        # Create a new department under ORG-TECH and a child team under it
        st_cr, cr, _ = sa.request("POST", "/api/v1/admin/org-units", {
            "code": "UNIT-QA", "name": "تضمین کیفیت", "unit_type": "department",
            "parent_id": "ORG-TECH", "manager_name": "سهراب اکبری", "sort_order": 5,
        })
        self.assertEqual(st_cr, 201, cr)
        qa_id = cr["id"]

        st_tm, tm, _ = sa.request("POST", "/api/v1/admin/org-units", {
            "code": "TEAM-AUTO", "name": "تیم تست خودکار", "unit_type": "team",
            "parent_id": qa_id, "manager_name": "مهدیه کرمی", "sort_order": 1,
        })
        self.assertEqual(st_tm, 201, tm)

        # Cannot delete parent unit that still has children
        st_del_parent, _, _ = sa.request("DELETE", f"/api/v1/admin/org-units/{qa_id}")
        self.assertEqual(st_del_parent, 409)

        # Delete empty child team first
        st_del_tm, _, _ = sa.request("DELETE", f"/api/v1/admin/org-units/{tm['id']}")
        self.assertEqual(st_del_tm, 200)

        # Rename unit that has active employees (ORG-U-TECH) and verify sync across employees
        st_ren, ren, _ = sa.request("PUT", "/api/v1/admin/org-units/ORG-U-TECH", {
            "name": "مهندسی و محصول",
        })
        self.assertEqual(st_ren, 200, ren)
        self.assertGreaterEqual(ren["synced_employees"], 1)

        st_emps, emps, _ = sa.request("GET", "/api/v1/admin/employees")
        self.assertEqual(st_emps, 200)
        self.assertTrue(any(e["department"] == "مهندسی و محصول" for e in emps["employees"]))

        # Cannot delete unit with active employees
        st_del_busy, _, _ = sa.request("DELETE", "/api/v1/admin/org-units/ORG-U-TECH")
        self.assertEqual(st_del_busy, 409)

        # Delete empty QA unit
        st_del_qa, _, _ = sa.request("DELETE", f"/api/v1/admin/org-units/{qa_id}")
        self.assertEqual(st_del_qa, 200)

    def test_security_hardening_compression_seo_and_sessions(self) -> None:
        anon = TestClient("127.0.0.1", self.port)

        # 1. Path traversal attempts must be blocked (403/404)
        for bad_path in ("/../backend/config.py", "/%2e%2e/backend/config.py", "/..%2fbackend%2fconfig.py"):
            st_t, _, _ = anon.request("GET", bad_path)
            self.assertIn(st_t, (400, 403, 404), bad_path)

        # 2. SEO files must be served with 200
        st_rob, _, hdr_rob = anon.request("GET", "/robots.txt")
        self.assertEqual(st_rob, 200)
        self.assertIn("text/plain", hdr_rob.get("content-type", ""))
        st_map, _, hdr_map = anon.request("GET", "/sitemap.xml")
        self.assertEqual(st_map, 200)
        self.assertIn("xml", hdr_map.get("content-type", ""))
        st_fav, _, _ = anon.request("GET", "/favicon.svg")
        self.assertEqual(st_fav, 200)

        # 3. Gzip compression enabled for HTML & CSS when accepted
        st_css, _, hdr_css = anon.request("GET", "/styles.css?v=18", headers={"Accept-Encoding": "gzip"})
        self.assertEqual(st_css, 200)
        self.assertEqual(hdr_css.get("content-encoding"), "gzip")
        self.assertIn("immutable", hdr_css.get("cache-control", ""))

        # 4. Protected endpoints reject unauthenticated access
        self.assertEqual(anon.request("GET", "/api/v1/sidebar/badges")[0], 401)
        self.assertEqual(anon.request("POST", "/api/v1/employee/sessions/revoke-others", {})[0], 401)
        self.assertEqual(anon.request("POST", "/api/v1/admin/sessions/revoke-others", {})[0], 401)

        # 5. Employee manages own sessions: revoke others preserves current
        emp_a = self._login_employee("6219-8610-4428-9104")
        emp_b = self._login_employee("6219-8610-4428-9104")
        st_ro, d_ro, _ = emp_a.request("POST", "/api/v1/employee/sessions/revoke-others", {})
        self.assertEqual(st_ro, 200, d_ro)
        self.assertGreaterEqual(d_ro["revoked_count"], 1)
        self.assertEqual(emp_a.request("GET", "/api/v1/employee/overview")[0], 200)
        self.assertEqual(emp_b.request("GET", "/api/v1/employee/overview")[0], 401)

        # 6. Admin lists all sessions with display_name & revokes all other sessions
        sa = self._login_admin("m.rad@rasa.ir", "RasaAdmin!2026#")
        st_ls, d_ls, _ = sa.request("GET", "/api/v1/admin/sessions")
        self.assertEqual(st_ls, 200, d_ls)
        self.assertTrue(any(s["current"] for s in d_ls["sessions"]))
        self.assertTrue(any(s.get("display_name") for s in d_ls["sessions"]))

        st_ao, d_ao, _ = sa.request("POST", "/api/v1/admin/sessions/revoke-others", {})
        self.assertEqual(st_ao, 200, d_ao)
        self.assertGreaterEqual(d_ao["revoked_count"], 1)
        # Admin's current session stays alive, employee's session is revoked
        self.assertEqual(sa.request("GET", "/api/v1/admin/sessions")[0], 200)
        self.assertEqual(emp_a.request("GET", "/api/v1/employee/overview")[0], 401)

    def test_employee_delete_modes_and_encrypted_totp_fallback(self) -> None:
        sa = self._login_admin("m.rad@rasa.ir", "RasaAdmin!2026#")

        # 1. Verify NO admin user retains plaintext totp_secret in SQLite
        conn = self.app.open_db()
        plain_cnt = conn.execute("SELECT COUNT(*) AS c FROM admin_users WHERE totp_secret != ''").fetchone()["c"]
        conn.close()
        self.assertEqual(plain_cnt, 0)

        # 2. Creating a new admin user generates unique encrypted random secret + local QR SVG
        st_nu, d_nu, _ = sa.request("POST", "/api/v1/admin/users", {
            "email": "newsec@rasa.ir",
            "full_name": "کارشناس امنیت جدید",
            "role": "auditor",
            "department": "امنیت اطلاعات",
            "password": "StrongPassword!2026#",
        })
        self.assertEqual(st_nu, 201, d_nu)
        self.assertNotEqual(d_nu["secret_b32"], "JBSWY3DPEHPK3PXP")
        self.assertIn("<svg", d_nu["qr_svg"])
        self.assertIn("otpauth://totp/", d_nu["otpauth_uri"])

        # 3. Enable Google Authenticator for EMP-1001
        st_gt, d_gt, _ = sa.request("POST", "/api/v1/admin/employees/EMP-1001/totp", {"action": "enable"})
        self.assertEqual(st_gt, 200, d_gt)
        self.assertTrue(d_gt["totp_enabled"])
        self.assertIn("<svg", d_gt["qr_svg"])
        emp_secret = d_gt["secret_b32"]

        # Verify employee TOTP secret is encrypted at rest
        conn = self.app.open_db()
        erow = conn.execute("SELECT totp_enabled, totp_secret_enc FROM employees WHERE id = 'EMP-1001'").fetchone()
        conn.close()
        self.assertEqual(erow["totp_enabled"], 1)
        self.assertTrue(erow["totp_secret_enc"].startswith("v1:"))

        # 4. Employee login: OTP -> require_totp (NO session cookie) -> GA code -> login OK with rasa_id
        emp = TestClient("127.0.0.1", self.port)
        st_r, d_r, _ = emp.request("POST", "/api/v1/auth/employee/request-otp", {"identifier": "6219-8610-4428-9104"})
        self.assertEqual(st_r, 200, d_r)
        self.assertTrue(d_r["totp_enabled"])
        self.assertEqual(d_r["totp_fallback_after_seconds"], 60)

        # Fallback BEFORE 60 seconds must be blocked by server (429)
        st_fb_early, d_fb_early, _ = emp.request("POST", "/api/v1/auth/employee/verify-totp", {
            "challenge_id": d_r["challenge_id"],
            "totp_code": generate_totp(emp_secret),
            "fallback": True,
        })
        self.assertEqual(st_fb_early, 429, d_fb_early)
        self.assertEqual(d_fb_early["error"], "FALLBACK_TOO_EARLY")

        # Verify SMS OTP -> advances to step 3 (require_totp), no session cookie issued yet
        st_v, d_v, _ = emp.request("POST", "/api/v1/auth/employee/verify-otp", {
            "challenge_id": d_r["challenge_id"],
            "otp_code": d_r["dev_otp_code"],
        })
        self.assertEqual(st_v, 200, d_v)
        self.assertTrue(d_v.get("require_totp"))
        self.assertEqual(emp.request("GET", "/api/v1/employee/overview")[0], 401)

        # Verify GA code -> completes MFA login and returns rasa_id for card animation
        st_t, d_t, _ = emp.request("POST", "/api/v1/auth/employee/verify-totp", {
            "challenge_id": d_r["challenge_id"],
            "totp_code": generate_totp(emp_secret),
            "fallback": False,
        })
        self.assertEqual(st_t, 200, d_t)
        self.assertEqual(d_t["user"]["rasa_id"], "6219-8610-4428-9104")
        emp.csrf_token = d_t["user"]["csrf_token"]
        self.assertEqual(emp.request("GET", "/api/v1/employee/overview")[0], 200)

        # 5. SMS-less fallback AFTER 60 seconds succeeds with valid GA code
        emp2 = TestClient("127.0.0.1", self.port)
        st_r2, d_r2, _ = emp2.request("POST", "/api/v1/auth/employee/request-otp", {"identifier": "6219-8610-4428-9104"})
        self.assertEqual(st_r2, 200, d_r2)
        conn = self.app.open_db()
        conn.execute(
            "UPDATE otp_challenges SET created_at = '2026-01-01T00:00:00+00:00' WHERE id = ?",
            (d_r2["challenge_id"],),
        )
        conn.commit()
        conn.close()
        st_fb_ok, d_fb_ok, _ = emp2.request("POST", "/api/v1/auth/employee/verify-totp", {
            "challenge_id": d_r2["challenge_id"],
            "totp_code": generate_totp(emp_secret),
            "fallback": True,
        })
        # Backdated past 300s is expired (security check!) — verify exact 65s works cleanly
        self.assertEqual(st_fb_ok, 401, d_fb_ok)
        self.assertEqual(d_fb_ok["error"], "CHALLENGE_EXPIRED")

        from datetime import datetime, timedelta, timezone
        st_r3, d_r3, _ = emp2.request("POST", "/api/v1/auth/employee/request-otp", {"identifier": "6219-8610-4428-9104"})
        self.assertEqual(st_r3, 200, d_r3)
        t_65 = (datetime.now(timezone.utc) - timedelta(seconds=65)).isoformat()
        conn = self.app.open_db()
        conn.execute("UPDATE otp_challenges SET created_at = ? WHERE id = ?", (t_65, d_r3["challenge_id"]))
        # Simulate advancing to the next 30-second TOTP window for the second login scenario.
        conn.execute("UPDATE employees SET totp_last_step = 0 WHERE id = 'EMP-1001'")
        conn.commit()
        conn.close()
        st_fb2, d_fb2, _ = emp2.request("POST", "/api/v1/auth/employee/verify-totp", {
            "challenge_id": d_r3["challenge_id"],
            "totp_code": generate_totp(emp_secret),
            "fallback": True,
        })
        self.assertEqual(st_fb2, 200, d_fb2)
        self.assertEqual(d_fb2["user"]["id"], "EMP-1001")

        # 6. Employee delete protections + hard-delete on zero-ledger employee
        st_del_debt, _, _ = sa.request("DELETE", "/api/v1/admin/employees/EMP-1001")
        self.assertEqual(st_del_debt, 409)

        # Create clean employee with zero financial history and hard-delete
        st_ce, d_ce, _ = sa.request("POST", "/api/v1/admin/employees", {
            "full_name": "کارمند تستی حذف",
            "national_id": "0099887766",
            "mobile": "09120001122",
            "department": "فناوری و محصول",
            "job_title": "تستر",
            "policy_id": "POL-GOLD",
            "total_limit_toman": 20_000_000,
        })
        self.assertEqual(st_ce, 201, d_ce)
        new_emp_id = d_ce["employee_id"]
        st_hd, d_hd, _ = sa.request("DELETE", f"/api/v1/admin/employees/{new_emp_id}?mode=hard")
        self.assertEqual(st_hd, 200, d_hd)
        self.assertEqual(d_hd["mode"], "hard")

    def test_session_timeout_policies_and_group_revocation(self) -> None:
        sa = self._login_admin("m.rad@rasa.ir", "RasaAdmin!2026#")
        hr = self._login_admin("n.sharifi@rasa.ir", "RasaHR!2026#")
        emp = self._login_employee("6219-8610-4428-9104")

        # 1. Default session timeout is 10 minutes (600s) for both employees and admins
        st_me, d_me, _ = emp.request("GET", "/api/v1/auth/me")
        self.assertEqual(st_me, 200, d_me)
        self.assertEqual(d_me["user"]["session_timeout_minutes"], 10)
        self.assertGreater(d_me["user"]["session_remaining_seconds"], 540)
        self.assertLessEqual(d_me["user"]["session_remaining_seconds"], 605)

        st_sp, d_sp, _ = sa.request("GET", "/api/v1/admin/sessions/policies")
        self.assertEqual(st_sp, 200, d_sp)
        self.assertTrue(any(p["role"] == "employee" and p["timeout_minutes"] == 10 for p in d_sp["policies"]))

        # 2. Group timeout update for employees (25 min) & single role update for hr (15 min)
        st_ug, d_ug, _ = sa.request("PUT", "/api/v1/admin/sessions/policies", {
            "target": "group", "group": "employees", "timeout_minutes": 25, "apply_to_active": True,
        })
        self.assertEqual(st_ug, 200, d_ug)
        self.assertEqual(d_ug["timeout_minutes"], 25)
        self.assertGreaterEqual(d_ug["updated_sessions"], 1)

        st_me2, d_me2, _ = emp.request("GET", "/api/v1/auth/me")
        self.assertEqual(st_me2, 200)
        self.assertEqual(d_me2["user"]["session_timeout_minutes"], 25)
        self.assertGreater(d_me2["user"]["session_remaining_seconds"], 1400)

        st_ur, d_ur, _ = sa.request("PUT", "/api/v1/admin/sessions/policies", {
            "target": "role", "role": "hr", "timeout_minutes": 15, "apply_to_active": True,
        })
        self.assertEqual(st_ur, 200, d_ur)

        # Reject out-of-range timeout
        st_bad, _, _ = sa.request("PUT", "/api/v1/admin/sessions/policies", {
            "target": "role", "role": "hr", "timeout_minutes": 0,
        })
        self.assertEqual(st_bad, 400)

        # 3. Bulk group revocation: employees revoked, level-2 admins revoked, superadmin stays alive
        st_rg1, d_rg1, _ = sa.request("POST", "/api/v1/admin/sessions/revoke-group", {"group": "employees"})
        self.assertEqual(st_rg1, 200, d_rg1)
        self.assertGreaterEqual(d_rg1["revoked_count"], 1)
        self.assertEqual(emp.request("GET", "/api/v1/auth/me")[0], 401)

        st_rg2, d_rg2, _ = sa.request("POST", "/api/v1/admin/sessions/revoke-group", {"group": "level2_admins"})
        self.assertEqual(st_rg2, 200, d_rg2)
        self.assertGreaterEqual(d_rg2["revoked_count"], 1)
        self.assertEqual(hr.request("GET", "/api/v1/auth/me")[0], 401)
        self.assertEqual(sa.request("GET", "/api/v1/auth/me")[0], 200)

        # 4. Selectable login animation model ('glass' / 'flip') exposed via public overview
        st_ov, d_ov, _ = sa.request("GET", "/api/v1/public/overview")
        self.assertEqual(st_ov, 200)
        self.assertEqual(d_ov["login_animation_model"], "glass")
        st_ui, d_ui, _ = sa.request("PUT", "/api/v1/admin/ui-settings", {"login_animation_model": "flip"})
        self.assertEqual(st_ui, 200, d_ui)
        self.assertEqual(d_ui["login_animation_model"], "flip")
        self.assertEqual(sa.request("GET", "/api/v1/public/overview")[1]["login_animation_model"], "flip")
        self.assertEqual(sa.request("PUT", "/api/v1/admin/ui-settings", {"login_animation_model": "invalid"})[0], 400)

    def test_modern_security_hardening_asvs_v5(self) -> None:
        sa = self._login_admin("m.rad@rasa.ir", "RasaAdmin!2026#")

        # 1. Cross-site Sec-Fetch-Site & Origin mismatch rejected (defense-in-depth CSRF)
        st_cs, d_cs, _ = sa.request(
            "PUT", "/api/v1/admin/ui-settings", {"login_animation_model": "glass"},
            headers={"Sec-Fetch-Site": "cross-site"},
        )
        self.assertEqual(st_cs, 403, d_cs)
        self.assertEqual(d_cs["error"], "CSRF_CROSS_SITE")

        st_og, d_og, _ = sa.request(
            "PUT", "/api/v1/admin/ui-settings", {"login_animation_model": "glass"},
            headers={"Origin": "https://evil.example.com", "Host": "127.0.0.1"},
        )
        self.assertEqual(st_og, 403, d_og)
        self.assertEqual(d_og["error"], "CSRF_ORIGIN_MISMATCH")

        # 2. CSV download security headers (X-Download-Options: noopen + safe filename)
        st_csv, _, hdrs_csv = sa.request("GET", "/api/v1/admin/employees/export")
        self.assertEqual(st_csv, 200)
        self.assertEqual(hdrs_csv.get("x-download-options"), "noopen")
        self.assertIn('filename="rasa_employees.csv"', hdrs_csv.get("content-disposition", ""))

        # 3. TOTP replay rejection within the same 30-second step (NIST SP 800-63B)
        _, d_gt, _ = sa.request("POST", "/api/v1/admin/employees/EMP-1002/totp", {"action": "enable"})
        emp_secret = d_gt["secret_b32"]
        live_code = generate_totp(emp_secret)
        from datetime import datetime, timedelta, timezone
        e1 = TestClient("127.0.0.1", self.port)
        _, r1, _ = e1.request("POST", "/api/v1/auth/employee/request-otp", {"identifier": "6219-8610-7731-5520"})
        conn = self.app.open_db()
        conn.execute(
            "UPDATE otp_challenges SET created_at = ? WHERE id = ?",
            ((datetime.now(timezone.utc) - timedelta(seconds=65)).isoformat(), r1["challenge_id"]),
        )
        conn.commit()
        conn.close()
        st_ok, _, _ = e1.request("POST", "/api/v1/auth/employee/verify-totp", {
            "challenge_id": r1["challenge_id"], "totp_code": live_code, "fallback": True,
        })
        self.assertEqual(st_ok, 200)

        # Replay exact same live_code within the same 30s window -> MUST BE REJECTED!
        e2 = TestClient("127.0.0.1", self.port)
        _, r2, _ = e2.request("POST", "/api/v1/auth/employee/request-otp", {"identifier": "6219-8610-7731-5520"})
        conn = self.app.open_db()
        conn.execute(
            "UPDATE otp_challenges SET created_at = ? WHERE id = ?",
            ((datetime.now(timezone.utc) - timedelta(seconds=65)).isoformat(), r2["challenge_id"]),
        )
        conn.commit()
        conn.close()
        st_rep, d_rep, _ = e2.request("POST", "/api/v1/auth/employee/verify-totp", {
            "challenge_id": r2["challenge_id"], "totp_code": live_code, "fallback": True,
        })
        self.assertEqual(st_rep, 401, d_rep)
        self.assertEqual(d_rep["error"], "INVALID_MFA")

        # 4. Bounded rate limiter does not grow unboundedly under synthetic flood
        from backend.server import SlidingWindowRateLimiter
        rl = SlidingWindowRateLimiter(max_keys=50)
        for i in range(300):
            rl.allow(f"bot:{i}", 5, 60)
        self.assertLessEqual(len(rl._buckets), 120)

    def test_employee_mobile_forgot_password_flow(self) -> None:
        # 1. Non-enumerating response on unknown mobile number
        anon = TestClient("127.0.0.1", self.port)
        st_u, d_u, _ = anon.request("POST", "/api/v1/auth/employee/forgot-password/request", {"mobile": "09350009999"})
        self.assertEqual(st_u, 200)
        self.assertTrue(d_u["ok"])
        self.assertNotIn("dev_otp_code", d_u)

        # 2. Log in EMP-1001 first so we can verify session revocation after password reset
        emp_sess = self._login_employee("6219-8610-4428-9104")
        st_me1, _, _ = emp_sess.request("GET", "/api/v1/auth/me")
        self.assertEqual(st_me1, 200)

        # 3. Request reset OTP using EMP-1001's seeded mobile number
        conn = self.app.open_db()
        from backend.security import decrypt_field
        row = conn.execute("SELECT mobile_enc FROM employees WHERE id = 'EMP-1001'").fetchone()
        conn.close()
        mob = decrypt_field(self.app.settings.master_key, row["mobile_enc"], "mobile")
        st_rq, d_rq, _ = anon.request("POST", "/api/v1/auth/employee/forgot-password/request", {"mobile": mob})
        self.assertEqual(st_rq, 200)
        self.assertIn("dev_otp_code", d_rq)
        ch_id = d_rq["challenge_id"]
        otp = d_rq["dev_otp_code"]

        # 4. Reset OTP must NOT be usable on login verify-otp endpoint (purpose separation)
        st_cross, _, _ = anon.request("POST", "/api/v1/auth/employee/verify-otp", {"challenge_id": ch_id, "otp_code": otp})
        self.assertEqual(st_cross, 401)

        # 5. Weak password rejected
        st_weak, _, _ = anon.request("POST", "/api/v1/auth/employee/forgot-password/confirm", {
            "challenge_id": ch_id, "mobile": mob, "otp_code": otp, "new_password": "onlyletters",
        })
        self.assertIn(st_weak, {400, 401})

        # 6. Valid confirm sets hashed password & revokes prior employee session
        st_ok, d_ok, _ = anon.request("POST", "/api/v1/auth/employee/forgot-password/confirm", {
            "challenge_id": ch_id, "mobile": mob, "otp_code": otp, "new_password": "NewPass@1405",
        })
        self.assertEqual(st_ok, 200, d_ok)
        self.assertGreaterEqual(d_ok["revoked_sessions"], 1)

        # Prior session MUST now be revoked
        st_me2, _, _ = emp_sess.request("GET", "/api/v1/auth/me")
        self.assertEqual(st_me2, 401)

        # Replay consumed reset challenge MUST fail
        st_rep, _, _ = anon.request("POST", "/api/v1/auth/employee/forgot-password/confirm", {
            "challenge_id": ch_id, "mobile": mob, "otp_code": otp, "new_password": "AnotherPass@1405",
        })
        self.assertEqual(st_rep, 401)

        # Stored password must be hashed, never plaintext
        conn = self.app.open_db()
        pw_row = conn.execute("SELECT password_hash FROM employees WHERE id = 'EMP-1001'").fetchone()
        conn.close()
        self.assertTrue(pw_row["password_hash"])
        self.assertNotIn("NewPass@1405", pw_row["password_hash"])

    def test_otp_resend_limit_and_two_step_admin_mfa(self) -> None:
        from backend.security import decrypt_field, generate_totp

        # 1. Employee OTP: 120s TTL + max 3 sends per 5-min window, 4th returns 429 with retry_after_seconds
        emp = TestClient("127.0.0.1", self.port)
        rem_seen = []
        for _ in range(3):
            st, data, _ = emp.request("POST", "/api/v1/auth/employee/request-otp", {
                "identifier": "6219-8610-4428-9104",
            })
            self.assertEqual(st, 200, data)
            self.assertEqual(data.get("expires_in_seconds"), 120)
            rem_seen.append(data.get("otp_resends_remaining"))
        self.assertEqual(rem_seen, [2, 1, 0])

        st4, d4, _ = emp.request("POST", "/api/v1/auth/employee/request-otp", {
            "identifier": "6219-8610-4428-9104",
        })
        self.assertEqual(st4, 429, d4)
        self.assertEqual(d4.get("error"), "OTP_RESEND_LIMITED")
        self.assertGreater(int(d4.get("retry_after_seconds") or 0), 0)
        self.assertEqual(d4.get("otp_resends_remaining"), 0)

        # 2. Admin two-step login: step1 returns challenge (NO session), step2 validates TOTP and issues session
        adm = TestClient("127.0.0.1", self.port)
        st_s1, d_s1, _ = adm.request("POST", "/api/v1/auth/admin/login/step1", {
            "email": "m.rad@rasa.ir",
            "password": "RasaAdmin!2026#",
        })
        self.assertEqual(st_s1, 200, d_s1)
        self.assertTrue(d_s1.get("require_totp"))
        self.assertEqual(d_s1.get("expires_in_seconds"), 120)
        ch_id = d_s1["challenge_id"]
        self.assertTrue(d_s1.get("masked_email"))

        # Must NOT be authenticated yet after step 1
        st_me_pre, _, _ = adm.request("GET", "/api/v1/auth/me")
        self.assertEqual(st_me_pre, 401)

        # Wrong TOTP fails
        st_bad, _, _ = adm.request("POST", "/api/v1/auth/admin/login/step2", {
            "challenge_id": ch_id,
            "totp_code": "000000",
        })
        self.assertEqual(st_bad, 401)

        # Valid TOTP succeeds & issues session cookie
        conn = self.app.open_db()
        row = conn.execute("SELECT id, totp_secret_enc FROM admin_users WHERE email = 'm.rad@rasa.ir'").fetchone()
        conn.execute("UPDATE admin_users SET totp_last_step = 0 WHERE id = ?", (row["id"],))
        conn.commit()
        conn.close()
        secret = decrypt_field(self.app.settings.master_key, row["totp_secret_enc"], "totp")
        code = generate_totp(secret)

        st_s2, d_s2, _ = adm.request("POST", "/api/v1/auth/admin/login/step2", {
            "challenge_id": ch_id,
            "totp_code": code,
        })
        self.assertEqual(st_s2, 200, d_s2)
        self.assertEqual(d_s2["user"]["role"], "superadmin")
        self.assertEqual(adm.request("GET", "/api/v1/auth/me")[0], 200)

        # Replay of consumed challenge MUST fail
        st_rep, _, _ = adm.request("POST", "/api/v1/auth/admin/login/step2", {
            "challenge_id": ch_id,
            "totp_code": code,
        })
        self.assertEqual(st_rep, 401)


if __name__ == "__main__":
    unittest.main()
