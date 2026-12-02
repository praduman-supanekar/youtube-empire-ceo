"""Master Empire CEO v5.0 — Autonomous Decision Engine, Confidence Scoring,
Versioned Decision Journal (data/decision_journal.json) & Idempotency Guard."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.security_guard import get_feature_flags, redact_secrets

ROOT = Path(__file__).resolve().parent.parent
JOURNAL_PATH = ROOT / "data" / "decision_journal.json"


def _load_journal() -> dict[str, Any]:
    if not JOURNAL_PATH.exists():
        return {"schema_version": "5.0.0", "entries": [], "idempotency_keys": []}
    try:
        return json.loads(JOURNAL_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {"schema_version": "5.0.0", "entries": [], "idempotency_keys": []}


def _save_journal(data: dict[str, Any]) -> None:
    JOURNAL_PATH.parent.mkdir(parents=True, exist_ok=True)
    data["entries"] = (data.get("entries") or [])[-120:]
    data["idempotency_keys"] = (data.get("idempotency_keys") or [])[-300:]
    JOURNAL_PATH.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def has_executed(idempotency_key: str) -> bool:
    data = _load_journal()
    return idempotency_key in (data.get("idempotency_keys") or [])


def compute_confidence(has_api_data: bool, sync_lag: bool, sample_videos: int) -> tuple[float, str]:
    """Return (0.0-1.0 confidence score, human explanation) — never claim false certainty."""
    if not has_api_data:
        return 0.15, "API data unavailable — deferring strategy changes"
    score = 0.55
    reasons = []
    if sample_videos >= 10:
        score += 0.25
        reasons.append(f"{sample_videos} videos baseline")
    elif sample_videos >= 3:
        score += 0.12
        reasons.append(f"small baseline ({sample_videos} videos)")
    else:
        score -= 0.15
        reasons.append("very small sample (<3 videos)")
    if sync_lag:
        score -= 0.25
        reasons.append("YouTube Analytics sync lag detected")
    else:
        score += 0.10
    score = round(max(0.10, min(0.95, score)), 2)
    return score, ", ".join(reasons) or "standard API freshness"


def record_decision(
    *,
    channel: str,
    trigger: str,
    problem: str,
    chosen_action: str,
    permission_level: str,
    confidence: float,
    reason: str,
    result: str,
    idempotency_key: str | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    entry = {
        "decision_id": f"dec_{uuid.uuid4().hex[:10]}",
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "channel": channel,
        "trigger": trigger,
        "problem": redact_secrets(problem),
        "chosen_action": chosen_action,
        "permission_level": permission_level,
        "confidence": confidence,
        "reason": redact_secrets(reason),
        "result": redact_secrets(result),
        "dry_run": dry_run,
    }
    if dry_run or not get_feature_flags().get("decision_journal_enabled", True):
        return entry
    data = _load_journal()
    data.setdefault("entries", []).append(entry)
    if idempotency_key:
        data.setdefault("idempotency_keys", []).append(idempotency_key)
    _save_journal(data)
    return entry
