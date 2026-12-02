import unittest
from src.channel_managers import CHANNEL_PROFILES, compute_ypp_progress, update_all_channel_memories
from src.dashboard_builder import build_empire_dashboard
from src.self_coder_pr import open_safe_diagnostic_pr


class TestCEOv5Stage2(unittest.TestCase):
    def test_eight_independent_channel_profiles(self):
        self.assertEqual(len(CHANNEL_PROFILES), 8)
        voices = [v["voice"] for k, v in CHANNEL_PROFILES.items() if k != "BloxTwist"]
        # Verify unique voice isolation across automated channels
        self.assertEqual(len(voices), len(set(voices)))

    def test_ypp_progress_math(self):
        ypp = compute_ypp_progress(250, 500_000, 10_000_000)
        self.assertEqual(ypp["subs_pct"], 25.0)
        self.assertEqual(ypp["views_pct"], 5.0)

    def test_channel_memories_and_dashboard_dry_run(self):
        sample_metrics = [
            {"name": "DoggoLogic", "emoji": "🐶", "subs": 2, "total_views": 3265, "latest_views": 189, "video_count": 15, "uploaded_today": True, "views_delta": 189},
            {"name": "ThePancham", "emoji": "🎯", "subs": 2, "total_views": 1126, "latest_views": 137, "video_count": 12, "uploaded_today": True, "views_delta": 137},
        ]
        mems = update_all_channel_memories(sample_metrics, dry_run=True)
        self.assertEqual(len(mems), 2)
        dash = build_empire_dashboard(sample_metrics, mems, "02 December 2026", dry_run=True)
        self.assertTrue(str(dash).endswith("docs/index.html"))

    def test_self_coder_pr_respects_feature_flag_off_by_default(self):
        res = open_safe_diagnostic_pr(
            channel_name="Roughly Smart", repo="roughlysmartyt/roughly-smart-bot",
            token="dummy", run_id=12345, failure_summary="KeyError: test", dry_run=True
        )
        self.assertIn("standby", res.lower())


if __name__ == "__main__":
    unittest.main()
