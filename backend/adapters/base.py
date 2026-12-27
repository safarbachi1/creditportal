"""Abstract interface for credit provider adapters."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class AdapterResult:
    provider_id: str
    step: str
    endpoint: str
    http_status: int
    ticket_or_token: str | None = None
    trace_id: str | None = None
    barcode: str | None = None
    redirect_url: str | None = None
    request_payload: dict[str, Any] = field(default_factory=dict)
    response_payload: dict[str, Any] = field(default_factory=dict)


class ProviderAdapter(ABC):
    provider_id: str
    requires_delivery_confirm: bool = False

    @abstractmethod
    def get_workflow_steps(self) -> list[dict[str, str]]:
        raise NotImplementedError

    @abstractmethod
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
        raise NotImplementedError

    @abstractmethod
    def verify_purchase(
        self,
        *,
        tx_id: str,
        ticket_or_token: str,
        amount_toman: int,
    ) -> AdapterResult:
        raise NotImplementedError

    def deliver_order(
        self,
        *,
        tx_id: str,
        ticket_or_token: str,
        invoice_no: str,
        merchant_name: str,
    ) -> AdapterResult:
        raise NotImplementedError("This provider does not require delivery confirmation.")

    @abstractmethod
    def reverse_or_refund(
        self,
        *,
        tx_id: str,
        ticket_or_token: str,
        amount_toman: int,
        reason: str,
    ) -> AdapterResult:
        raise NotImplementedError

    @abstractmethod
    def trace_inquiry(
        self,
        *,
        tx_id: str,
        ticket_or_token: str,
        current_state: str,
    ) -> AdapterResult:
        raise NotImplementedError
