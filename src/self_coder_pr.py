"""Master Empire CEO v5.0 (Stage 2) — Safe Self-Coding Engineer (Blueprint Section 10).
Strictly gated by feature_flags.self_coding_pr_enabled and emergency_stop.
NEVER pushes blind edits directly to main — creates an isolated diagnostic branch + Pull Request
with redacted logs and rollback instructions for owner 1-tap review."""

from __future__ import annotations

import base64
import json
from datetime import datetime, timezone
from typing import Any

import requests

from src.decision_engine import has_executed, record_decision
from src.security_guard import get_feature_flags, is_action_permitted, is_emergency_stopped, redact_secrets


def _headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "YouTube-Empire-CEO-v5-SelfCoder",
    }


def open_safe_diagnostic_pr(
    *,
    channel_name: str,
    repo: str,
    token: str,
    run_id: int,
    failure_summary: str,
    dry_run: bool = False,
) -> str:
    """Create isolated branch ceo-fix/run-<id>, commit redacted incident report, and open a PR for owner review."""
    if is_emergency_stopped():
        return "PR blocked (Emergency Stop)"
    flags = get_feature_flags()
    if not flags.get("self_coding_pr_enabled", False):
        return "PR standby (enable self_coding_pr_enabled in feature_flags.json when ready)"
    if not is_action_permitted("create_fix_branch_and_pr", "LEVEL_2_CONTROLLED"):
        return "PR blocked by policy"

    idem_key = f"diag_pr:{repo}:{run_id}"
    if has_executed(idem_key):
        return f"PR already opened for run #{run_id}"
    if dry_run:
        return f"[DRY] Would open Safe Diagnostic PR on branch ceo-fix/run-{run_id}"

    h = _headers(token)
    branch = f"ceo-fix/run-{run_id}"
    safe_summary = redact_secrets(failure_summary)[:1500]

    # 1. Get main branch SHA
    ref_r = requests.get(f"https://api.github.com/repos/{repo}/git/ref/heads/main", headers=h, timeout=20)
    if ref_r.status_code != 200:
        return f"PR skip (main ref HTTP {ref_r.status_code})"
    base_sha = ref_r.json()["object"]["sha"]

    # 2. Create isolated branch
    requests.post(
        f"https://api.github.com/repos/{repo}/git/refs",
        headers=h,
        json={"ref": f"refs/heads/{branch}", "sha": base_sha},
        timeout=20,
    )

    # 3. Commit redacted incident diagnosis note on the isolated branch
    note_path = f"incidents/run_{run_id}_diagnosis.md"
    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    md = (
        f"# CEO v5.0 Safe Incident Diagnosis — {channel_name}\n\n"
        f"- **Timestamp:** {now_utc}\n"
        f"- **Failed Run ID:** `{run_id}`\n"
        f"- **Safety Policy:** Isolated branch `{branch}` (NEVER pushed directly to `main`).\n\n"
        f"## Redacted Failure Evidence\n```\n{safe_summary}\n```\n\n"
        f"## Rollback Plan\nClose this PR without merging to keep `main` untouched.\n"
    )
    b64 = base64.b64encode(md.encode("utf-8")).decode("ascii")
    requests.put(
        f"https://api.github.com/repos/{repo}/contents/{note_path}",
        headers=h,
        json={"message": f"CEO v5.0: safe diagnostic report for run #{run_id}", "content": b64, "branch": branch},
        timeout=20,
    )

    # 4. Open Pull Request for owner review (LEVEL 3 approval required to merge)
    pr_r = requests.post(
        f"https://api.github.com/repos/{repo}/pulls",
        headers=h,
        json={
            "title": f"[CEO v5.0 Safe Diagnosis] {channel_name} Repeat Failure (Run #{run_id})",
            "head": branch,
            "base": "main",
            "body": f"Automated safe diagnostic PR created by Master Empire CEO v5.0.\n\n- **Run ID:** `{run_id}`\n- **Risk:** Low (diagnostic note only; requires owner review before any code merge).",
        },
        timeout=20,
    )
    if pr_r.status_code in (200, 201):
        pr_url = pr_r.json().get("html_url", "")
        record_decision(
            channel=channel_name, trigger="repeat_failure", problem=f"Run #{run_id} failed >=2 attempts",
            chosen_action="create_fix_branch_and_pr", permission_level="LEVEL_2_CONTROLLED",
            confidence=0.85, reason="Safe isolated PR opened for owner review", result=pr_url,
            idempotency_key=idem_key, dry_run=dry_run
        )
        return f"Safe PR opened: {pr_url}"
    return f"PR HTTP {pr_r.status_code}"
