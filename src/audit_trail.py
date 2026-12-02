"""Master Empire CEO v6.0 (Pack 1) — Tamper-Evident Hash-Chained Audit Trail (data/audit_trail.jsonl)."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.security_guard import redact_secrets

ROOT = Path(__file__).resolve().parent.parent
TRAIL_PATH = ROOT / "data" / "audit_trail.jsonl"
GENESIS_HASH = "0" * 64


def _compute_hash(record_without_hash: dict[str, Any]) -> str:
    canonical = json.dumps(record_without_hash, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _last_hash() -> str:
    if not TRAIL_PATH.exists():
        return GENESIS_HASH
    lines = [ln.strip() for ln in TRAIL_PATH.read_text(encoding="utf-8").splitlines() if ln.strip()]
    if not lines:
        return GENESIS_HASH
    try:
        return str(json.loads(lines[-1]).get("entry_hash") or GENESIS_HASH)
    except Exception:
        return GENESIS_HASH


def append_audit_event(
    *,
    actor: str,
    action: str,
    target: str,
    permission_level: str,
    result: str,
    approval_id: str | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    rec = {
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "actor": actor,
        "action": action,
        "target": target,
        "permission_level": permission_level,
        "approval_id": approval_id or "autonomous_policy",
        "result": redact_secrets(result)[:240],
        "prev_hash": _last_hash(),
    }
    rec["entry_hash"] = _compute_hash(rec)
    if not dry_run:
        TRAIL_PATH.parent.mkdir(parents=True, exist_ok=True)
        with TRAIL_PATH.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def verify_chain_integrity(path: Path | None = None) -> tuple[bool, str]:
    p = path or TRAIL_PATH
    if not p.exists():
        return True, "Empty trail (valid)"
    prev = GENESIS_HASH
    count = 0
    for idx, raw in enumerate(p.read_text(encoding="utf-8").splitlines(), start=1):
        if not raw.strip():
            continue
        try:
            obj = json.loads(raw)
        except Exception:
            return False, f"Corrupt JSON at line {idx}"
        stored_hash = obj.pop("entry_hash", None)
        if obj.get("prev_hash") != prev:
            return False, f"Broken prev_hash link at line {idx}"
        calc = _compute_hash(obj)
        if stored_hash != calc:
            return False, f"Tampered hash mismatch at line {idx}"
        prev = stored_hash
        count += 1
    return True, f"Verified {count} hash-chained audit entries"
