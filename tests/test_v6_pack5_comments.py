"""Tests for Centralized Comment Manager — Phase B (B1 Spam Hold + B2 Approved Replies)."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import src.comment_manager as cm


class TestCommentManagerPhaseB(unittest.TestCase):
    def test_spam_and_abuse_rules(self):
        self.assertEqual(cm.classify_rule_based("Check my channel sub4sub!!"), "spam")
        self.assertEqual(cm.classify_rule_based("DM me on telegram https://t.me/xyz"), "spam")
        self.assertEqual(cm.classify_rule_based("nice nice nice nice nice nice"), "spam")
        self.assertEqual(cm.classify_rule_based("This Shiba face killed me lmao"), "needs_ai_or_genuine")

    def test_zero_robotic_fallback_when_llm_unavailable(self):
        with patch.object(cm, "_call_free_llm", return_value=""):
            self.assertEqual(cm.draft_human_reply("DoggoLogic", "Alarm Video", "Alex", "So relatable!"), "")

    def test_rejects_banned_robotic_phrases_and_duplicates(self):
        with patch.object(cm, "_call_free_llm", return_value="Thanks for sharing your perspective!"):
            self.assertEqual(cm.draft_human_reply("DoggoLogic", "Alarm Video", "Alex", "Great video"), "")
        with patch.object(cm, "_call_free_llm", return_value="Haha right? 19 alarms never work"):
            self.assertEqual(
                cm.draft_human_reply("DoggoLogic", "Alarm Video", "Alex", "Great video", recent_replies=["Haha right? 19 alarms never work"]),
                "",
            )
            self.assertEqual(
                cm.draft_human_reply("DoggoLogic", "Alarm Video", "Alex", "Great video", recent_replies=[]),
                "Haha right? 19 alarms never work",
            )

    def test_skips_own_channel_comments_and_holds_spam_without_auto_posting(self):
        threads = [
            {"thread_id": "t1", "comment_id": "c_self", "author_channel_id": "MY_CH", "author_name": "DoggoLogic", "text": "Which alarm are you?", "video_id": "v1", "reply_count": 0},
            {"thread_id": "t2", "comment_id": "c_replied", "author_channel_id": "U2", "author_name": "Bob", "text": "Love this!", "video_id": "v1", "reply_count": 1},
            {"thread_id": "t3", "comment_id": "c_spam", "author_channel_id": "U3", "author_name": "Bot", "text": "sub4sub check my channel!", "video_id": "v1", "reply_count": 0},
            {"thread_id": "t4", "comment_id": "c_real", "author_channel_id": "U4", "author_name": "Maya", "text": "That ending caught me off guard", "video_id": "v1", "reply_count": 0},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            sp = Path(tmp) / "state.json"
            dp = Path(tmp) / "drafts.json"
            with patch.dict("os.environ", {"YOUTUBE_CLIENT_ID": "cid", "YOUTUBE_CLIENT_SECRET": "csec", "YT_TOKEN_DOGGO": "rt"}, clear=True),                     patch.object(cm, "get_feature_flags", return_value={"emergency_stop": False, "spam_auto_hold_enabled": True}),                     patch.object(cm, "_get_access_token", return_value="tok"),                     patch.object(cm, "_fetch_my_channel_id", return_value="MY_CH"),                     patch.object(cm, "_fetch_recent_comment_threads", return_value=threads),                     patch.object(cm, "_hold_spam_comment", return_value=True) as mock_hold,                     patch.object(cm, "_post_comment_reply") as mock_post,                     patch.object(cm, "_send_telegram_approval"),                     patch.object(cm, "_call_free_llm", return_value="Right? That twist got everybody"):
                res = cm.run_comment_manager(dry_run=False, state_path=sp, drafts_path=dp)

            self.assertEqual(res["skipped_self"], 2)
            self.assertEqual(res["held_spam"], 1)
            self.assertEqual(res["drafts_queued"], 1)
            mock_hold.assert_called_once_with("tok", "c_spam")
            mock_post.assert_not_called()  # NEVER auto-posts!

            drafts = json.loads(dp.read_text(encoding="utf-8"))["drafts"]
            self.assertEqual(len(drafts), 1)
            did = drafts[0]["draft_id"]

            # Now test owner approval executes reply once and blocks replay
            with patch.dict("os.environ", {"YOUTUBE_CLIENT_ID": "cid", "YOUTUBE_CLIENT_SECRET": "csec", "YT_TOKEN_DOGGO": "rt"}, clear=True),                     patch.object(cm, "get_feature_flags", return_value={"emergency_stop": False, "spam_auto_hold_enabled": True}),                     patch.object(cm, "_get_access_token", return_value="tok"),                     patch.object(cm, "_post_comment_reply", return_value=True) as mock_post2:
                ok1 = cm.execute_approved_draft(did, action="approve", drafts_path=dp)
                ok2 = cm.execute_approved_draft(did, action="approve", drafts_path=dp)
            self.assertTrue(ok1["ok"])
            self.assertFalse(ok2["ok"])
            mock_post2.assert_called_once()


    def test_audit_hardening_rejects_invalid_action_and_expired_draft_and_shadow_spam(self):
        with tempfile.TemporaryDirectory() as tmp:
            dp = Path(tmp) / "drafts.json"
            dp.write_text(json.dumps({"drafts": [{
                "draft_id": "d_old",
                "channel": "DoggoLogic",
                "comment_id": "c1",
                "reply": "Haha true!",
                "status": "PENDING_APPROVAL",
                "created_at": "2020-01-01T00:00:00+05:30",
            }]}), encoding="utf-8")

            with patch.object(cm, "get_feature_flags", return_value={"emergency_stop": False}):
                bad_act = cm.execute_approved_draft("d_old", action="delete_all", drafts_path=dp)
                self.assertFalse(bad_act["ok"])
                self.assertIn("Invalid action", bad_act["reason"])

                exp_res = cm.execute_approved_draft("d_old", action="approve", drafts_path=dp)
                self.assertFalse(exp_res["ok"])
                self.assertIn("expired", exp_res["reason"].lower())

    def test_shadow_spam_mode_by_default_does_not_hide_comments(self):
        threads = [
            {"thread_id": "t1", "comment_id": "c_spam", "author_channel_id": "U3", "author_name": "Bot", "text": "sub4sub check my channel!", "video_id": "v1", "reply_count": 0},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            sp = Path(tmp) / "state.json"
            dp = Path(tmp) / "drafts.json"
            with patch.dict("os.environ", {"YOUTUBE_CLIENT_ID": "cid", "YOUTUBE_CLIENT_SECRET": "csec", "YT_TOKEN_DOGGO": "rt"}, clear=True),                     patch.object(cm, "get_feature_flags", return_value={"emergency_stop": False}),                     patch.object(cm, "_get_access_token", return_value="tok"),                     patch.object(cm, "_fetch_my_channel_id", return_value="MY_CH"),                     patch.object(cm, "_fetch_recent_comment_threads", return_value=threads),                     patch.object(cm, "_hold_spam_comment") as mock_hold:
                res = cm.run_comment_manager(dry_run=False, state_path=sp, drafts_path=dp)
            self.assertEqual(res["held_spam"], 0)
            mock_hold.assert_not_called()


if __name__ == "__main__":
    unittest.main()
