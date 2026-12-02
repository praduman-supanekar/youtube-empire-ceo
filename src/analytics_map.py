"""Channel-wise Analytics Capability Map (v6.0 Pack 2 — Y5)."""
from __future__ import annotations

import json
from pathlib import Path

MAP_PATH = Path("config/analytics_capability_map.json")


def load_capability_map(path: Path = MAP_PATH) -> dict:
    if not path.exists():
        return {"channels": []}
    return json.loads(path.read_text(encoding="utf-8"))


def get_channel_capabilities(channel_name: str, path: Path = MAP_PATH) -> dict | None:
    cmap = load_capability_map(path)
    for ch in cmap.get("channels", []):
        if ch.get("name", "").lower() == channel_name.lower():
            return ch
    return None


def metric_is_available(channel_name: str, metric: str, path: Path = MAP_PATH) -> bool:
    ch = get_channel_capabilities(channel_name, path=path)
    if not ch:
        return False
    return metric in ch.get("available_metrics", [])


def summarize_capability_map(path: Path = MAP_PATH) -> dict:
    channels = load_capability_map(path).get("channels", [])
    v3_count = sum(1 for c in channels if c.get("apis", {}).get("youtube_data_v3"))
    v2_count = sum(1 for c in channels if c.get("apis", {}).get("youtube_analytics_v2"))
    return {
        "total_channels": len(channels),
        "youtube_data_v3_ready": v3_count,
        "youtube_analytics_v2_ready": v2_count,
        "cadence_breakdown": {
            "daily_shorts": sum(1 for c in channels if c.get("cadence") == "daily_shorts"),
            "biweekly_longform": sum(1 for c in channels if c.get("cadence") == "biweekly_longform"),
            "on_demand": sum(1 for c in channels if c.get("cadence") == "on_demand"),
        },
    }
