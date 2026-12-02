"""Master Empire CEO v6.0 (Pack 1) — Action-Bound Approval Intelligence (X22).
Binds every owner approval to: authenticated owner_id + exact payload SHA-256 hash + one-time nonce + expiry."""

from __future__ import annotations

import hashlib
import json
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
APPROVALS_PATH = ROOT / "data" / "pending_approvals.json"


def payload_hash(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def create_approval_request(
    *,
    owner_chat_id: str,
    action: str,
    target_repo: str,
    payload: dict[str, Any],
    risk: str,
    rollback_plan: str,
    expiry_hours: int = 24,
) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    return {
        "approval_id": f"apr_{secrets.token_hex(6)}",
        "nonce": secrets.token_hex(12),
        "owner_chat_id": str(owner_chat_id),
        "action": action,
        "target_repo": target_repo,
        "payload_hash": payload_hash(payload),
        "risk": risk,
        "rollback_plan": rollback_plan,
        "created_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "expires_utc": (now + timedelta(hours=expiry_hours)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "status": "PENDING",
        "used": False,
    }


def verify_and_consume_approval(
    approval_record: dict[str, Any],
    *,
    actor_chat_id: str,
    nonce: str,
    payload: dict[str, Any],
    now_utc: datetime | None = None,
) -> tuple[bool, str]:
    now = now_utc or datetime.now(timezone.utc)
    if str(approval_record.get("owner_chat_id")) != str(actor_chat_id):
        return False, "Unauthorized actor (owner mismatch)"
    if approval_record.get("used"):
        return False, "Approval replay rejected (already consumed)"
    if approval_record.get("nonce") != nonce:
        return False, "Invalid approval nonce"
    exp = datetime.strptime(approval_record["expires_utc"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    if now > exp:
        return False, "Approval expired (silence is never approval)"
    if approval_record.get("payload_hash") != payload_hash(payload):
        return False, "Payload modified after approval request (hash mismatch)"
    approval_record["used"] = True
    approval_record["status"] = "APPROVED_CONSUMED"
    return True, "Approval verified and bound to exact payload"
