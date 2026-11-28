import json
import os
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path
import requests

IST = timezone(timedelta(hours=5, minutes=30))
HISTORY_PATH = Path("data/empire_history.json")
YT_BASE = "https://www.googleapis.com/youtube/v3"

# All 6 active channels in Pancham's YouTube Shorts Empire
# fallback_handles is used if a handle is still in YouTube's 14-day rename cooldown
CHANNELS = [
    {
        "name": "PanchamDocs",
        "handle": "@PanchamDocs",
        "fallback_handles": [],
        "niche": "Untold Documentary 3D",
        "schedule_ist": "6:15 PM IST",
        "repo": "panchamsupanekar/daily-shorts-bot",
    },
    {
        "name": "DoggoLogic",
        "handle": "@DoggoLogic",
        "fallback_handles": [],
        "niche": "2-Dog Comedy Banter",
        "schedule_ist": "6:45 PM IST",
        "repo": "theuntolditihasofficial-ship-it/doggo-banter-bot",
    },
    {
        "name": "MidnightPOV",
        "handle": "@MidnightPOV",
        "fallback_handles": ["@PanchamPOV"],
        "niche": "Music-Only Deep POV (9.5s)",
        "schedule_ist": "7:15 PM IST",
        "repo": "theuntolditihasofficial-ship-it/midnight-pov-shorts",
    },
    {
        "name": "ThePancham",
        "handle": "@ThePancham",
        "fallback_handles": [],
        "niche": "Psychological Horror (40s)",
        "schedule_ist": "8:00 PM IST",
        "repo": "pradumansupanekar/horror-stories-bot",
    },
    {
        "name": "Inside & Beyond",
        "handle": "@Inside_And_Beyond_01",
        "fallback_handles": [],
        "niche": "Extreme Science 3D",
        "schedule_ist": "8:30 PM IST",
        "repo": "pradumansupanekar/inside-and-beyond-bot",
    },
    {
        "name": "FlickMind",
        "handle": "@FlickMindRecaps",
        "fallback_handles": [],
        "niche": "Face-Locked Thriller Recaps",
        "schedule_ist": "9:00 PM IST",
        "repo": "pancham2008/flickmind-recaps-bot",
    },
]


def load_history() -> dict:
    if HISTORY_PATH.exists():
        try:
            return json.loads(HISTORY_PATH.read_text(encoding="utf-8"))
        except Exception:
            return {"snapshots": []}
    return {"snapshots": []}


def save_history(history: dict) -> None:
    HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    # Keep last 60 days of snapshots
    history["snapshots"] = history.get("snapshots", [])[-60:]
    HISTORY_PATH.write_text(json.dumps(history, indent=2), encoding="utf-8")


def yt_get(endpoint: str, params: dict, api_key: str) -> dict:
    p = dict(params)
    p["key"] = api_key
    r = requests.get(f"{YT_BASE}/{endpoint}", params=p, timeout=20)
    r.raise_for_status()
    return r.json()


def fetch_channel_by_handle(handle: str, api_key: str) -> dict | None:
    clean_handle = handle.lstrip("@")
    data = yt_get(
        "channels",
        {
            "part": "snippet,statistics,contentDetails",
            "forHandle": clean_handle,
        },
        api_key,
    )
    items = data.get("items", [])
    return items[0] if items else None


def fetch_recent_videos(uploads_playlist_id: str, api_key: str, max_results: int = 5) -> list[dict]:
    if not uploads_playlist_id:
        return []
    pl = yt_get(
        "playlistItems",
        {
            "part": "snippet,contentDetails",
            "playlistId": uploads_playlist_id,
            "maxResults": max_results,
        },
        api_key,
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
            "part": "snippet,statistics,contentDetails",
            "id": ",".join(video_ids),
        },
        api_key,
    )
    results = []
    for v in vids.get("items", []):
        st = v.get("statistics", {})
        sn = v.get("snippet", {})
        results.append(
            {
                "id": v["id"],
                "title": sn.get("title", "Untitled"),
                "published_at": sn.get("publishedAt", ""),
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


def collect_empire_metrics(api_key: str, prev_channels: dict) -> list[dict]:
    now_utc = datetime.now(timezone.utc)
    report = []

    for ch in CHANNELS:
        handles_to_try = [ch["handle"]] + ch.get("fallback_handles", [])
        item = None
        matched_handle = ch["handle"]
        error_msg = None

        for h in handles_to_try:
            try:
                item = fetch_channel_by_handle(h, api_key)
                if item:
                    matched_handle = h
                    break
            except Exception as e:
                error_msg = str(e)

        if not item:
            report.append(
                {
                    "name": ch["name"],
                    "handle": ch["handle"],
                    "niche": ch["niche"],
                    "schedule_ist": ch["schedule_ist"],
                    "status": "ERROR",
                    "error": error_msg or "Channel not found for handle",
                }
            )
            continue

        stats = item.get("statistics", {})
        uploads_pl = (
            item.get("contentDetails", {})
            .get("relatedPlaylists", {})
            .get("uploads", "")
        )
        subs = int(stats.get("subscriberCount", 0))
        total_views = int(stats.get("viewCount", 0))
        video_count = int(stats.get("videoCount", 0))

        try:
            recent_videos = fetch_recent_videos(uploads_pl, api_key, max_results=5)
        except Exception:
            recent_videos = []

        # Calculate 24h deltas from previous snapshot
        prev = prev_channels.get(ch["name"], {})
        delta_views = total_views - int(prev.get("total_views", total_views))
        delta_subs = subs - int(prev.get("subs", subs))
        delta_videos = video_count - int(prev.get("video_count", video_count))

        # Check upload health (did it publish within last 26 hours?)
        hours_since_last = None
        latest_video = recent_videos[0] if recent_videos else None
        if latest_video:
            pub_dt = parse_iso_utc(latest_video["published_at"])
            if pub_dt:
                hours_since_last = round((now_utc - pub_dt).total_seconds() / 3600.0, 1)

        if hours_since_last is None:
            upload_health = "NO_VIDEOS"
        elif hours_since_last <= 26.0:
            upload_health = "OK"
        else:
            upload_health = f"MISSED ({hours_since_last}h ago)"

        top_recent = max(recent_videos, key=lambda x: x["views"]) if recent_videos else None

        report.append(
            {
                "name": ch["name"],
                "handle": matched_handle,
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


def generate_ceo_analysis(metrics: list[dict]) -> str:
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    groq_key = os.getenv("GROQ_API_KEY", "").strip()

    prompt = (
        "You are the Master Empire CEO AI managing Pancham's 6 autonomous USA/Global YouTube Shorts channels. "
        "Review today's JSON metrics below and write a crisp, practical, no-fluff CEO brief in simple Hinglish/English "
        "(under 1,200 characters) with EXACTLY 4 short sections:\n"
        "1. WINNER OF THE DAY: Which channel/video performed best & why.\n"
        "2. ALERTS / PROBLEMS: Any missed uploads (>26h), errors, or flat channels.\n"
        "3. DO TOMORROW (1-2 actions): Concrete, specific change to improve views/retention.\n"
        "4. DO NOT TOUCH: What is working well and should stay untouched.\n\n"
        f"METRICS JSON:\n{json.dumps(metrics, indent=2)}"
    )

    if gemini_key:
        for model in ["gemini-2.5-flash", "gemini-2.0-flash"]:
            try:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}"
                payload = {"contents": [{"parts": [{"text": prompt}]}]}
                r = requests.post(url, json=payload, timeout=30)
                if r.status_code == 200:
                    data = r.json()
                    text = (
                        data.get("candidates", [{}])[0]
                        .get("content", {})
                        .get("parts", [{}])[0]
                        .get("text", "")
                        .strip()
                    )
                    if text:
                        return text
            except Exception as e:
                print(f"[WARN] Gemini {model} failed: {e}")

    if groq_key:
        try:
            r = requests.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {groq_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": "llama-3.3-70b-versatile",
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.4,
                },
                timeout=30,
            )
            if r.status_code == 200:
                text = r.json()["choices"][0]["message"]["content"].strip()
                if text:
                    return text
        except Exception as e:
            print(f"[WARN] Groq failed: {e}")

    return "AI CEO analysis skipped (add GEMINI_API_KEY or GROQ_API_KEY secret for automated insights)."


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
            lines.append(f"❌ {m['name']} ({m['handle']}): {m.get('error', 'Error')}")
            continue
        icon = "✅" if m["upload_health"] == "OK" else "⚠️"
        latest = m.get("latest_video")
        latest_txt = (
            f"Latest: \"{latest['title'][:38]}\" ({latest['views']:,}v)"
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

    # Telegram limit is 4096 chars per message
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
    api_key = os.getenv("YOUTUBE_API_KEY", "").strip()
    dry_run = os.getenv("DRY_RUN", "false").lower() == "true"
    now_ist = datetime.now(IST)
    date_str = now_ist.strftime("%d %b %Y, %I:%M %p IST")

    if not api_key:
        print("[ERROR] YOUTUBE_API_KEY secret is missing!")
        return 1

    history = load_history()
    prev_channels = {}
    if history.get("snapshots"):
        prev_channels = history["snapshots"][-1].get("channels", {})

    print(f"[INFO] Collecting metrics for {len(CHANNELS)} channels...")
    metrics = collect_empire_metrics(api_key, prev_channels)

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

    # Save snapshot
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
