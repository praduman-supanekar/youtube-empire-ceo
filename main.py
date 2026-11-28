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

CHANNELS = [
    {"name": "PanchamDocs", "token_env": "YT_TOKEN_DOCS", "schedule_ist": "6:15 PM"},
    {"name": "DoggoLogic", "token_env": "YT_TOKEN_DOGGO", "schedule_ist": "6:45 PM"},
    {"name": "MidnightPOV", "token_env": "YT_TOKEN_POV", "schedule_ist": "7:15 PM"},
    {"name": "ThePancham", "token_env": "YT_TOKEN_HORROR", "schedule_ist": "8:00 PM"},
    {"name": "Inside & Beyond", "token_env": "YT_TOKEN_SCIENCE", "schedule_ist": "8:30 PM"},
    {"name": "FlickMind", "token_env": "YT_TOKEN_FLICKMIND", "schedule_ist": "9:00 PM"},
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
        raise RuntimeError(f"Login token error ({r.status_code})")
    token = r.json().get("access_token")
    if not token:
        raise RuntimeError("Login token milala nahi")
    return token


def yt_get(endpoint: str, params: dict, access_token: str) -> dict:
    r = requests.get(
        f"{YT_BASE}/{endpoint}",
        params=params,
        headers={"Authorization": f"Bearer {access_token}"},
        timeout=20,
    )
    if r.status_code != 200:
        raise RuntimeError(f"YouTube API error ({r.status_code})")
    return r.json()


def fetch_my_channel(access_token: str) -> dict | None:
    data = yt_get(
        "channels",
        {"part": "snippet,statistics,contentDetails", "mine": "true"},
        access_token,
    )
    items = data.get("items", [])
    return items[0] if items else None


def fetch_latest_video(uploads_playlist_id: str, access_token: str) -> dict | None:
    if not uploads_playlist_id:
        return None
    pl = yt_get(
        "playlistItems",
        {
            "part": "snippet,contentDetails,status",
            "playlistId": uploads_playlist_id,
            "maxResults": 1,
        },
        access_token,
    )
    items = pl.get("items", [])
    if not items:
        return None
    vid = items[0].get("contentDetails", {}).get("videoId")
    if not vid:
        return None
    vids = yt_get("videos", {"part": "snippet,statistics,status", "id": vid}, access_token)
    vitems = vids.get("items", [])
    if not vitems:
        return None
    v = vitems[0]
    st = v.get("statistics", {})
    sn = v.get("snippet", {})
    status = v.get("status", {})
    return {
        "title": sn.get("title", "Untitled"),
        "published_at": sn.get("publishedAt", ""),
        "privacy": status.get("privacyStatus", "unknown"),
        "views": int(st.get("viewCount", 0)),
    }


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
                    "schedule_ist": ch["schedule_ist"],
                    "status": "ERROR",
                    "problem": f"{ch['token_env']} secret empty aahe",
                    "latest_views": -1,
                }
            )
            continue

        try:
            access_token = get_access_token(client_id, client_secret, refresh_token)
            item = fetch_my_channel(access_token)
            if not item:
                raise RuntimeError("Channel sapadla nahi")

            stats = item.get("statistics", {})
            uploads_pl = (
                item.get("contentDetails", {})
                .get("relatedPlaylists", {})
                .get("uploads", "")
            )
            subs = int(stats.get("subscriberCount", 0))
            total_views = int(stats.get("viewCount", 0))
            latest_video = fetch_latest_video(uploads_pl, access_token)
        except Exception as e:
            report.append(
                {
                    "name": ch["name"],
                    "schedule_ist": ch["schedule_ist"],
                    "status": "ERROR",
                    "problem": str(e),
                    "latest_views": -1,
                }
            )
            continue

        prev = prev_channels.get(ch["name"], {})
        delta_views = total_views - int(prev.get("total_views", total_views))
        delta_subs = subs - int(prev.get("subs", subs))

        hours_ago = None
        if latest_video:
            pub_dt = parse_iso_utc(latest_video["published_at"])
            if pub_dt:
                hours_ago = round((now_utc - pub_dt).total_seconds() / 3600.0, 1)

        if latest_video is None:
            ok_today = False
            problem = "Ajun ekahi video upload zala nahi"
            latest_views = 0
        elif latest_video.get("privacy") != "public":
            ok_today = False
            problem = f"Video ajun {latest_video.get('privacy')} aahe (Public nahi)"
            latest_views = 0
        elif hours_ago is not None and hours_ago <= 26.0:
            ok_today = True
            problem = ""
            latest_views = latest_video.get("views", 0)
        else:
            ok_today = False
            problem = f"Aajcha upload zala nahi ({int(hours_ago or 0)} tas zale)"
            latest_views = latest_video.get("views", 0)

        report.append(
            {
                "name": ch["name"],
                "schedule_ist": ch["schedule_ist"],
                "status": "OK",
                "ok_today": ok_today,
                "problem": problem,
                "subs": subs,
                "total_views": total_views,
                "delta_views": delta_views,
                "delta_subs": delta_subs,
                "latest_views": latest_views,
                "latest_title": (latest_video or {}).get("title", "")[:45],
            }
        )

    # Sort: Active channels by highest latest_views first, problem channels at bottom
    report.sort(key=lambda x: (x.get("ok_today", False), x.get("latest_views", -1)), reverse=True)
    return report


def generate_simple_advice(metrics: list[dict]) -> str:
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    groq_key = os.getenv("GROQ_API_KEY", "").strip()

    simple_data = [
        {
            "channel": m["name"],
            "aaj_upload_ok": m.get("ok_today", False),
            "problem": m.get("problem", ""),
            "navin_video_views": m.get("latest_views", 0),
            "total_views": m.get("total_views", 0),
            "subs": m.get("subs", 0),
            "schedule": m.get("schedule_ist", ""),
        }
        for m in metrics
    ]

    prompt = (
        "Tu Pancham cha dost aani YouTube helper aahes. Khalil 6 channels cha data bagh aani "
        "EKDAM SOPPYA, ROJCHYA MARATHI (English aksharat, jase WhatsApp var boltat tase) madhe "
        "fakta 4 CHHOTYA LINES lihi. Kahihi avghad shabda, technical terms, kinva ** stars vaparu nakos!\n\n"
        "EXACT 4 LINES:\n"
        "🏆 Best: <konta channel aani kiti views aale, 1 chhoti line>\n"
        "⚠️ Problem: <kontya channel madhe problem aahe, kinva 'Kahi problem nahi'>\n"
        "👉 Udya Kay Karayacha: <1 ekdam sopi step>\n"
        "🛑 Kay Badlu Nakos: <kontya channels la haat lavayacha nahi>\n\n"
        f"DATA:\n{json.dumps(simple_data, indent=2)}"
    )

    if gemini_key:
        for model in GEMINI_MODELS:
            try:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}"
                r = requests.post(
                    url,
                    json={
                        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                        "generationConfig": {"temperature": 0.3, "maxOutputTokens": 1200},
                    },
                    timeout=30,
                )
                if r.status_code == 200:
                    parts = (r.json().get("candidates") or [{}])[0].get("content", {}).get("parts") or []
                    text = "".join(str(p.get("text", "")) for p in parts).strip().replace("**", "")
                    if text:
                        return text
            except Exception:
                pass

    if groq_key:
        for model in GROQ_MODELS:
            try:
                r = requests.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": f"Bearer {groq_key}", "Content-Type": "application/json"},
                    json={
                        "model": model,
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": 0.3,
                        "max_tokens": 1200,
                    },
                    timeout=30,
                )
                if r.status_code == 200:
                    text = r.json()["choices"][0]["message"]["content"].strip().replace("**", "")
                    if text:
                        return text
            except Exception:
                pass

    ok_chs = [m for m in metrics if m.get("ok_today")]
    probs = [f"{m['name']} ({m.get('problem', 'Error')})" for m in metrics if not m.get("ok_today")]
    best_txt = f"{ok_chs[0]['name']} ({ok_chs[0]['latest_views']:,} views)" if ok_chs else "Ajun data yetoy"
    prob_txt = ", ".join(probs) if probs else "Kahi problem nahi, sagle 6 channels ok aahet!"
    return (
        f"🏆 Best: {best_txt} aaj top la aahe.\n"
        f"⚠️ Problem: {prob_txt}\n"
        f"👉 Udya Kay Karayacha: Problem aslelya channel cha udya upload check kar.\n"
        f"🛑 Kay Badlu Nakos: Je channels chhan chaltayet tyana haat lavu nakos."
    )


def format_simple_report(metrics: list[dict], advice: str, date_str: str) -> str:
    ok_all = [m for m in metrics if m["status"] == "OK"]
    total_views = sum(m.get("total_views", 0) for m in ok_all)
    total_subs = sum(m.get("subs", 0) for m in ok_all)
    delta_views = sum(m.get("delta_views", 0) for m in ok_all)
    active_count = sum(1 for m in metrics if m.get("ok_today"))

    growth_txt = f" (+{delta_views:,} aaj)" if delta_views > 0 else ""

    lines = [
        f"👑 YOUTUBE EMPIRE — {date_str}",
        f"Total Views: {total_views:,}{growth_txt} | Total Subs: {total_subs:,}",
        f"Aaj Upload Zalele Channels: {active_count} / {len(metrics)}",
        "",
        "📺 6 CHANNELS CHI STHITI:",
    ]

    for idx, m in enumerate(metrics, 1):
        if m["status"] != "OK":
            lines.append(f"\n❌ {idx}. {m['name']} — ERROR\n   Karan: {m.get('problem', 'Check logs')}")
            continue

        if not m.get("ok_today"):
            lines.append(
                f"\n⚠️ {idx}. {m['name']} — UPLOAD ZALA NAHI\n"
                f"   Karan: {m['problem']} | Subs: {m['subs']}"
            )
            continue

        is_top = idx == 1 and m["latest_views"] > 0
        icon = "🔥" if is_top else "✅"
        top_badge = " — TOP!" if is_top else ""
        lines.append(
            f"\n{icon} {idx}. {m['name']}{top_badge}\n"
            f"   Navin Video: {m['latest_views']:,} views | Total: {m['total_views']:,} | Subs: {m['subs']}"
        )

    lines.extend(["", "💡 AAJCHA SALLA:", advice])
    return "\n".join(lines)


def send_telegram(text: str) -> None:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        print("[WARN] Telegram secrets missing.")
        return
    chunks = [text[i : i + 3900] for i in range(0, len(text), 3900)]
    for chunk in chunks:
        requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": chunk, "disable_web_page_preview": True},
            timeout=20,
        )


def main() -> int:
    client_id = os.getenv("YOUTUBE_CLIENT_ID", "").strip()
    client_secret = os.getenv("YOUTUBE_CLIENT_SECRET", "").strip()
    dry_run = os.getenv("DRY_RUN", "false").lower() == "true"
    now_ist = datetime.now(IST)
    date_str = now_ist.strftime("%d %b %Y")

    if not client_id or not client_secret:
        print("[ERROR] YOUTUBE_CLIENT_ID or YOUTUBE_CLIENT_SECRET missing!")
        return 1

    history = load_history()
    prev_channels = history["snapshots"][-1].get("channels", {}) if history.get("snapshots") else {}

    metrics = collect_empire_metrics(client_id, client_secret, prev_channels)
    advice = generate_simple_advice(metrics)
    report_text = format_simple_report(metrics, advice, date_str)

    print("\n" + "=" * 50)
    print(report_text)
    print("=" * 50 + "\n")

    if dry_run:
        return 0

    send_telegram(report_text)
    history.setdefault("snapshots", []).append(
        {
            "timestamp_ist": now_ist.isoformat(),
            "channels": {
                m["name"]: {"subs": m.get("subs", 0), "total_views": m.get("total_views", 0)}
                for m in metrics
                if m["status"] == "OK"
            },
        }
    )
    save_history(history)
    return 0


if __name__ == "__main__":
    sys.exit(main())
