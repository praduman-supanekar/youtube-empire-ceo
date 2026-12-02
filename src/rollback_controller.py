"""Automatic Rollback Controller (v6.0 Pack 2 — X13)."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from src.audit_trail import append_audit_event

IST = timezone(timedelta(hours=5, minutes=30))
ROLLBACK_PATH = Path("data/rollback_history.json")
FLAGS_PATH = Path("config/feature_flags.json")


def evaluate_and_rollback(
    failed_channels_count: int,
    sev1_incidents: int,
    canary_blocked: bool = False,
    flags_path: Path = FLAGS_PATH,
    rollback_path: Path = ROLLBACK_PATH,
    dry_run: bool = False,
) -> dict:
    reasons = []
    if sev1_incidents > 0:
        reasons.append(f"sev1_incidents={sev1_incidents}")
    if failed_channels_count >= 3:
        reasons.append(f"fleet_failure_spike={failed_channels_count}")
    if canary_blocked:
        reasons.append("canary_failed")

    if not reasons:
        return {"triggered": False, "action": "NONE", "reasons": []}

    now = datetime.now(IST).isoformat()
    disabled_flags = []
    if flags_path.exists():
        flags = json.loads(flags_path.read_text(encoding="utf-8"))
        for k in ("auto_directives_enabled", "self_coding_pr_enabled"):
            if flags.get(k):
                flags[k] = False
                disabled_flags.append(k)
        if not dry_run and disabled_flags:
            flags_path.write_text(json.dumps(flags, indent=2), encoding="utf-8")

    event = {
        "timestamp_ist": now,
        "triggered": True,
        "action": "AUTO_ROLLBACK_SAFE_MODE",
        "reasons": reasons,
        "disabled_flags": disabled_flags,
        "dry_run": dry_run,
    }
    if not dry_run:
        hist = []
        if rollback_path.exists():
            try:
                hist = json.loads(rollback_path.read_text(encoding="utf-8")).get("events", [])
            except Exception:
                hist = []
        hist.append(event)
        rollback_path.parent.mkdir(parents=True, exist_ok=True)
        rollback_path.write_text(json.dumps({"events": hist[-50:]}, indent=2), encoding="utf-8")

    append_audit_event(
        actor="rollback_controller",
        action="auto_rollback",
        target="feature_flags",
        permission_level="LEVEL_1_AUTONOMOUS",
        result="; ".join(reasons),
        dry_run=dry_run,
    )
    return event
