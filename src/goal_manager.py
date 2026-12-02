"""Autonomous Goal Manager & Niche Momentum Ranker (v6.0 Pack 3 — X2)."""
from __future__ import annotations


def evaluate_empire_goals(metrics: list[dict]) -> dict:
    ranked = []
    for m in metrics:
        name = m.get("name", "unknown")
        subs = int(m.get("subs", 0))
        total_views = int(m.get("total_views", 0))
        latest_views = int(m.get("latest_views", 0))
        sub_pct = round(min(100.0, (subs / 1000.0) * 100.0), 2)
        view_target = 10_000_000 if name != "Roughly Smart" else 500_000
        view_pct = round(min(100.0, (total_views / view_target) * 100.0), 3)
        momentum_score = round((latest_views * 0.6) + (total_views * 0.05) + (subs * 15.0), 1)
        ranked.append({
            "channel": name,
            "subs": subs,
            "total_views": total_views,
            "latest_views": latest_views,
            "ypp_sub_progress_pct": sub_pct,
            "ypp_view_progress_pct": view_pct,
            "momentum_score": momentum_score,
        })

    ranked.sort(key=lambda x: x["momentum_score"], reverse=True)
    return {
        "top_momentum_niche": ranked[0]["channel"] if ranked else "N/A",
        "needs_acceleration": [r["channel"] for r in ranked[-2:] if r["momentum_score"] < 50],
        "niche_ranking": ranked,
    }
