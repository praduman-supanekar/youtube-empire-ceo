"""Packaging, 21-Formula Hook Scorer & Single-Fix Channel Auditor (v6.0.2 — Zero-Quota, Pure Python).

Inspired by deterministic title/hook linting (40-char mobile survival, vague-word ban, 5-property weakest-link hook scoring)
integrated into Master Empire CEO v6.0.2 autonomous 8-channel pipeline.
"""
from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Any

AUDIT_OUT = Path("data/packaging_hook_audit.json")

VAGUE_WORDS = {
    "amazing", "incredible", "insane", "crazy", "huge", "massive", "ultimate",
    "best", "powerful", "secret", "revolutionary", "mindblowing", "epic",
    "perfect", "complete", "everything", "unbelievable",
}
STOP_WORDS = {
    "the", "a", "an", "of", "for", "to", "in", "on", "and", "or", "is", "are",
    "with", "your", "you", "my", "i", "this", "that", "it", "how", "what", "why",
}
FILLER_WORDS = {
    "basically", "actually", "literally", "just", "really", "very", "so", "kind",
    "sort", "like", "guys", "hey", "welcome", "today", "video", "subscribe", "channel",
}
CONCRETE_RE = re.compile(r"\b(\d[\d,.]*\s?(%|k|m|x|s|h)?|\$\d|\d+\s?(second|minute|hour|day|week|month|year)s?)\b", re.I)
YOU_RE = re.compile(r"\b(you|your|yours|you're|youre|yourself)\b", re.I)
STAKE_RE = re.compile(r"\b(lose|lost|wasting|waste|quit|fail|broke|cost|risk|before|stop|never|die|dying|dead|trap|survive)\b", re.I)
CURIOSITY_RE = re.compile(r"\b(why|how|what|which|until|before|but|nobody|almost|except|reason|actually|hidden)\b", re.I)

HOOK_FORMULAS = [
    ("The Statistic", [r"\b\d+(\.\d+)?\s?%", r"\b\d+ (out of|in) \d+\b"]),
    ("Someone Else's Result", [r"\bthis (man|woman|guy|boy|girl|channel|crew)\b", r"\bwent from .* to\b"]),
    ("The Mistake", [r"\byou('re| are) (probably |still )?(doing|making)\b", r"\bstop (doing )?\b"]),
    ("Contrarian Flip", [r"\beveryone (says|thinks|tells you)\b", r"\bis (actually )?wrong\b", r"\bnobody (tells|talks about)\b"]),
    ("The Reveal", [r"\bhere('s| is) (the|exactly|what)\b", r"\bwhat really happened\b"]),
    ("The Clock", [r"\bin (the next )?\d+ (seconds|minutes|hours|days)\b", r"\bfor \d+ (days|hours|minutes)\b"]),
    ("The Warning", [r"\bdo not\b", r"\bdon'?t (open|look|trust|sleep|answer)\b", r"\bbefore you\b"]),
    ("The Question", [r"^(why|how|what|when|should|can|would|could)\b", r"\?\s*$"]),
    ("The Insider", [r"\b(nobody|almost nobody|most people) (knows?|notices?|sees?)\b", r"\bhidden\b", r"\bburied\b"]),
    ("The Impossible Claim", [r"\bwithout\b", r"\bnever\b", r"\bzero\b"]),
    ("The Direct Address", [r"^if you\b", r"^pov\b", r"\bimagine\b"]),
]


def lint_title(title: str) -> dict[str, Any]:
    """Lints a YouTube title for 40-char mobile survival, vague filler, caps ceiling, and front-loading."""
    t = re.sub(r"#\w+", "", str(title or "")).strip()
    n = len(t)
    words = re.findall(r"[a-z0-9']+", t.lower())
    issues: list[str] = []
    good: list[str] = []

    if n > 100:
        issues.append(f"too_long({n}>100)")
    elif n > 60:
        issues.append(f"desktop_cut({n}>60)")
    else:
        good.append("fits_desktop")

    if n > 42:
        issues.append("mobile_cut(>42)")

    caps = [w for w in t.split() if len(w) > 2 and w.isupper()]
    if len(caps) > 2:
        issues.append(f"all_caps_spam({len(caps)})")

    vague = sorted({w for w in words if w in VAGUE_WORDS})
    if vague:
        issues.append(f"vague({','.join(vague[:2])})")

    if CONCRETE_RE.search(t):
        good.append("concrete_number")
    else:
        issues.append("no_number_or_name")

    front = [w for w in words[:3] if w not in STOP_WORDS]
    if not front:
        issues.append("weak_front_3_words")

    score = max(0, min(100, 100 - 14 * len(issues) + 5 * len(good)))
    return {"title": t, "chars": n, "score": score, "issues": issues, "good": good}


def score_hook(hook_text: str) -> dict[str, Any]:
    """5-property weakest-link hook scorer (60% mean + 40% weakest property)."""
    t = str(hook_text or "").strip()
    w = re.findall(r"[a-z0-9'%$.]+", t.lower())
    if not w:
        return {"verdict": 0, "band": "WEAK", "weakest": "BREVITY", "formula": "None", "props": {}}

    nums = len(CONCRETE_RE.findall(t))
    vague = sum(1 for x in w if x in VAGUE_WORDS)
    filler = sum(1 for x in w if x in FILLER_WORDS)
    spec = max(0, min(100, 34 + nums * 22 - vague * 16 - filler * 5 + min(18, 6 * sum(1 for x in t.split()[1:] if x[:1].isupper()))))

    you_cnt = len(YOU_RE.findall(t))
    addr = max(0, min(100, 26 + you_cnt * 20 + (30 if YOU_RE.search(" ".join(t.split()[:6])) else 0)))

    stake_cnt = len(STAKE_RE.findall(t))
    stk = max(0, min(100, 22 + stake_cnt * 26 + (14 if CONCRETE_RE.search(t) else 0)))

    cur_cnt = len(CURIOSITY_RE.findall(t))
    q = 18 if t.endswith("?") else 0
    closed = -18 if re.search(r"\b(because|so that|which means)\b", t, re.I) else 0
    cur = max(0, min(100, 24 + cur_cnt * 17 + q + closed))

    wc = len(w)
    brev = 100 if 9 <= wc <= 24 else (max(30, 100 - (9 - wc) * 11) if wc < 9 else max(10, 100 - (wc - 24) * 7))

    props = {"SPECIFICITY": spec, "ADDRESS": addr, "STAKES": stk, "CURIOSITY": cur, "BREVITY": brev}
    vals = list(props.values())
    verdict = round(0.6 * (sum(vals) / len(vals)) + 0.4 * min(vals))
    band = "STRONG" if verdict >= 72 else ("WORKABLE" if verdict >= 55 else "WEAK")
    weakest = min(props, key=props.get)

    best_f, best_hits = "Unclassified", 0
    for fname, pats in HOOK_FORMULAS:
        hits = sum(1 for p in pats if re.search(p, t, re.I))
        if hits > best_hits:
            best_f, best_hits = fname, hits

    return {"verdict": verdict, "band": band, "weakest": weakest, "formula": best_f, "props": props}


def pick_single_biggest_fix(m: dict[str, Any], title_lint: dict[str, Any], hook_res: dict[str, Any]) -> str:
    """yt-audit rule: name ONE biggest bottleneck per channel, not twenty."""
    rep = m.get("repetition_audit") or {}
    if rep.get("status") == "CRITICAL":
        return "FORMAT: Repeated title/template — Auto-Ban active"
    avp = float(m.get("avp") or 0.0)
    if avp > 0 and avp < 55.0:
        return f"HOOK/PACING: 28d View% {avp:.0f}% — tighten first 3s ({hook_res['weakest']})"
    if title_lint["score"] < 70 and title_lint["issues"]:
        return f"PACKAGING: {title_lint['issues'][0]}"
    if hook_res["verdict"] < 55:
        return f"HOOK: Weakest={hook_res['weakest']} ({hook_res['verdict']}/100)"
    return "SCALE: Packaging & hook healthy — keep format"


def run_packaging_and_hook_audit(metrics: list[dict[str, Any]], dry_run: bool = False) -> dict[str, Any]:
    per_channel: dict[str, Any] = {}
    lines: list[str] = []
    weak_count = 0

    for m in metrics:
        if not m.get("api_ok"):
            continue
        name = str(m.get("name") or "unknown")
        recent = m.get("recent_titles") or ([m["latest_title"]] if m.get("latest_title") else [])
        linted = [lint_title(t) for t in recent[:5]]
        avg_title_score = round(sum(x["score"] for x in linted) / max(1, len(linted)), 1) if linted else 0.0
        latest_lint = linted[0] if linted else lint_title(m.get("latest_title", ""))
        hook_res = score_hook(m.get("latest_title", ""))
        one_fix = pick_single_biggest_fix(m, latest_lint, hook_res)

        if latest_lint["score"] < 70 or hook_res["verdict"] < 55:
            weak_count += 1

        res = {
            "avg_title_score": avg_title_score,
            "latest_title_lint": latest_lint,
            "hook_score": hook_res,
            "single_biggest_fix": one_fix,
        }
        per_channel[name] = res
        m["packaging_audit"] = res
        icon = "🟢" if ("healthy" in one_fix.lower()) else "🟡"
        lines.append(
            f"• {icon} <b>{html.escape(name)}:</b> Title <b>{latest_lint['score']}/100</b> | Fix: <i>{html.escape(one_fix)}</i>"
        )

    payload = {
        "checked_channels": len(per_channel),
        "needs_packaging_fix": weak_count,
        "channels": per_channel,
        "report_lines": lines,
    }
    if not dry_run:
        AUDIT_OUT.parent.mkdir(parents=True, exist_ok=True)
        AUDIT_OUT.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return payload
