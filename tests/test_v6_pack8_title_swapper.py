"""Unit tests for v6.0.3 48-Hour Auto Title-Swapper."""
import unittest
from datetime import datetime, timedelta, timezone

from src.title_swapper import is_eligible_for_title_swap


class TestV6Pack8TitleSwapper(unittest.TestCase):
    def test_eligibility_window_and_threshold(self):
        now = datetime(2026, 12, 7, 14, 0, tzinfo=timezone.utc)
        # 60h old, 20 views vs 200 avg -> ELIGIBLE
        v_low = {
            "video_id": "abc123",
            "privacy": "public",
            "published_at": (now - timedelta(hours=60)).isoformat(),
            "views": 20,
        }
        ok, _ = is_eligible_for_title_swap(v_low, 200.0, set(), now_utc=now)
        self.assertTrue(ok)

        # Already swapped -> BLOCKED
        ok2, reason2 = is_eligible_for_title_swap(v_low, 200.0, {"abc123"}, now_utc=now)
        self.assertFalse(ok2)
        self.assertEqual(reason2, "already_swapped")

        # Too new (20h) -> BLOCKED
        v_new = {**v_low, "published_at": (now - timedelta(hours=20)).isoformat()}
        ok3, _ = is_eligible_for_title_swap(v_new, 200.0, set(), now_utc=now)
        self.assertFalse(ok3)

        # Healthy views (500) -> BLOCKED
        v_good = {**v_low, "views": 500}
        ok4, _ = is_eligible_for_title_swap(v_good, 200.0, set(), now_utc=now)
        self.assertFalse(ok4)


if __name__ == "__main__":
    unittest.main()
