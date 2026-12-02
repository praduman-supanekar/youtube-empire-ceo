"""Dependency Update Intelligence (v6.0 Pack 2 — X14)."""
from __future__ import annotations

import re
from pathlib import Path

RISKY_OR_DEPRECATED = {
    "pycrypto": "Deprecated/unmaintained — migrate to cryptography",
    "oauth2client": "Deprecated — use google-auth / requests OAuth2",
    "nose": "Deprecated test runner — use unittest/pytest",
}


def audit_requirements_text(content: str) -> dict:
    advisories = []
    seen = {}
    pinned = 0
    unpinned = 0

    for idx, raw in enumerate(content.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        pkg_match = re.match(r"^([A-Za-z0-9_.-]+)(.*)$", line)
        if not pkg_match:
            continue
        pkg = pkg_match.group(1).lower()
        spec = pkg_match.group(2).strip()

        if pkg in seen:
            advisories.append({"severity": "MEDIUM", "package": pkg, "line": idx, "note": f"Duplicate entry (first at line {seen[pkg]})"})
        seen[pkg] = idx

        if pkg in RISKY_OR_DEPRECATED:
            advisories.append({"severity": "HIGH", "package": pkg, "line": idx, "note": RISKY_OR_DEPRECATED[pkg]})

        if "==" in spec:
            pinned += 1
        else:
            unpinned += 1
            advisories.append({"severity": "LOW", "package": pkg, "line": idx, "note": "Unpinned version — pin with == for reproducible builds"})

    return {
        "total_packages": len(seen),
        "pinned": pinned,
        "unpinned": unpinned,
        "advisories": advisories,
    }


def audit_requirements_file(path: Path = Path("requirements.txt")) -> dict:
    if not path.exists():
        return {"total_packages": 0, "pinned": 0, "unpinned": 0, "advisories": [], "note": "requirements.txt not present"}
    return audit_requirements_text(path.read_text(encoding="utf-8"))
