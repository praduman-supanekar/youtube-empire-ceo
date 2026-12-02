"""AI Board of Directors Consensus Engine (v6.0 Pack 3 — X1)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))


def convene_ai_board(
    goals: dict,
    radar: dict,
    fatigue: dict,
    cfo: dict,
    health: dict,
    security_leaks: int = 0,
) -> dict:
    votes = []

    # Seat 1: Risk & Security Officer (Veto Power)
    sec_ok = security_leaks == 0
    votes.append({
        "seat": "Chief_Security_Officer",
        "vote": "APPROVE_GROWTH" if sec_ok else "VETO_LOCKDOWN",
        "reason": "Zero secret leaks & audit chain intact" if sec_ok else f"VETO: {security_leaks} secret leaks detected",
    })

    # Seat 2: Zero-Cost CFO
    cfo_risk = cfo.get("overall_risk", "LOW")
    votes.append({
        "seat": "Zero_Cost_CFO",
        "vote": "APPROVE_GROWTH" if cfo_risk == "LOW" else "THROTTLE_SAFE",
        "reason": f"₹0 strict budget — quota risk is {cfo_risk}",
    })

    # Seat 3: Growth Director (Opportunity Radar)
    hot = radar.get("hottest_breakouts", [])
    votes.append({
        "seat": "Growth_Director",
        "vote": "SCALE_TOP_NICHE",
        "reason": f"Top momentum: {goals.get('top_momentum_niche', 'N/A')} | Breakouts found: {len(hot)}",
    })

    # Seat 4: Audience Psychologist
    high_fat = int(fatigue.get("high_risk_count", 0))
    votes.append({
        "seat": "Audience_Psychologist",
        "vote": "ROTATE_CREATIVE" if high_fat > 0 else "KEEP_WINNING_DNA",
        "reason": f"High-fatigue channels: {high_fat}",
    })

    # Seat 5: Operations Chief
    h_score = int(health.get("health_score", 100))
    votes.append({
        "seat": "Operations_Chief",
        "vote": "APPROVE_GROWTH" if h_score >= 80 else "STABILIZE_FIRST",
        "reason": f"System Health Score {h_score}/100 ({health.get('status', 'HEALTHY')})",
    })

    if not sec_ok:
        resolution = "LOCKDOWN_SECURITY_FIRST"
    elif cfo_risk == "CRITICAL" or h_score < 60:
        resolution = "STABILIZE_AND_THROTTLE"
    elif high_fat > 0:
        resolution = "ROTATE_FATIGUED_CHANNELS_AND_SCALE_WINNERS"
    else:
        resolution = "SCALE_WINNING_NICHES_AT_ZERO_COST"

    return {
        "convened_at": datetime.now(IST).isoformat(),
        "resolution": resolution,
        "seats_count": len(votes),
        "votes": votes,
    }
