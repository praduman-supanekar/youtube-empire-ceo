"""Audience Psychology Engine (v6.0 Pack 3 — X5)."""
from __future__ import annotations

CHANNEL_PSYCH_PROFILE = {
    "PanchamDocs": {"primary_driver": "curiosity_awe", "retention_lever": "3s visual payoff + rapid escalation"},
    "DoggoLogic": {"primary_driver": "humor_empathy", "retention_lever": "relatable pet inner monologue + punchline"},
    "MidnightPOV": {"primary_driver": "nostalgia_mood", "retention_lever": "ambient loop + emotional caption sync"},
    "ThePancham": {"primary_driver": "suspense_fear", "retention_lever": "unresolved tension until final 3 seconds"},
    "Inside & Beyond": {"primary_driver": "scale_wonder", "retention_lever": "mind-bending size/time comparisons"},
    "FlickMind": {"primary_driver": "narrative_tension", "retention_lever": "instant conflict hook + twist reveal"},
    "Roughly Smart": {"primary_driver": "intellectual_humor", "retention_lever": "witty storytelling + visual gags"},
    "BloxTwist": {"primary_driver": "social_drama_twist", "retention_lever": "character betrayal + cliffhanger"},
}


def analyze_audience_psychology(metrics: list[dict]) -> dict:
    profiles = {}
    for m in metrics:
        name = m.get("name", "unknown")
        views = max(1, int(m.get("latest_views", 0)))
        likes = int(m.get("latest_likes", 0))
        comments = int(m.get("latest_comments", 0))
        eng_score = round(((likes + comments * 3) / views) * 100.0, 2)
        base = CHANNEL_PSYCH_PROFILE.get(name, {"primary_driver": "curiosity", "retention_lever": "strong 3s hook"})
        profiles[name] = {
            **base,
            "engagement_index_pct": eng_score,
            "resonance": "STRONG" if eng_score >= 4.0 else ("MODERATE" if eng_score >= 1.5 else "NEEDS_STRONGER_HOOK"),
        }
    return {"channel_psychology": profiles}
