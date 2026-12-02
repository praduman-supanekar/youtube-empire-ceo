"""Master Empire CEO v6.0 (Pack 1) — Zero-Trust Autonomy Governor & Security Incident Logger (X19/X20/X23).
Fails CLOSED (read-only) if policy is unreadable or emergency_stop is ON; blocks all privilege escalation."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.audit_trail import append_audit_event
from src.security_guard import get_feature_flags, get_policy, is_emergency_stopped, redact_secrets

ROOT = Path(__file__).resolve().parent.parent
INCIDENTS_PATH = ROOT / "data" / "security_incidents.json"


def log_security_incident(
    *,
    severity: str,
    category: str,
    detail: str,
    affected_target: str = "empire",
    dry_run: bool = False,
) -> dict[str, Any]:
    inc = {
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "severity": severity,  # SEV-1 .. SEV-4
        "category": category,
        "target": affected_target,
        "detail": redact_secrets(detail)[:300],
    }
    if not dry_run:
        data: dict[str, Any] = {"schema_version": "6.0.0-pack1", "incidents": []}
        if INCIDENTS_PATH.exists():
            try:
                data = json.loads(INCIDENTS_PATH.read_text(encoding="utf-8"))
            except Exception:
                pass
        data.setdefault("incidents", []).append(inc)
        data["incidents"] = data["incidents"][-100:]
        INCIDENTS_PATH.parent.mkdir(parents=True, exist_ok=True)
        INCIDENTS_PATH.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return inc


def authorize_autonomous_action(
    *,
    actor: str,
    action: str,
    target: str,
    estimated_cost_inr: float = 0.0,
    dry_run: bool = False,
) -> tuple[bool, str]:
    """Fail-closed zero-trust gate checked before EVERY mutating action across all 8 repos."""
    if estimated_cost_inr > 0:
        log_security_incident(severity="SEV-2", category="budget_violation", detail=f"Blocked paid action {action}", affected_target=target, dry_run=dry_run)
        return False, "BLOCKED: Paid action prohibited under ₹0 policy without explicit owner approval"

    if is_emergency_stopped():
        append_audit_event(actor=actor, action=action, target=target, permission_level="BLOCKED", result="Blocked by Emergency STOP", dry_run=dry_run)
        return False, "BLOCKED: Emergency STOP is active across all repositories"

    policy = get_policy()
    perms = policy.get("permission_levels")
    if not isinstance(perms, dict) or not perms:
        return False, "FAIL-CLOSED: Policy missing or corrupt — switching to read-only mode"

    if action in (perms.get("LEVEL_1_AUTONOMOUS") or []):
        return True, "PERMITTED (LEVEL_1_AUTONOMOUS)"
    if action in (perms.get("LEVEL_2_CONTROLLED") or []):
        return True, "PERMITTED (LEVEL_2_CONTROLLED)"

    log_security_incident(severity="SEV-3", category="unauthorized_elevation", detail=f"Blocked {action} by {actor}", affected_target=target, dry_run=dry_run)
    return False, f"BLOCKED: Action '{action}' requires LEVEL_3/LEVEL_4 explicit owner approval"
