"""Tests for Analytics v2 (Phase A): parsing, small-sample guard, error handling, no secret leakage."""
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import requests

import src.analytics_v2 as av


class FakeResp:
    def __init__(self, status=200, payload=None):
        self.status_code = status
        self._p = payload if payload is not None else {}
        self.text = json.dumps(self._p)

    def json(self):
        return self._p


def _table(names, rows):
    return {"columnHeaders": [{"name": n} for n in names], "rows": rows}


VID_COLS = ["video", "views", "estimatedMinutesWatched", "averageViewDuration", "averageViewPercentage",
            "likes", "comments", "shares", "subscribersGained"]


def make_get(videos, fail_dims=None, forbidden=False):
    """Fake requests.get routing by URL / dimensions."""
    def fake_get(url, headers=None, params=None, timeout=None):
        params = params or {}
        if forbidden:
            return FakeResp(403, {"error": {"errors": [{"reason": "insufficientPermissions"}]}})
        if url == av.VIDEOS_URL:
            return FakeResp(200, {"items": [
                {"id": v[0], "snippet": {"title": f"Title {v[0]}"}, "contentDetails": {"duration": "PT30S"}} for v in videos]})
        dims = params.get("dimensions")
        if dims == "insightTrafficSourceType":
            return FakeResp(200, _table(["insightTrafficSourceType", "views"], [["SHORTS", 900], ["YT_SEARCH", 60], ["EXT_URL", 40]]))
        if dims == "video":
            if fail_dims == "rich" and params["metrics"] == av.VIDEO_METRICS_RICH:
                return FakeResp(400, {"error": {"errors": [{"reason": "badRequest"}]}})
            return FakeResp(200, _table(VID_COLS, videos))
        return FakeResp(200, _table(
            ["views", "estimatedMinutesWatched", "averageViewDuration", "averageViewPercentage", "likes", "comments",
             "shares", "subscribersGained", "subscribersLost"], [[1000, 120, 18.5, 61.2, 80, 9, 12, 7, 1]]))
    return fake_get


# video, views, minutes, avgDur, avp, likes, comments, shares, subs
GOOD_VIDEOS = [
    ["v1", 500, 40, 25, 90.0, 20, 2, 5, 3],
    ["v2", 400, 30, 20, 70.0, 15, 1, 3, 2],
    ["v3", 300, 20, 18, 65.0, 10, 1, 2, 1],
    ["v4", 250, 15, 15, 60.0, 8, 0, 1, 1],
    ["v5", 200, 10, 12, 62.0, 5, 0, 1, 0],
    ["v6", 150, 5, 5, 20.0, 1, 0, 0, 0],
]


class TestAnalyticsV2(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.patches = [
            patch.object(av, "OUT_PATH", base / "analytics_v2.json"),
            patch.object(av, "HISTORY_PATH", base / "analytics_v2_history.json"),
            patch.object(av, "get_feature_flags", return_value={"emergency_stop": False}),
            patch.object(av.time, "sleep", lambda s: None),
        ]
        for p in self.patches:
            p.start()
        self.now = datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc)

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def test_date_window_ends_yesterday(self):
        self.assertEqual(av.date_window(28, self.now), ("2026-11-05", "2026-12-02"))

    def test_iso_duration(self):
        self.assertEqual(av.parse_iso_duration("PT1M5S"), 65)
        self.assertEqual(av.parse_iso_duration("PT45S"), 45)
        self.assertEqual(av.parse_iso_duration("garbage"), 0)

    def test_traffic_share(self):
        t = av.summarize_traffic([{"insightTrafficSourceType": "SHORTS", "views": 90}, {"insightTrafficSourceType": "EXT_URL", "views": 10}])
        self.assertEqual(t["shorts_feed_pct"], 90.0)
        self.assertEqual(av.summarize_traffic([])["shorts_feed_pct"], 0.0)

    def test_classify_winner_and_weak(self):
        vids = [{"video_id": r[0], "views": r[1], "avg_duration_sec": r[3], "avp": r[4], "title": r[0], "subs_gained": r[8]} for r in GOOD_VIDEOS]
        res = av.classify_videos(vids)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["winners"][0]["video_id"], "v1")
        self.assertEqual(res["weak"][0]["video_id"], "v6")

    def test_small_sample_gives_no_verdict(self):
        vids = [{"video_id": "a", "views": 500, "avg_duration_sec": 10, "avp": 90.0}, {"video_id": "b", "views": 400, "avg_duration_sec": 5, "avp": 10.0}]
        res = av.classify_videos(vids)
        self.assertEqual(res["status"], "insufficient_data")
        self.assertEqual(res["winners"] + res["weak"], [])

    def test_avp_computed_from_duration_when_api_lacks_it(self):
        vids = [{"video_id": str(i), "views": 100, "avg_duration_sec": 15, "avp": None, "duration_sec": 30} for i in range(6)]
        vids[0]["avg_duration_sec"] = 30
        res = av.classify_videos(vids)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["winners"][0]["avp"], 100.0)

    def test_not_configured_makes_no_network_calls(self):
        with patch.dict("os.environ", {}, clear=True), patch.object(requests, "get", side_effect=AssertionError("no network")), \
                patch.object(requests, "post", side_effect=AssertionError("no network")):
            res = av.run_analytics_v2([], dry_run=True, now=self.now)
        self.assertEqual(res["status"], "not_configured")

    def test_disabled_by_flag(self):
        with patch.object(av, "get_feature_flags", return_value={"analytics_v2_enabled": False}):
            self.assertEqual(av.run_analytics_v2([], now=self.now)["status"], "disabled")

    def _env(self):
        return {"YTA_CLIENT_ID": "cid", "YTA_CLIENT_SECRET": "SECRET-CS", "YTA_TOKEN_DOGGO": "REFRESH-DOGGO-SECRET"}

    def test_full_run_writes_files_and_enriches_metrics(self):
        metrics = [{"name": "DoggoLogic", "api_ok": True}]
        with patch.dict("os.environ", self._env(), clear=True), \
                patch.object(requests, "post", return_value=FakeResp(200, {"access_token": "ACCESS-XYZ"})), \
                patch.object(requests, "get", side_effect=make_get(GOOD_VIDEOS)):
            res = av.run_analytics_v2(metrics, now=self.now)
        self.assertEqual((res["status"], res["ok"], res["configured"]), ("ok", 1, 1))
        self.assertEqual(metrics[0]["analytics"]["avg_view_pct"], 61.2)
        self.assertEqual(metrics[0]["analytics"]["verdict_status"], "ok")
        blob = av.OUT_PATH.read_text() + av.HISTORY_PATH.read_text() + "\n".join(res["report_lines"])
        for secret in ("ACCESS-XYZ", "REFRESH-DOGGO-SECRET", "SECRET-CS"):
            self.assertNotIn(secret, blob)
        self.assertIn("DoggoLogic", "\n".join(res["report_lines"]))
        self.assertIn("Shorts feed", "\n".join(res["report_lines"]))
        hist = json.loads(av.HISTORY_PATH.read_text())
        self.assertEqual(len(hist["snapshots"]), 1)

    def test_rich_metrics_rejected_falls_back_to_core(self):
        with patch.dict("os.environ", self._env(), clear=True), \
                patch.object(requests, "post", return_value=FakeResp(200, {"access_token": "T"})), \
                patch.object(requests, "get", side_effect=make_get(GOOD_VIDEOS, fail_dims="rich")):
            res = av.run_analytics_v2([], dry_run=True, now=self.now)
        self.assertEqual(res["ok"], 1)

    def test_dry_run_writes_nothing(self):
        with patch.dict("os.environ", self._env(), clear=True), \
                patch.object(requests, "post", return_value=FakeResp(200, {"access_token": "T"})), \
                patch.object(requests, "get", side_effect=make_get(GOOD_VIDEOS)):
            av.run_analytics_v2([], dry_run=True, now=self.now)
        self.assertFalse(av.OUT_PATH.exists())

    def test_missing_scope_is_reported_not_raised(self):
        with patch.dict("os.environ", self._env(), clear=True), \
                patch.object(requests, "post", return_value=FakeResp(200, {"access_token": "T"})), \
                patch.object(requests, "get", side_effect=make_get([], forbidden=True)):
            res = av.run_analytics_v2([], now=self.now)
        self.assertEqual(res["status"], "error")
        self.assertIn("forbidden", res["errors"]["DoggoLogic"])
        self.assertTrue(any("⚠️" in l for l in res["report_lines"]))

    def test_bad_refresh_token_reported_without_leaking_it(self):
        with patch.dict("os.environ", self._env(), clear=True), \
                patch.object(requests, "post", return_value=FakeResp(400, {"error": "invalid_grant"})):
            res = av.run_analytics_v2([], now=self.now)
        self.assertIn("oauth_failed", res["errors"]["DoggoLogic"])
        self.assertNotIn("REFRESH-DOGGO-SECRET", json.dumps(res))

    def test_network_error_is_contained(self):
        with patch.dict("os.environ", self._env(), clear=True), \
                patch.object(requests, "post", side_effect=requests.ConnectionError("boom https://x?token=abc")):
            res = av.run_analytics_v2([], now=self.now)
        self.assertEqual(res["errors"]["DoggoLogic"], "network: ConnectionError")


if __name__ == "__main__":
    unittest.main()
