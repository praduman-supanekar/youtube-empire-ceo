"""Master Empire CEO v5.0 (Stage 3) — Controlled Cohort Experiment Manager (Blueprint Sections 18 & 33).
Tracks sequential/cohort experiments with explicit minimum sample sizes — never declares winners on tiny samples."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
EXP_PATH = ROOT / "data" / "experiments.json"


def load_experiments() -> dict[str, Any]:
    if not EXP_PATH.exists():
        return {"schema_version": "5.0.0-stage3", "experiments": []}
    try:
        return json.loads(EXP_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {"schema_version": "5.0.0-stage3", "experiments": []}


def create_experiment(
    *,
    channel: str,
    hypothesis: str,
    change_tested: str,
    baseline_avg_views: float,
    min_samples: int = 5,
    dry_run: bool = False,
) -> dict[str, Any]:
    exp = {
        "experiment_id": f"exp_{uuid.uuid4().hex[:8]}",
        "created_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "channel": channel,
        "hypothesis": hypothesis,
        "change_tested": change_tested,
        "baseline_avg_views": round(float(baseline_avg_views), 1),
        "min_samples": max(3, int(min_samples)),
        "samples": [],
        "status": "RUNNING",
        "decision": "PENDING",
    }
    if not dry_run:
        data = load_experiments()
        data.setdefault("experiments", []).append(exp)
        data["experiments"] = data["experiments"][-40:]
        EXP_PATH.parent.mkdir(parents=True, exist_ok=True)
        EXP_PATH.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return exp


def evaluate_experiment(exp: dict[str, Any]) -> dict[str, Any]:
    samples = [float(x) for x in (exp.get("samples") or [])]
    min_s = int(exp.get("min_samples") or 5)
    base = max(1.0, float(exp.get("baseline_avg_views") or 1.0))
    if len(samples) < min_s:
        return {
            "status": "RUNNING",
            "decision": "PENDING",
            "reason": f"Need {min_s - len(samples)} more samples before deciding (have {len(samples)}/{min_s}).",
        }
    avg = sum(samples) / len(samples)
    lift = round((avg - base) / base * 100.0, 1)
    if lift >= 20.0:
        decision = "KEEP"
    elif lift <= -20.0:
        decision = "REJECT"
    else:
        decision = "REVISE"
    return {
        "status": "COMPLETED",
        "decision": decision,
        "test_avg_views": round(avg, 1),
        "lift_pct": lift,
        "reason": f"Test avg {avg:.1f} vs baseline {base:.1f} ({lift:+.1f}% over {len(samples)} videos).",
    }
