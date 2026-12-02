"""Video Autopsy Engine (v6.0 Pack 3 — X9)."""
from __future__ import annotations


def run_video_autopsy(metrics: list[dict]) -> dict:
    valid_views = [int(m.get("latest_views", 0)) for m in metrics if m.get("api_ok") and int(m.get("latest_views", 0)) > 0]
    empire_avg = (sum(valid_views) / len(valid_views)) if valid_views else 100.0
    autopsies = []

    for m in metrics:
        name = m.get("name", "unknown")
        views = int(m.get("latest_views", 0))
        privacy = str(m.get("privacy", "public")).lower()
        title = str(m.get("latest_title", "")).strip()

        if views >= empire_avg * 1.8 and views > 50:
            autopsies.append({
                "channel": name,
                "verdict": "BREAKOUT_WINNER",
                "views": views,
                "diagnosis": f"Outperformed empire average ({round(empire_avg, 1)}) — replicate hook & pacing DNA",
                "title": title,
            })
        elif m.get("api_ok") and views < max(30, empire_avg * 0.4) and not m.get("optional"):
            causes = []
            if privacy != "public":
                causes.append(f"video_privacy={privacy}")
            if len(title.split()) > 13:
                causes.append("title_too_long")
            if not causes:
                causes.append("weak_3s_hook_or_low_topic_demand")
            autopsies.append({
                "channel": name,
                "verdict": "UNDERPERFORMER",
                "views": views,
                "diagnosis": ", ".join(causes),
                "fix": "Apply high-outlier topic from Opportunity Radar + punchier 3s opening",
                "title": title,
            })

    return {
        "empire_avg_latest_views": round(empire_avg, 1),
        "winners_count": sum(1 for a in autopsies if a["verdict"] == "BREAKOUT_WINNER"),
        "underperformers_count": sum(1 for a in autopsies if a["verdict"] == "UNDERPERFORMER"),
        "autopsies": autopsies,
    }
