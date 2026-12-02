"""Master Empire CEO v5.0 (Stage 3) — Public-Only Competitor Intelligence (Blueprint Section 21).
Gated by feature_flags.competitor_tracker_enabled. Uses only public YouTube Data API v3 data."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

from src.security_guard import get_feature_flags, sanitize_untrusted_text

ROOT = Path(__file__).resolve().parent.parent
CFG_PATH = ROOT / "config" / "competitors.json"
OUT_PATH = ROOT / "data" / "competitor_report.json"


def run_public_competitor_scan(api_key: str | None = None, dry_run: bool = False) -> dict[str, Any]:
    flags = get_feature_flags()
    if not flags.get("competitor_tracker_enabled", False):
        return {"status": "disabled", "note": "Enable competitor_tracker_enabled in config/feature_flags.json"}

    key = (api_key or os.getenv("YT_API_KEY", "")).strip()
    if not key:
        return {"status": "skipped", "note": "YT_API_KEY not configured (optional)"}

    watch = []
    if CFG_PATH.exists():
        try:
            watch = json.loads(CFG_PATH.read_text(encoding="utf-8")).get("watch") or []
        except Exception:
            watch = []

    findings: list[dict[str, Any]] = []
    for item in watch[:8]:
        handle = str(item.get("handle") or "").lstrip("@")
        if not handle:
            continue
        try:
            r = requests.get(
                "https://www.googleapis.com/youtube/v3/channels",
                params={"part": "snippet,statistics", "forHandle": handle, "key": key},
                timeout=15,
            )
            if r.status_code != 200:
                continue
            items = r.json().get("items") or []
            if not items:
                continue
            ch = items[0]
            stats = ch.get("statistics") or {}
            findings.append({
                "niche": item.get("niche", "General"),
                "handle": f"@{handle}",
                "title": sanitize_untrusted_text(ch.get("snippet", {}).get("title", handle), 80),
                "public_subs": int(stats.get("subscriberCount") or 0),
                "public_views": int(stats.get("viewCount") or 0),
                "video_count": int(stats.get("videoCount") or 0),
            })
        except Exception:
            continue

    report = {
        "schema_version": "5.0.0-stage3",
        "updated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": "YouTube Data API v3 (Public Data Only)",
        "competitors": findings,
    }
    if not dry_run:
        OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
        OUT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report
