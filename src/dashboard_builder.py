"""Master Empire CEO v5.0 (Stage 2) — ₹0 Mobile-First Live Web Dashboard Generator (docs/index.html).
Publish via GitHub Pages (Settings -> Pages -> Branch: main /docs) for a 24x7 live dashboard URL."""

from __future__ import annotations

import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.security_guard import get_feature_flags

ROOT = Path(__file__).resolve().parent.parent
DOCS_INDEX = ROOT / "docs" / "index.html"
JOURNAL_PATH = ROOT / "data" / "decision_journal.json"


def _e(v: Any) -> str:
    return html.escape(str(v if v is not None else ""))


def build_empire_dashboard(
    metrics: list[dict[str, Any]],
    channel_memories: list[dict[str, Any]],
    date_str: str,
    dry_run: bool = False,
) -> Path:
    total_views = sum(int(m.get("total_views") or 0) for m in metrics)
    total_subs = sum(int(m.get("subs") or 0) for m in metrics)
    delta_views = sum(int(m.get("views_delta") or 0) for m in metrics)
    uploaded_ok = sum(1 for m in metrics if m.get("uploaded_today"))
    flags = get_feature_flags()
    stop_badge = "🛑 EMERGENCY STOP" if flags.get("emergency_stop") else "🟢 AUTOPILOT ACTIVE"
    updated_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    mem_by_name = {c["channel"]: c for c in channel_memories}

    cards_html = []
    for m in sorted(metrics, key=lambda x: int(x.get("total_views") or 0), reverse=True):
        name = m.get("name", "Channel")
        mem = mem_by_name.get(name, {})
        ypp = mem.get("ypp_progress", {"subs_pct": 0, "views_pct": 0})
        status_cls = "ok" if m.get("uploaded_today") else "warn"
        status_txt = "Uploaded ✅" if m.get("uploaded_today") else "Pending / Watch ⚠️"
        voice = mem.get("voice_lock", "configured")
        cards_html.append(f"""
        <div class="card">
          <div class="card-head">
            <span class="ch-name">{_e(m.get('emoji', '📺'))} {_e(name)}</span>
            <span class="badge {status_cls}">{status_txt}</span>
          </div>
          <div class="kpi-row">
            <div><div class="k-lbl">Total Views</div><div class="k-val">{int(m.get('total_views') or 0):,}</div></div>
            <div><div class="k-lbl">Latest Video</div><div class="k-val">{int(m.get('latest_views') or 0):,}</div></div>
            <div><div class="k-lbl">Subscribers</div><div class="k-val">{int(m.get('subs') or 0):,}</div></div>
          </div>
          <div class="meta">🎙️ Voice: {_e(voice)}</div>
          <div class="bar-wrap">
            <div class="bar-lbl">YPP Subs ({ypp.get('subs_pct', 0)}%)</div>
            <div class="bar"><div class="fill" style="width:{min(100, float(ypp.get('subs_pct', 0)))}%"></div></div>
          </div>
        </div>""")

    decisions_html = ""
    if JOURNAL_PATH.exists():
        try:
            entries = (json.loads(JOURNAL_PATH.read_text(encoding="utf-8")).get("entries") or [])[-8:][::-1]
            rows = []
            for d in entries:
                rows.append(
                    f"<li><b>{_e(d.get('channel'))}</b> · {_e(d.get('chosen_action'))} "
                    f"<span class='dim'>(conf {_e(d.get('confidence'))})</span> → {_e(d.get('result'))}</li>"
                )
            decisions_html = "".join(rows)
        except Exception:
            pass
    if not decisions_html:
        decisions_html = "<li class='dim'>No live decisions logged yet — first entries populate on tonight's 10 PM IST run.</li>"

    page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Master Empire CEO v5.0 — Live Dashboard</title>
<style>
  :root {{ --bg:#080b14; --card:#111827; --border:#1f2937; --text:#f3f4f6; --dim:#9ca3af; --accent:#00e5ff; --ok:#10b981; --warn:#f59e0b; }}
  * {{ box-sizing:border-box; margin:0; padding:0; }}
  body {{ background:var(--bg); color:var(--text); font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif; padding:18px; max-width:960px; margin:0 auto; }}
  header {{ display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:10px; margin-bottom:18px; border-bottom:1px solid var(--border); padding-bottom:14px; }}
  h1 {{ font-size:1.25rem; letter-spacing:0.3px; }}
  .pill {{ background:#0f172a; border:1px solid var(--border); padding:6px 12px; border-radius:999px; font-size:0.78rem; color:var(--accent); font-weight:700; }}
  .hero {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); gap:12px; margin-bottom:20px; }}
  .stat {{ background:var(--card); border:1px solid var(--border); border-radius:14px; padding:14px; }}
  .stat .lbl {{ color:var(--dim); font-size:0.75rem; text-transform:uppercase; }}
  .stat .val {{ font-size:1.45rem; font-weight:800; margin-top:4px; color:#fff; }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(260px,1fr)); gap:14px; margin-bottom:22px; }}
  .card {{ background:var(--card); border:1px solid var(--border); border-radius:14px; padding:15px; }}
  .card-head {{ display:flex; justify-content:space-between; align-items:center; margin-bottom:12px; gap:8px; }}
  .ch-name {{ font-weight:800; font-size:1rem; }}
  .badge {{ font-size:0.72rem; padding:4px 9px; border-radius:999px; font-weight:700; }}
  .badge.ok {{ background:rgba(16,185,129,.16); color:#34d399; }}
  .badge.warn {{ background:rgba(245,158,11,.16); color:#fbbf24; }}
  .kpi-row {{ display:grid; grid-template-columns:repeat(3,1fr); gap:8px; margin-bottom:10px; }}
  .k-lbl {{ font-size:0.7rem; color:var(--dim); }}
  .k-val {{ font-size:1.05rem; font-weight:700; margin-top:2px; }}
  .meta {{ font-size:0.75rem; color:var(--dim); margin-bottom:10px; }}
  .bar-lbl {{ font-size:0.72rem; color:var(--dim); margin-bottom:4px; }}
  .bar {{ height:7px; background:#1f2937; border-radius:999px; overflow:hidden; }}
  .fill {{ height:100%; background:linear-gradient(90deg,#00e5ff,#3b82f6); }}
  .panel {{ background:var(--card); border:1px solid var(--border); border-radius:14px; padding:16px; }}
  .panel h2 {{ font-size:1rem; margin-bottom:10px; color:var(--accent); }}
  ul {{ list-style:none; display:flex; flex-direction:column; gap:8px; font-size:0.86rem; line-height:1.4; }}
  .dim {{ color:var(--dim); }}
  footer {{ text-align:center; color:var(--dim); font-size:0.75rem; margin-top:20px; }}
</style>
</head>
<body>
  <header>
    <div>
      <h1>👑 Master Empire CEO v5.0</h1>
      <div class="dim" style="font-size:0.8rem;margin-top:3px;">Date: {_e(date_str)} · Updated: {_e(updated_utc)} · Budget: ₹0</div>
    </div>
    <span class="pill">{stop_badge}</span>
  </header>

  <section class="hero">
    <div class="stat"><div class="lbl">Total Empire Views</div><div class="val">{total_views:,}</div></div>
    <div class="stat"><div class="lbl">24h View Delta</div><div class="val">+{delta_views:,}</div></div>
    <div class="stat"><div class="lbl">Total Subscribers</div><div class="val">{total_subs:,}</div></div>
    <div class="stat"><div class="lbl">Uploads Today</div><div class="val">{uploaded_ok}/{len(metrics)}</div></div>
  </section>

  <section class="grid">{"".join(cards_html)}</section>

  <section class="panel">
    <h2>📋 Recent CEO Decision Journal</h2>
    <ul>{decisions_html}</ul>
  </section>

  <footer>Autonomous YouTube Empire Operating System (AYEOS v5.0) · 100% ₹0 GitHub Pages Dashboard</footer>
</body>
</html>"""

    if not dry_run:
        DOCS_INDEX.parent.mkdir(parents=True, exist_ok=True)
        DOCS_INDEX.write_text(page, encoding="utf-8")
    return DOCS_INDEX
