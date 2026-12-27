"""Central credit ledger engine with strict ceiling enforcement, state machine, and idempotency."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from .config import ALLOWED_TX_TRANSITIONS
from .security import canonical_json


class LedgerError(Exception):
    def __init__(self, message: str, status_code: int = 400, code: str = "LEDGER_ERROR"):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def check_or_get_idempotency(
    conn: sqlite3.Connection,
    idempotency_key: str,
    scope: str,
    payload: dict[str, Any],
) -> tuple[bool, dict[str, Any] | None]:
    """Return (True, cached_response) for exact duplicate; raise on mismatched payload reuse."""
    p_hash = hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()
    row = conn.execute(
        "SELECT * FROM idempotency_keys WHERE idempotency_key = ?",
        (idempotency_key,),
    ).fetchone()
    if not row:
        return False, None
    if row["scope"] != scope or row["payload_hash"] != p_hash:
        raise LedgerError(
            "شناسه یکتای درخواست (Idempotency-Key) قبلاً با داده متفاوت استفاده شده است.",
            422,
            "IDEMPOTENCY_PAYLOAD_MISMATCH",
        )
    return True, {
        "http_code": row["response_code"],
        "body": json.loads(row["response_json"]),
        "replayed": True,
    }


def save_idempotency(
    conn: sqlite3.Connection,
    idempotency_key: str,
    scope: str,
    payload: dict[str, Any],
    response_code: int,
    response_body: dict[str, Any],
) -> None:
    p_hash = hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()
    conn.execute(
        """
        INSERT INTO idempotency_keys (idempotency_key, scope, payload_hash, response_code, response_json, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (idempotency_key, scope, p_hash, response_code, json.dumps(response_body, ensure_ascii=False), _now_iso()),
    )


def assert_tx_transition(current_state: str, next_state: str) -> None:
    allowed = ALLOWED_TX_TRANSITIONS.get(current_state, frozenset())
    if next_state not in allowed:
        raise LedgerError(
            f"گذار وضعیت نامعتبر از {current_state} به {next_state}.",
            409,
            "INVALID_STATE_TRANSITION",
        )


def _record_ledger_entry(
    conn: sqlite3.Connection,
    *,
    employee_id: str,
    provider_id: str,
    tx_id: str | None,
    action: str,
    amount_toman: int,
    available_after: int,
    idempotency_key: str,
    actor: str,
    note: str,
) -> str:
    entry_id = f"LDG-{uuid.uuid4().hex[:8].upper()}"
    conn.execute(
        """
        INSERT INTO credit_ledger (
            entry_id, employee_id, provider_id, tx_id, action, amount_toman,
            share_available_after_toman, idempotency_key, actor, note, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            entry_id, employee_id, provider_id, tx_id, action, amount_toman,
            available_after, idempotency_key, actor, note, _now_iso(),
        ),
    )
    return entry_id


def _record_tx_event(
    conn: sqlite3.Connection,
    tx_id: str,
    step_name: str,
    from_state: str | None,
    to_state: str,
    actor: str,
    payload: dict[str, Any],
) -> None:
    conn.execute(
        """
        INSERT INTO transaction_events (
            transaction_id, step_name, from_state, to_state, actor, payload_json, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (tx_id, step_name, from_state, to_state, actor, json.dumps(payload, ensure_ascii=False), _now_iso()),
    )


def _generate_installments(
    conn: sqlite3.Connection,
    employee_id: str,
    provider_id: str,
    tx_id: str,
    amount_toman: int,
    count: int,
    settlement_mode: str,
) -> None:
    base = amount_toman // count
    remainder = amount_toman - base * count
    # Use deterministic Jalali-style cycle label starting from 1405/10/05.
    base_month = 10
    base_year = 1405
    for idx in range(1, count + 1):
        m_total = (base_month - 1) + (idx - 1)
        year = base_year + (m_total // 12)
        month = (m_total % 12) + 1
        due = f"{year}/{month:02d}/05"
        part = base + (remainder if idx == count else 0)
        ins_id = f"INS-{uuid.uuid4().hex[:8].upper()}"
        conn.execute(
            """
            INSERT INTO installments (
                id, employee_id, provider_id, tx_id, installment_no, installment_total,
                amount_toman, due_date, settlement_mode, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'upcoming')
            """,
            (ins_id, employee_id, provider_id, tx_id, idx, count, part, due, settlement_mode),
        )


def initiate_and_reserve(
    conn: sqlite3.Connection,
    *,
    employee_id: str,
    provider_id: str,
    merchant_name: str,
    merchandise_group: str,
    amount_toman: int,
    installment_count: int,
    channel: str,
    idempotency_key: str,
    actor: str,
    provider_ticket: str | None = None,
) -> dict[str, Any]:
    """Reserve credit atomically before purchase confirmation."""
    emp = conn.execute("SELECT * FROM employees WHERE id = ?", (employee_id,)).fetchone()
    if not emp:
        raise LedgerError("کارمند یافت نشد.", 404, "EMPLOYEE_NOT_FOUND")
    if emp["status"] != "active":
        raise LedgerError("وضعیت اعتباری کارمند فعال نیست.", 403, "EMPLOYEE_NOT_ACTIVE")

    prov = conn.execute("SELECT * FROM providers WHERE id = ?", (provider_id,)).fetchone()
    if not prov or prov["status"] == "disabled":
        raise LedgerError("تامین‌کننده مجاز یا فعال نیست.", 400, "PROVIDER_DISABLED")

    share = conn.execute(
        "SELECT * FROM employee_provider_shares WHERE employee_id = ? AND provider_id = ?",
        (employee_id, provider_id),
    ).fetchone()
    if not share or share["alias_status"] != "active" or not share["alias_id"]:
        raise LedgerError("شناسه مستعار فعال برای این تامین‌کننده وجود ندارد.", 403, "ALIAS_INACTIVE")

    available = share["allocated_toman"] - share["used_toman"] - share["reserved_toman"]
    if amount_toman > available:
        raise LedgerError("مانده سهم اعتبار در این تامین‌کننده کافی نیست.", 409, "INSUFFICIENT_CREDIT")

    fee_toman = (amount_toman * prov["fee_bps"]) // 10_000
    tx_id = f"TX-{uuid.uuid4().hex[:8].upper()}"
    now_iso = _now_iso()

    conn.execute(
        """
        UPDATE employee_provider_shares
        SET reserved_toman = reserved_toman + ?, updated_at = ?
        WHERE employee_id = ? AND provider_id = ?
        """,
        (amount_toman, now_iso, employee_id, provider_id),
    )
    new_available = available - amount_toman

    conn.execute(
        """
        INSERT INTO transactions (
            id, employee_id, provider_id, provider_alias_id, merchant_name,
            merchandise_group, amount_toman, fee_toman, installment_count, channel,
            state, provider_ticket, idempotency_key, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'RESERVED', ?, ?, ?, ?)
        """,
        (
            tx_id, employee_id, provider_id, share["alias_id"], merchant_name,
            merchandise_group, amount_toman, fee_toman, installment_count, channel,
            provider_ticket, idempotency_key, now_iso, now_iso,
        ),
    )
    _record_tx_event(
        conn, tx_id, "reserve_credit", "INITIATED", "RESERVED", actor,
        {"amount_toman": amount_toman, "fee_toman": fee_toman, "ticket": provider_ticket},
    )
    _record_ledger_entry(
        conn,
        employee_id=employee_id,
        provider_id=provider_id,
        tx_id=tx_id,
        action="RESERVE",
        amount_toman=amount_toman,
        available_after=new_available,
        idempotency_key=idempotency_key,
        actor=actor,
        note=f"رزرو پیش از تایید نهایی خرید در {merchant_name}",
    )

    return {
        "tx_id": tx_id,
        "state": "RESERVED",
        "provider_id": provider_id,
        "provider_alias_id": share["alias_id"],
        "provider_ticket": provider_ticket,
        "amount_toman": amount_toman,
        "fee_toman": fee_toman,
        "available_after_toman": new_available,
    }


def transition_authorize(
    conn: sqlite3.Connection,
    tx_id: str,
    actor: str,
    provider_ticket: str | None = None,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    tx = conn.execute("SELECT * FROM transactions WHERE id = ?", (tx_id,)).fetchone()
    if not tx:
        raise LedgerError("تراکنش یافت نشد.", 404, "TX_NOT_FOUND")
    assert_tx_transition(tx["state"], "AUTHORIZED")
    now_iso = _now_iso()
    conn.execute(
        """
        UPDATE transactions
        SET state = 'AUTHORIZED', provider_ticket = COALESCE(?, provider_ticket), updated_at = ?
        WHERE id = ?
        """,
        (provider_ticket, now_iso, tx_id),
    )
    _record_tx_event(conn, tx_id, "provider_authorize", tx["state"], "AUTHORIZED", actor, payload or {})
    return {"tx_id": tx_id, "state": "AUTHORIZED"}


def transition_verify_and_capture(
    conn: sqlite3.Connection,
    tx_id: str,
    actor: str,
    trace_id: str,
    idempotency_key: str,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Capture reserved credit into used balance and debt, and generate installments."""
    tx = conn.execute("SELECT * FROM transactions WHERE id = ?", (tx_id,)).fetchone()
    if not tx:
        raise LedgerError("تراکنش یافت نشد.", 404, "TX_NOT_FOUND")
    if tx["state"] == "RESERVED":
        assert_tx_transition("RESERVED", "AUTHORIZED")
        conn.execute("UPDATE transactions SET state = 'AUTHORIZED' WHERE id = ?", (tx_id,))
        _record_tx_event(conn, tx_id, "auto_authorize_callback", "RESERVED", "AUTHORIZED", actor, {})
        current = "AUTHORIZED"
    else:
        current = tx["state"]
    assert_tx_transition(current, "VERIFIED")

    now_iso = _now_iso()
    share = conn.execute(
        "SELECT * FROM employee_provider_shares WHERE employee_id = ? AND provider_id = ?",
        (tx["employee_id"], tx["provider_id"]),
    ).fetchone()
    if not share or share["reserved_toman"] < tx["amount_toman"]:
        raise LedgerError("ناسازگاری مقدار رزروشده با مبلغ تراکنش.", 409, "RESERVATION_MISMATCH")

    conn.execute(
        """
        UPDATE employee_provider_shares
        SET reserved_toman = reserved_toman - ?, used_toman = used_toman + ?, updated_at = ?
        WHERE employee_id = ? AND provider_id = ?
        """,
        (tx["amount_toman"], tx["amount_toman"], now_iso, tx["employee_id"], tx["provider_id"]),
    )
    conn.execute(
        "UPDATE employees SET debt_toman = debt_toman + ?, updated_at = ? WHERE id = ?",
        (tx["amount_toman"], now_iso, tx["employee_id"]),
    )
    conn.execute(
        """
        UPDATE transactions
        SET state = 'VERIFIED', provider_trace_id = ?, updated_at = ?
        WHERE id = ?
        """,
        (trace_id, now_iso, tx_id),
    )

    emp_pol = conn.execute(
        "SELECT p.settlement_mode FROM employees e JOIN policies p ON p.id = e.policy_id WHERE e.id = ?",
        (tx["employee_id"],),
    ).fetchone()
    settlement_mode = emp_pol["settlement_mode"] if emp_pol else "payroll_deduction"

    _generate_installments(
        conn, tx["employee_id"], tx["provider_id"], tx_id,
        tx["amount_toman"], tx["installment_count"], settlement_mode,
    )

    available_after = share["allocated_toman"] - (share["used_toman"] + tx["amount_toman"]) - (share["reserved_toman"] - tx["amount_toman"])
    _record_tx_event(conn, tx_id, "provider_verify", current, "VERIFIED", actor, payload or {"trace_id": trace_id})
    _record_ledger_entry(
        conn,
        employee_id=tx["employee_id"],
        provider_id=tx["provider_id"],
        tx_id=tx_id,
        action="CAPTURE",
        amount_toman=tx["amount_toman"],
        available_after=available_after,
        idempotency_key=idempotency_key,
        actor=actor,
        note=f"تایید نهایی خرید (verify) با کد رهگیری {trace_id}",
    )
    return {
        "tx_id": tx_id,
        "state": "VERIFIED",
        "trace_id": trace_id,
        "available_after_toman": available_after,
    }


def transition_deliver(
    conn: sqlite3.Connection,
    tx_id: str,
    invoice_no: str,
    actor: str,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    tx = conn.execute("SELECT * FROM transactions WHERE id = ?", (tx_id,)).fetchone()
    if not tx:
        raise LedgerError("تراکنش یافت نشد.", 404, "TX_NOT_FOUND")
    assert_tx_transition(tx["state"], "DELIVERED")
    now_iso = _now_iso()
    conn.execute(
        """
        UPDATE transactions
        SET state = 'DELIVERED', delivery_invoice_no = ?, delivered_at = ?, updated_at = ?
        WHERE id = ?
        """,
        (invoice_no, now_iso, now_iso, tx_id),
    )
    _record_tx_event(
        conn, tx_id, "provider_deliver", tx["state"], "DELIVERED", actor,
        {"invoice_no": invoice_no, **(payload or {})},
    )
    return {"tx_id": tx_id, "state": "DELIVERED", "delivery_invoice_no": invoice_no}


def transition_release_or_refund(
    conn: sqlite3.Connection,
    tx_id: str,
    target_state: str,
    actor: str,
    idempotency_key: str,
    reason: str,
) -> dict[str, Any]:
    """Release reserved credit or refund/reverse verified/delivered credit only via valid state transition."""
    if target_state not in {"RELEASED", "REVERSED", "REFUNDED"}:
        raise LedgerError("وضعیت بازگشت نامعتبر است.", 400, "INVALID_TARGET_STATE")
    tx = conn.execute("SELECT * FROM transactions WHERE id = ?", (tx_id,)).fetchone()
    if not tx:
        raise LedgerError("تراکنش یافت نشد.", 404, "TX_NOT_FOUND")
    assert_tx_transition(tx["state"], target_state)

    now_iso = _now_iso()
    share = conn.execute(
        "SELECT * FROM employee_provider_shares WHERE employee_id = ? AND provider_id = ?",
        (tx["employee_id"], tx["provider_id"]),
    ).fetchone()
    amt = tx["amount_toman"]

    if tx["state"] in {"RESERVED", "AUTHORIZED"}:
        conn.execute(
            """
            UPDATE employee_provider_shares
            SET reserved_toman = MAX(0, reserved_toman - ?), updated_at = ?
            WHERE employee_id = ? AND provider_id = ?
            """,
            (amt, now_iso, tx["employee_id"], tx["provider_id"]),
        )
        action = "RELEASE"
        available_after = share["allocated_toman"] - share["used_toman"] - max(0, share["reserved_toman"] - amt)
    else:
        conn.execute(
            """
            UPDATE employee_provider_shares
            SET used_toman = MAX(0, used_toman - ?), updated_at = ?
            WHERE employee_id = ? AND provider_id = ?
            """,
            (amt, now_iso, tx["employee_id"], tx["provider_id"]),
        )
        conn.execute(
            "UPDATE employees SET debt_toman = MAX(0, debt_toman - ?), updated_at = ? WHERE id = ?",
            (amt, now_iso, tx["employee_id"]),
        )
        conn.execute(
            "UPDATE installments SET status = 'paid', paid_at = ? WHERE tx_id = ? AND status = 'upcoming'",
            (now_iso, tx_id),
        )
        action = "REFUND" if target_state == "REFUNDED" else "REVERSE"
        available_after = share["allocated_toman"] - max(0, share["used_toman"] - amt) - share["reserved_toman"]

    conn.execute(
        "UPDATE transactions SET state = ?, updated_at = ? WHERE id = ?",
        (target_state, now_iso, tx_id),
    )
    _record_tx_event(
        conn, tx_id, f"provider_{target_state.lower()}", tx["state"], target_state, actor,
        {"reason": reason, "amount_toman": amt},
    )
    _record_ledger_entry(
        conn,
        employee_id=tx["employee_id"],
        provider_id=tx["provider_id"],
        tx_id=tx_id,
        action=action,
        amount_toman=amt,
        available_after=available_after,
        idempotency_key=idempotency_key,
        actor=actor,
        note=reason,
    )
    return {
        "tx_id": tx_id,
        "state": target_state,
        "available_after_toman": available_after,
    }


def update_employee_allocations(
    conn: sqlite3.Connection,
    employee_id: str,
    allocations: dict[str, int],
    actor: str,
    idempotency_key: str,
) -> dict[str, Any]:
    """Validate sum(shares) <= total_limit AND each share >= used + reserved."""
    emp = conn.execute("SELECT * FROM employees WHERE id = ?", (employee_id,)).fetchone()
    if not emp:
        raise LedgerError("کارمند یافت نشد.", 404, "EMPLOYEE_NOT_FOUND")

    existing_rows = conn.execute(
        "SELECT * FROM employee_provider_shares WHERE employee_id = ?",
        (employee_id,),
    ).fetchall()
    existing = {r["provider_id"]: r for r in existing_rows}

    total_after = 0
    for pid, row in existing.items():
        new_alloc = allocations.get(pid, row["allocated_toman"])
        if not isinstance(new_alloc, int) or new_alloc < 0:
            raise LedgerError(f"مبلغ سهمیه برای {pid} نامعتبر است.", 400, "INVALID_ALLOCATION")
        committed = row["used_toman"] + row["reserved_toman"]
        if new_alloc < committed:
            raise LedgerError(
                f"سهمیه {pid} نمی‌تواند کمتر از مجموع مصرف و رزرو ({committed:,} تومان) باشد.",
                409,
                "ALLOCATION_BELOW_COMMITTED",
            )
        total_after += new_alloc

    for pid in allocations:
        if pid not in existing:
            raise LedgerError(f"تامین‌کننده {pid} برای این کارمند تعریف نشده است.", 400, "UNKNOWN_PROVIDER")

    if total_after > emp["total_limit_toman"]:
        raise LedgerError(
            f"مجموع سهمیه‌ها ({total_after:,} تومان) از سقف کل مصوب ({emp['total_limit_toman']:,} تومان) بیشتر است.",
            409,
            "TOTAL_LIMIT_EXCEEDED",
        )

    now_iso = _now_iso()
    for pid, new_alloc in allocations.items():
        old_row = existing[pid]
        if new_alloc == old_row["allocated_toman"]:
            continue
        conn.execute(
            """
            UPDATE employee_provider_shares
            SET allocated_toman = ?, updated_at = ?
            WHERE employee_id = ? AND provider_id = ?
            """,
            (new_alloc, now_iso, employee_id, pid),
        )
        available_after = new_alloc - old_row["used_toman"] - old_row["reserved_toman"]
        delta = abs(new_alloc - old_row["allocated_toman"])
        _record_ledger_entry(
            conn,
            employee_id=employee_id,
            provider_id=pid,
            tx_id=None,
            action="REALLOCATE",
            amount_toman=delta,
            available_after=available_after,
            idempotency_key=f"{idempotency_key}:{pid}",
            actor=actor,
            note=f"اصلاح سهمیه از {old_row['allocated_toman']:,} به {new_alloc:,} تومان",
        )

    return {"employee_id": employee_id, "total_allocated_toman": total_after}
