"""Master Empire CEO v6.1 — Anti-AI-Slop & Repetition Watchdog.
Inspects the last 10 uploaded video titles per channel to catch topic loops, snake_case title leaks,
and high-similarity clusters BEFORE YouTube's Inauthentic Content filter penalizes the channel,
then automatically feeds banned_topics + avoid_lessons into each repo's config/ceo_directives.json."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

SNAKE_CASE_RE = re.compile(r"\b[a-z0-9]+(?:_[a-z0-9]+)+\b")

STOPWORDS: set[str] = {
    "what", "happens", "when", "your", "that", "this", "with", "from", "into",
    "over", "under", "about", "after", "before", "could", "would", "should",
    "there", "their", "they", "them", "then", "than", "just", "only", "even",
    "more", "most", "very", "here", "where", "which", "while", "shorts", "short",
    "story", "secret", "hidden", "truth", "never", "still", "will", "have",
    "inside", "real", "miracle", "stop", "falling", "trap", "wait", "until",
}


def _tokenize(title: str) -> set[str]:
    cleaned = re.sub(r"#shorts\b", "", str(title or "").lower())
    return {t for t in re.findall(r"[a-z0-9]{4,}", cleaned) if t not in STOPWORDS}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    union = a | b
    return len(a & b) / len(union) if union else 0.0


def audit_channel_recent_titles(channel_name: str, recent_titles: list[str]) -> dict[str, Any]:
    """Audit up to 10 recent titles for a single channel for repetition loops and snake_case leaks."""
    titles = [str(t or "").strip() for t in (recent_titles or []) if str(t or "").strip()][:10]
    if not titles:
        return {
            "channel": channel_name,
            "checked_count": 0,
            "slop_risk": "LOW",
            "snake_case_leaks": [],
            "repeated_terms": [],
            "high_similarity_pairs": 0,
            "auto_banned_topics": [],
            "avoid_lessons": [],
            "alert": "",
        }

    # 1. Detect accidental snake_case pillar/slug leaks in live YouTube titles
    snake_leaks: list[str] = []
    for t in titles:
        for match in SNAKE_CASE_RE.findall(t):
            if match not in snake_leaks:
                snake_leaks.append(match)

    # 2. Count meaningful tokens across distinct titles (a term in >= 3 titles out of <=10 is a loop!)
    doc_freq: Counter[str] = Counter()
    token_sets: list[set[str]] = []
    for t in titles:
        toks = _tokenize(t)
        token_sets.append(toks)
        for tok in toks:
            doc_freq[tok] += 1

    repeated_terms = [term for term, cnt in doc_freq.most_common(6) if cnt >= 3]

    # 3. Count pairwise near-duplicate title pairs (Jaccard >= 0.42)
    sim_pairs = 0
    for i in range(len(token_sets)):
        for j in range(i + 1, len(token_sets)):
            if _jaccard(token_sets[i], token_sets[j]) >= 0.42:
                sim_pairs += 1

    auto_banned: list[str] = list(dict.fromkeys(repeated_terms[:5] + snake_leaks[:3]))
    avoid_lessons: list[str] = []
    if repeated_terms:
        avoid_lessons.append(
            f"CEO Watchdog: Stop repeating overused terms ({', '.join(repeated_terms[:4])}) seen in >=3 of last {len(titles)} uploads."
        )
    if snake_leaks:
        avoid_lessons.append(
            f"CEO Watchdog: Sanitize titles — raw snake_case slug leaked ({', '.join(snake_leaks[:3])})."
        )
    if sim_pairs >= 2:
        avoid_lessons.append(
            f"CEO Watchdog: {sim_pairs} near-duplicate title pairs detected — rotate pillar, hook structure & visual style."
        )

    max_repeat = max(doc_freq.values(), default=0)
    if snake_leaks or max_repeat >= 4 or len(repeated_terms) >= 2 or sim_pairs >= 2:
        risk = "HIGH"
    elif repeated_terms or sim_pairs == 1:
        risk = "MEDIUM"
    else:
        risk = "LOW"

    alert = ""
    if risk in ("HIGH", "MEDIUM"):
        parts = []
        if repeated_terms:
            parts.append(f"repeat={','.join(repeated_terms[:3])}")
        if snake_leaks:
            parts.append(f"slug_leak={','.join(snake_leaks[:2])}")
        if sim_pairs:
            parts.append(f"dup_pairs={sim_pairs}")
        alert = f"{channel_name}: {risk} slop risk ({'; '.join(parts)})"

    return {
        "channel": channel_name,
        "checked_count": len(titles),
        "slop_risk": risk,
        "snake_case_leaks": snake_leaks,
        "repeated_terms": repeated_terms,
        "high_similarity_pairs": sim_pairs,
        "auto_banned_topics": auto_banned,
        "avoid_lessons": avoid_lessons,
        "alert": alert,
    }


def run_empire_slop_watchdog(metrics: list[dict[str, Any]]) -> dict[str, Any]:
    """Run Anti-AI-Slop Watchdog across all empire channels and attach directives payload onto each metric."""
    per_channel: dict[str, Any] = {}
    alerts: list[str] = []
    high_risk_channels: list[str] = []
    total_auto_bans = 0

    for m in metrics:
        name = str(m.get("name") or "unknown")
        recent_titles = m.get("recent_titles") or ([m["latest_title"]] if m.get("latest_title") else [])
        res = audit_channel_recent_titles(name, recent_titles)
        per_channel[name] = res
        m["slop_audit"] = res
        m["auto_banned_topics"] = res["auto_banned_topics"]
        m["watchdog_avoid_lessons"] = res["avoid_lessons"]
        total_auto_bans += len(res["auto_banned_topics"])
        if res["slop_risk"] == "HIGH":
            high_risk_channels.append(name)
        if res["alert"]:
            alerts.append(res["alert"])

    return {
        "checked_channels": len(per_channel),
        "high_risk_count": len(high_risk_channels),
        "high_risk_channels": high_risk_channels,
        "total_auto_bans": total_auto_bans,
        "alerts": alerts,
        "channels": per_channel,
    }
