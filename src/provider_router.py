"""Free Provider Health Router (v6.0 Pack 3 — X17 — Strict ₹0 Stack)."""
from __future__ import annotations

FREE_PROVIDER_CHAINS = {
    "llm_text": ["groq", "gemini_free"],
    "voice_stt": ["groq_whisper"],
    "voice_tts": ["edge_tts"],
    "visuals": ["pixabay_free", "cloudflare_neurons_free", "pillow_local"],
}


def select_healthy_provider(capability: str, provider_health: dict[str, dict] | None = None) -> dict:
    chain = FREE_PROVIDER_CHAINS.get(capability, [])
    health = provider_health or {}
    for p in chain:
        st = health.get(p, {})
        if st.get("rate_limited") or int(st.get("consecutive_errors", 0)) >= 3:
            continue
        return {"capability": capability, "selected": p, "fallback_chain": chain, "cost_inr": 0}
    return {"capability": capability, "selected": chain[-1] if chain else "none", "fallback_chain": chain, "degraded": True, "cost_inr": 0}
