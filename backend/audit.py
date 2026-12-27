"""Append-only SHA-256 hash-chained audit logging and chain integrity verification."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from typing import Any

from .security import canonical_json

GENESIS_HASH = "0" * 64


def _compute_entry_hash(
    prev_hash: str,
    created_at: str,
    actor_id: str,
    actor_role: str,
    action: str,
    target_type: str,
    target_id: str,
    outcome: str,
    level: str,
    ip_address: str,
    metadata_json: str,
) -> str:
    payload = "|".join([
        prev_hash,
        created_at,
        actor_id,
        actor_role,
        action,
        target_type,
        target_id,
        outcome,
        level,
        ip_address,
        metadata_json,
    ])
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def write_audit(
    conn: sqlite3.Connection,
    *,
    actor_id: str,
    actor_name: str,
    actor_role: str,
    action: str,
    target_type: str,
    target_id: str,
    outcome: str = "success",
    level: str = "info",
    ip_address: str = "127.0.0.1",
    request_id: str = "",
    metadata: dict[str, Any] | None = None,
) -> str:
    if level not in {"info", "warning", "security", "error"}:
        level = "info"
    created_at = datetime.now(timezone.utc).isoformat()
    meta_json = canonical_json(metadata or {})

    row = conn.execute(
        "SELECT entry_hash FROM audit_logs ORDER BY seq DESC LIMIT 1"
    ).fetchone()
    prev_hash = row["entry_hash"] if row else GENESIS_HASH

    entry_hash = _compute_entry_hash(
        prev_hash,
        created_at,
        actor_id,
        actor_role,
        action,
        target_type,
        target_id,
        outcome,
        level,
        ip_address,
        meta_json,
    )

    conn.execute(
        """
        INSERT INTO audit_logs (
            created_at, actor_id, actor_name, actor_role, action,
            target_type, target_id, outcome, level, ip_address,
            request_id, metadata_json, prev_hash, entry_hash
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            created_at, actor_id, actor_name, actor_role, action,
            target_type, target_id, outcome, level, ip_address,
            request_id, meta_json, prev_hash, entry_hash,
        ),
    )
    return entry_hash


def verify_audit_chain(conn: sqlite3.Connection) -> dict[str, Any]:
    """Recompute the entire SHA-256 hash chain and report integrity status."""
    rows = conn.execute(
        "SELECT * FROM audit_logs ORDER BY seq ASC"
    ).fetchall()
    prev_hash = GENESIS_HASH
    checked = 0
    for row in rows:
        expected = _compute_entry_hash(
            prev_hash,
            row["created_at"],
            row["actor_id"],
            row["actor_role"],
            row["action"],
            row["target_type"],
            row["target_id"],
            row["outcome"],
            row["level"],
            row["ip_address"],
            row["metadata_json"],
        )
        if row["prev_hash"] != prev_hash or row["entry_hash"] != expected:
            return {
                "valid": False,
                "checked_entries": checked,
                "broken_at_seq": row["seq"],
                "expected_hash": expected,
                "actual_hash": row["entry_hash"],
            }
        prev_hash = row["entry_hash"]
        checked += 1
    return {
        "valid": True,
        "checked_entries": checked,
        "head_hash": prev_hash,
    }
