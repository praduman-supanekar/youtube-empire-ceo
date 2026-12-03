"""Analytics v2 - Phase A (read-only): real Shorts retention and growth data.

Uses the free YouTube Analytics API (yt-analytics.readonly) with SEPARATE refresh tokens
(YTA_TOKEN_*), so the existing upload/Data-API tokens are never touched.

Never raises into main(): every failure becomes a short status code per channel.
Output: data/analytics_v2.json (latest) + data/analytics_v2_history.json (trend base for Phase C).
"""
from __future__ import annotations

import json
import os
import re
import statistics
import time
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path
from typing import Any

import requests

from src.security_guard import get_feature_flags, redact_secrets, sanitize_untrusted_text

OAUTH_TOKEN_URL = "https://oauth2.googleapis.com/token"
ANALYTICS_URL = "https://youtubeanalytics.googleapis.com/v2/reports"
VIDEOS_URL = "https://www.googleapis.com/youtube/v3/videos"

OUT_PATH = Path("data/analytics_v2.json")
HISTORY_PATH = Path("data/analytics_v2_history.json")

WINDOW_DAYS = 28
MIN_VIDEOS_FOR_VERDICT = 5
MIN_VIEWS_PER_VIDEO = 30

# channel name -> secret holding the Analytics refresh token
ANALYTICS_TOKEN_ENV = {
    "PanchamDocs": "YTA_TOKEN_DOCS",
    "DoggoLogic": "YTA_TOKEN_DOGGO",
    "MidnightPOV": "YTA_TOKEN_POV",
    "ThePancham": "YTA_TOKEN_HORROR",
    "Inside & Beyond": "YTA_TOKEN_SCIENCE",
    "FlickMind": "YTA_TOKEN_FLICKMIND",
    "Roughly Smart": "YTA_TOKEN_ROUGHLY",
    "BloxTwist": "YTA_TOKEN_BLOXTWIST",
}

TOTAL_METRICS = "views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,likes,comments,shares,subscribersGained,subscribersLost"
VIDEO_METRICS_RICH = "views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,likes,comments,shares,subscribersGained"
VIDEO_METRICS_CORE = "views,estimatedMinutesWatched,averageViewDuration,likes,comments,shares,subscribersGained"


class AnalyticsError(RuntimeError):
    """Short, secret-free error. `code` is what the Telegram report shows."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code


# ----------------------------------------------------------------------------- HTTP

def _error_from_response(r: requests.Response) -> AnalyticsError:
    reason = ""
    try:
        err = (r.json() or {}).get("error", {})
        if isinstance(err, dict):
            errs = err.get("errors") or []
            reason = (errs[0].get("reason") if errs and isinstance(errs[0], dict) else "") or str(err.get("status") or "")
    except Exception:
        reason = ""
    reason = redact_secrets(reason)[:60]
    code = {400: "bad_request", 401: "unauthorized", 403: "forbidden", 429: "rate_limited"}.get(
        r.status_code, "server_error" if r.status_code >= 500 else f"http_{r.status_code}"
    )
    return AnalyticsError(code, reason)


def _get(url: str, token: str, params: dict[str, Any]) -> dict[str, Any]:
    r = None
    for attempt in (1, 2):
        try:
            r = requests.get(url, headers={"Authorization": f"Bearer {token}"}, params=params, timeout=25)
        except requests.RequestException as e:
            raise AnalyticsError("network", type(e).__name__)
        if r.status_code in (429, 500, 502, 503) and attempt == 1:
            time.sleep(2)
            continue
        break
    if r.status_code == 200:
        return r.json()
    raise _error_from_response(r)


def get_access_token(client_id: str, client_secret: str, refresh_token: str) -> str:
    try:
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
    except requests.RequestException as e:
        raise AnalyticsError("network", type(e).__name__)
    if r.status_code != 200:
        why = ""
        try:
            why = str((r.json() or {}).get("error", ""))[:40]  # e.g. invalid_grant
        except Exception:
            pass
        raise AnalyticsError("oauth_failed", f"HTTP {r.status_code} {why}".strip())
    tok = (r.json() or {}).get("access_token")
    if not tok:
        raise AnalyticsError("oauth_failed", "no access_token")
    return tok


# ----------------------------------------------------------------------------- reports

def _rows(resp: dict[str, Any]) -> list[dict[str, Any]]:
    names = [h.get("name") for h in resp.get("columnHeaders", [])]
    return [dict(zip(names, row)) for row in resp.get("rows") or []]


def date_window(days: int = WINDOW_DAYS, now: datetime | None = None) -> tuple[str, str]:
    """Analytics data lags ~2 days; the window ends yesterday (UTC)."""
    now = now or datetime.now(timezone.utc)
    end = now.date() - timedelta(days=1)
    start = end - timedelta(days=days - 1)
    return start.isoformat(), end.isoformat()


def fetch_channel_totals(token: str, start: str, end: str) -> dict[str, float]:
    rows = _rows(_get(ANALYTICS_URL, token, {
        "ids": "channel==MINE", "startDate": start, "endDate": end, "metrics": TOTAL_METRICS,
    }))
    r = rows[0] if rows else {}
    return {
        "views": int(r.get("views") or 0),
        "minutes_watched": int(r.get("estimatedMinutesWatched") or 0),
        "avg_duration_sec": round(float(r.get("averageViewDuration") or 0), 1),
        "avg_view_pct": round(float(r.get("averageViewPercentage") or 0), 1),
        "likes": int(r.get("likes") or 0),
        "comments": int(r.get("comments") or 0),
        "shares": int(r.get("shares") or 0),
        "subs_gained": int(r.get("subscribersGained") or 0),
        "subs_lost": int(r.get("subscribersLost") or 0),
    }


def fetch_traffic_sources(token: str, start: str, end: str) -> dict[str, Any]:
    rows = _rows(_get(ANALYTICS_URL, token, {
        "ids": "channel==MINE", "startDate": start, "endDate": end,
        "dimensions": "insightTrafficSourceType", "metrics": "views", "sort": "-views",
    }))
    return summarize_traffic(rows)


def summarize_traffic(rows: list[dict[str, Any]]) -> dict[str, Any]:
    total = sum(int(r.get("views") or 0) for r in rows)
    if total <= 0:
        return {"shorts_feed_pct": 0.0, "top_sources": []}
    shares = [(str(r.get("insightTrafficSourceType")), int(r.get("views") or 0)) for r in rows]
    shares.sort(key=lambda x: -x[1])
    shorts = sum(v for k, v in shares if k == "SHORTS")
    return {
        "shorts_feed_pct": round(shorts * 100.0 / total, 1),
        "top_sources": [{"source": k, "pct": round(v * 100.0 / total, 1)} for k, v in shares[:3]],
    }


def fetch_top_videos(token: str, start: str, end: str) -> list[dict[str, Any]]:
    """Top videos. Tries the rich metric set first, then falls back (API combos differ by channel type)."""
    last: AnalyticsError | None = None
    for metrics in (VIDEO_METRICS_RICH, VIDEO_METRICS_CORE):
        for max_results in (50, 10):
            try:
                resp = _get(ANALYTICS_URL, token, {
                    "ids": "channel==MINE", "startDate": start, "endDate": end,
                    "dimensions": "video", "metrics": metrics, "sort": "-views", "maxResults": max_results,
                })
            except AnalyticsError as e:
                if e.code != "bad_request":
                    raise
                last = e
                continue
            out = []
            for r in _rows(resp):
                out.append({
                    "video_id": str(r.get("video")),
                    "views": int(r.get("views") or 0),
                    "avg_duration_sec": round(float(r.get("averageViewDuration") or 0), 1),
                    "avp": (round(float(r["averageViewPercentage"]), 1) if r.get("averageViewPercentage") is not None else None),
                    "likes": int(r.get("likes") or 0),
                    "shares": int(r.get("shares") or 0),
                    "subs_gained": int(r.get("subscribersGained") or 0),
                })
            return out
    raise last or AnalyticsError("bad_request")


_DUR = re.compile(r"^PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$")


def parse_iso_duration(s: str) -> int:
    m = _DUR.match(s or "")
    if not m:
        return 0
    h, mi, se = (int(x or 0) for x in m.groups())
    return h * 3600 + mi * 60 + se


def fetch_video_meta(token: str, ids: list[str]) -> dict[str, dict[str, Any]]:
    meta: dict[str, dict[str, Any]] = {}
    for i in range(0, len(ids), 50):
        resp = _get(VIDEOS_URL, token, {"part": "snippet,contentDetails", "id": ",".join(ids[i:i + 50])})
        for it in resp.get("items", []):
            meta[it["id"]] = {
                "title": sanitize_untrusted_text(it.get("snippet", {}).get("title", ""), max_len=80),
                "duration_sec": parse_iso_duration(it.get("contentDetails", {}).get("duration", "")),
            }
    return meta


# ----------------------------------------------------------------------------- analysis

def classify_videos(videos: list[dict[str, Any]], min_videos: int = MIN_VIDEOS_FOR_VERDICT,
                    min_views: int = MIN_VIEWS_PER_VIDEO) -> dict[str, Any]:
    """Winners/weak by view-percentage vs the channel's own median. Small samples get NO verdict."""
    rated = []
    for v in videos:
        avp = v.get("avp")
        if avp is None and v.get("duration_sec"):
            avp = round(v["avg_duration_sec"] * 100.0 / v["duration_sec"], 1)
        if avp is not None and v.get("views", 0) >= min_views:
            rated.append({**v, "avp": avp})
    if len(rated) < min_videos:
        return {"status": "insufficient_data", "eligible": len(rated), "needed": min_videos, "winners": [], "weak": []}

    med = statistics.median(v["avp"] for v in rated)
    pick = lambda v: {k: v.get(k) for k in ("video_id", "title", "views", "avp", "avg_duration_sec", "subs_gained")}
    winners = [v for v in rated if v["avp"] >= med * 1.25 and v["avp"] - med >= 5]
    weak = [v for v in rated if v["avp"] <= med * 0.7 and med - v["avp"] >= 5]
    winners.sort(key=lambda v: -v["avp"])
    weak.sort(key=lambda v: v["avp"])
    return {
        "status": "ok", "eligible": len(rated), "needed": min_videos, "median_avp": round(med, 1),
        "winners": [pick(v) for v in winners[:3]], "weak": [pick(v) for v in weak[:3]],
    }


def analyze_channel(access_token: str, now: datetime | None = None, days: int = WINDOW_DAYS) -> dict[str, Any]:
    start, end = date_window(days, now)
    result: dict[str, Any] = {"window_days": days, "start": start, "end": end}
    result["totals"] = fetch_channel_totals(access_token, start, end)  # failure here = channel error

    try:
        result["traffic"] = fetch_traffic_sources(access_token, start, end)
    except AnalyticsError as e:
        result["traffic"] = None
        result["traffic_error"] = e.code

    try:
        vids = fetch_top_videos(access_token, start, end)
        try:
            meta = fetch_video_meta(access_token, [v["video_id"] for v in vids])
        except AnalyticsError:
            meta = {}
        for v in vids:
            m = meta.get(v["video_id"], {})
            v["title"] = m.get("title", "")
            v["duration_sec"] = m.get("duration_sec", 0)
        result["verdict"] = classify_videos(vids)
    except AnalyticsError as e:
        result["verdict"] = {"status": "unavailable", "error": e.code, "winners": [], "weak": []}
    return result


# ----------------------------------------------------------------------------- orchestration

def _history_append(per_channel: dict[str, Any], today: str) -> None:
    try:
        hist = json.loads(HISTORY_PATH.read_text(encoding="utf-8")) if HISTORY_PATH.exists() else {}
    except Exception:
        hist = {}
    snaps = [s for s in hist.get("snapshots", []) if s.get("date_utc") != today]
    snaps.append({
        "date_utc": today,
        "channels": {
            n: {
                "views": d["totals"]["views"], "avg_view_pct": d["totals"]["avg_view_pct"],
                "avg_duration_sec": d["totals"]["avg_duration_sec"], "subs_gained": d["totals"]["subs_gained"],
                "shorts_feed_pct": (d.get("traffic") or {}).get("shorts_feed_pct"),
            }
            for n, d in per_channel.items() if d.get("totals")
        },
    })
    HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    HISTORY_PATH.write_text(json.dumps({"snapshots": snaps[-90:]}, indent=2), encoding="utf-8")


def _channel_line(name: str, d: dict[str, Any]) -> list[str]:
    t, tr, vd = d["totals"], d.get("traffic") or {}, d.get("verdict") or {}
    line = (f"• <b>{escape(name)}</b>: View% <b>{t['avg_view_pct']:.0f}%</b> | Watch <b>{t['avg_duration_sec']:.0f}s</b>"
            f" | Subs <b>+{t['subs_gained']}</b>")
    if tr:
        line += f" | Shorts feed <b>{tr.get('shorts_feed_pct', 0):.0f}%</b>"
    if vd.get("status") == "insufficient_data":
        line += f" | 🧪 डेटा कमी {vd['eligible']}/{vd['needed']}"
    lines = [line]
    if vd.get("winners"):
        w = vd["winners"][0]
        lines.append(f"   🏆 {escape(w.get('title') or w['video_id'])[:60]} ({w['avp']:.0f}%)")
    return lines


def run_analytics_v2(metrics: list[dict[str, Any]], dry_run: bool = False, now: datetime | None = None) -> dict[str, Any]:
    flags = get_feature_flags()
    if flags.get("emergency_stop") or not flags.get("analytics_v2_enabled", True):
        return {"status": "disabled", "configured": 0, "ok": 0, "errors": {}, "report_lines": []}

    client_id = (os.getenv("YTA_CLIENT_ID") or os.getenv("YOUTUBE_CLIENT_ID") or "").strip()
    client_secret = (os.getenv("YTA_CLIENT_SECRET") or os.getenv("YOUTUBE_CLIENT_SECRET") or "").strip()
    now = now or datetime.now(timezone.utc)

    per_channel: dict[str, Any] = {}
    errors: dict[str, str] = {}
    configured = 0
    for name, env in ANALYTICS_TOKEN_ENV.items():
        refresh = os.getenv(env, "").strip()
        if not refresh:
            continue
        configured += 1
        try:
            if not client_id or not client_secret:
                raise AnalyticsError("oauth_failed", "client id/secret missing")
            token = get_access_token(client_id, client_secret, refresh)
            per_channel[name] = analyze_channel(token, now=now)
        except AnalyticsError as e:
            errors[name] = str(e)
        except Exception as e:  # never break the nightly run
            errors[name] = f"unexpected_{type(e).__name__}"

    if configured == 0:
        return {"status": "not_configured", "configured": 0, "ok": 0, "errors": {}, "report_lines": [
            "• Analytics v2: अजून कॉन्फिगर नाही (YTA_TOKEN_* सिक्रेट्स जोडा)."]}

    for m in metrics:
        d = per_channel.get(m.get("name"))
        if d:
            m["analytics"] = {**d["totals"], "verdict_status": d["verdict"].get("status")}

    lines = [f"• Window: {WINDOW_DAYS} दिवस (डेटा ~2 दिवस उशिरा) | Connected: <b>{len(per_channel)}/{configured}</b>"]
    for name in ANALYTICS_TOKEN_ENV:
        if name in per_channel:
            lines += _channel_line(name, per_channel[name])
        elif name in errors:
            lines.append(f"• <b>{escape(name)}</b>: ⚠️ Analytics {escape(errors[name])}")

    if not dry_run and per_channel:
        payload = {
            "generated_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "window_days": WINDOW_DAYS,
            "channels": per_channel,
            "errors": errors,
        }
        OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
        OUT_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        _history_append(per_channel, now.date().isoformat())

    return {"status": "ok" if per_channel else "error", "configured": configured, "ok": len(per_channel),
            "errors": errors, "report_lines": lines}
