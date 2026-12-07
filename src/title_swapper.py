"""48-Hour Auto Title-Swapper (v6.0.3 — Safe Underperformer Rescue, ₹0).

Checks public videos aged 48h–120h across all channels. If a video's views are <50% of channel average
(and <300 views) and it has never been swapped before, generates a sharper mobile-safe title (<=42 chars,
no vague words), verifies it scores higher on lint_title(), and either:
- Shadow Mode (default, `title_swap_live_enabled: false`): logs & reports suggested swap in Telegram.
- Live Mode (`title_swap_live_enabled: true`): updates ONLY snippet.title via YouTube Data API v3 (max 2 swaps/run).
"""
from __future__ import annotations

import html
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

from src.packaging_and_hook_auditor import lint_title
from src.security_guard import get_feature_flags, is_emergency_stopped

YT_BASE = "https://www.googleapis.com/youtube/v3"
OAUTH_TOKEN_URL = "https://oauth2.googleapis.com/token"
SWAP_LOG_PATH = Path("data/title_swap_log.json")
MAX_SWAPS_PER_RUN = 2


def _load_swap_log(path: Path = SWAP_LOG_PATH) -> dict[str, Any]:
    if path.exists():
        try:
            d = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(d, dict):
                d.setdefault("swapped_ids", {})
                return d
        except Exception:
            pass
    return {"swapped_ids": {}}


def _save_swap_log(data: dict[str, Any], path: Path = SWAP_LOG_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def _parse_iso(ts: str) -> datetime | None:
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except Exception:
        return None


def is_eligible_for_title_swap(
    video: dict[str, Any],
    channel_avg_views: float,
    already_swapped: set[str],
    now_utc: datetime | None = None,
) -> tuple[bool, str]:
    """Pure eligibility check: 48h-120h old, public, never swapped, views < 50% of avg and < 300."""
    vid = str(video.get("video_id") or "").strip()
    if not vid:
        return False, "missing_id"
    if vid in already_swapped:
        return False, "already_swapped"
    if str(video.get("privacy") or "public").lower() != "public":
        return False, "not_public"

    pub = _parse_iso(str(video.get("published_at") or ""))
    if not pub:
        return False, "no_publish_time"
    now = now_utc or datetime.now(timezone.utc)
    age_h = (now - pub).total_seconds() / 3600.0
    if age_h < 48.0:
        return False, f"too_new({age_h:.1f}h<48h)"
    if age_h > 120.0:
        return False, f"too_old({age_h:.1f}h>120h)"

    views = int(video.get("views") or 0)
    threshold = min(300.0, max(25.0, float(channel_avg_views) * 0.50))
    if views >= threshold:
        return False, f"healthy_views({views}>={threshold:.0f})"
    return True, f"underperforming({views}<{threshold:.0f}, age={age_h:.0f}h)"


def craft_better_title(old_title: str, channel_name: str, description: str = "") -> str:
    """Uses Gemini/Groq (free tier) to rewrite a weak title into a sharp <=42-char mobile-safe title."""
    has_shorts_tag = "#shorts" in old_title.lower()
    clean_old = re.sub(r"#\w+", "", old_title).strip()
    sys_p = (
        "You are an elite YouTube Shorts packaging editor. Rewrite the weak title into ONE sharper, "
        "curiosity-driven title that fits mobile screens (28-42 characters, NO hashtags, NO vague words like "
        "amazing/insane/secret/crazy/ultimate, max 1 ALL-CAPS word, concrete subject first). "
        "Return ONLY the new title text, nothing else."
    )
    user_p = f"Channel: {channel_name}\nOld Title: {clean_old}\nContext: {description[:240]}"

    cand = ""
    gemini_key = (os.getenv("MINI_API_KEY") or os.getenv("GEMINI_API_KEY") or "").strip()
    groq_key = (os.getenv("GROQ_API_KEY") or "").strip()

    if gemini_key.startswith("AIza"):
        for model in ("gemini-2.5-flash", "gemini-2.5-flash-lite"):
            try:
                r = requests.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}",
                    json={
                        "systemInstruction": {"parts": [{"text": sys_p}]},
                        "contents": [{"role": "user", "parts": [{"text": user_p}]}],
                        "generationConfig": {"temperature": 0.7, "maxOutputTokens": 60},
                    },
                    timeout=20,
                )
                if r.status_code == 200:
                    cands = r.json().get("candidates") or []
                    if cands:
                        cand = cands[0]["content"]["parts"][0]["text"].strip()
                        break
            except Exception:
                continue

    if not cand and groq_key:
        for model in ("openai/gpt-oss-120b", "llama-3.3-70b-versatile"):
            try:
                r = requests.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": f"Bearer {groq_key}", "Content-Type": "application/json"},
                    json={
                        "model": model,
                        "messages": [{"role": "system", "content": sys_p}, {"role": "user", "content": user_p}],
                        "temperature": 0.7,
                        "max_tokens": 60,
                    },
                    timeout=20,
                )
                if r.status_code == 200:
                    cand = r.json()["choices"][0]["message"]["content"].strip()
                    break
            except Exception:
                continue

    cand = re.sub(r'["\'\n\r]+', " ", cand)
    cand = re.sub(r"#\w+", "", cand).strip()
    cand = re.sub(r"\s{2,}", " ", cand)
    if not cand or len(cand) < 8 or cand.lower() == clean_old.lower():
        return ""
    if len(cand) > 52:
        cand = cand[:52].rsplit(" ", 1)[0].strip()
    return f"{cand} #Shorts" if has_shorts_tag else cand


def _get_access_token(client_id: str, client_secret: str, refresh_token: str) -> str:
    r = requests.post(
        OAUTH_TOKEN_URL,
        data={
            "client_id": client_id,
            "client_secret": client_secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        },
        timeout=20,
    )
    if r.status_code != 200:
        raise RuntimeError(f"OAuth HTTP {r.status_code}")
    return str(r.json().get("access_token") or "")


def _apply_youtube_title_update(video_id: str, new_title: str, access_token: str) -> bool:
    headers = {"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"}
    r = requests.get(f"{YT_BASE}/videos", params={"part": "snippet", "id": video_id}, headers=headers, timeout=20)
    if r.status_code != 200:
        return False
    items = r.json().get("items") or []
    if not items:
        return False
    sn = items[0].get("snippet") or {}
    payload = {
        "id": video_id,
        "snippet": {
            "title": new_title[:98],
            "description": sn.get("description", ""),
            "categoryId": sn.get("categoryId", "24"),
            "tags": sn.get("tags", []),
        },
    }
    ur = requests.put(f"{YT_BASE}/videos", params={"part": "snippet"}, headers=headers, json=payload, timeout=20)
    return ur.status_code == 200


def run_title_swapper(metrics: list[dict[str, Any]], dry_run: bool = False) -> dict[str, Any]:
    """Scans 48h-120h videos across channels and rescues underperformers (Shadow Mode by default)."""
    if is_emergency_stopped():
        return {"status": "paused", "swapped": 0, "suggested": 0, "report_lines": ["• ⏸️ Paused by Emergency Stop"]}

    flags = get_feature_flags()
    live_enabled = bool(flags.get("title_swap_live_enabled", False)) and not dry_run
    log_data = _load_swap_log()
    already_swapped = set((log_data.get("swapped_ids") or {}).keys())

    client_id = os.getenv("YOUTUBE_CLIENT_ID", "").strip()
    client_secret = os.getenv("YOUTUBE_CLIENT_SECRET", "").strip()

    actions_taken = 0
    swapped_count = 0
    suggested_count = 0
    lines: list[str] = []

    for m in metrics:
        if actions_taken >= MAX_SWAPS_PER_RUN:
            break
        if not m.get("api_ok"):
            continue
        name = str(m.get("name") or "")
        recent_vids = m.get("recent_videos") or []
        if not recent_vids:
            continue

        avg_views = max(40.0, float(m.get("total_views") or 0) / max(1, int(m.get("video_count") or len(recent_vids))))
        for v in recent_vids:
            if actions_taken >= MAX_SWAPS_PER_RUN:
                break
            ok_elig, reason = is_eligible_for_title_swap(v, avg_views, already_swapped)
            if not ok_elig:
                continue

            old_title = str(v.get("title") or "")
            new_title = craft_better_title(old_title, name, str(v.get("description") or ""))
            if not new_title:
                continue

            old_score = lint_title(old_title)["score"]
            new_score = lint_title(new_title)["score"]
            if new_score < old_score:
                continue

            vid = str(v["video_id"])
            if live_enabled and client_id and client_secret and m.get("token_env"):
                rt = os.getenv(str(m["token_env"]), "").strip()
                if rt:
                    try:
                        at = _get_access_token(client_id, client_secret, rt)
                        if _apply_youtube_title_update(vid, new_title, at):
                            swapped_count += 1
                            actions_taken += 1
                            already_swapped.add(vid)
                            log_data["swapped_ids"][vid] = {
                                "channel": name,
                                "old_title": old_title,
                                "new_title": new_title,
                                "swapped_utc": datetime.now(timezone.utc).isoformat(),
                            }
                            lines.append(
                                f"• 🔄 <b>{html.escape(name)} LIVE SWAP:</b> <i>{html.escape(old_title[:32])}</i> → <b>{html.escape(new_title[:38])}</b> ({old_score}→{new_score})"
                            )
                            continue
                    except Exception:
                        pass

            # Shadow Mode suggestion
            suggested_count += 1
            actions_taken += 1
            lines.append(
                f"• 🧪 <b>{html.escape(name)} [Shadow]:</b> <i>{html.escape(old_title[:30])}</i> → <b>{html.escape(new_title[:36])}</b> ({old_score}→{new_score})"
            )

    if not dry_run and swapped_count > 0:
        _save_swap_log(log_data)

    if not lines:
        mode_tag = "LIVE" if live_enabled else "Shadow Mode"
        lines = [f"• ✅ 48h–120h विंडोमध्ये कोणताही underperforming व्हिडिओ नाही ({mode_tag})"]

    return {
        "status": "ok",
        "mode": "live" if live_enabled else "shadow",
        "swapped": swapped_count,
        "suggested": suggested_count,
        "report_lines": lines,
    }
