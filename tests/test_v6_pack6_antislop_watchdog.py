"""Unit tests for Master Empire CEO v6.1 Anti-AI-Slop Watchdog & Directives Sync."""

import base64
import json
import unittest
from unittest import mock

from src.anti_slop_watchdog import audit_channel_recent_titles, run_empire_slop_watchdog
from src.cross_repo_manager import REPO_MAP, _push_ceo_directives


class TestCEOv6Pack6AntiSlopWatchdog(unittest.TestCase):
    def test_detects_repetition_loop_and_snake_case_leak(self) -> None:
        titles = [
            "Sherpa Survives 6 Days in Everest Whiteout Miracle #Shorts",
            "Sherpa Survives 6 Days in Everest Blizzard Miracle #Shorts",
            "Sherpa Lost 6 Days on Everest Blizzard Survives #Shorts",
            "6 Days Lost in Everest's Death Zone: Sherpa's Miracle #Shorts",
            "STOP Falling For This real_survival_miracles Trap! #Shorts",
        ]
        res = audit_channel_recent_titles("PanchamDocs", titles)
        self.assertEqual(res["slop_risk"], "HIGH")
        self.assertIn("real_survival_miracles", res["snake_case_leaks"])
        self.assertIn("sherpa", res["auto_banned_topics"])
        self.assertGreaterEqual(res["high_similarity_pairs"], 2)

    def test_clean_diverse_titles_score_low_risk(self) -> None:
        titles = [
            "Why Glass Rain Falls Sideways on HD 189733b #Shorts",
            "What Happens Inside Your Lungs After 90 Seconds #Shorts",
            "How Lightning Turns Desert Sand Into Solid Glass #Shorts",
            "Why Denmark Strait Has an Underwater Waterfall #Shorts",
        ]
        res = audit_channel_recent_titles("Inside & Beyond", titles)
        self.assertEqual(res["slop_risk"], "LOW")
        self.assertEqual(res["auto_banned_topics"], [])
        self.assertEqual(res["snake_case_leaks"], [])

    def test_repo_map_targets_praduman_supanekar(self) -> None:
        for ch, (repo, _) in REPO_MAP.items():
            self.assertTrue(repo.startswith("praduman-supanekar/"), f"{ch} points to {repo}")

    def test_watchdog_feeds_banned_topics_into_ceo_directives(self) -> None:
        metrics = [
            {
                "name": "ThePancham",
                "api_ok": True,
                "sync_lag": False,
                "video_count": 20,
                "total_views": 4000,
                "latest_views": 77,
                "latest_title": "The 3:12 AM Doorbell Alert That Wasn't a Visitor #Shorts",
                "recent_titles": [
                    "The 3:12 AM Doorbell Alert That Wasn't a Visitor #Shorts",
                    "The 3:12 AM Doorbell Glitch You Won't Believe #Shorts",
                    "Smart Doorbell Rings at 3:12 AM #Shorts",
                    "Midnight Doorbell Glitch Reveals Listener #Shorts",
                ],
            }
        ]
        summary = run_empire_slop_watchdog(metrics)
        self.assertEqual(summary["high_risk_count"], 1)
        self.assertIn("doorbell", metrics[0]["auto_banned_topics"])

        captured_payload = {}

        class FakeResp:
            status_code = 200
            def json(self):
                return {"sha": "abc123", "content": base64.b64encode(b"{}").decode("ascii")}

        def fake_put(url, headers=None, json=None, timeout=20):
            captured_payload["body"] = json
            r = FakeResp()
            r.status_code = 200
            return r

        with mock.patch("src.cross_repo_manager.requests.get", return_value=FakeResp()), \
             mock.patch("src.cross_repo_manager.requests.put", side_effect=fake_put), \
             mock.patch("src.cross_repo_manager.has_executed", return_value=False), \
             mock.patch("src.cross_repo_manager.record_decision"):
            msg = _push_ceo_directives("ThePancham", "praduman-supanekar/horror-stories-bot", "tok", metrics[0], dry_run=False)
            self.assertIn("Directives + AntiSlop synced", msg)
            decoded = json.loads(base64.b64decode(captured_payload["body"]["content"]).decode("utf-8"))
            self.assertIn("doorbell", decoded["banned_topics"])
            self.assertEqual(decoded["slop_risk"], "HIGH")
            self.assertIn("radar_hint", decoded)


if __name__ == "__main__":
    unittest.main()
