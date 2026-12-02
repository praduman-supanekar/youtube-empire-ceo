"""Decision Simulation Engine & Independent Controlled Experiments (v6.0 Pack 3 — X3)."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

IST = timezone(timedelta(hours=5, minutes=30))
EXP_PATH = Path("data/controlled_experiments.json")


def simulate_action_scenarios(channel: str, current_avg_views: float, fatigue_risk: str, has_outlier: bool) -> dict:
    base = max(50.0, float(current_avg_views))
    scenarios = [
        {
            "action": "keep_current_cadence",
            "expected_uplift_pct": -10.0 if fatigue_risk == "HIGH" else 5.0,
            "risk_score": 0.6 if fatigue_risk == "HIGH" else 0.1,
            "cost_inr": 0,
        },
        {
            "action": "adopt_niche_outlier_topic",
            "expected_uplift_pct": 35.0 if has_outlier else 12.0,
            "risk_score": 0.2,
            "cost_inr": 0,
        },
        {
            "action": "rotate_hook_dna_and_layout",
            "expected_uplift_pct": 25.0 if fatigue_risk in ("MEDIUM", "HIGH") else 10.0,
            "risk_score": 0.25,
            "cost_inr": 0,
        },
    ]
    for sc in scenarios:
        sc["projected_views"] = round(base * (1.0 + sc["expected_uplift_pct"] / 100.0), 1)
        sc["utility_score"] = round(sc["expected_uplift_pct"] - (sc["risk_score"] * 20.0), 2)
    scenarios.sort(key=lambda x: x["utility_score"], reverse=True)
    return {"channel": channel, "best_action": scenarios[0]["action"], "scenarios": scenarios}


def design_controlled_experiment(
    exp_id: str,
    channel: str,
    hypothesis: str,
    control_arm: str,
    treatment_arm: str,
    min_samples_per_arm: int = 5,
    exp_path: Path = EXP_PATH,
    dry_run: bool = False,
) -> dict:
    exp = {
        "exp_id": exp_id,
        "channel": channel,
        "hypothesis": hypothesis,
        "control_arm": control_arm,
        "treatment_arm": treatment_arm,
        "min_samples_per_arm": int(min_samples_per_arm),
        "control_views": [],
        "treatment_views": [],
        "status": "RUNNING",
        "created_at": datetime.now(IST).isoformat(),
    }
    if not dry_run:
        data = json.loads(exp_path.read_text(encoding="utf-8")) if exp_path.exists() else {"experiments": []}
        data["experiments"].append(exp)
        exp_path.parent.mkdir(parents=True, exist_ok=True)
        exp_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return exp


def evaluate_controlled_experiment(control_views: list[float], treatment_views: list[float], min_samples: int = 5, min_uplift_pct: float = 15.0) -> dict:
    if len(control_views) < min_samples or len(treatment_views) < min_samples:
        return {
            "decision": "CONTINUE_COLLECTING",
            "control_n": len(control_views),
            "treatment_n": len(treatment_views),
            "uplift_pct": 0.0,
        }
    c_avg = max(1.0, sum(control_views) / len(control_views))
    t_avg = sum(treatment_views) / len(treatment_views)
    uplift = round(((t_avg - c_avg) / c_avg) * 100.0, 2)
    decision = "ADOPT_TREATMENT" if uplift >= min_uplift_pct else "KEEP_CONTROL"
    return {
        "decision": decision,
        "control_avg": round(c_avg, 1),
        "treatment_avg": round(t_avg, 1),
        "uplift_pct": uplift,
    }
