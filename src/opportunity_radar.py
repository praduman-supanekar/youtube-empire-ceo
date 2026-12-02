"""Content Opportunity Radar & 8-Niche Competitor Outlier Scanner (v6.0 Pack 3 — X8)."""
from __future__ import annotations

import json
import os
import statistics
from datetime import datetime, timedelta, timezone
from pathlib import Path
import requests

from src.security_guard import get_feature_flags, sanitize_untrusted_text

IST = timezone(timedelta(hours=5, minutes=30))
CFG_PATH = Path("config/competitors.json")
OUT_PATH = Path("data/opportunity_radar.json")


def score_outlier_videos(videos: list[dict], threshold: float = 2.5) -> list[dict]:
    """Identify breakout videos whose views exceed channel median by >= threshold."""
    if not videos:
        return []
    view_vals = [max(1, int(v.get("views", 0))) for v in videos]
    med = max(1.0, float(statistics.median(view_vals)))
    outliers = []
    for v in videos:
        views = int(v.get("views", 0))
        hours = max(1.0, float(v.get("age_hours", 24.0)))
        mult = round(views / med, 2)
        vph = round(views / hours, 1)
        if mult >= threshold:
            outliers.append({
                "title": sanitize_untrusted_text(str(v.get("title", "")), 100),
                "views": views,
                "views_per_hour": vph,
                "outlier_multiplier": mult,
                "source_handle": str(v.get("handle", "")),
            })
    outliers.sort(key=lambda x: (x["outlier_multiplier"], x["views_per_hour"]), reverse=True)
    return outliers


def _fetch_handle_recent_videos(handle: str, api_key: str) -> list[dict]:
    clean = handle.lstrip("@")
    try:
        r = requests.get(
            "https://www.googleapis.com/youtube/v3/channels",
            params={"part": "contentDetails,statistics", "forHandle": clean, "key": api_key},
            timeout=12,
        )
        if r.status_code != 200:
            return []
        items = r.json().get("items") or []
        if not items:
            return []
        uploads_pl = items[0].get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads")
        if not uploads_pl:
            return []
        pl = requests.get(
            "https://www.googleapis.com/youtube/v3/playlistItems",
            params={"part": "contentDetails", "playlistId": uploads_pl, "maxResults": 8, "key": api_key},
            timeout=12,
        )
        if pl.status_code != 200:
            return []
        vids = [it.get("contentDetails", {}).get("videoId") for it in (pl.json().get("items") or []) if it.get("contentDetails", {}).get("videoId")]
        if not vids:
            return []
        vd = requests.get(
            "https://www.googleapis.com/youtube/v3/videos",
            params={"part": "snippet,statistics", "id": ",".join(vids), "key": api_key},
            timeout=12,
        )
        if vd.status_code != 200:
            return []
        now_utc = datetime.now(timezone.utc)
        out = []
        for v in vd.json().get("items") or []:
            sn = v.get("snippet") or {}
            st = v.get("statistics") or {}
            pub = sn.get("publishedAt", "")
            age_h = 24.0
            if pub:
                try:
                    dt = datetime.fromisoformat(pub.replace("Z", "+00:00"))
                    age_h = max(1.0, (now_utc - dt).total_seconds() / 3600.0)
                except Exception:
                    pass
            out.append({
                "handle": f"@{clean}",
                "title": sn.get("title", ""),
                "views": int(st.get("viewCount") or 0),
                "age_hours": round(age_h, 1),
            })
        return out
    except Exception:
        return []


def run_opportunity_radar(
    cfg_path: Path = CFG_PATH,
    out_path: Path = OUT_PATH,
    api_key: str | None = None,
    injected_videos_by_channel: dict[str, list[dict]] | None = None,
    dry_run: bool = False,
) -> dict:
    flags = get_feature_flags()
    if not flags.get("opportunity_radar_enabled", True):
        return {"status": "disabled", "channel_opportunities": {}}

    cfg = json.loads(cfg_path.read_text(encoding="utf-8")) if cfg_path.exists() else {}
    niches = cfg.get("niches", {})
    threshold = float(cfg.get("outlier_multiplier_threshold", 2.5))
    key = (api_key or os.getenv("YT_API_KEY", "")).strip()

    per_channel = {}
    hottest = []

    for ch_name, spec in niches.items():
        vids = []
        if injected_videos_by_channel and ch_name in injected_videos_by_channel:
            vids = injected_videos_by_channel[ch_name]
        elif key:
            for handle in spec.get("opponents", [])[:2]:
                vids.extend(_fetch_handle_recent_videos(handle, key))

        outliers = score_outlier_videos(vids, threshold=threshold)
        top_angle = outliers[0]["title"] if outliers else f"Test high-curiosity angle around: {', '.join(spec.get('keywords', [])[:2])}"
        per_channel[ch_name] = {
            "niche_label": spec.get("niche_label", ch_name),
            "opponents_mapped": spec.get("opponents", []),
            "videos_scanned": len(vids),
            "outliers_found": len(outliers),
            "top_outliers": outliers[:3],
            "recommended_directive_angle": top_angle,
        }
        if outliers:
            hottest.append({"channel": ch_name, "top_multiplier": outliers[0]["outlier_multiplier"], "title": outliers[0]["title"]})

    hottest.sort(key=lambda x: x["top_multiplier"], reverse=True)
    report = {
        "updated_at": datetime.now(IST).isoformat(),
        "niches_mapped": len(per_channel),
        "live_api_used": bool(key),
        "hottest_breakouts": hottest[:5],
        "channel_opportunities": per_channel,
    }
    if not dry_run:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report
