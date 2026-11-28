import json
import os
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path
import requests

IST = timezone(timedelta(hours=5, minutes=30))
HISTORY_PATH = Path("data/empire_history.json")
YT_BASE = "https://www.googleapis.com/youtube/v3"
OAUTH_TOKEN_URL = "https://oauth2.googleapis.com/token"

# All 6 active channels mapped directly to Pancham's GitHub OAuth Secrets
CHANNELS = [
    {
        "name": "PanchamDocs",
        "token_env": "YT_TOKEN_DOCS",
        "niche": "Untold Documentary 3D",
        "schedule_ist": "6:15 PM IST",
        "repo": "panchamsupanekar/daily-shorts-bot",
    },
    {
        "name": "DoggoLogic",
        "token_env": "YT_TOKEN_DOGGO",
        "niche": "2-Dog Comedy Banter",
        "schedule_ist": "6:45 PM IST",
        "repo": "theuntolditihasofficial-ship-it/doggo-banter-bot",
    },
    {
        "name": "MidnightPOV",
        "token_env": "YT_TOKEN_POV",
        "niche": "Music-Only Deep POV (9.5s)",
        "schedule_ist": "7:15 PM IST",
        "repo": "theuntolditihasofficial-ship-it/midnight-pov-shorts",
    },
    {
        "name": "ThePancham",
        "token_env": "YT_TOKEN_HORROR",
        "niche": "Psychological Horror (40s)",
        "schedule_ist": "8:00 PM IST",
        "repo": "pradumansupanekar/horror-stories-bot",
    },
    {
        "name": "Inside & Beyond",
        "token_env": "YT_TOKEN_SCIENCE",
        "niche": "Extreme Science 3D",
        "schedule_ist": "8:30 PM IST",
        "repo": "pradumansupanekar/inside-and-beyond-bot",
    },
    {
        "name": "FlickMind",
        "token_env": "YT_TOKEN_FLICKMIND",
        "niche": "Face-Locked Thriller Recaps",
        "schedule_ist": "9:00 PM IST",
        "repo": "pancham2008/flickmind-recaps-bot",
    },
]

GEMINI_MODELS = ("gemini-3.8-flash", "gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-2.5-pro")
GROQ_MODELS = ("openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b", "llama-3.3-70b-versatile")


def load_history() -> dict:
    if HISTORY_PATH.exists():
        try:
            return json.loads(HISTORY_PATH.read_text(encoding="utf-8"))
        except Exception:
            return {"snapshots": []}
    return {"snapshots": []}


def save_history(history: dict) -> None:
    HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    history["snapshots"] = history.get("snapshots", [])[-60:]
    HISTORY_PATH.write_text(json.dumps(history, indent=2), encoding="utf-8")


def get_access_token(client_id: str, client_secret: str, refresh_token: str) -> str:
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
        raise RuntimeError(f"OAuth token refresh failed ({r.status_code}): {r.text[:160]}")
    token = r.json().get("access_token")
    if not token:
        raise RuntimeError("No access_token in OAuth response")
    return token


def yt_get(endpoint: str, params: dict, access_token: str) -> dict:
    r = requests.get(
        f"{YT_BASE}/{endpoint}",
        params=params,
        headers={"Authorization": f"Bearer {access_token}"},
        timeout=20,
    )
    if r.status_code != 200:
        raise RuntimeError(f"YouTube API {endpoint} failed ({r.status_code}): {r.text[:160]}")
    return r.json()


def fetch_my_channel(access_token: str) -> dict | None:
    data = yt_get(
        "channels",
        {"part": "snippet,statistics,contentDetails", "mine": "true"},
        access_token,
    )
    items = data.get("items", [])
    return items[0] if items else None


def fetch_recent_videos(uploads_playlist_id: str, access_token: str, max_results: int = 5) -> list[dict]:
    if not uploads_playlist_id:
        return []
    pl = yt_get(
        "playlistItems",
        {
            "part": "snippet,contentDetails,status",
            "playlistId": uploads_playlist_id,
            "maxResults": max_results,
        },
        access_token,
    )
    video_ids = [
        item["contentDetails"]["videoId"]
        for item in pl.get("items", [])
        if item.get("contentDetails", {}).get("videoId")
    ]
    if not video_ids:
        return []

    vids = yt_get(
        "videos",
        {
            "part": "snippet,statistics,status",
            "id": ",".join(video_ids),
        },
        access_token,
    )
    results = []
    for v in vids.get("items", []):
        st = v.get("statistics", {})
        sn = v.get("snippet", {})
        status = v.get("status", {})
        results.append(
            {
                "id": v["id"],
                "title": sn.get("title", "Untitled"),
                "published_at": sn.get("publishedAt", ""),
                "privacy": status.get("privacyStatus", "unknown"),
                "views": int(st.get("viewCount", 0)),
                "likes": int(st.get("likeCount", 0)),
                "comments": int(st.get("commentCount", 0)),
            }
        )
    return results


def parse_iso_utc(ts: str) -> datetime | None:
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except Exception:
        return None


def collect_empire_metrics(client_id: str, client_secret: str, prev_channels: dict) -> list[dict]:
    now_utc = datetime.now(timezone.utc)
    report = []

    for ch in CHANNELS:
        refresh_token = os.getenv(ch["token_env"], "").strip()
        if not refresh_token:
            report.append(
                {
                    "name": ch["name"],
                    "token_env": ch["token_env"],
                    "niche": ch["niche"],
                    "schedule_ist": ch["schedule_ist"],
                    "status": "ERROR",
                    "error": f"Secret {ch['token_env']} is empty",
                }
            )
            continue

        try:
            access_token = get_access_token(client_id, client_secret, refresh_token)
            item = fetch_my_channel(access_token)
            if not item:
                raise RuntimeError("No channel found for this OAuth token")

            snippet = item.get("snippet", {})
            handle = snippet.get("customUrl") or snippet.get("title") or ch["name"]
            stats = item.get("statistics", {})
            uploads_pl = (
                item.get("contentDetails", {})
                .get("relatedPlaylists", {})
                .get("uploads", "")
            )
            subs = int(stats.get("subscriberCount", 0))
            total_views = int(stats.get("viewCount", 0))
            video_count = int(stats.get("videoCount", 0))

            recent_videos = fetch_recent_videos(uploads_pl, access_token, max_results=5)
        except Exception as e:
            report.append(
                {
                    "name": ch["name"],
                    "token_env": ch["token_env"],
                    "niche": ch["niche"],
                    "schedule_ist": ch["schedule_ist"],
                    "status": "ERROR",
                    "error": str(e),
                }
            )
            continue

        prev = prev_channels.get(ch["name"], {})
        delta_views = total_views - int(prev.get("total_views", total_views))
        delta_subs = subs - int(prev.get("subs", subs))
        delta_videos = video_count - int(prev.get("video_count", video_count))

        hours_since_last = None
        latest_video = recent_videos[0] if recent_videos else None
        if latest_video:
            pub_dt = parse_iso_utc(latest_video["published_at"])
            if pub_dt:
                hours_since_last = round((now_utc - pub_dt).total_seconds() / 3600.0, 1)

        if hours_since_last is None:
            upload_health = "NO_VIDEOS"
        elif latest_video and latest_video.get("privacy") != "public":
            upload_health = f"NOT_PUBLIC ({latest_video.get('privacy')}, {hours_since_last}h ago)"
        elif hours_since_last <= 26.0:
            upload_health = "OK"
        else:
            upload_health = f"MISSED ({hours_since_last}h ago)"

        top_recent = max(recent_videos, key=lambda x: x["views"]) if recent_videos else None

        report.append(
            {
                "name": ch["name"],
                "handle": handle,
                "niche": ch["niche"],
                "schedule_ist": ch["schedule_ist"],
                "repo": ch["repo"],
                "status": "OK",
                "subs": subs,
                "total_views": total_views,
                "video_count": video_count,
                "delta_views_24h": delta_views,
                "delta_subs_24h": delta_subs,
                "delta_videos_24h": delta_videos,
                "upload_health": upload_health,
                "hours_since_last": hours_since_last,
                "latest_video": latest_video,
                "top_recent_video": top_recent,
                "recent_videos": recent_videos[:3],
            }
        )

    return report


def _compact_metrics_for_llm(metrics: list[dict]) -> list[dict]:
    compact = []
    for m in metrics:
        if m["status"] != "OK":
            compact.append({"name": m["name"], "status": "ERROR", "error": m.get("error", "")[:120]})
            continue
        lv = m.get("latest_video") or {}
        compact.append(
            {
                "name": m["name"],
                "niche": m["niche"],
                "views": m["total_views"],
                "delta_24h": m["delta_views_24h"],
                "subs": m["subs"],
                "health": m["upload_health"],
                "latest": {"title": lv.get("title", "")[:55], "views": lv.get("views", 0), "privacy": lv.get("privacy", "")},
            }
        )
    return compact


def generate_ceo_analysis(metrics: list[dict]) -> str:
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    compact_json = json.dumps(_compact_metrics_for_llm(metrics), indent=2)

    prompt = (
        "You are the Master Empire CEO AI managing Pancham's 6 autonomous USA/Global YouTube Shorts channels. "
        "Review today's compact metrics JSON below and write a crisp, practical, no-fluff CEO brief in simple Hinglish/English "
        "(under 1,100 characters) with EXACTLY 4 short sections:\n"
        "1. WINNER OF THE DAY: Which channel/video performed best & why.\n"
        "2. ALERTS / PROBLEMS: Any missed uploads (>26h), stuck private/unlisted videos, errors, or flat channels.\n"
        "3. DO TOMORROW (1-2 actions): Concrete, specific change to improve views/retention.\n"
        "4. DO NOT TOUCH: What is working well and should stay untouched.\n\n"
        f"METRICS JSON:\n{compact_json}"
    )

    errors = []

    if gemini_key:
        for model in GEMINI_MODELS:
            try:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}"
                payload = {
                    "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                    "generationConfig": {"temperature": 0.4, "maxOutputTokens": 600},
                }
                r = requests.post(url, json=payload, timeout=30)
                if r.status_code == 200:
                    data = r.json()
                    parts = (data.get("candidates") or [{}])[0].get("content", {}).get("parts") or []
                    text = "".join(str(p.get("text", "")) for p in parts).strip()
                    if text:
                        print(f"[OK] CEO Analysis generated via Gemini ({model})")
                        return text
                else:
                    msg = f"Gemini:{model} HTTP {r.status_code}"
                    print(f"[WARN] {msg}: {r.text[:160]}")
                    errors.append(msg)
            except Exception as e:
                print(f"[WARN] Gemini:{model} exception: {e}")
                errors.append(f"Gemini:{model} err")

    if groq_key:
        for model in GROQ_MODELS:
            try:
                r = requests.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {groq_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": model,
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": 0.4,
                        "max_tokens": 600,
                    },
                    timeout=30,
                )
                if r.status_code == 200:
                    text = r.json()["choices"][0]["message"]["content"].strip()
                    if text:
                        print(f"[OK] CEO Analysis generated via Groq ({model})")
                        return text
                else:
                    msg = f"Groq:{model} HTTP {r.status_code}"
                    print(f"[WARN] {msg}: {r.text[:160]}")
                    errors.append(msg)
            except Exception as e:
                print(f"[WARN] Groq:{model} exception: {e}")
                errors.append(f"Groq:{model} err")

    # Deterministic fallback summary if both LLM APIs are temporarily unavailable
    ok_list = [m for m in metrics if m["status"] == "OK"]
    best = max(ok_list, key=lambda x: (x.get("latest_video") or {}).get("views", 0)) if ok_list else None
    issues = [f"{m['name']} ({m.get('upload_health') or m.get('error')})" for m in metrics if m.get("upload_health") != "OK"]
    best_line = (
        f"{best['name']} — \"{(best.get('latest_video') or {}).get('title', '')[:40]}\" ({(best.get('latest_video') or {}).get('views', 0):,}v)"
        if best
        else "N/A"
    )
    issue_line = ", ".join(issues) if issues else "All 6 channels healthy!"
    err_hint = f" ({', '.join(errors[:2])})" if errors else ""
    return (
        f"1. WINNER: {best_line}\n"
        f"2. ALERTS: {issue_line}\n"
        f"3. NOTE: LLM fallback mode{err_hint} — check MINI_API_KEY / GROQ_API_KEY in Actions logs."
    )


def format_telegram_report(metrics: list[dict], ceo_notes: str, date_str: str) -> str:
    total_views = sum(m.get("total_views", 0) for m in metrics if m["status"] == "OK")
    total_subs = sum(m.get("subs", 0) for m in metrics if m["status"] == "OK")
    delta_views = sum(m.get("delta_views_24h", 0) for m in metrics if m["status"] == "OK")
    delta_subs = sum(m.get("delta_subs_24h", 0) for m in metrics if m["status"] == "OK")
    ok_uploads = sum(1 for m in metrics if m.get("upload_health") == "OK")

    lines = [
        f"👑 YOUTUBE EMPIRE CEO REPORT — {date_str}",
        f"📊 Total Views: {total_views:,} (+{delta_views:,} 24h)",
        f"👥 Total Subs: {total_subs:,} (+{delta_subs:,} 24h)",
        f"🚀 Upload Health: {ok_uploads}/{len(metrics)} channels active (<=26h)",
        "",
        "📺 CHANNEL BREAKDOWN:",
    ]

    for m in metrics:
        if m["status"] != "OK":
            lines.append(f"❌ {m['name']}: {m.get('error', 'Error')}")
            continue
        icon = "✅" if m["upload_health"] == "OK" else "⚠️"
        latest = m.get("latest_video")
        latest_txt = (
            f"Latest: \"{latest['title'][:38]}\" ({latest['views']:,}v, {latest.get('privacy', 'public')})"
            if latest
            else "No uploads yet"
        )
        lines.append(
            f"{icon} {m['name']} ({m['handle']})\n"
            f"   Views: {m['total_views']:,} (+{m['delta_views_24h']:,}) | Subs: {m['subs']:,} (+{m['delta_subs_24h']:,})\n"
            f"   Status: {m['upload_health']} | {latest_txt}"
        )

    lines.extend(["", "🧠 CEO ANALYSIS:", ceo_notes])
    return "\n".join(lines)


def send_telegram(text: str) -> None:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        print("[WARN] TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID missing; skipping Telegram send.")
        return

    chunks = [text[i : i + 3900] for i in range(0, len(text), 3900)]
    for idx, chunk in enumerate(chunks, 1):
        r = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": chunk, "disable_web_page_preview": True},
            timeout=20,
        )
        if r.status_code != 200:
            print(f"[ERROR] Telegram chunk {idx} failed: {r.status_code} {r.text}")
        else:
            print(f"[OK] Telegram chunk {idx}/{len(chunks)} sent.")


def main() -> int:
    client_id = os.getenv("YOUTUBE_CLIENT_ID", "").strip()
    client_secret = os.getenv("YOUTUBE_CLIENT_SECRET", "").strip()
    dry_run = os.getenv("DRY_RUN", "false").lower() == "true"
    now_ist = datetime.now(IST)
    date_str = now_ist.strftime("%d %b %Y, %I:%M %p IST")

    if not client_id or not client_secret:
        print("[ERROR] YOUTUBE_CLIENT_ID or YOUTUBE_CLIENT_SECRET secret is missing!")
        return 1

    history = load_history()
    prev_channels = {}
    if history.get("snapshots"):
        prev_channels = history["snapshots"][-1].get("channels", {})

    print(f"[INFO] Collecting OAuth metrics for {len(CHANNELS)} channels...")
    metrics = collect_empire_metrics(client_id, client_secret, prev_channels)

    print("[INFO] Generating Master Empire CEO analysis...")
    ceo_notes = generate_ceo_analysis(metrics)

    report_text = format_telegram_report(metrics, ceo_notes, date_str)
    print("\n" + "=" * 60)
    print(report_text)
    print("=" * 60 + "\n")

    if dry_run:
        print("[DRY RUN] Skipping Telegram send and history save.")
        return 0

    send_telegram(report_text)

    snapshot = {
        "timestamp_ist": now_ist.isoformat(),
        "channels": {
            m["name"]: {
                "subs": m.get("subs", 0),
                "total_views": m.get("total_views", 0),
                "video_count": m.get("video_count", 0),
            }
            for m in metrics
            if m["status"] == "OK"
        },
    }
    history.setdefault("snapshots", []).append(snapshot)
    save_history(history)
    print("[OK] Snapshot saved to data/empire_history.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
