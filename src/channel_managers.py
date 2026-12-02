"""Master Empire CEO v5.0 (Stage 2) — 8 Independent Channel Managers & Separate Memories.
Maintains isolated strategy, voice lock, YPP progress, and lessons per channel in data/channel_memories/*.json,
plus transferable patterns in data/shared_knowledge.json."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.security_guard import sanitize_untrusted_text

ROOT = Path(__file__).resolve().parent.parent
MEM_DIR = ROOT / "data" / "channel_memories"
SHARED_PATH = ROOT / "data" / "shared_knowledge.json"

CHANNEL_PROFILES: dict[str, dict[str, Any]] = {
    "PanchamDocs": {
        "slug": "panchamdocs",
        "format": "shorts_3d_documentary",
        "voice": "en-US-BrianMultilingualNeural",
        "ypp_target_views": 10_000_000,
        "rules": ["3D stylized documentary", "5-mood color rotation", "factual verification"],
    },
    "DoggoLogic": {
        "slug": "doggologic",
        "format": "shorts_comedy_banter",
        "voice": "en-US-AnaNeural + en-US-GuyNeural",
        "ypp_target_views": 10_000_000,
        "rules": ["clean real Shiba/Pug photos only", "0 Cloudflare Neurons", "5-photo Q3 rotation"],
    },
    "MidnightPOV": {
        "slug": "midnightpov",
        "format": "shorts_music_only_pov",
        "voice": "music_only",
        "ypp_target_views": 10_000_000,
        "rules": ["9.5s music-only POV", "3 visual layout rotation", "429-proof art"],
    },
    "ThePancham": {
        "slug": "thepancham",
        "format": "shorts_psychological_horror",
        "voice": "en-US-ChristopherNeural",
        "ypp_target_views": 10_000_000,
        "rules": ["grounded psychological horror", "zero-flash cuts", "3s punch-in"],
    },
    "Inside & Beyond": {
        "slug": "inside_and_beyond",
        "format": "shorts_3d_science",
        "voice": "en-US-EricNeural",
        "ypp_target_views": 10_000_000,
        "rules": ["extreme 3D science", "What Happens If curiosity hooks", "factual accuracy"],
    },
    "FlickMind": {
        "slug": "flickmind",
        "format": "shorts_thriller_recap",
        "voice": "en-US-SteffanNeural",
        "ypp_target_views": 10_000_000,
        "rules": ["face-locked thriller recaps", "transformative commentary", "3s punch-in"],
    },
    "Roughly Smart": {
        "slug": "roughly_smart",
        "format": "longform_16x9_countdown",
        "voice": "en-US-AndrewMultilingualNeural",
        "ypp_target_views": 500_000,
        "rules": ["7-9 min MS-Paint countdown", "Hybrid Pixabay + FLUX", "Voiceover storytelling psychology"],
    },
    "BloxTwist": {
        "slug": "bloxtwist",
        "format": "shorts_3d_blocky_story",
        "voice": "en-US-ChristopherNeural",
        "ypp_target_views": 10_000_000,
        "rules": ["BloxCine Pro v4.2 1080p", "glare-free moods", "All-5-NO audit >=85"],
    },
}


def _slug(name: str) -> str:
    if name in CHANNEL_PROFILES:
        return CHANNEL_PROFILES[name]["slug"]
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or "channel"


def compute_ypp_progress(subs: int, total_views: int, target_views: int) -> dict[str, Any]:
    sub_pct = round(min(100.0, (subs / 1000.0) * 100.0), 2)
    view_pct = round(min(100.0, (total_views / max(1, target_views)) * 100.0), 3)
    return {
        "subs_current": subs,
        "subs_target": 1000,
        "subs_pct": sub_pct,
        "views_current": total_views,
        "views_target": target_views,
        "views_pct": view_pct,
    }


def update_all_channel_memories(metrics: list[dict[str, Any]], dry_run: bool = False) -> list[dict[str, Any]]:
    """Update isolated memory file for each of the 8 channels and extract proven shared patterns."""
    MEM_DIR.mkdir(parents=True, exist_ok=True)
    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    summaries: list[dict[str, Any]] = []
    shared_hits: list[dict[str, Any]] = []

    for m in metrics:
        name = m.get("name", "Unknown")
        prof = CHANNEL_PROFILES.get(name, {"slug": _slug(name), "format": "shorts", "voice": "custom", "ypp_target_views": 10_000_000, "rules": []})
        mem_path = MEM_DIR / f"{prof['slug']}.json"

        cur: dict[str, Any] = {}
        if mem_path.exists():
            try:
                cur = json.loads(mem_path.read_text(encoding="utf-8"))
            except Exception:
                cur = {}

        subs = int(m.get("subs") or 0)
        total_views = int(m.get("total_views") or 0)
        latest_views = int(m.get("latest_views") or 0)
        vid_count = max(1, int(m.get("video_count") or 1))
        avg_views = round(total_views / vid_count, 1)
        latest_title = sanitize_untrusted_text(m.get("latest_title") or "", max_len=120)

        winners = list(cur.get("winning_patterns") or [])
        lessons = list(cur.get("failure_lessons") or [])

        if latest_title and latest_views >= max(50, avg_views * 2.0):
            if latest_title not in winners:
                winners.append(latest_title)
            shared_hits.append({"channel": name, "format": prof["format"], "title": latest_title, "views": latest_views, "date_utc": now_utc})
        elif latest_title and latest_views <= max(5, avg_views * 0.35) and m.get("uploaded_today") and not m.get("sync_lag"):
            l_txt = f"Low retention pattern on: {latest_title[:75]}"
            if l_txt not in lessons:
                lessons.append(l_txt)

        ypp = compute_ypp_progress(subs, total_views, int(prof.get("ypp_target_views", 10_000_000)))
        record = {
            "schema_version": "5.0.0-stage2",
            "updated_utc": now_utc,
            "channel": name,
            "format": prof["format"],
            "voice_lock": prof["voice"],
            "brand_rules": prof["rules"],
            "stats": {
                "subs": subs,
                "total_views": total_views,
                "latest_views": latest_views,
                "avg_views": avg_views,
                "sync_lag": bool(m.get("sync_lag", False)),
            },
            "ypp_progress": ypp,
            "winning_patterns": winners[-15:],
            "failure_lessons": lessons[-15:],
        }
        summaries.append(record)
        if not dry_run:
            mem_path.write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")

    # Update cross-channel shared knowledge only with verified 2x+ winners
    if shared_hits and not dry_run:
        shared: dict[str, Any] = {"schema_version": "5.0.0-stage2", "verified_hits": []}
        if SHARED_PATH.exists():
            try:
                shared = json.loads(SHARED_PATH.read_text(encoding="utf-8"))
            except Exception:
                pass
        existing_titles = {h.get("title") for h in shared.get("verified_hits", [])}
        for hit in shared_hits:
            if hit["title"] not in existing_titles:
                shared.setdefault("verified_hits", []).append(hit)
        shared["verified_hits"] = shared["verified_hits"][-40:]
        shared["updated_utc"] = now_utc
        SHARED_PATH.write_text(json.dumps(shared, indent=2, ensure_ascii=False), encoding="utf-8")

    return summaries
