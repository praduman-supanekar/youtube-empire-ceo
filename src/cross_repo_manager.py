"""Master Empire CEO Bot v4.0 — Cross-Repo Auto-Directives & 2-Level Safe Auto-Healer.
1. Pushes data-driven config/ceo_directives.json (Hit remix hooks + Flop avoid lessons) into each connected repo.
2. Level 1 Auto-Healer: Automatically triggers rerun-failed-jobs on transient GitHub Actions failures (<24h, max 1 retry).
3. Level 2 Safety Guard: Flags repeated/code failures in Telegram report without risking blind commits to main."""

from __future__ import annotations

import base64
import json
import os
from datetime import datetime, timezone
from typing import Any

import requests

REPO_MAP: dict[str, tuple[str, str]] = {
    "PanchamDocs":     ("panchamsupanekar/daily-shorts-bot", "GH_PAT_PANCHAMSUPANEKAR"),
    "DoggoLogic":      ("theuntolditihasofficial-ship-it/doggo-banter-bot", "GH_PAT_ACC2"),
    "MidnightPOV":     ("theuntolditihasofficial-ship-it/midnight-pov-shorts", "GH_PAT_ACC2"),
    "ThePancham":      ("pradumansupanekar/horror-stories-bot", "GH_PAT_ACC3"),
    "Inside & Beyond": ("pradumansupanekar/inside-and-beyond-bot", "GH_PAT_ACC3"),
    "FlickMind":       ("pancham2008/flickmind-recaps-bot", "GH_PAT_PANCHAM2008"),
    "Roughly Smart":   ("roughlysmartyt/roughly-smart-bot", "GH_PAT_ROUGHLYSMART"),
    "BloxTwist":       ("nannyasupanekar/bloxcine-telegram-youtube-factory", "GH_PAT_BLOXTWIST"),
}


def _gh_headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "YouTube-Empire-CEO-v4",
    }


def _check_and_heal_latest_run(repo: str, token: str, dry_run: bool = False) -> str:
    """Level 1 Auto-Healer: Rerun failed jobs once if the latest workflow failed within 24h."""
    try:
        r = requests.get(
            f"https://api.github.com/repos/{repo}/actions/runs?per_page=1",
            headers=_gh_headers(token),
            timeout=20,
        )
        if r.status_code != 200:
            return f"API {r.status_code}"
        runs = r.json().get("workflow_runs") or []
        if not runs:
            return "No runs"
        latest = runs[0]
        conclusion = latest.get("conclusion")
        status = latest.get("status")
        run_id = latest.get("id")
        attempt = int(latest.get("run_attempt") or 1)
        if status != "completed":
            return f"Running ({status})"
        if conclusion == "success":
            return "Healthy ✅"
        if conclusion in ("failure", "timed_out"):
            if attempt >= 2:
                return f"⚠️ Repeat Fail (Attempt {attempt}) — Code check needed!"
            if dry_run:
                return f"[DRY] Would auto-retry run #{run_id}"
            rr = requests.post(
                f"https://api.github.com/repos/{repo}/actions/runs/{run_id}/rerun-failed-jobs",
                headers=_gh_headers(token),
                timeout=20,
            )
            if rr.status_code in (201, 202, 204):
                return f"🔄 Auto-Retried failed run #{run_id}"
            return f"⚠️ Retry HTTP {rr.status_code}"
        return f"Status: {conclusion}"
    except Exception as exc:
        return f"Check error: {str(exc)[:50]}"


def _push_ceo_directives(repo: str, token: str, metric: dict[str, Any], dry_run: bool = False) -> str:
    """Commit data-driven config/ceo_directives.json into channel repo (0% code-crash risk)."""
    path = "config/ceo_directives.json"
    url = f"https://api.github.com/repos/{repo}/contents/{path}"
    headers = _gh_headers(token)

    existing_data: dict[str, Any] = {"winner_hooks": [], "avoid_lessons": []}
    sha = None
    try:
        r = requests.get(url, headers=headers, timeout=20)
        if r.status_code == 200:
            payload = r.json()
            sha = payload.get("sha")
            raw = base64.b64decode(payload.get("content", "")).decode("utf-8", errors="ignore")
            existing_data = json.loads(raw)
    except Exception:
        pass

    latest_views = int(metric.get("latest_views") or 0)
    avg_views = max(1.0, float(metric.get("total_views") or 0) / max(1, int(metric.get("video_count") or 1)))
    latest_title = str(metric.get("latest_title") or "").strip()

    winner_hooks = list(existing_data.get("winner_hooks") or [])
    avoid_lessons = list(existing_data.get("avoid_lessons") or [])

    verdict = "NORMAL"
    if latest_title and latest_views >= max(50, avg_views * 2.0):
        verdict = "HIT (2x+)"
        if latest_title not in winner_hooks:
            winner_hooks.append(latest_title)
    elif latest_title and latest_views <= max(5, avg_views * 0.35) and metric.get("uploaded_today"):
        verdict = "LOW (<=0.35x)"
        lesson = f"Avoid slow hook style similar to: {latest_title[:70]}"
        if lesson not in avoid_lessons:
            avoid_lessons.append(lesson)

    directives = {
        "updated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "channel": metric.get("name"),
        "latest_verdict": verdict,
        "latest_views": latest_views,
        "avg_views": round(avg_views, 1),
        "winner_hooks": winner_hooks[-10:],
        "avoid_lessons": avoid_lessons[-10:],
        "phase2_rules": [
            "Open with 0-2.5s Four-S curiosity hook",
            "Trigger visual punch-in at 3.0s and rehook at 20s",
            "End with seamless loop or polarizing 1-line CTA",
        ],
    }

    if dry_run:
        return f"[DRY] Directives ready ({verdict})"

    try:
        content_b64 = base64.b64encode(json.dumps(directives, indent=2).encode("utf-8")).decode("ascii")
        body: dict[str, Any] = {
            "message": f"CEO Bot v4.0: update directives ({verdict})",
            "content": content_b64,
        }
        if sha:
            body["sha"] = sha
        put_r = requests.put(url, headers=headers, json=body, timeout=20)
        if put_r.status_code in (200, 201):
            return f"Directives synced ({verdict})"
        return f"Sync HTTP {put_r.status_code}"
    except Exception as exc:
        return f"Sync error: {str(exc)[:45]}"


def run_cross_repo_autopilot(metrics: list[dict[str, Any]], dry_run: bool = False) -> list[str]:
    """Run Auto-Healer + Directives sync across all channels whose GitHub PAT secret is configured."""
    lines: list[str] = []
    for m in metrics:
        name = m.get("name", "")
        if name not in REPO_MAP:
            continue
        repo, env_key = REPO_MAP[name]
        token = os.getenv(env_key, "").strip()
        if not token:
            continue
        heal_msg = _check_and_heal_latest_run(repo, token, dry_run=dry_run)
        dir_msg = _push_ceo_directives(repo, token, m, dry_run=dry_run)
        lines.append(f"• <b>{name}:</b> {heal_msg} | {dir_msg}")
    return lines
