"""Master Empire CEO v6.0 (Pack 1) — Automated Secret Leak Scanner & Credential Rotation Checker."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.security_guard import SECRET_PATTERNS

ROOT = Path(__file__).resolve().parent.parent
SCAN_DIRS = ("config", "src", "data", "docs")
SCAN_FILES = ("main.py",)


def scan_repository_for_secrets(base_dir: Path | None = None) -> list[dict[str, Any]]:
    """Scan code, config, data, and generated HTML for accidental plaintext credentials."""
    root = base_dir or ROOT
    findings: list[dict[str, Any]] = []
    targets: list[Path] = [root / f for f in SCAN_FILES if (root / f).is_file()]
    for d in SCAN_DIRS:
        dp = root / d
        if dp.is_dir():
            for p in dp.rglob("*"):
                if p.is_file() and p.suffix.lower() in (".py", ".json", ".jsonl", ".html", ".md", ".yml", ".yaml", ".js"):
                    targets.append(p)

    for fp in targets:
        try:
            text = fp.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        for pat in SECRET_PATTERNS:
            if pat.search(text):
                findings.append({"file": str(fp.relative_to(root)), "pattern": pat.pattern[:24]})
                break
    return findings


def check_credential_rotation(base_dir: Path | None = None) -> list[str]:
    """Return rotation warnings for credentials older than rotation_days_default (reads names/dates only)."""
    root = base_dir or ROOT
    cfg_p = root / "config" / "token_audit.json"
    if not cfg_p.exists():
        return []
    try:
        cfg = json.loads(cfg_p.read_text(encoding="utf-8"))
    except Exception:
        return ["token_audit.json unreadable"]
    max_days = int(cfg.get("rotation_days_default", 90))
    now = datetime.now(timezone.utc)
    due: list[str] = []
    for c in cfg.get("credentials") or []:
        try:
            dt = datetime.strptime(c["last_rotated"], "%Y-%m-%d").replace(tzinfo=timezone.utc)
            age = (now - dt).days
            if age >= max_days:
                due.append(f"{c['name']} ({age}d old — rotation recommended)")
        except Exception:
            continue
    return due
