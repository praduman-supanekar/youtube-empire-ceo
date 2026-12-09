"""Master Empire CEO v6.1 — Governed Cross-Repo Auto-Directives (Anti-Slop + 8-Niche Radar Bridge) & Safe Auto-Healer.
Respects Emergency Stop, Feature Flags, 4-Level Permission Policy, Idempotency Keys, and Decision Journal."""

from __future__ import annotations

import base64
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

from src.audit_trail import append_audit_event
from src.autonomy_governor import authorize_autonomous_action
from src.decision_engine import compute_confidence, has_executed, record_decision
from src.security_guard import (
    get_feature_flags,
    is_emergency_stopped,
    redact_secrets,
    sanitize_untrusted_text,
)

DEFAULT_GH_OWNER = os.getenv("GH_OWNER", "praduman-supanekar").strip() or "praduman-supanekar"

REPO_MAP: dict[str, tuple[str, str]] = {
    "PanchamDocs":     (f"{DEFAULT_GH_OWNER}/daily-shorts-bot", "GH_PAT_PRADUMAN"),
    "DoggoLogic":      (f"{DEFAULT_GH_OWNER}/doggo-banter-bot", "GH_PAT_PRADUMAN"),
    "MidnightPOV":     (f"{DEFAULT_GH_OWNER}/midnight-pov-shorts", "GH_PAT_PRADUMAN"),
    "ThePancham":      (f"{DEFAULT_GH_OWNER}/horror-stories-bot", "GH_PAT_PRADUMAN"),
    "Inside & Beyond": (f"{DEFAULT_GH_OWNER}/inside-and-beyond-bot", "GH_PAT_PRADUMAN"),
    "FlickMind":       (f"{DEFAULT_GH_OWNER}/flickmind-recaps-bot", "GH_PAT_PRADUMAN"),
    "Roughly Smart":   (f"{DEFAULT_GH_OWNER}/roughly-smart-bot", "GH_PAT_PRADUMAN"),
    "BloxTwist":       (f"{DEFAULT_GH_OWNER}/bloxcine-telegram-youtube-factory", "GH_PAT_PRADUMAN"),
}


def _resolve_gh_token(preferred_env: str) -> str:
    """Resolve GitHub PAT across migrated praduman-supanekar and legacy env variable names."""
    for env_name in (preferred_env, "GH_PAT", "GH_PAT_PANCHAM2008", "GITHUB_TOKEN"):
        val = os.getenv(env_name, "").strip()
        if val:
            return val
    return ""


def _gh_headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "YouTube-Empire-CEO-v6.1-AntiSlopBridge",
    }


def _load_radar_for_channel(channel_name: str) -> dict[str, Any]:
    radar_path = Path("data/opportunity_radar.json")
    if not radar_path.exists():
        return {}
    try:
        data = json.loads(radar_path.read_text(encoding="utf-8"))
        ch_op = (data.get("channel_opportunities") or {}).get(channel_name) or {}
        if not ch_op:
            return {}
        return {
            "niche_label": ch_op.get("niche_label", channel_name),
            "recommended_angle": sanitize_untrusted_text(ch_op.get("recommended_directive_angle", ""), max_len=140),
            "top_outliers": ch_op.get("top_outliers", [])[:2],
            "originality_rule": "NEVER copy competitor script or visuals — create a 100% original angle inspired by this niche demand.",
        }
    except Exception:
        return {}


def _check_and_heal_latest_run(name: str, repo: str, token: str, dry_run: bool = False) -> str:
    flags = get_feature_flags()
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
                record_decision(
                    channel=name, trigger="nightly_health", problem=f"Run #{run_id} failed attempt {attempt}",
                    chosen_action="escalate_to_owner", permission_level="LEVEL_1_AUTONOMOUS",
                    confidence=0.92, reason="Repeat failure — blind retry stopped", result="Escalated", dry_run=dry_run
                )
                return f"⚠️ Repeat Fail (Attempt {attempt}) — Code check needed!"
            ok_gov, _ = authorize_autonomous_action(actor="cross_repo_manager", action="safe_transient_retry", target=repo, dry_run=dry_run)
            if not flags.get("auto_retry_enabled", True) or not ok_gov:
                return f"⏸️ Retry paused by policy (run #{run_id})"
            idem_key = f"retry:{repo}:{run_id}"
            if has_executed(idem_key):
                return f"ℹ️ Already retried run #{run_id}"
            if dry_run:
                return f"[DRY] Would auto-retry run #{run_id}"
            rr = requests.post(
                f"https://api.github.com/repos/{repo}/actions/runs/{run_id}/rerun-failed-jobs",
                headers=_gh_headers(token),
                timeout=20,
            )
            res_msg = f"🔄 Auto-Retried failed run #{run_id}" if rr.status_code in (201, 202, 204) else f"⚠️ Retry HTTP {rr.status_code}"
            record_decision(
                channel=name, trigger="nightly_health", problem=f"Run #{run_id} {conclusion} on attempt 1",
                chosen_action="safe_transient_retry", permission_level="LEVEL_1_AUTONOMOUS",
                confidence=0.80, reason="Single safe retry permitted by policy", result=res_msg,
                idempotency_key=idem_key, dry_run=dry_run
            )
            return res_msg
        return f"Status: {conclusion}"
    except Exception as exc:
        return f"Check error: {redact_secrets(str(exc))[:50]}"


def _push_ceo_directives(name: str, repo: str, token: str, metric: dict[str, Any], dry_run: bool = False) -> str:
    flags = get_feature_flags()
    ok_gov, _ = authorize_autonomous_action(actor="cross_repo_manager", action="update_ceo_directives", target=repo, dry_run=dry_run)
    if not flags.get("auto_directives_enabled", True) or not ok_gov:
        return "Directives paused by policy"

    conf, conf_reason = compute_confidence(
        bool(metric.get("api_ok", True)),
        bool(metric.get("sync_lag", False)),
        int(metric.get("video_count") or 0),
    )
    if conf < 0.35:
        return f"Directives deferred (low confidence {conf}: {conf_reason})"

    today_key = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    idem_key = f"directives:{repo}:{today_key}"
    if not dry_run and has_executed(idem_key):
        return "Directives already synced today"

    path = "config/ceo_directives.json"
    url = f"https://api.github.com/repos/{repo}/contents/{path}"
    headers = _gh_headers(token)

    existing_data: dict[str, Any] = {"winner_hooks": [], "avoid_lessons": [], "banned_topics": []}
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
    latest_title = sanitize_untrusted_text(metric.get("latest_title") or "", max_len=120)

    winner_hooks = list(existing_data.get("winner_hooks") or [])
    avoid_lessons = list(existing_data.get("avoid_lessons") or [])
    banned_topics = list(existing_data.get("banned_topics") or [])

    verdict = "NORMAL"
    if latest_title and latest_views >= max(50, avg_views * 2.0):
        verdict = "HIT (2x+)"
        if latest_title not in winner_hooks:
            winner_hooks.append(latest_title)
    elif latest_title and latest_views <= max(5, avg_views * 0.35) and metric.get("uploaded_today") and not metric.get("sync_lag"):
        verdict = "LOW (<=0.35x)"
        lesson = f"Avoid slow hook style similar to: {latest_title[:70]}"
        if lesson not in avoid_lessons:
            avoid_lessons.append(lesson)

    # Merge Anti-AI-Slop Watchdog auto-banned topics & warnings directly into channel directives
    for term in metric.get("auto_banned_topics") or []:
        t_clean = sanitize_untrusted_text(str(term), max_len=48).strip().lower()
        if t_clean and t_clean not in banned_topics:
            banned_topics.append(t_clean)
    for w_lesson in metric.get("watchdog_avoid_lessons") or []:
        w_clean = sanitize_untrusted_text(str(w_lesson), max_len=140).strip()
        if w_clean and w_clean not in avoid_lessons:
            avoid_lessons.append(w_clean)

    radar_op = _load_radar_for_channel(name)
    radar_hint = str(radar_op.get("recommended_angle") or "").strip()
    slop_risk = str((metric.get("slop_audit") or {}).get("slop_risk") or "LOW")

    directives = {
        "schema_version": "6.1.0-antislop-bridge",
        "updated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "channel": name,
        "confidence": conf,
        "confidence_reason": conf_reason,
        "latest_verdict": verdict,
        "slop_risk": slop_risk,
        "latest_views": latest_views,
        "avg_views": round(avg_views, 1),
        "banned_topics": banned_topics[-20:],
        "winner_hooks": winner_hooks[-10:],
        "avoid_lessons": avoid_lessons[-12:],
        "radar_hint": radar_hint,
        "radar_opportunity": radar_op,
        "phase2_rules": [
            "Open with 0-2.5s Four-S curiosity hook",
            "Trigger visual punch-in at 3.0s and rehook at 20s",
            "End with seamless loop or polarizing 1-line CTA",
            "Rotate pillar, visual style, and voice every upload — zero consecutive repeats",
        ],
    }

    if dry_run:
        return f"[DRY] Directives + AntiSlop ready ({verdict}, slop={slop_risk}, bans={len(directives['banned_topics'])}, conf={conf})"

    try:
        content_b64 = base64.b64encode(json.dumps(directives, indent=2, ensure_ascii=False).encode("utf-8")).decode("ascii")
        body: dict[str, Any] = {
            "message": f"CEO v6.1: sync anti-slop directives & radar ({verdict}, slop={slop_risk}, conf={conf})",
            "content": content_b64,
        }
        if sha:
            body["sha"] = sha
        put_r = requests.put(url, headers=headers, json=body, timeout=20)
        res_msg = (
            f"Directives + AntiSlop synced ({verdict}, slop={slop_risk}, bans={len(directives['banned_topics'])})"
            if put_r.status_code in (200, 201)
            else f"Sync HTTP {put_r.status_code}"
        )
        record_decision(
            channel=name, trigger="preflight_or_nightly_directives", problem=f"Latest video verdict={verdict}, slop={slop_risk}",
            chosen_action="update_ceo_directives", permission_level="LEVEL_2_CONTROLLED",
            confidence=conf, reason=conf_reason, result=res_msg, idempotency_key=idem_key, dry_run=dry_run
        )
        return res_msg
    except Exception as exc:
        return f"Sync error: {redact_secrets(str(exc))[:45]}"


def run_cross_repo_autopilot(metrics: list[dict[str, Any]], dry_run: bool = False) -> list[str]:
    if is_emergency_stopped():
        for _ch, (_rp, _) in REPO_MAP.items():
            append_audit_event(actor="cross_repo_manager", action="emergency_stop_enforce", target=_rp, permission_level="LEVEL_1_AUTONOMOUS", result="Verified write-blocked", dry_run=dry_run)
        return [f"🛑 <b>EMERGENCY STOP VERIFIED ({len(REPO_MAP)}/8 repos write-blocked):</b> All retries &amp; directives paused. Send /resume on Telegram to re-enable."]
    lines: list[str] = []
    for m in metrics:
        name = m.get("name", "")
        if name not in REPO_MAP:
            continue
        repo, env_key = REPO_MAP[name]
        token = _resolve_gh_token(env_key)
        if not token:
            continue
        heal_msg = _check_and_heal_latest_run(name, repo, token, dry_run=dry_run)
        dir_msg = _push_ceo_directives(name, repo, token, m, dry_run=dry_run)
        lines.append(f"• <b>{name}:</b> {heal_msg} | {dir_msg}")
    return lines
