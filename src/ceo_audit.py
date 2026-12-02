"""Master Empire CEO v5.0 (Stage 3) — Weekly/Monthly Self-Audit, Growth Forecast & CEO Performance Score.
Explicitly separates verified historical data from forecasts with uncertainty ranges."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.security_guard import get_feature_flags

ROOT = Path(__file__).resolve().parent.parent
AUDIT_PATH = ROOT / "data" / "ceo_audit.json"
JOURNAL_PATH = ROOT / "data" / "decision_journal.json"


def compute_ceo_performance_score(metrics: list[dict[str, Any]], history: dict[str, Any]) -> dict[str, Any]:
    flags = get_feature_flags()
    api_ok_count = sum(1 for m in metrics if m.get("api_ok", True))
    total_ch = max(1, len(metrics))
    data_health = round((api_ok_count / total_ch) * 40.0, 1)

    uploaded_count = sum(1 for m in metrics if m.get("uploaded_today"))
    ops_health = round((uploaded_count / total_ch) * 35.0, 1)

    governance_score = 25.0 if not flags.get("emergency_stop") else 15.0
    total_score = round(min(100.0, data_health + ops_health + governance_score), 1)
    grade = "A+" if total_score >= 90 else "A" if total_score >= 80 else "B" if total_score >= 70 else "C"

    # Simple 30-day growth forecast with explicit +/-30% uncertainty band
    snaps = history.get("snapshots") or []
    daily_view_gain = sum(int(m.get("views_delta") or 0) for m in metrics)
    if len(snaps) >= 2:
        first_v = sum(int(v.get("total_views") or 0) for v in (snaps[-min(7, len(snaps))].get("channels") or {}).values())
        last_v = sum(int(m.get("total_views") or 0) for m in metrics)
        days = max(1, min(7, len(snaps)) - 1)
        daily_view_gain = max(daily_view_gain, int((last_v - first_v) / days))

    cur_total = sum(int(m.get("total_views") or 0) for m in metrics)
    proj_30d_low = cur_total + int(max(0, daily_view_gain) * 30 * 0.7)
    proj_30d_high = cur_total + int(max(0, daily_view_gain) * 30 * 1.3)

    journal_entries = 0
    if JOURNAL_PATH.exists():
        try:
            journal_entries = len(json.loads(JOURNAL_PATH.read_text(encoding="utf-8")).get("entries") or [])
        except Exception:
            pass

    return {
        "schema_version": "5.0.0-stage3",
        "updated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "ceo_score": total_score,
        "grade": grade,
        "breakdown": {
            "data_health_40": data_health,
            "ops_delivery_35": ops_health,
            "governance_25": governance_score,
        },
        "journal_decisions_logged": journal_entries,
        "forecast_30d_views_estimate": {
            "current_verified_views": cur_total,
            "estimated_low": proj_30d_low,
            "estimated_high": proj_30d_high,
            "note": "Estimate only (+/-30% uncertainty band); not a guarantee.",
        },
    }


def save_ceo_audit(metrics: list[dict[str, Any]], history: dict[str, Any], dry_run: bool = False) -> dict[str, Any]:
    audit = compute_ceo_performance_score(metrics, history)
    if not dry_run:
        AUDIT_PATH.parent.mkdir(parents=True, exist_ok=True)
        AUDIT_PATH.write_text(json.dumps(audit, indent=2, ensure_ascii=False), encoding="utf-8")
    return audit
