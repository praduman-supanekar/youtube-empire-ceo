"""Revenue Intelligence & YPP Readiness Forecaster (v6.0 Pack 3 — X18)."""
from __future__ import annotations

# Illustrative USA benchmark RPM ranges (USD per 1,000 views) — NOT actual YouTube Analytics figures
EST_RPM_USD = {
    "daily_shorts": (0.04, 0.12),
    "biweekly_longform": (3.00, 8.00),
    "on_demand": (0.05, 0.15),
}


def estimate_revenue_readiness(metrics: list[dict]) -> dict:
    channels = []
    for m in metrics:
        name = m.get("name", "unknown")
        subs = int(m.get("subs", 0))
        total_views = int(m.get("total_views", 0))
        cadence = "biweekly_longform" if name == "Roughly Smart" else ("on_demand" if name == "BloxTwist" else "daily_shorts")
        rpm_lo, rpm_hi = EST_RPM_USD[cadence]
        ypp_unlocked = subs >= 1000
        est_monthly_low = round((total_views / 1000.0) * rpm_lo, 2) if ypp_unlocked else 0.0
        est_monthly_high = round((total_views / 1000.0) * rpm_hi, 2) if ypp_unlocked else 0.0
        channels.append({
            "channel": name,
            "format": cadence,
            "ypp_unlocked": ypp_unlocked,
            "subs_remaining_for_ypp": max(0, 1000 - subs),
            "illustrative_rpm_usd_range": [rpm_lo, rpm_hi],
            "estimated_current_usd_range": [est_monthly_low, est_monthly_high],
        })

    highest_rpm_channel = "Roughly Smart"
    return {
        "note": "Illustrative USA benchmark RPM ranges only — actual RPM requires YouTube Analytics API v2 after YPP unlock.",
        "highest_rpm_format_channel": highest_rpm_channel,
        "ypp_unlocked_count": sum(1 for c in channels if c["ypp_unlocked"]),
        "channels": channels,
    }
