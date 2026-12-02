"""Cross-Repo Drift Self-Audit (v6.0 Pack 2 — X10)."""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from src.analytics_map import load_capability_map, MAP_PATH

IST = timezone(timedelta(hours=5, minutes=30))


def _parse_hhmm(val: str) -> int | None:
    if ":" not in val or " " in val:
        return None
    parts = val.split(":")
    try:
        return int(parts[0]) * 60 + int(parts[1])
    except Exception:
        return None


def run_repo_drift_audit(map_path: Path = MAP_PATH, check_env_pats: bool = True) -> dict:
    cmap = load_capability_map(map_path)
    channels = cmap.get("channels", [])
    findings = []

    # 1. Schedule collision check (<20 min apart for daily shorts)
    daily_times = []
    for ch in channels:
        mins = _parse_hhmm(str(ch.get("schedule_ist", "")))
        if mins is not None:
            daily_times.append((mins, ch["name"], ch["schedule_ist"]))
    daily_times.sort()
    for i in range(1, len(daily_times)):
        gap = daily_times[i][0] - daily_times[i - 1][0]
        if gap < 20:
            findings.append({
                "severity": "HIGH",
                "type": "schedule_collision",
                "detail": f"{daily_times[i-1][1]} ({daily_times[i-1][2]}) & {daily_times[i][1]} ({daily_times[i][2]}) only {gap}m apart",
            })

    # 2. Voice uniqueness check across daily narrated shorts
    voices: dict[str, list[str]] = {}
    for ch in channels:
        v = ch.get("voice_engine", "")
        if v and v != "music_only" and ch.get("cadence") == "daily_shorts":
            voices.setdefault(v, []).append(ch["name"])
    for v, chs in voices.items():
        if len(chs) > 1:
            findings.append({
                "severity": "MEDIUM",
                "type": "duplicate_voice_engine",
                "detail": f"Shared voice {v} across {', '.join(chs)}",
            })

    # 3. Required repo & PAT config completeness
    missing_pats = []
    for ch in channels:
        if not ch.get("repo") or "/" not in str(ch.get("repo")):
            findings.append({"severity": "HIGH", "type": "invalid_repo", "detail": f"{ch.get('name')} missing owner/repo"})
        pat_env = ch.get("pat_env", "")
        if not pat_env:
            findings.append({"severity": "HIGH", "type": "missing_pat_config", "detail": f"{ch.get('name')} missing pat_env"})
        elif check_env_pats and not os.getenv(pat_env, "").strip():
            missing_pats.append(pat_env)

    drift_score = max(0, 100 - len(findings) * 15)
    return {
        "audited_at": datetime.now(IST).isoformat(),
        "channels_audited": len(channels),
        "drift_score": drift_score,
        "findings_count": len(findings),
        "findings": findings,
        "missing_runtime_pats": sorted(set(missing_pats)),
    }
