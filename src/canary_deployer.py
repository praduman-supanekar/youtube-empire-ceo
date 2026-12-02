"""Canary Deployment Controller (v6.0 Pack 2 — X12)."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

IST = timezone(timedelta(hours=5, minutes=30))
CANARY_PATH = Path("data/canary_state.json")


def load_canary_state(path: Path = CANARY_PATH) -> dict:
    if not path.exists():
        return {"active_rollout": None, "history": []}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {"active_rollout": None, "history": []}


def save_canary_state(state: dict, path: Path = CANARY_PATH, dry_run: bool = False) -> None:
    if dry_run:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2), encoding="utf-8")


def start_canary_rollout(
    change_id: str,
    canary_channel: str = "FlickMind",
    fleet_channels: list[str] | None = None,
    path: Path = CANARY_PATH,
    dry_run: bool = False,
) -> dict:
    state = load_canary_state(path)
    rollout = {
        "change_id": change_id,
        "canary_channel": canary_channel,
        "fleet_channels": fleet_channels or [],
        "status": "CANARY_MONITORING",
        "started_at": datetime.now(IST).isoformat(),
        "evaluated_at": None,
        "reason": "",
    }
    state["active_rollout"] = rollout
    save_canary_state(state, path=path, dry_run=dry_run)
    return rollout


def evaluate_canary(
    canary_failed_runs: int,
    security_incidents_sev12: int,
    publish_ok: bool,
    path: Path = CANARY_PATH,
    dry_run: bool = False,
) -> dict:
    state = load_canary_state(path)
    active = state.get("active_rollout")
    if not active:
        return {"status": "IDLE", "promote_fleet": False, "reason": "No active canary rollout"}

    now = datetime.now(IST).isoformat()
    active["evaluated_at"] = now
    if canary_failed_runs > 0 or security_incidents_sev12 > 0 or not publish_ok:
        active["status"] = "BLOCKED_CANARY_FAILED"
        active["reason"] = (
            f"failed_runs={canary_failed_runs}, sev12_incidents={security_incidents_sev12}, publish_ok={publish_ok}"
        )
        state.setdefault("history", []).append(active)
        state["history"] = state["history"][-30:]
        state["active_rollout"] = None
        save_canary_state(state, path=path, dry_run=dry_run)
        return {"status": "BLOCKED_CANARY_FAILED", "promote_fleet": False, "reason": active["reason"], "change_id": active["change_id"]}

    active["status"] = "PROMOTED_TO_FLEET"
    active["reason"] = "Canary passed all health, publish, and security gates"
    state.setdefault("history", []).append(active)
    state["history"] = state["history"][-30:]
    state["active_rollout"] = None
    save_canary_state(state, path=path, dry_run=dry_run)
    return {"status": "PROMOTED_TO_FLEET", "promote_fleet": True, "reason": active["reason"], "change_id": active["change_id"]}
