"""DigiPay UPG/BPG/CPG integration adapter.

Models the documented DigiPay REST lifecycle:
  1. POST /digipay/api/oauth/token              (Basic + password -> JWT)
  2. POST /digipay/api/tickets/business?type=11 (Amount in Rials, providerId, callbackUrl)
  3. Redirect / Callback
  4. POST /digipay/api/purchases/verify?type=5  (trackingCode, providerId -> RRN, status=0)
  5. POST /digipay/api/purchases/deliver?type=5 (invoiceNumber, deliveryDate, products)
  6. POST /digipay/api/refunds                  (Reversal / full or partial refund)
"""

from __future__ import annotations

import secrets
import time

from .base import AdapterResult, ProviderAdapter


class DigiPayAdapter(ProviderAdapter):
    provider_id = "digipay"
    requires_delivery_confirm = True

    def get_workflow_steps(self) -> list[dict[str, str]]:
        return [
            {"method": "POST", "path": "/digipay/api/oauth/token", "label": "دریافت JWT از طریق OAuth2"},
            {"method": "POST", "path": "/digipay/api/tickets/business?type=11", "label": "صدور تیکت خرید اعتباری (مبلغ به ریال)"},
            {"method": "GET", "path": "/callback/digipay", "label": "بازگشت کاربر و دریافت trackingCode"},
            {"method": "POST", "path": "/digipay/api/purchases/verify?type=5", "label": "تایید سرور به سرور (Verify)"},
            {"method": "POST", "path": "/digipay/api/purchases/deliver?type=5", "label": "اعلام تحویل سفارش (الزامی برای تسویه)"},
            {"method": "POST", "path": "/digipay/api/refunds", "label": "عودت وجه / لغو خرید (Refund)"},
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
        amount_rial = amount_toman * 10
        ticket = f"DGP-TKT-{secrets.randbelow(900000) + 100000}"
        redirect_url = f"https://api.mydigipay.com/digipay/api/purchases/ipg/pay/{ticket}"
        req = {
            "amount": amount_rial,
            "providerId": tx_id,
            "callbackUrl": callback_url,
            "corporateAliasId": alias_id,
            "basketDetailsDto": {
                "items": [{"productCode": merchandise_group, "count": 1, "sellerId": merchant_name}],
                "basketId": tx_id,
            },
            "preferredInstallments": installment_count,
            "piiShared": False,
        }
        res = {
            "result": {"title": "SUCCESS", "status": 0, "message": "عملیات با موفقیت انجام شد", "level": "INFO"},
            "ticket": ticket,
            "redirectUrl": redirect_url,
            "currency": "IRR",
            "expiresInSeconds": 900,
        }
        return AdapterResult(
            provider_id=self.provider_id,
            step="tickets_business",
            endpoint="POST /digipay/api/tickets/business?type=11",
            http_status=200,
            ticket_or_token=ticket,
            redirect_url=redirect_url,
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
        rrn = f"RRN-{secrets.randbelow(90000000) + 10000000}"
        tracking_code = ticket_or_token.replace("TKT", "TRK")
        req = {
            "trackingCode": tracking_code,
            "providerId": tx_id,
        }
        res = {
            "result": {"title": "SUCCESS", "status": 0, "message": "تراکنش با موفقیت تایید شد", "level": "INFO"},
            "trackingCode": tracking_code,
            "providerId": tx_id,
            "rrn": rrn,
            "amount": amount_toman * 10,
            "paymentGateway": 5,
            "deliveryRequired": True,
        }
        return AdapterResult(
            provider_id=self.provider_id,
            step="purchases_verify",
            endpoint="POST /digipay/api/purchases/verify?type=5",
            http_status=200,
            ticket_or_token=tracking_code,
            trace_id=rrn,
            request_payload=req,
            response_payload=res,
        )

    def deliver_order(
        self,
        *,
        tx_id: str,
        ticket_or_token: str,
        invoice_no: str,
        merchant_name: str,
    ) -> AdapterResult:
        epoch_ms = int(time.time() * 1000)
        req = {
            "trackingCode": ticket_or_token,
            "invoiceNumber": invoice_no,
            "deliveryDate": epoch_ms,
            "products": [merchant_name],
        }
        res = {
            "result": {"title": "SUCCESS", "status": 0, "message": "تحویل سفارش ثبت و آماده تسویه شد", "level": "INFO"},
            "invoiceNumber": invoice_no,
            "providerId": tx_id,
            "settlementEligible": True,
        }
        return AdapterResult(
            provider_id=self.provider_id,
            step="purchases_deliver",
            endpoint="POST /digipay/api/purchases/deliver?type=5",
            http_status=200,
            ticket_or_token=ticket_or_token,
            trace_id=invoice_no,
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
        refund_id = f"DGP-RFD-{secrets.randbelow(900000) + 100000}"
        req = {
            "providerId": tx_id,
            "trackingCode": ticket_or_token,
            "amount": amount_toman * 10,
            "reason": reason,
        }
        res = {
            "result": {"title": "SUCCESS", "status": 0, "message": "درخواست عودت وجه تایید شد", "level": "INFO"},
            "refundId": refund_id,
            "status": "REFUNDED",
        }
        return AdapterResult(
            provider_id=self.provider_id,
            step="refunds",
            endpoint="POST /digipay/api/refunds",
            http_status=200,
            ticket_or_token=ticket_or_token,
            trace_id=refund_id,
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
        req = {"providerId": tx_id, "trackingCode": ticket_or_token}
        res = {
            "result": {"title": "SUCCESS", "status": 0, "level": "INFO"},
            "providerId": tx_id,
            "state": current_state,
            "checkedAt": int(time.time()),
        }
        return AdapterResult(
            provider_id=self.provider_id,
            step="refunds_inquiry",
            endpoint="GET /digipay/api/purchases/inquiry",
            http_status=200,
            ticket_or_token=ticket_or_token,
            request_payload=req,
            response_payload=res,
        )
