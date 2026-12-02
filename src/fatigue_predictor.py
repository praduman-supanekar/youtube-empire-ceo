"""Audience Fatigue Predictor (v6.0 Pack 3 — X7)."""
from __future__ import annotations


def predict_audience_fatigue(metrics: list[dict], history: dict | None = None) -> dict:
    snaps = (history or {}).get("snapshots", [])
    alerts = []
    per_channel = {}

    for m in metrics:
        name = m.get("name", "unknown")
        recent_deltas = []
        prev_v = None
        for s in snaps[-5:]:
            ch_s = s.get("channels", {}).get(name)
            if ch_s and "total_views" in ch_s:
                cur_v = int(ch_s["total_views"])
                if prev_v is not None:
                    recent_deltas.append(cur_v - prev_v)
                prev_v = cur_v

        decay_streak = 0
        for i in range(1, len(recent_deltas)):
            if recent_deltas[i] < recent_deltas[i - 1]:
                decay_streak += 1
            else:
                decay_streak = 0

        risk = "HIGH" if decay_streak >= 2 else ("MEDIUM" if decay_streak == 1 else "LOW")
        action = "Rotate hook archetype & visual layout immediately" if risk == "HIGH" else (
            "Test fresh sub-topic angle next upload" if risk == "MEDIUM" else "Keep current winning format"
        )
        per_channel[name] = {"fatigue_risk": risk, "decay_streak": decay_streak, "recommended_action": action}
        if risk == "HIGH":
            alerts.append(f"{name}: audience fatigue risk HIGH ({decay_streak} consecutive drops)")

    return {"high_risk_count": len(alerts), "alerts": alerts, "channels": per_channel}
