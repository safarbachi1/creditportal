"""Tara corporate credit / BNPL integration adapter.

Models the standard Tara REST lifecycle:
  1. POST /api/v1/access/token     (Client credentials -> Bearer token)
  2. GET  /api/v1/api/clubGroups   (Merchandise category mapping)
  3. POST /api/v1/purchase         (Online token or in-store barcode/QR authorization)
  4. POST /api/v1/purchase/verify  (Server-to-server finalize -> traceNumber)
  5. POST /api/v1/purchase/trace   (Inquiry for indeterminate callback states)
  6. POST /api/v1/purchase/reverse (Full/partial reversal)
"""

from __future__ import annotations

import secrets
import time

from .base import AdapterResult, ProviderAdapter


class TaraAdapter(ProviderAdapter):
    provider_id = "tara"
    requires_delivery_confirm = False

    def get_workflow_steps(self) -> list[dict[str, str]]:
        return [
            {"method": "POST", "path": "/api/v1/access/token", "label": "احراز هویت و دریافت Bearer Token"},
            {"method": "GET", "path": "/api/v1/api/clubGroups", "label": "نگاشت گروه کالایی (merchandiseGroup)"},
            {"method": "POST", "path": "/api/v1/purchase", "label": "ایجاد تراکنش آنلاین یا صدور بارکد حضوری"},
            {"method": "POST", "path": "/api/v1/purchase/verify", "label": "تایید سرور به سرور و دریافت traceNumber"},
            {"method": "POST", "path": "/api/v1/purchase/trace", "label": "استعلام وضعیت در تراکنش‌های نامشخص"},
            {"method": "POST", "path": "/api/v1/purchase/reverse", "label": "برگشت تراکنش (Reverse / Refund)"},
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
        token = f"TARA-TK-{secrets.randbelow(900000) + 100000}"
        barcode = f"8841{secrets.randbelow(90000000) + 10000000}" if channel == "in_store_barcode" else None
        req = {
            "orderId": tx_id,
            "amount": amount_toman * 10,
            "corporateAliasId": alias_id,
            "merchandiseGroup": merchandise_group,
            "merchantTitle": merchant_name,
            "channel": channel,
            "callBackUrl": callback_url,
            "installments": installment_count,
            "piiShared": False,
        }
        res = {
            "result": 0,
            "message": "TOKEN_CREATED",
            "token": token,
            "barcode": barcode,
            "paymentUrl": None if barcode else f"https://pay.tara360.ir/ipg?token={token}",
            "expiresInSeconds": 600,
        }
        return AdapterResult(
            provider_id=self.provider_id,
            step="purchase_init",
            endpoint="POST /api/v1/purchase",
            http_status=200,
            ticket_or_token=token,
            barcode=barcode,
            redirect_url=res["paymentUrl"],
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
        trace_no = f"TRC-{secrets.randbelow(9000000) + 1000000}"
        req = {
            "token": ticket_or_token,
            "orderId": tx_id,
        }
        res = {
            "result": 0,
            "message": "VERIFIED",
            "traceNumber": trace_no,
            "amount": amount_toman * 10,
            "status": "SUCCESS",
        }
        return AdapterResult(
            provider_id=self.provider_id,
            step="purchase_verify",
            endpoint="POST /api/v1/purchase/verify",
            http_status=200,
            ticket_or_token=ticket_or_token,
            trace_id=trace_no,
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
        rev_trace = f"REV-{secrets.randbelow(9000000) + 1000000}"
        req = {
            "token": ticket_or_token,
            "orderId": tx_id,
            "amount": amount_toman * 10,
            "reason": reason,
        }
        res = {
            "result": 0,
            "message": "REVERSED",
            "reverseTraceNumber": rev_trace,
            "status": "REVERSED",
        }
        return AdapterResult(
            provider_id=self.provider_id,
            step="purchase_reverse",
            endpoint="POST /api/v1/purchase/reverse",
            http_status=200,
            ticket_or_token=ticket_or_token,
            trace_id=rev_trace,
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
        req = {"token": ticket_or_token, "orderId": tx_id}
        res = {
            "result": 0,
            "orderId": tx_id,
            "token": ticket_or_token,
            "state": current_state,
            "timestamp": int(time.time()),
        }
        return AdapterResult(
            provider_id=self.provider_id,
            step="purchase_trace",
            endpoint="POST /api/v1/purchase/trace",
            http_status=200,
            ticket_or_token=ticket_or_token,
            request_payload=req,
            response_payload=res,
        )
