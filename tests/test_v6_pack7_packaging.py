"""Unit tests for v6.0.2 Packaging, 21-Formula Hook Scorer & Single-Fix Auditor."""
import unittest
from src.packaging_and_hook_auditor import lint_title, run_packaging_and_hook_audit, score_hook
from src.title_hook_gate import validate_short_packaging


class TestV6Pack7Packaging(unittest.TestCase):
    def test_title_linter_catches_vague_and_mobile_cut(self):
        bad = lint_title("INSANE AMAZING SECRET WAY TO NEVER LOSE MONEY ON ANYTHING IN LIFE FOREVER")
        self.assertLess(bad["score"], 60)
        self.assertTrue(any("vague" in i for i in bad["issues"]))
        self.assertTrue(any("mobile_cut" in i for i in bad["issues"]))

        good = lint_title("72 Days Adrift With Zero Water")
        self.assertGreaterEqual(good["score"], 85)

    def test_hook_scorer_weakest_link_and_formula(self):
        weak = score_hook("Hey guys welcome back to my channel today")
        self.assertEqual(weak["band"], "WEAK")
        strong = score_hook("97% of channels quit before video 30 — why are you risking yours?")
        self.assertGreaterEqual(strong["verdict"], 68)
        self.assertEqual(strong["formula"], "The Statistic")

    def test_run_packaging_audit_names_single_biggest_fix(self):
        metrics = [
            {
                "name": "FlickMind",
                "api_ok": True,
                "avp": 42.0,
                "latest_title": "One Observation Saves Him #Shorts",
                "recent_titles": ["One Observation Saves Him #Shorts"],
                "repetition_audit": {"status": "CRITICAL"},
            }
        ]
        res = run_packaging_and_hook_audit(metrics, dry_run=True)
        self.assertIn("FORMAT: Repeated", res["channels"]["FlickMind"]["single_biggest_fix"])

    def test_channel_gate_validates_packaging(self):
        g = validate_short_packaging(
            "72 Days Adrift at Sea",
            "For 72 days you risk dying alone until a hidden shadow appears — what would you do?",
        )
        self.assertTrue(g["ok"])
        self.assertGreaterEqual(g["hook_score"], 65)


if __name__ == "__main__":
    unittest.main()
