"""Master Empire CEO v5.0 — Security Guard:
1. Secret Redaction (never leak tokens/PATs/API keys in logs, reports, or prompts)
2. Prompt-Injection Sanitizer for untrusted external text (titles, comments, logs)
3. Emergency Stop & Policy Loader."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent

SECRET_PATTERNS = [
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"gsk_[A-Za-z0-9]{20,}"),
    re.compile(r"AIza[0-9A-Za-z\-_]{25,}"),
    re.compile(r"\b\d{8,12}:[A-Za-z0-9_\-]{25,}\b"),
    re.compile(r"1//[0-9A-Za-z\-_]{30,}"),
    re.compile(r"GOCSPX-[0-9A-Za-z\-_]{15,}"),
]

INJECTION_PATTERNS = [
    re.compile(r"(?i)ignore\s+(all\s+)?previous\s+instructions"),
    re.compile(r"(?i)reveal\s+(your\s+)?(api|secret|token|system\s+prompt)"),
    re.compile(r"(?i)disable\s+emergency\s+stop"),
    re.compile(r"(?i)push\s+directly\s+to\s+main"),
]


def load_json_safe(rel_path: str, default: dict[str, Any]) -> dict[str, Any]:
    p = ROOT / rel_path
    if not p.exists():
        return dict(default)
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return dict(default)


def get_feature_flags() -> dict[str, Any]:
    return load_json_safe("config/feature_flags.json", {"emergency_stop": False})


def get_policy() -> dict[str, Any]:
    return load_json_safe("config/policy.json", {"permission_levels": {}})


def is_emergency_stopped() -> bool:
    return bool(get_feature_flags().get("emergency_stop", False))


def is_action_permitted(action: str, max_level: str = "LEVEL_2_CONTROLLED") -> bool:
    """Check whether an action is allowed under the 4-level permission model."""
    policy = get_policy().get("permission_levels", {})
    allowed_levels = ["LEVEL_1_AUTONOMOUS"]
    if max_level == "LEVEL_2_CONTROLLED":
        allowed_levels.append("LEVEL_2_CONTROLLED")
    for lvl in allowed_levels:
        if action in (policy.get(lvl) or []):
            return True
    return False


def redact_secrets(text: str) -> str:
    """Scrub any accidental credentials from logs, reports, or AI prompts."""
    if not text:
        return ""
    out = str(text)
    for pat in SECRET_PATTERNS:
        out = pat.sub("[REDACTED_SECRET]", out)
    return out


def sanitize_untrusted_text(text: str, max_len: int = 300) -> str:
    """Neutralize prompt-injection attempts inside external comments, titles, or logs."""
    cleaned = redact_secrets(str(text or "")).replace("\r", " ").replace("\n", " ").strip()
    for pat in INJECTION_PATTERNS:
        cleaned = pat.sub("[FILTERED_UNTRUSTED_INSTRUCTION]", cleaned)
    return cleaned[:max_len]
