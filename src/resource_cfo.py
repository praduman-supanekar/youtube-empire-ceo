"""Zero-Cost Resource CFO & Quota Forecaster (v6.0 Pack 2 — X15/X16)."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

IST = timezone(timedelta(hours=5, minutes=30))
CFO_PATH = Path("data/resource_cfo.json")

FREE_QUOTAS = {
    "github_actions_min_monthly": {"limit": 2000.0, "period": "monthly", "unit": "min"},
    "youtube_api_units_daily": {"limit": 10000.0, "period": "daily", "unit": "units"},
    "cloudflare_workers_req_daily": {"limit": 100000.0, "period": "daily", "unit": "req"},
    "cloudflare_neurons_daily": {"limit": 10000.0, "period": "daily", "unit": "neurons"},
    "groq_requests_daily": {"limit": 1000.0, "period": "daily", "unit": "req"},
}


def forecast_zero_cost_quotas(
    daily_usage: dict[str, float] | None = None,
    day_of_month: int | None = None,
    cfo_path: Path = CFO_PATH,
    dry_run: bool = False,
) -> dict:
    now = datetime.now(IST)
    dom = max(1, min(31, int(day_of_month or now.day)))
    # Conservative realistic baseline for 8-channel ₹0 empire
    usage = {
        "github_actions_min_monthly": 36.0 * dom,  # ~36 min/day across 8 bots + CEO
        "youtube_api_units_daily": 1650.0,         # ~200 units/channel * 8 + CEO read
        "cloudflare_workers_req_daily": 250.0,     # Telegram commands + dashboard
        "cloudflare_neurons_daily": 2400.0,        # DoggoLogic=0, MidnightPOV=fallback
        "groq_requests_daily": 45.0,               # Scripts + CEO Marathi brief + Whisper
    }
    if daily_usage:
        usage.update({k: float(v) for k, v in daily_usage.items() if k in FREE_QUOTAS})

    items = {}
    alerts = []
    throttles = []

    for key, spec in FREE_QUOTAS.items():
        used = float(usage.get(key, 0.0))
        limit = spec["limit"]
        pct = round((used / limit) * 100.0, 1) if limit > 0 else 0.0
        if spec["period"] == "monthly":
            daily_rate = used / dom
            projected_30d = round(daily_rate * 30.0, 1)
            projected_pct = round((projected_30d / limit) * 100.0, 1)
        else:
            daily_rate = used
            projected_30d = round(used, 1)
            projected_pct = pct

        risk = "LOW"
        if projected_pct >= 90.0:
            risk = "CRITICAL"
            alerts.append(f"{key}: projected {projected_pct}% of ₹0 free tier")
            throttles.append(f"Throttle {key}: reduce polling/run frequency immediately")
        elif projected_pct >= 75.0:
            risk = "WARNING"
            alerts.append(f"{key}: projected {projected_pct}% of ₹0 free tier")
            throttles.append(f"Monitor {key}: keep cadence staggered")

        items[key] = {
            "used": round(used, 1),
            "limit": limit,
            "unit": spec["unit"],
            "period": spec["period"],
            "utilization_pct": pct,
            "projected_pct": projected_pct,
            "risk": risk,
        }

    report = {
        "updated_at": now.isoformat(),
        "budget_inr": 0,
        "strict_zero_cost": True,
        "overall_risk": "CRITICAL" if any(v["risk"] == "CRITICAL" for v in items.values()) else (
            "WARNING" if any(v["risk"] == "WARNING" for v in items.values()) else "LOW"
        ),
        "quotas": items,
        "alerts": alerts,
        "throttle_recommendations": throttles,
    }
    if not dry_run:
        cfo_path.parent.mkdir(parents=True, exist_ok=True)
        cfo_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
