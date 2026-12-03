"""Content Opportunity Radar & 8-Niche Auto-Discovering Competitor Scanner (v6.0 — X8).

Features:
1. Daily 1-Niche Rotation Auto-Discovery (only 1 search.list call/day = 100 units = 1% YouTube quota).
2. Targets fast-growing small & mid-size breakout channels (1,000 to 500,000 subs) ranked by views/sub velocity.
3. Automatically prunes stale/low-velocity competitors and merges live discovered channels with config/competitors.json.
4. Strictly keeps all 8 channel niches isolated (zero cross-niche mixing).
"""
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
DISCOVERED_PATH = Path("data/discovered_competitors.json")

MIN_DISCOVERY_SUBS = 1_000
MAX_DISCOVERY_SUBS = 500_000
MAX_DISCOVERED_PER_NICHE = 6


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


def rank_and_prune_competitors(candidates: list[dict], max_keep: int = MAX_DISCOVERED_PER_NICHE) -> list[dict]:
    """Keep fast-growing small/mid-size channels (1K-500K subs) ranked by views-per-sub breakout score."""
    scored = []
    seen_ids = set()
    for c in candidates:
        cid = str(c.get("channel_id") or "").strip()
        if not cid or cid in seen_ids:
            continue
        seen_ids.add(cid)
        subs = int(c.get("subs") or 0)
        vids = int(c.get("video_count") or 0)
        sample_views = int(c.get("sample_video_views") or 0)
        if subs < MIN_DISCOVERY_SUBS or subs > MAX_DISCOVERY_SUBS or vids < 3:
            continue
        breakout_ratio = round(sample_views / max(1, subs), 3)
        scored.append({
            "channel_id": cid,
            "handle": sanitize_untrusted_text(str(c.get("handle") or c.get("title") or cid), 50),
            "subs": subs,
            "sample_video_views": sample_views,
            "breakout_ratio": breakout_ratio,
            "discovered_at": str(c.get("discovered_at") or datetime.now(IST).isoformat()),
        })
    scored.sort(key=lambda x: (x["breakout_ratio"], x["sample_video_views"]), reverse=True)
    return scored[:max_keep]


def discover_niche_competitors(
    niche_name: str,
    keywords: list[str],
    api_key: str,
    discovered_path: Path = DISCOVERED_PATH,
    dry_run: bool = False,
) -> list[dict]:
    """Run 1 lightweight YouTube search (100 units) for the given niche and update discovered_competitors.json."""
    if not api_key or not keywords:
        return []
    query = " OR ".join(f'"{k}"' for k in keywords[:2])
    published_after = (datetime.now(timezone.utc) - timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        sr = requests.get(
            "https://www.googleapis.com/youtube/v3/search",
            params={
                "part": "snippet",
                "q": query,
                "type": "video",
                "order": "viewCount",
                "publishedAfter": published_after,
                "maxResults": 12,
                "relevanceLanguage": "en",
                "key": api_key,
            },
            timeout=15,
        )
        if sr.status_code != 200:
            return []
        items = sr.json().get("items") or []
        vid_ids = [it.get("id", {}).get("videoId") for it in items if it.get("id", {}).get("videoId")]
        ch_ids = list({it.get("snippet", {}).get("channelId") for it in items if it.get("snippet", {}).get("channelId")})
        if not ch_ids or not vid_ids:
            return []

        vr = requests.get(
            "https://www.googleapis.com/youtube/v3/videos",
            params={"part": "snippet,statistics", "id": ",".join(vid_ids[:12]), "key": api_key},
            timeout=15,
        )
        ch_best_views: dict[str, int] = {}
        if vr.status_code == 200:
            for v in vr.json().get("items") or []:
                cid = v.get("snippet", {}).get("channelId", "")
                vw = int((v.get("statistics") or {}).get("viewCount") or 0)
                if cid and vw > ch_best_views.get(cid, 0):
                    ch_best_views[cid] = vw

        cr = requests.get(
            "https://www.googleapis.com/youtube/v3/channels",
            params={"part": "snippet,statistics", "id": ",".join(ch_ids[:12]), "key": api_key},
            timeout=15,
        )
        if cr.status_code != 200:
            return []
        fresh = []
        for ch in cr.json().get("items") or []:
            cid = ch.get("id", "")
            sn = ch.get("snippet") or {}
            st = ch.get("statistics") or {}
            fresh.append({
                "channel_id": cid,
                "handle": sn.get("customUrl") or sn.get("title") or cid,
                "subs": int(st.get("subscriberCount") or 0),
                "video_count": int(st.get("videoCount") or 0),
                "sample_video_views": ch_best_views.get(cid, 0),
            })

        existing_all = {}
        if discovered_path.exists():
            try:
                existing_all = json.loads(discovered_path.read_text(encoding="utf-8"))
            except Exception:
                existing_all = {}
        prev = existing_all.get("niches", {}).get(niche_name, [])
        ranked = rank_and_prune_competitors(prev + fresh)
        existing_all.setdefault("niches", {})[niche_name] = ranked
        existing_all["updated_at"] = datetime.now(IST).isoformat()
        if not dry_run:
            discovered_path.parent.mkdir(parents=True, exist_ok=True)
            discovered_path.write_text(json.dumps(existing_all, indent=2, ensure_ascii=False), encoding="utf-8")
        return ranked
    except Exception:
        return []


def _fetch_channel_recent_videos(identifier: str, api_key: str, by_id: bool = False) -> list[dict]:
    params = {"part": "contentDetails,statistics", "key": api_key}
    label = identifier
    if by_id or identifier.startswith("UC"):
        params["id"] = identifier
    else:
        clean = identifier.lstrip("@")
        params["forHandle"] = clean
        label = f"@{clean}"

    try:
        r = requests.get("https://www.googleapis.com/youtube/v3/channels", params=params, timeout=12)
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
                "handle": label,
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
    discovered_path: Path = DISCOVERED_PATH,
    api_key: str | None = None,
    injected_videos_by_channel: dict[str, list[dict]] | None = None,
    dry_run: bool = False,
    now_ist: datetime | None = None,
) -> dict:
    flags = get_feature_flags()
    if not flags.get("opportunity_radar_enabled", True):
        return {"status": "disabled", "channel_opportunities": {}}

    cfg = json.loads(cfg_path.read_text(encoding="utf-8")) if cfg_path.exists() else {}
    niches = cfg.get("niches", {})
    threshold = float(cfg.get("outlier_multiplier_threshold", 2.5))
    key = (api_key if api_key is not None else os.getenv("YT_API_KEY", "")).strip()
    now_ist = now_ist or datetime.now(IST)

    # Rotate 1 niche per day for auto-discovery (100 units/day = 1% YouTube quota)
    niche_names = list(niches.keys())
    discovered_today_niche = ""
    if key and niche_names and not injected_videos_by_channel:
        rot_idx = now_ist.timetuple().tm_yday % len(niche_names)
        discovered_today_niche = niche_names[rot_idx]
        discover_niche_competitors(
            discovered_today_niche,
            niches[discovered_today_niche].get("keywords", []),
            key,
            discovered_path=discovered_path,
            dry_run=dry_run,
        )

    discovered_all = {}
    if discovered_path.exists():
        try:
            discovered_all = json.loads(discovered_path.read_text(encoding="utf-8")).get("niches", {})
        except Exception:
            discovered_all = {}

    per_channel = {}
    hottest = []

    for ch_name, spec in niches.items():
        vids = []
        disc_list = discovered_all.get(ch_name, [])
        if injected_videos_by_channel and ch_name in injected_videos_by_channel:
            vids = injected_videos_by_channel[ch_name]
        elif key:
            for handle in spec.get("opponents", [])[:3]:
                vids.extend(_fetch_channel_recent_videos(handle, key, by_id=False))
            for dc in disc_list[:3]:
                vids.extend(_fetch_channel_recent_videos(dc["channel_id"], key, by_id=True))

        outliers = score_outlier_videos(vids, threshold=threshold)
        top_angle = outliers[0]["title"] if outliers else f"Test high-curiosity angle around: {', '.join(spec.get('keywords', [])[:2])}"
        per_channel[ch_name] = {
            "niche_label": spec.get("niche_label", ch_name),
            "opponents_mapped": spec.get("opponents", []),
            "auto_discovered_count": len(disc_list),
            "videos_scanned": len(vids),
            "outliers_found": len(outliers),
            "top_outliers": outliers[:3],
            "recommended_directive_angle": top_angle,
        }
        if outliers:
            hottest.append({"channel": ch_name, "top_multiplier": outliers[0]["outlier_multiplier"], "title": outliers[0]["title"]})

    hottest.sort(key=lambda x: x["top_multiplier"], reverse=True)
    report = {
        "updated_at": now_ist.isoformat(),
        "niches_mapped": len(per_channel),
        "discovered_today_niche": discovered_today_niche,
        "live_api_used": bool(key),
        "hottest_breakouts": hottest[:5],
        "channel_opportunities": per_channel,
    }
    if not dry_run:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report
