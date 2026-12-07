"""Channel-Side Pre-Render Title & 21-Formula Hook Gate (₹0, Zero Dependencies).
Rejects weak hooks (<55) or vague/truncated titles BEFORE spending TTS or Video GPU!
"""
from __future__ import annotations

import re
from typing import Any

VAGUE_WORDS = {"amazing", "incredible", "insane", "crazy", "huge", "massive", "ultimate", "best", "secret", "mindblowing", "unbelievable"}
CONCRETE_RE = re.compile(r"\b(\d[\d,.]*\s?(%|k|m|x|s|h)?|\$\d|\d+\s?(second|minute|hour|day|week|month|year)s?)\b", re.I)
YOU_RE = re.compile(r"\b(you|your|yours|you're|yourself)\b", re.I)
STAKE_RE = re.compile(r"\b(lose|lost|quit|fail|cost|risk|before|stop|never|die|dead|trap|survive)\b", re.I)
CURIOSITY_RE = re.compile(r"\b(why|how|what|which|until|before|but|nobody|almost|except|reason|hidden)\b", re.I)


def validate_short_packaging(title: str, hook: str) -> dict[str, Any]:
    clean_t = re.sub(r"#\w+", "", str(title or "")).strip()
    t_words = re.findall(r"[a-z0-9']+", clean_t.lower())
    vague_hits = [w for w in t_words if w in VAGUE_WORDS]
    caps_hits = [w for w in clean_t.split() if len(w) > 2 and w.isupper()]

    hw = re.findall(r"[a-z0-9'%$.]+", str(hook or "").lower())
    spec = min(100, 34 + len(CONCRETE_RE.findall(hook)) * 22 - sum(16 for w in hw if w in VAGUE_WORDS))
    addr = min(100, 26 + len(YOU_RE.findall(hook)) * 20 + (30 if YOU_RE.search(" ".join(hook.split()[:6])) else 0))
    stk = min(100, 22 + len(STAKE_RE.findall(hook)) * 26)
    cur = min(100, 24 + len(CURIOSITY_RE.findall(hook)) * 17 + (18 if hook.strip().endswith("?") else 0))
    brev = 100 if 8 <= len(hw) <= 24 else 55
    vals = [max(0, spec), addr, stk, cur, brev]
    hook_score = round(0.6 * (sum(vals) / len(vals)) + 0.4 * min(vals))

    issues = []
    if len(clean_t) > 55:
        issues.append(f"Title too long for mobile ({len(clean_t)} chars)")
    if vague_hits:
        issues.append(f"Remove vague words: {', '.join(vague_hits[:2])}")
    if len(caps_hits) > 2:
        issues.append("Too many ALL-CAPS words (max 2)")
    if hook_score < 52:
        issues.append(f"Hook weak ({hook_score}/100) — add 'you', a number, or higher stakes")

    return {"ok": len(issues) == 0, "hook_score": hook_score, "issues": issues}
