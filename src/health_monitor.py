"""Structured JSONL Logging & Composite Empire Health Monitor (v6.0 Pack 2 — Y11)."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

IST = timezone(timedelta(hours=5, minutes=30))
LOG_PATH = Path("data/system_logs.jsonl")


def log_structured(
    component: str,
    event: str,
    level: str = "INFO",
    details: dict | None = None,
    log_path: Path = LOG_PATH,
    dry_run: bool = False,
) -> dict:
    entry = {
        "ts": datetime.now(IST).isoformat(),
        "level": level.upper(),
        "component": component,
        "event": event,
        "details": details or {},
    }
    if not dry_run:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


def compute_system_health(
    publish_report: dict,
    cfo_report: dict,
    drift_report: dict,
    queue_stats: dict,
    backup_verified: bool,
    security_leaks: int = 0,
    audit_chain_ok: bool = True,
) -> dict:
    score = 100
    deductions = []

    pub_fails = int(publish_report.get("failed_count", 0))
    if pub_fails > 0:
        pen = min(30, pub_fails * 10)
        score -= pen
        deductions.append(f"publish_anomalies(-{pen})")

    cfo_risk = cfo_report.get("overall_risk", "LOW")
    if cfo_risk == "CRITICAL":
        score -= 20
        deductions.append("cfo_quota_critical(-20)")
    elif cfo_risk == "WARNING":
        score -= 10
        deductions.append("cfo_quota_warning(-10)")

    drift_findings = int(drift_report.get("findings_count", 0))
    if drift_findings > 0:
        pen = min(15, drift_findings * 5)
        score -= pen
        deductions.append(f"repo_drift(-{pen})")

    dlq_count = int(queue_stats.get("dead_letter", 0))
    if dlq_count > 0:
        pen = min(15, dlq_count * 5)
        score -= pen
        deductions.append(f"dead_letter_queue(-{pen})")

    if not backup_verified:
        score -= 10
        deductions.append("backup_unverified(-10)")

    if security_leaks > 0:
        score -= 30
        deductions.append("secret_leak(-30)")

    if not audit_chain_ok:
        score -= 20
        deductions.append("audit_chain_broken(-20)")

    score = max(0, score)
    status = "HEALTHY" if score >= 85 else ("DEGRADED" if score >= 60 else "CRITICAL")
    return {
        "checked_at": datetime.now(IST).isoformat(),
        "health_score": score,
        "status": status,
        "deductions": deductions,
    }
