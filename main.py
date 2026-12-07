import html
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
    {"name": "PanchamDocs", "emoji": "📚", "token_env": "YT_TOKEN_DOCS", "schedule_ist": "6:15 PM", "max_hours": 26.0},
    {"name": "DoggoLogic", "emoji": "🐶", "token_env": "YT_TOKEN_DOGGO", "schedule_ist": "6:45 PM", "max_hours": 26.0},
    {"name": "MidnightPOV", "emoji": "🌙", "token_env": "YT_TOKEN_POV", "schedule_ist": "7:15 PM", "max_hours": 26.0},
    {"name": "ThePancham", "emoji": "🎯", "token_env": "YT_TOKEN_HORROR", "schedule_ist": "8:00 PM", "max_hours": 26.0},
    {"name": "Inside & Beyond", "emoji": "🌍", "token_env": "YT_TOKEN_SCIENCE", "schedule_ist": "8:30 PM", "max_hours": 26.0},
    {"name": "FlickMind", "emoji": "🎬", "token_env": "YT_TOKEN_FLICKMIND", "schedule_ist": "9:00 PM", "max_hours": 26.0},
    {"name": "Roughly Smart", "emoji": "💡", "token_env": "YT_TOKEN_ROUGHLY", "schedule_ist": "Wed & Sun 11:00 AM", "max_hours": 108.0},
    {"name": "BloxTwist", "emoji": "🧱", "token_env": "YT_TOKEN_BLOXTWIST", "schedule_ist": "On-Demand", "max_hours": 72.0, "optional": True},
]

GEMINI_MODELS = ("gemini-3.8-flash", "gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-2.5-pro")
GROQ_MODELS = ("openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b", "llama-3.3-70b-versatile")
DIVIDER = "━━━━━━━━━━━━━━━━━━"


def esc(text: object) -> str:
    return html.escape(str(text if text is not None else ""))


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
        raise RuntimeError(f"OAuth Error ({r.status_code})")
    token = r.json().get("access_token")
    if not token:
        raise RuntimeError("Access token मिळाला नाही")
    return token


def yt_get(endpoint: str, params: dict, access_token: str) -> dict:
    r = requests.get(
        f"{YT_BASE}/{endpoint}",
        params=params,
        headers={"Authorization": f"Bearer {access_token}"},
        timeout=20,
    )
    if r.status_code != 200:
        raise RuntimeError(f"YouTube API Error ({r.status_code})")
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
            "maxResults": 15,
        },
        access_token,
    )
    items = pl.get("items", [])
    if not items:
        return None
    recent_titles = [
        str(it.get("snippet", {}).get("title", "")).strip()
        for it in items
        if str(it.get("snippet", {}).get("title", "")).strip()
    ]
    vid_ids = [
        str(it.get("contentDetails", {}).get("videoId") or "").strip()
        for it in items[:10]
        if str(it.get("contentDetails", {}).get("videoId") or "").strip()
    ]
    if not vid_ids:
        return None
    vids = yt_get("videos", {"part": "snippet,statistics,status", "id": ",".join(vid_ids)}, access_token)
    vitems = vids.get("items", [])
    if not vitems:
        return None
    v = vitems[0]
    st = v.get("statistics", {})
    sn = v.get("snippet", {})
    status = v.get("status", {})
    recent_videos = [
        {
            "video_id": str(vi.get("id") or ""),
            "title": str((vi.get("snippet") or {}).get("title") or ""),
            "description": str((vi.get("snippet") or {}).get("description") or "")[:240],
            "published_at": str((vi.get("snippet") or {}).get("publishedAt") or ""),
            "privacy": str((vi.get("status") or {}).get("privacyStatus") or "unknown"),
            "views": int((vi.get("statistics") or {}).get("viewCount") or 0),
        }
        for vi in vitems
    ]
    return {
        "title": sn.get("title", "Untitled"),
        "published_at": sn.get("publishedAt", ""),
        "privacy": status.get("privacyStatus", "unknown"),
        "views": int(st.get("viewCount", 0)),
        "recent_titles": recent_titles,
        "recent_videos": recent_videos,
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
        if ch.get("optional") and not refresh_token:
            continue
        if not refresh_token:
            report.append(
                {
                    "name": ch["name"],
                    "emoji": ch["emoji"],
                    "schedule_ist": ch["schedule_ist"],
                    "api_ok": False,
                    "upload_ok": False,
                    "problem": f"{ch['token_env']} सिक्रेट रिकामे आहे.",
                    "latest_views": -1,
                    "total_views": 0,
                    "subs": 0,
                    "delta_views": 0,
                    "delta_subs": 0,
                    "sync_lag": False,
                }
            )
            continue

        try:
            access_token = get_access_token(client_id, client_secret, refresh_token)
            item = fetch_my_channel(access_token)
            if not item:
                raise RuntimeError("Channel सापडला नाही")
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
                    "emoji": ch["emoji"],
                    "schedule_ist": ch["schedule_ist"],
                    "api_ok": False,
                    "upload_ok": False,
                    "problem": str(e),
                    "latest_views": -1,
                    "total_views": 0,
                    "subs": 0,
                    "delta_views": 0,
                    "delta_subs": 0,
                    "sync_lag": False,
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
            upload_ok = False
            problem = "अजून एकही व्हिडिओ Upload झालेला नाही."
            latest_views = -1
        elif latest_video.get("privacy") != "public":
            upload_ok = False
            priv = str(latest_video.get("privacy", "private")).upper()
            problem = f"व्हिडिओ अजून {priv} आहे (Public नाही)."
            latest_views = -1
        elif hours_ago is not None and hours_ago <= float(ch.get("max_hours", 26.0)):
            upload_ok = True
            problem = ""
            latest_views = latest_video.get("views", 0)
        else:
            upload_ok = False
            problem = f"आजचा Upload पूर्ण झालेला नाही ({int(hours_ago or 0)} तास झाले)."
            latest_views = latest_video.get("views", 0)

        sync_lag = upload_ok and latest_views > total_views

        report.append(
            {
                "name": ch["name"],
                "emoji": ch["emoji"],
                "schedule_ist": ch["schedule_ist"],
                "api_ok": True,
                "upload_ok": upload_ok,
                "problem": problem,
                "subs": subs,
                "total_views": total_views,
                "delta_views": delta_views,
                "delta_subs": delta_subs,
                "latest_views": latest_views,
                "latest_title": (latest_video or {}).get("title", "")[:48],
                "recent_titles": (latest_video or {}).get("recent_titles", []),
                "sync_lag": sync_lag,
            }
        )

    # Sort: Completed uploads by highest New Video Views first, pending/error channels at bottom
    report.sort(key=lambda x: (x.get("upload_ok", False), x.get("latest_views", -1)), reverse=True)
    return report


def _extract_json_block(raw: str) -> dict | None:
    txt = (raw or "").strip()
    if "```" in txt:
        for part in txt.split("```"):
            s = part.strip()
            if s.startswith("json"):
                s = s[4:].strip()
            if s.startswith("{") and s.endswith("}"):
                try:
                    return json.loads(s)
                except Exception:
                    pass
    s, e = txt.find("{"), txt.rfind("}")
    if s != -1 and e > s:
        try:
            return json.loads(txt[s : e + 1])
        except Exception:
            return None
    return None


def generate_marathi_ai_insights(metrics: list[dict]) -> dict:
    """Ask Gemini/Groq for concise Devanagari Marathi per-channel analysis, action plan & main decision."""
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    groq_key = os.getenv("GROQ_API_KEY", "").strip()

    compact = [
        {
            "name": m["name"],
            "upload_ok": m["upload_ok"],
            "new_video_views": m["latest_views"],
            "total_views": m["total_views"],
            "subs": m["subs"],
            "problem": m["problem"],
            "sync_lag": m["sync_lag"],
            "schedule": m["schedule_ist"],
        }
        for m in metrics
    ]

    prompt = (
        "तू पंचमचा YouTube Empire CEO आहेस. खालील 7 YouTube चॅनेल्सच्या (6 Shorts + 1 Long-Form Roughly Smart) डेटावरून "
        "एकदम सोप्या, स्पष्ट देवनागरी मराठीत (Devanagari Marathi) JSON उत्तर दे.\n"
        "नियम:\n"
        "- प्रत्येक चॅनेलसाठी 1 छोटी स्पष्ट ओळ `channel_notes` मध्ये लिही.\n"
        "- `action_plan` मध्ये उद्याच्या 3 ते 4 ठोस कृती (मराठीत) दे.\n"
        "- `main_decision` मध्ये 1-2 वाक्यांचा मुख्य निर्णय (मराठीत) दे.\n"
        "- जर `sync_lag: true` असेल तर सांग की नवीन चॅनेलवर YouTube Total Views अपडेट व्हायला 24-48 तास लागतात (काळजी नको).\n\n"
        "फक्त वैध JSON परत कर:\n"
        "{\n"
        '  "channel_notes": {"PanchamDocs": "...", "DoggoLogic": "...", "MidnightPOV": "...", "ThePancham": "...", "Inside & Beyond": "...", "FlickMind": "...", "Roughly Smart": "..."},\n'
        '  "action_plan": ["...", "...", "..."],\n'
        '  "main_decision": "..."\n'
        "}\n\n"
        f"DATA:\n{json.dumps(compact, ensure_ascii=False, indent=2)}"
    )

    if gemini_key:
        for model in GEMINI_MODELS:
            try:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}"
                r = requests.post(
                    url,
                    json={
                        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                        "generationConfig": {
                            "temperature": 0.3,
                            "maxOutputTokens": 1200,
                            "responseMimeType": "application/json",
                        },
                    },
                    timeout=30,
                )
                if r.status_code == 200:
                    parts = (r.json().get("candidates") or [{}])[0].get("content", {}).get("parts") or []
                    parsed = _extract_json_block("".join(str(p.get("text", "")) for p in parts))
                    if isinstance(parsed, dict) and parsed.get("channel_notes"):
                        print(f"[OK] Marathi CEO insights via Gemini ({model})")
                        return parsed
            except Exception as e:
                print(f"[WARN] Gemini:{model} failed: {e}")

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
                        "response_format": {"type": "json_object"},
                    },
                    timeout=30,
                )
                if r.status_code == 200:
                    parsed = _extract_json_block(r.json()["choices"][0]["message"]["content"])
                    if isinstance(parsed, dict) and parsed.get("channel_notes"):
                        print(f"[OK] Marathi CEO insights via Groq ({model})")
                        return parsed
            except Exception as e:
                print(f"[WARN] Groq:{model} failed: {e}")

    return {}


def _fallback_channel_note(m: dict, is_top: bool, best_subs_name: str) -> str:
    if not m["api_ok"]:
        return f"कनेक्शन एरर: {m['problem']}"
    if not m["upload_ok"]:
        return f"{m['problem']} त्यामुळे आजचा Upload पूर्ण झालेला नाही."
    if is_top:
        return f"आजच्या नवीन व्हिडिओला सर्वाधिक {m['latest_views']:,} Views मिळाले. हा आजचा Best Performing Channel आहे."
    if m["latest_views"] <= 10:
        return "व्हिडिओ Upload झाला आहे, पण अजून Views वाढायचे आहेत. पुढील २४ तासांचा Performance तपासा."
    if m["sync_lag"]:
        return f"नवीन व्हिडिओला {m['latest_views']:,} Views मिळाले आहेत (Total Views Sync व्हायला 24-48 तास लागतात)."
    if m["name"] == best_subs_name and m["subs"] >= 5:
        return f"{m['subs']:,} Subscribers सह हा Subscribers च्या बाबतीत मजबूत Channel आहे."
    return f"आजचा व्हिडिओ वेळेवर Upload झाला ({m['latest_views']:,} Views). कामगिरी स्थिर आहे."


def build_executive_report(metrics: list[dict], ai: dict, date_str: str) -> str:
    api_ok_list = [m for m in metrics if m["api_ok"]]
    completed = [m for m in metrics if m["upload_ok"]]
    pending = [m for m in metrics if not m["upload_ok"]]

    total_views = sum(m["total_views"] for m in api_ok_list)
    total_subs = sum(m["subs"] for m in api_ok_list)
    delta_views = sum(m["delta_views"] for m in api_ok_list)
    delta_subs = sum(m["delta_subs"] for m in api_ok_list)

    top_ch = completed[0] if (completed and completed[0]["latest_views"] > 0) else None
    best_total_ch = max(api_ok_list, key=lambda x: x["total_views"]) if api_ok_list else None
    best_subs_ch = max(api_ok_list, key=lambda x: x["subs"]) if api_ok_list else None

    v_growth = f" (+{delta_views:,} आज)" if delta_views > 0 else ""
    s_growth = f" (+{delta_subs:,} आज)" if delta_subs > 0 else ""

    ai_notes = ai.get("channel_notes") or {}

    # SECTION 1: HEADER & EMPIRE OVERVIEW
    lines = [
        "👑 <b>YOUTUBE EMPIRE</b>",
        "<b>DAILY PERFORMANCE REPORT</b>",
        f"📅 Date: {esc(date_str)}",
        DIVIDER,
        "📊 <b>1. EMPIRE OVERVIEW</b>",
        f"• Total Channels: <b>{len(metrics)}</b>",
        f"• Total Views: <b>{total_views:,}</b>{esc(v_growth)}",
        f"• Total Subscribers: <b>{total_subs:,}</b>{esc(s_growth)}",
        f"• Upload Completed: <b>{len(completed)}/{len(metrics)}</b>",
        f"• Upload Pending: <b>{len(pending)}</b>",
        f"• Best Performing: <b>{esc(top_ch['name'] if top_ch else 'N/A')}</b>",
        "",
        f"<i>Overall Status: {len(completed)} Channels Updated | {len(pending)} Needs Attention</i>",
        DIVIDER,
        "📺 <b>2. INDIVIDUAL CHANNEL REPORT</b>",
    ]

    # SECTION 2: INDIVIDUAL CHANNEL CARDS
    for idx, m in enumerate(metrics, 1):
        is_top = top_ch is not None and m["name"] == top_ch["name"]
        icon = "🔥" if is_top else m["emoji"]

        if not m["upload_ok"]:
            status_badge = "⚠️ ACTION REQUIRED"
            upload_str = "NOT COMPLETED"
            new_v_str = "N/A"
            tot_v_str = f"{m['total_views']:,}" if m["api_ok"] else "N/A"
            analysis_icon = "🔴"
        elif is_top:
            status_badge = "TOP PERFORMER"
            upload_str = "Completed"
            new_v_str = f"{m['latest_views']:,}"
            tot_v_str = f"{m['total_views']:,}" + (" (Sync Lag)" if m["sync_lag"] else "")
            analysis_icon = "📈"
        elif m["latest_views"] <= 10:
            status_badge = "NEEDS GROWTH"
            upload_str = "Completed"
            new_v_str = f"{m['latest_views']:,}"
            tot_v_str = f"{m['total_views']:,}" + (" (Sync Lag)" if m["sync_lag"] else "")
            analysis_icon = "📈"
        else:
            status_badge = "ACTIVE"
            upload_str = "Completed"
            new_v_str = f"{m['latest_views']:,}"
            tot_v_str = f"{m['total_views']:,}" + (" (Sync Lag)" if m["sync_lag"] else "")
            analysis_icon = "📈"

        note = str(ai_notes.get(m["name"]) or "").strip() or _fallback_channel_note(
            m, is_top, best_subs_ch["name"] if best_subs_ch else ""
        )

        lines.append("")
        lines.append(f"{icon} <b>{idx:02d}. {esc(m['name'])}</b>")
        lines.append(f"Status: <b>{esc(status_badge)}</b>")
        lines.append(f"• New Video Views: {esc(new_v_str)}")
        lines.append(f"• Total Channel Views: {esc(tot_v_str)}")
        lines.append(f"• Subscribers: {m['subs']:,}")
        lines.append(f"• Upload Status: {esc(upload_str)}")
        if m["problem"]:
            lines.append(f"• Problem: {esc(m['problem'])}")
        lines.append(f"{analysis_icon} Analysis: {esc(note)}")

    # SECTION 3: TODAY'S PERFORMANCE RANKING
    lines.extend(["", DIVIDER, "🏆 <b>3. TODAY'S PERFORMANCE RANKING</b>"])
    medals = {1: "🥇", 2: "🥈", 3: "🥉"}
    for idx, m in enumerate(metrics, 1):
        prefix = medals.get(idx, f"{idx}.")
        score = f"{m['latest_views']:,} Views" if m["upload_ok"] else "Not Uploaded"
        lines.append(f"{prefix} <b>{esc(m['name'])}</b> — {esc(score)}")

    # SECTION 4: PROBLEM & ALERT CENTER
    high_pri = [m for m in metrics if not m["upload_ok"]]
    watch_list = [m for m in metrics if m["upload_ok"] and (m["latest_views"] <= 10 or m["sync_lag"])]
    green_list = [m for m in metrics if m["upload_ok"] and m not in watch_list]

    lines.extend(["", DIVIDER, "🚨 <b>4. PROBLEM & ALERT CENTER</b>"])
    lines.append("\n🔴 <b>HIGH PRIORITY</b>")
    if high_pri:
        for m in high_pri:
            lines.append(f"• <b>{esc(m['name'])}</b>: {esc(m['problem'])}")
    else:
        lines.append("• कोणताही मोठा प्रॉब्लेम नाही!")

    if watch_list:
        lines.append("\n🟡 <b>WATCH / DATA CHECK</b>")
        for m in watch_list:
            if m["latest_views"] <= 10:
                lines.append(f"• <b>{esc(m['name'])}</b>: नवीन व्हिडिओला अजून कमी Views आहेत ({m['latest_views']}).")
            else:
                lines.append(f"• <b>{esc(m['name'])}</b>: Total Views YouTube Sync Lag मुळे कमी दिसत आहेत (काळजी नको).")

    lines.append("\n🟢 <b>NO IMMEDIATE ACTION</b>")
    if green_list:
        for m in green_list:
            lines.append(f"• {esc(m['name'])}")
    else:
        lines.append("• सध्या सर्व चॅनेल्स मॉनिटरिंगवर आहेत.")

    # SECTION 5: TOMORROW'S ACTION PLAN
    lines.extend(["", DIVIDER, "🎯 <b>5. TOMORROW'S ACTION PLAN</b>"])
    ai_plan = ai.get("action_plan") if isinstance(ai.get("action_plan"), list) else []
    if ai_plan:
        for i, step in enumerate(ai_plan[:5], 1):
            lines.append(f"{i}. {esc(step)}")
    else:
        plan = []
        for m in high_pri:
            plan.append(f"{m['name']} चा उद्या {m['schedule_ist']} चा Upload तपासा / Public करा.")
        for m in watch_list[:2]:
            plan.append(f"{m['name']} चा पुढील २४ तासांचा Performance तपासा.")
        if top_ch:
            plan.append(f"{top_ch['name']} ची आजची चांगली कामगिरी कायम ठेवा (यात काही बदल करू नका).")
        plan.append("बाकी सर्व Channels चे नियमित ऑटो-अपलोड सुरू ठेवा.")
        for i, step in enumerate(plan[:5], 1):
            lines.append(f"{i}. {esc(step)}")

    # SECTION 6: FINAL EMPIRE SUMMARY
    lines.extend(["", DIVIDER, "👑 <b>6. FINAL EMPIRE SUMMARY</b>", "<b>आज काय झालं?</b>"])
    lines.append(f"• {len(metrics)} पैकी {len(completed)} Channels चे Upload पूर्ण झाले.")
    if top_ch:
        lines.append(f"• {esc(top_ch['name'])} ने {top_ch['latest_views']:,} Views मिळवून पहिला क्रमांक मिळवला.")
    if best_total_ch and best_total_ch["total_views"] > 0:
        lines.append(f"• {esc(best_total_ch['name'])} चे Total Views सर्वाधिक ({best_total_ch['total_views']:,}) आहेत.")
    if best_subs_ch and best_subs_ch["subs"] > 0:
        lines.append(f"• {esc(best_subs_ch['name'])} कडे सर्वाधिक Subscribers ({best_subs_ch['subs']:,}) आहेत.")
    if high_pri:
        names = ", ".join(m["name"] for m in high_pri)
        lines.append(f"• {esc(names)} चा आजचा Upload अपूर्ण आहे.")

    decision = str(ai.get("main_decision") or "").strip()
    if not decision:
        if high_pri:
            names = ", ".join(m["name"] for m in high_pri)
            decision = f"उद्या सर्वप्रथम {names} चा Upload तपासा. बाकी Channels चे काम नियमित सुरू ठेवा."
        else:
            decision = "सर्व ६ Channels सुरळीत चालू आहेत — उद्या कोणत्याही सेटिंगला हात लावू नका!"

    lines.extend([
        "",
        "<b>मुख्य निर्णय:</b>",
        esc(decision),
        "",
        f"<b>REPORT STATUS: {len(completed)}/{len(metrics)} CHANNELS COMPLETED</b>",
    ])

    return "\n".join(lines)


def send_telegram_html(text: str) -> None:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        print("[WARN] Telegram secrets missing.")
        return

    # Smart section-aware chunking under Telegram's 4096-char limit
    sections = text.split(f"\n{DIVIDER}\n")
    chunks: list[str] = []
    current = ""
    for sec in sections:
        candidate = f"{current}\n{DIVIDER}\n{sec}" if current else sec
        if len(candidate) <= 3800:
            current = candidate
        else:
            if current:
                chunks.append(current)
            current = sec
    if current:
        chunks.append(current)

    for idx, chunk in enumerate(chunks, 1):
        r = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={
                "chat_id": chat_id,
                "text": chunk,
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            },
            timeout=20,
        )
        if r.status_code != 200:
            print(f"[ERROR] Telegram chunk {idx} failed: {r.status_code} {r.text}")
        else:
            print(f"[OK] Telegram chunk {idx}/{len(chunks)} sent ({len(chunk)} chars).")


def main() -> int:
    client_id = os.getenv("YOUTUBE_CLIENT_ID", "").strip()
    client_secret = os.getenv("YOUTUBE_CLIENT_SECRET", "").strip()
    dry_run = os.getenv("DRY_RUN", "false").lower() == "true"
    now_ist = datetime.now(IST)
    date_str = now_ist.strftime("%d %B %Y")

    if not client_id or not client_secret:
        print("[ERROR] YOUTUBE_CLIENT_ID or YOUTUBE_CLIENT_SECRET missing!")
        return 1

    history = load_history()
    prev_channels = history["snapshots"][-1].get("channels", {}) if history.get("snapshots") else {}

    metrics = collect_empire_metrics(client_id, client_secret, prev_channels)
    ai_insights = generate_marathi_ai_insights(metrics)
    report_html = build_executive_report(metrics, ai_insights, date_str)
    try:
        from src.channel_managers import update_all_channel_memories
        from src.dashboard_builder import build_empire_dashboard
        ch_mems = update_all_channel_memories(metrics, dry_run=dry_run)
        build_empire_dashboard(metrics, ch_mems, date_str, dry_run=dry_run)
        from src.ceo_audit import save_ceo_audit
        from src.competitor_intel import run_public_competitor_scan
        audit_res = save_ceo_audit(metrics, history, dry_run=dry_run)
        run_public_competitor_scan(dry_run=dry_run)
        from src.secret_scanner import scan_repository_for_secrets, check_credential_rotation
        from src.audit_trail import append_audit_event, verify_chain_integrity
        from src.autonomy_governor import log_security_incident
        leaks = scan_repository_for_secrets()
        rot_due = check_credential_rotation()
        if leaks:
            log_security_incident(severity='SEV-1', category='secret_leak', detail=str(leaks), dry_run=dry_run)
        append_audit_event(actor='main_ceo', action='nightly_run', target='empire_8_channels', permission_level='LEVEL_1_AUTONOMOUS', result=f'leaks={len(leaks)},rot_due={len(rot_due)}', dry_run=dry_run)
        chain_ok, chain_msg = verify_chain_integrity()
        print(f'[OK] v6.0 Pack 1 Security: leaks={len(leaks)}, rotation_due={len(rot_due)}, audit_chain={chain_ok} ({chain_msg})')
        # --- v6.0 Pack 2: Reliability, Recovery, Deployment Safety & Zero-Cost CFO ---
        from src.publish_verifier import verify_channel_publishing
        from src.resource_cfo import forecast_zero_cost_quotas
        from src.repo_drift_auditor import run_repo_drift_audit
        from src.backup_manager import create_backup, verify_restore, get_latest_backup
        from src.task_queue import queue_summary
        from src.canary_deployer import load_canary_state
        from src.rollback_controller import evaluate_and_rollback
        from src.dependency_intel import audit_requirements_file
        from src.analytics_map import summarize_capability_map
        from src.health_monitor import compute_system_health, log_structured

        pub_res = verify_channel_publishing(metrics)
        cfo_res = forecast_zero_cost_quotas(dry_run=dry_run)
        drift_res = run_repo_drift_audit(check_env_pats=False)
        dep_res = audit_requirements_file()
        cap_res = summarize_capability_map()
        bkp_info = create_backup(dry_run=dry_run)
        latest_bkp = get_latest_backup()
        bkp_ok, bkp_verify = (verify_restore(latest_bkp) if latest_bkp else (dry_run, {"note": "dry_run"}))
        q_stats = queue_summary()
        canary_st = load_canary_state()
        rb_res = evaluate_and_rollback(
            failed_channels_count=pub_res["failed_count"],
            sev1_incidents=len(leaks),
            canary_blocked=False,
            dry_run=dry_run,
        )
        health_res = compute_system_health(
            publish_report=pub_res,
            cfo_report=cfo_res,
            drift_report=drift_res,
            queue_stats=q_stats,
            backup_verified=bkp_ok,
            security_leaks=len(leaks),
            audit_chain_ok=chain_ok,
        )
        pack2_report = {
            "health": health_res,
            "publishing": pub_res,
            "resource_cfo": cfo_res,
            "repo_drift": drift_res,
            "backup": {"latest": bkp_info, "restore_verified": bkp_ok, "verify_detail": bkp_verify},
            "queue": q_stats,
            "canary": canary_st.get("active_rollout"),
            "rollback": rb_res,
            "dependencies": dep_res,
            "analytics_map": cap_res,
        }
        if not dry_run:
            Path("data").mkdir(parents=True, exist_ok=True)
            Path("data/pack2_reliability_report.json").write_text(json.dumps(pack2_report, indent=2), encoding="utf-8")
        log_structured("main_ceo", "pack2_reliability_complete", details={"health_score": health_res["health_score"], "cfo_risk": cfo_res["overall_risk"]}, dry_run=dry_run)
        report_html += (
            f"\n{DIVIDER}\n⚙️ <b>8. v6.0 PACK 2 RELIABILITY, CFO &amp; HEALTH</b>\n"
            f"• System Health Score: <b>{health_res['health_score']}/100 ({health_res['status']})</b>\n"
            f"• Publish Verifier: <b>{pub_res['verified_count']}/{pub_res['total_channels']} Verified</b> | Anomalies: <b>{pub_res['failed_count']}</b>\n"
            f"• Zero-Cost CFO (₹0): <b>{cfo_res['overall_risk']} Risk</b> | Alerts: <b>{len(cfo_res['alerts'])}</b>\n"
            f"• Backup &amp; SHA-256 Restore: <b>{'VERIFIED ✅' if bkp_ok else 'PENDING ⚠️'}</b> | DLQ: <b>{q_stats['dead_letter']}</b>\n"
            f"• Repo Drift Score: <b>{drift_res['drift_score']}/100</b> | Auto-Rollback: <b>{'TRIGGERED 🛑' if rb_res['triggered'] else 'STANDBY 🟢'}</b>"
        )
        print(f"[OK] v6.0 Pack 2 Reliability: health={health_res['health_score']}/100, cfo={cfo_res['overall_risk']}, bkp_ok={bkp_ok}")
        # --- v6.0 Pack 3: AI Board, 8-Niche Competitor Opportunity Radar & Intelligence ---
        from src.opportunity_radar import run_opportunity_radar
        from src.content_genome import analyze_empire_genome
        from src.audience_psychology import analyze_audience_psychology
        from src.fatigue_predictor import predict_audience_fatigue
        from src.video_autopsy import run_video_autopsy
        from src.goal_manager import evaluate_empire_goals
        from src.decision_simulator import simulate_action_scenarios
        from src.ai_board import convene_ai_board
        from src.ceo_memory import remember_lesson
        from src.provider_router import select_healthy_provider
        from src.revenue_intel import estimate_revenue_readiness

        radar_res = run_opportunity_radar(dry_run=dry_run)
        genome_res = analyze_empire_genome(metrics)
        psych_res = analyze_audience_psychology(metrics)
        fatigue_res = predict_audience_fatigue(metrics, history)
        autopsy_res = run_video_autopsy(metrics)
        goals_res = evaluate_empire_goals(metrics)
        rev_res = estimate_revenue_readiness(metrics)
        llm_route = select_healthy_provider("llm_text")
        top_niche = goals_res.get("top_momentum_niche", "DoggoLogic")
        sim_res = simulate_action_scenarios(
            channel=top_niche,
            current_avg_views=autopsy_res.get("empire_avg_latest_views", 100.0),
            fatigue_risk=fatigue_res.get("channels", {}).get(top_niche, {}).get("fatigue_risk", "LOW"),
            has_outlier=bool(radar_res.get("hottest_breakouts")),
        )
        board_res = convene_ai_board(
            goals=goals_res,
            radar=radar_res,
            fatigue=fatigue_res,
            cfo=cfo_res,
            health=health_res,
            security_leaks=len(leaks),
        )
        remember_lesson(
            channel=top_niche,
            category="nightly_momentum",
            lesson=f"Top momentum niche={top_niche}; winning DNA={genome_res['top_winning_archetype']}; board={board_res['resolution']}",
            dry_run=dry_run,
        )
        pack3_report = {
            "ai_board": board_res,
            "opportunity_radar": radar_res,
            "content_genome": genome_res,
            "audience_psychology": psych_res,
            "fatigue_predictor": fatigue_res,
            "video_autopsy": autopsy_res,
            "goals": goals_res,
            "simulation": sim_res,
            "provider_router": llm_route,
            "revenue_intel": rev_res,
        }
        if not dry_run:
            Path("data/pack3_intelligence_report.json").write_text(json.dumps(pack3_report, indent=2, ensure_ascii=False), encoding="utf-8")
        report_html += (
            f"\n{DIVIDER}\n🧠 <b>9. v6.0 PACK 3 AI BOARD, 8-NICHE RADAR &amp; INTELLIGENCE</b>\n"
            f"• AI Board Resolution: <b>{esc(board_res['resolution'])}</b> ({board_res['seats_count']}/5 seats)\n"
            f"• Top Momentum Niche: <b>{esc(top_niche)}</b> | Winning DNA: <b>{esc(genome_res['top_winning_archetype'])}</b>\n"
            f"• 8-Niche Opportunity Radar: <b>{radar_res.get('niches_mapped', 8)} Niches Mapped</b> | Breakouts: <b>{len(radar_res.get('hottest_breakouts', []))}</b>\n"
            f"• Audience Fatigue Alerts: <b>{fatigue_res['high_risk_count']}</b> | Autopsy Winners: <b>{autopsy_res['winners_count']}</b>\n"
            f"• Free Provider Router (₹0): <b>{esc(llm_route['selected'])}</b> | YPP Unlocked: <b>{rev_res['ypp_unlocked_count']}/8</b>"
        )
        print(f"[OK] v6.0 Pack 3 Intelligence: board={board_res['resolution']}, top_niche={top_niche}, radar_niches={radar_res.get('niches_mapped', 0)}")
    except Exception as _me:
        print(f'[WARN] Channel memories/dashboard skipped: {_me}')
    try:
        from src.analytics_v2 import run_analytics_v2
        an_res = run_analytics_v2(metrics, dry_run=dry_run)
        if an_res.get("report_lines"):
            report_html += f"\n{DIVIDER}\n📈 <b>10. ANALYTICS v2 (Shorts retention &amp; growth)</b>\n" + "\n".join(an_res["report_lines"])
        print(f"[OK] Analytics v2: status={an_res['status']} ok={an_res['ok']}/{an_res['configured']}")
    except Exception as _ae:
        print(f"[WARN] Analytics v2 skipped: {_ae}")
    try:
        from src.comment_manager import run_comment_manager
        cm_res = run_comment_manager(dry_run=dry_run)
        if cm_res.get("status") == "ok":
            report_html += (
                f"\n{DIVIDER}\n💬 <b>11. CENTRALIZED COMMENT MANAGER (Phase B)</b>\n"
                f"• Spam Held: <b>{cm_res['held_spam']}</b> | Human Drafts Sent for Approval: <b>{cm_res['drafts_queued']}</b> | Self/Already-Replied Skipped: <b>{cm_res['skipped_self']}</b>"
            )
        print(f"[OK] Comment Manager: {cm_res}")
    except Exception as _cm_e:
        print(f"[WARN] Comment Manager skipped: {_cm_e}")
    try:
        from src.repetition_auditor import run_repetition_audit
        rep_res = run_repetition_audit(metrics, dry_run=dry_run)
        if rep_res.get("report_lines"):
            report_html += f"\n{DIVIDER}\n🔁 <b>12. 8-CHANNEL REPETITION AUDITOR &amp; AUTO-BAN</b>\n" + "\n".join(rep_res["report_lines"])
        print(f"[OK] Repetition Auditor: critical={rep_res['critical_count']} warn={rep_res['warn_count']} clean={rep_res['clean_count']}")
    except Exception as _re_e:
        print(f"[WARN] Repetition Auditor skipped: {_re_e}")
    try:
        from src.packaging_and_hook_auditor import run_packaging_and_hook_audit
        pk_res = run_packaging_and_hook_audit(metrics, dry_run=dry_run)
        if pk_res.get("report_lines"):
            report_html += f"\n{DIVIDER}\n🎯 <b>13. PACKAGING &amp; SINGLE-FIX AUDITOR (v6.0.2)</b>\n" + "\n".join(pk_res["report_lines"])
        print(f"[OK] Packaging Auditor: checked={pk_res['checked_channels']} needs_fix={pk_res['needs_packaging_fix']}")
    except Exception as _pk_e:
        print(f"[WARN] Packaging Auditor skipped: {_pk_e}")
    try:
        from src.title_swapper import run_title_swapper
        ts_res = run_title_swapper(metrics, dry_run=dry_run)
        if ts_res.get("report_lines"):
            report_html += f"\n{DIVIDER}\n🔄 <b>14. 48-HOUR AUTO TITLE-SWAPPER ({esc(ts_res.get('mode', 'shadow').upper())})</b>\n" + "\n".join(ts_res["report_lines"])
        print(f"[OK] Title Swapper: mode={ts_res.get('mode')} swapped={ts_res.get('swapped')} suggested={ts_res.get('suggested')}")
    except Exception as _ts_e:
        print(f"[WARN] Title Swapper skipped: {_ts_e}")
    try:
        from src.cross_repo_manager import run_cross_repo_autopilot
        auto_lines = run_cross_repo_autopilot(metrics, dry_run=dry_run)
        if auto_lines:
            report_html += '\n━━━━━━━━━━━━━━━━━━\n🤖 <b>7. CEO v5.0 GOVERNANCE, AUTO-HEALER &amp; DIRECTIVES</b>\n' + '\n'.join(auto_lines)
    except Exception as _ce:
        print(f'[WARN] Cross-repo autopilot skipped: {_ce}')

    print("\n" + "=" * 60)
    print(report_html)
    print("=" * 60 + "\n")

    if dry_run:
        print("[DRY RUN] Skipping Telegram send and history save.")
        return 0

    from src.security_guard import redact_secrets
    send_telegram_html(redact_secrets(report_html))
    history.setdefault("snapshots", []).append(
        {
            "timestamp_ist": now_ist.isoformat(),
            "channels": {
                m["name"]: {"subs": m["subs"], "total_views": m["total_views"]}
                for m in metrics
                if m["api_ok"]
            },
        }
    )
    save_history(history)
    print("[OK] Snapshot saved to data/empire_history.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
