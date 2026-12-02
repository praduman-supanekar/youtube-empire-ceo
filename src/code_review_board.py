"""AI Code Review Board — Static Security & Policy Gate for PRs (v6.0 Pack 3 — X11)."""
from __future__ import annotations

import re

BLOCK_RULES = [
    ("hardcoded_github_pat", r"gh[pousr]_[A-Za-z0-9_]{20,}"),
    ("hardcoded_google_key", r"AIza[0-9A-Za-z\-_]{35}"),
    ("dangerous_eval_exec", r"\b(eval|exec)\s*\("),
    ("paid_openai_billing", r"api\.openai\.com/v1"),
    ("emergency_stop_bypass", r"emergency_stop\s*=\s*False"),
]


def review_code_diff(diff_text: str) -> dict:
    findings = []
    for rule_name, pat in BLOCK_RULES:
        if re.search(pat, diff_text or ""):
            findings.append({"severity": "BLOCKER", "rule": rule_name})
    verdict = "APPROVE" if not findings else "REQUEST_CHANGES"
    return {"verdict": verdict, "blocker_count": len(findings), "findings": findings}
