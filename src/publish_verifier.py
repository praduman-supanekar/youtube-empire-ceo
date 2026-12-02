"""YouTube Publishing Verifier (v6.0 Pack 2 — Y4)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))


def verify_channel_publishing(metrics: list[dict], previous_titles: dict[str, str] | None = None) -> dict:
    previous_titles = previous_titles or {}
    results = []
    anomalies = []
    now = datetime.now(IST)

    for m in metrics:
        name = m.get("name", "unknown")
        optional = bool(m.get("optional", False))
        api_ok = bool(m.get("api_ok", False))
        privacy = str(m.get("privacy", "unknown")).lower()
        title = str(m.get("latest_title", "")).strip()
        hours_since = m.get("hours_since_upload")
        max_hours = float(m.get("max_hours", 26.0))

        issues = []
        if not api_ok:
            issues.append("api_unavailable")
        else:
            if privacy not in ("public", "unknown") and title:
                issues.append(f"not_public:{privacy}")
            if not title and not optional:
                issues.append("no_video_found")
            if hours_since is not None and float(hours_since) > max_hours and not optional:
                issues.append(f"overdue_{round(float(hours_since), 1)}h_gt_{max_hours}h")
            prev_t = previous_titles.get(name, "")
            if prev_t and title and prev_t == title and hours_since is not None and float(hours_since) < 12.0:
                issues.append("possible_duplicate_title")

        status = "VERIFIED" if not issues else ("WARN" if optional else "FAILED")
        entry = {
            "channel": name,
            "status": status,
            "privacy": privacy,
            "hours_since_upload": hours_since,
            "issues": issues,
        }
        results.append(entry)
        if status == "FAILED":
            anomalies.append(entry)

    return {
        "checked_at": now.isoformat(),
        "total_channels": len(results),
        "verified_count": sum(1 for r in results if r["status"] == "VERIFIED"),
        "failed_count": len(anomalies),
        "anomalies": anomalies,
        "channels": results,
    }
