"""Nesiba corporate alias credit wallet integration adapter.

Models the direct corporate credit lifecycle:
  1. POST /api/v1/verify-alias (Check isolated alias and available quota)
  2. POST /api/v1/reserve      (Hold amount prior to merchant checkout)
  3. POST /api/v1/confirm      (Capture held amount and emit installment schedule)
  4. POST /api/v1/release      (Release reserved/refunded credit on verified event)
"""

from __future__ import annotations

import secrets
import time

from .base import AdapterResult, ProviderAdapter


class NesibaAdapter(ProviderAdapter):
    provider_id = "nesiba"
    requires_delivery_confirm = False

    def get_workflow_steps(self) -> list[dict[str, str]]:
        return [
            {"method": "POST", "path": "/api/v1/verify-alias", "label": "استعلام شناسه مستعار بدون انتقال PII"},
            {"method": "POST", "path": "/api/v1/reserve", "label": "رزرو اعتبار پیش از خرید"},
            {"method": "POST", "path": "/api/v1/confirm", "label": "قطعیت خرید و صدور برنامه اقساط"},
            {"method": "POST", "path": "/api/v1/release", "label": "آزادسازی رزرو یا مرجوعی معتبر"},
        ]

    def create_authorization(
        self,
        *,
        alias_id: str,
        tx_id: str,
        amount_toman: int,
        installment_count: int,
        merchant_name: str,
        merchandise_group: str,
        channel: str,
        callback_url: str,
    ) -> AdapterResult:
        res_id = f"NSB-RES-{secrets.randbelow(900000) + 100000}"
        req = {
            "aliasId": alias_id,
            "referenceOrderId": tx_id,
            "amountToman": amount_toman,
            "categoryCode": merchandise_group,
            "merchantName": merchant_name,
            "installments": installment_count,
            "piiShared": False,
        }
        res = {
            "ok": True,
            "reservationId": res_id,
            "status": "RESERVED",
            "ttlSeconds": 900,
        }
        return AdapterResult(
            provider_id=self.provider_id,
            step="reserve",
            endpoint="POST /api/v1/reserve",
            http_status=200,
            ticket_or_token=res_id,
            request_payload=req,
            response_payload=res,
        )

    def verify_purchase(
        self,
        *,
        tx_id: str,
        ticket_or_token: str,
        amount_toman: int,
    ) -> AdapterResult:
        cnf_id = f"NSB-CNF-{secrets.randbelow(900000) + 100000}"
        req = {"reservationId": ticket_or_token, "referenceOrderId": tx_id, "amountToman": amount_toman}
        res = {"ok": True, "confirmationId": cnf_id, "status": "CONFIRMED"}
        return AdapterResult(
            provider_id=self.provider_id,
            step="confirm",
            endpoint="POST /api/v1/confirm",
            http_status=200,
            ticket_or_token=ticket_or_token,
            trace_id=cnf_id,
            request_payload=req,
            response_payload=res,
        )

    def reverse_or_refund(
        self,
        *,
        tx_id: str,
        ticket_or_token: str,
        amount_toman: int,
        reason: str,
    ) -> AdapterResult:
        rel_id = f"NSB-REL-{secrets.randbelow(900000) + 100000}"
        req = {"reservationId": ticket_or_token, "referenceOrderId": tx_id, "amountToman": amount_toman, "reason": reason}
        res = {"ok": True, "releaseId": rel_id, "status": "RELEASED"}
        return AdapterResult(
            provider_id=self.provider_id,
            step="release",
            endpoint="POST /api/v1/release",
            http_status=200,
            ticket_or_token=ticket_or_token,
            trace_id=rel_id,
            request_payload=req,
            response_payload=res,
        )

    def trace_inquiry(
        self,
        *,
        tx_id: str,
        ticket_or_token: str,
        current_state: str,
    ) -> AdapterResult:
        req = {"reservationId": ticket_or_token, "referenceOrderId": tx_id}
        res = {"ok": True, "status": current_state, "checkedAt": int(time.time())}
        return AdapterResult(
            provider_id=self.provider_id,
            step="verify_alias",
            endpoint="POST /api/v1/verify-alias",
            http_status=200,
            ticket_or_token=ticket_or_token,
            request_payload=req,
            response_payload=res,
        )
