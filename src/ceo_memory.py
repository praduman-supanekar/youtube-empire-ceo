"""CEO Memory Intelligence — Long-Term Episodic Lessons (v6.0 Pack 3 — X4)."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

IST = timezone(timedelta(hours=5, minutes=30))
MEM_PATH = Path("data/ceo_memory.json")


def remember_lesson(
    channel: str,
    category: str,
    lesson: str,
    confidence: float = 0.8,
    mem_path: Path = MEM_PATH,
    dry_run: bool = False,
) -> dict:
    data = json.loads(mem_path.read_text(encoding="utf-8")) if mem_path.exists() else {"lessons": []}
    entry = {
        "ts": datetime.now(IST).isoformat(),
        "channel": channel,
        "category": category,
        "lesson": lesson[:300],
        "confidence": round(float(confidence), 2),
    }
    data.setdefault("lessons", []).append(entry)
    data["lessons"] = data["lessons"][-200:]
    if not dry_run:
        mem_path.parent.mkdir(parents=True, exist_ok=True)
        mem_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return entry


def recall_channel_lessons(channel: str, limit: int = 5, mem_path: Path = MEM_PATH) -> list[dict]:
    if not mem_path.exists():
        return []
    data = json.loads(mem_path.read_text(encoding="utf-8"))
    matches = [e for e in data.get("lessons", []) if e.get("channel", "").lower() == channel.lower()]
    return matches[-limit:]
