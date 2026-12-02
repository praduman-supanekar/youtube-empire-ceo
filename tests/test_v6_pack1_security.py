import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.approval_manager import create_approval_request, verify_and_consume_approval
from src.audit_trail import append_audit_event, verify_chain_integrity
from src.autonomy_governor import authorize_autonomous_action
from src.secret_scanner import check_credential_rotation, scan_repository_for_secrets


class TestCEOv6Pack1Security(unittest.TestCase):
    def test_repo_has_zero_plaintext_secrets(self):
        leaks = scan_repository_for_secrets()
        self.assertEqual(leaks, [], f"Unexpected secret leaks found: {leaks}")

    def test_credential_rotation_registry_clean(self):
        due = check_credential_rotation()
        self.assertEqual(due, [])

    def test_hash_chained_audit_trail_detects_tampering(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "trail.jsonl"
            import src.audit_trail as at
            orig = at.TRAIL_PATH
            at.TRAIL_PATH = p
            try:
                append_audit_event(actor="ceo", action="test_1", target="repo1", permission_level="LEVEL_1", result="OK")
                append_audit_event(actor="ceo", action="test_2", target="repo2", permission_level="LEVEL_1", result="OK")
                ok, _ = verify_chain_integrity(p)
                self.assertTrue(ok)
                # Tamper with line 1
                lines = p.read_text(encoding="utf-8").splitlines()
                obj = json.loads(lines[0])
                obj["result"] = "TAMPERED"
                lines[0] = json.dumps(obj)
                p.write_text("\n".join(lines) + "\n", encoding="utf-8")
                ok2, msg2 = verify_chain_integrity(p)
                self.assertFalse(ok2)
                self.assertIn("Tampered", msg2)
            finally:
                at.TRAIL_PATH = orig

    def test_action_bound_approval_rejects_replay_and_modified_payload(self):
        payload = {"repo": "pancham2008/flickmind-recaps-bot", "pr": 42}
        req = create_approval_request(
            owner_chat_id="8938343326", action="merge_code_pr", target_repo=payload["repo"],
            payload=payload, risk="medium", rollback_plan="git revert"
        )
        # Wrong owner rejected
        ok_wrong, _ = verify_and_consume_approval(req, actor_chat_id="999999", nonce=req["nonce"], payload=payload)
        self.assertFalse(ok_wrong)
        # Modified payload rejected
        ok_mod, _ = verify_and_consume_approval(req, actor_chat_id="8938343326", nonce=req["nonce"], payload={"repo": payload["repo"], "pr": 99})
        self.assertFalse(ok_mod)
        # Exact match succeeds once
        ok_good, _ = verify_and_consume_approval(req, actor_chat_id="8938343326", nonce=req["nonce"], payload=payload)
        self.assertTrue(ok_good)
        # Replay rejected
        ok_rep, _ = verify_and_consume_approval(req, actor_chat_id="8938343326", nonce=req["nonce"], payload=payload)
        self.assertFalse(ok_rep)

    def test_autonomy_governor_blocks_paid_and_level4(self):
        ok_paid, _ = authorize_autonomous_action(actor="ceo", action="read_analytics", target="empire", estimated_cost_inr=10.0, dry_run=True)
        self.assertFalse(ok_paid)
        ok_del, _ = authorize_autonomous_action(actor="ceo", action="delete_channel_or_repo", target="empire", dry_run=True)
        self.assertFalse(ok_del)
        ok_l1, _ = authorize_autonomous_action(actor="ceo", action="safe_transient_retry", target="repo", dry_run=True)
        self.assertTrue(ok_l1)


if __name__ == "__main__":
    unittest.main()
