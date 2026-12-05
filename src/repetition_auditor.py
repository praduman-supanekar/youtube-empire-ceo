"""Content Repetition & Originality Auditor (v6.0.1 — 8-Channel Auto-Ban Bridge, ₹0 / 0 Extra Quota)."""
from __future__ import annotations

import html
import json
import re
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

AUDIT_PATH = Path("data/repetition_audit.json")

STOPWORDS = {
    "the", "a", "an", "to", "of", "in", "on", "at", "for", "and", "or", "is", "are",
    "was", "were", "be", "it", "this", "that", "with", "from", "by", "as", "you", "your",
    "shorts", "short", "viral", "pov", "story", "video", "part",
}


def normalize_title(title: str) -> str:
    """Strips hashtags, emojis/non-ASCII symbols, punctuation, and extra whitespace."""
    s = re.sub(r"#\w+", " ", str(title or ""))
    s = re.sub(r"[^a-zA-Z0-9\s]", " ", s)
    s = re.sub(r"\s+", " ", s).strip().lower()
    return s


def _content_tokens(norm: str) -> list[str]:
    return [w for w in norm.split() if len(w) >= 2 and w not in STOPWORDS]


def _titles_similar(norm_a: str, norm_b: str) -> bool:
    if not norm_a or not norm_b:
        return False
    if norm_a == norm_b:
        return True
    if SequenceMatcher(None, norm_a, norm_b).ratio() >= 0.78:
        return True
    ta, tb = set(_content_tokens(norm_a)), set(_content_tokens(norm_b))
    if len(ta) >= 3 and len(tb) >= 3:
        jaccard = len(ta & tb) / max(1, len(ta | tb))
        if jaccard >= 0.65:
            return True
    return False


def audit_channel_titles(channel_name: str, recent_titles: list[str]) -> dict[str, Any]:
    """Audits up to 15 recent video titles for exact duplicates, near-duplicates, and repeated stems."""
    cleaned: list[tuple[str, str]] = []
    for raw in (recent_titles or [])[:15]:
        r = str(raw or "").strip()
        n = normalize_title(r)
        if n:
            cleaned.append((r, n))

    if len(cleaned) < 2:
        return {
            "channel": channel_name,
            "checked_videos": len(cleaned),
            "status": "CLEAN",
            "exact_duplicates": [],
            "near_duplicates": [],
            "avoid_patterns": [],
            "banned_titles": [],
            "summary": "No repetition detected",
        }

    # 1) Exact duplicates (after stripping emojis/#Shorts)
    norm_counts = Counter(n for _, n in cleaned)
    first_display: dict[str, str] = {}
    for raw, n in cleaned:
        first_display.setdefault(n, re.sub(r"#\w+", "", raw).strip())

    exact_dups = [
        {"title": first_display[n], "normalized": n, "count": cnt}
        for n, cnt in norm_counts.most_common()
        if cnt >= 2
    ]

    # 2) Near-duplicate pairs (different normalized string but >=78% similar or >=65% token overlap)
    unique_norms = list(dict.fromkeys(n for _, n in cleaned))
    near_dups: list[dict[str, Any]] = []
    seen_near: set[tuple[str, str]] = set()
    for i in range(len(unique_norms)):
        for j in range(i + 1, len(unique_norms)):
            na, nb = unique_norms[i], unique_norms[j]
            if _titles_similar(na, nb):
                pair = (na, nb)
                if pair not in seen_near:
                    seen_near.add(pair)
                    near_dups.append({"a": first_display[na], "b": first_display[nb]})

    # 3) Repeated 3-word phrases across >= 3 videos (template fatigue)
    trigram_counts: Counter[str] = Counter()
    for _, n in cleaned:
        words = n.split()
        seen_in_title = set()
        for k in range(len(words) - 2):
            tg = " ".join(words[k : k + 3])
            if tg not in seen_in_title:
                seen_in_title.add(tg)
                trigram_counts[tg] += 1
    avoid_patterns = [tg for tg, cnt in trigram_counts.most_common(6) if cnt >= 3]

    # Build banned_titles list (exact dups first, then near-dup titles)
    banned_titles: list[str] = []
    for d in exact_dups:
        if d["title"] not in banned_titles:
            banned_titles.append(d["title"])
    for nd in near_dups:
        for t in (nd["a"], nd["b"]):
            if t not in banned_titles:
                banned_titles.append(t)
    banned_titles = banned_titles[:10]

    # Severity
    max_exact = max((d["count"] for d in exact_dups), default=0)
    if max_exact >= 3 or len(exact_dups) >= 2 or (max_exact >= 2 and len(near_dups) >= 1):
        status = "CRITICAL"
    elif exact_dups or len(near_dups) >= 2 or avoid_patterns:
        status = "WARN"
    else:
        status = "CLEAN"

    parts = []
    if exact_dups:
        top = exact_dups[0]
        parts.append(f'"{top["title"][:45]}" ({top["count"]}x)')
    if near_dups:
        parts.append(f"{len(near_dups)} similar title pair(s)")
    if avoid_patterns and not parts:
        parts.append(f'repeated pattern "{avoid_patterns[0]}"')
    summary = ", ".join(parts) if parts else "All recent titles unique"

    return {
        "channel": channel_name,
        "checked_videos": len(cleaned),
        "status": status,
        "exact_duplicates": exact_dups,
        "near_duplicates": near_dups[:5],
        "avoid_patterns": avoid_patterns,
        "banned_titles": banned_titles,
        "summary": summary,
    }


def run_repetition_audit(metrics: list[dict[str, Any]], dry_run: bool = False) -> dict[str, Any]:
    """Audits all channels in metrics, attaches result to each metric, saves JSON, and returns Telegram HTML lines."""
    per_channel: dict[str, dict[str, Any]] = {}
    flagged_lines: list[str] = []
    clean_count = 0
    critical_count = 0
    warn_count = 0

    for m in metrics:
        if not m.get("api_ok"):
            continue
        name = str(m.get("name") or "unknown")
        recent = m.get("recent_titles") or ([m["latest_title"]] if m.get("latest_title") else [])
        res = audit_channel_titles(name, recent)
        per_channel[name] = res
        m["repetition_audit"] = res

        st = res["status"]
        if st == "CRITICAL":
            critical_count += 1
            flagged_lines.append(
                f"• 🔴 <b>{html.escape(name)}:</b> {html.escape(res['summary'])} — <i>Auto-Ban queued</i>"
            )
        elif st == "WARN":
            warn_count += 1
            flagged_lines.append(
                f"• 🟡 <b>{html.escape(name)}:</b> {html.escape(res['summary'])} — <i>Auto-Ban queued</i>"
            )
        else:
            clean_count += 1

    if flagged_lines:
        report_lines = flagged_lines + [f"• ✅ उरलेले <b>{clean_count}</b> चॅनेल्स CLEAN (कोणतेही टायटल रिपीट नाही)"]
    else:
        report_lines = [f"• ✅ सर्व <b>{clean_count}</b> चॅनेल्स CLEAN — शेवटच्या 15 व्हिडिओंमध्ये कोणतेही टायटल रिपीट नाही!"]

    payload = {
        "checked_channels": len(per_channel),
        "critical_count": critical_count,
        "warn_count": warn_count,
        "clean_count": clean_count,
        "channels": per_channel,
        "report_lines": report_lines,
    }

    if not dry_run:
        AUDIT_PATH.parent.mkdir(parents=True, exist_ok=True)
        AUDIT_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    return payload
