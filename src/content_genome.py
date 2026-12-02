"""Content Genome Analyzer (v6.0 Pack 3 — X6)."""
from __future__ import annotations

import re

HOOK_PATTERNS = {
    "curiosity_gap": r"\b(why|secret|hidden|truth|never knew|actually|what happens)\b",
    "fear_suspense": r"\b(scary|horror|creepy|never|don't|dark|3am|night)\b",
    "pov_relatable": r"\b(pov|when you|me trying|relatable|alone)\b",
    "number_list": r"\b(\d+\s+(things|facts|reasons|rules|signs|secrets))\b",
    "story_twist": r"\b(twist|ending|betrayed|until|plot|shocking)\b",
}


def extract_title_dna(title: str) -> dict:
    low = (title or "").lower()
    archetypes = [k for k, pat in HOOK_PATTERNS.items() if re.search(pat, low)]
    return {
        "archetypes": archetypes or ["direct_statement"],
        "word_count": len(low.split()),
        "has_question": "?" in title,
        "has_number": bool(re.search(r"\d", low)),
        "concise_hook": 3 <= len(low.split()) <= 11,
    }


def analyze_empire_genome(metrics: list[dict]) -> dict:
    archetype_perf: dict[str, list[int]] = {}
    channel_dna = {}

    for m in metrics:
        name = m.get("name", "unknown")
        title = str(m.get("latest_title", "")).strip()
        views = int(m.get("latest_views", 0))
        dna = extract_title_dna(title)
        channel_dna[name] = {"title": title, "views": views, **dna}
        for arch in dna["archetypes"]:
            archetype_perf.setdefault(arch, []).append(views)

    ranked_dna = sorted(
        (
            {"archetype": k, "avg_views": round(sum(v) / max(1, len(v)), 1), "samples": len(v)}
            for k, v in archetype_perf.items()
        ),
        key=lambda x: x["avg_views"],
        reverse=True,
    )
    return {
        "top_winning_archetype": ranked_dna[0]["archetype"] if ranked_dna else "curiosity_gap",
        "archetype_ranking": ranked_dna,
        "channels": channel_dna,
    }
