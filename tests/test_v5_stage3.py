import unittest
from unittest.mock import patch
from src.competitor_intel import run_public_competitor_scan
from src.experiment_manager import create_experiment, evaluate_experiment
from src.ceo_audit import compute_ceo_performance_score


class TestCEOv5Stage3(unittest.TestCase):
    def test_competitor_scanner_respects_feature_flag(self):
        with patch("src.competitor_intel.get_feature_flags", return_value={"competitor_tracker_enabled": False}):
            res = run_public_competitor_scan(dry_run=True)
        self.assertEqual(res["status"], "disabled")

    def test_experiment_min_sample_and_decision(self):
        exp = create_experiment(
            channel="DoggoLogic", hypothesis="3s punch-in boosts views",
            change_tested="BanterShort v7", baseline_avg_views=100, min_samples=3, dry_run=True
        )
        exp["samples"] = [140, 150]
        self.assertEqual(evaluate_experiment(exp)["decision"], "PENDING")
        exp["samples"] = [140, 150, 160]
        ev = evaluate_experiment(exp)
        self.assertEqual(ev["decision"], "KEEP")
        self.assertGreater(ev["lift_pct"], 20.0)

    def test_ceo_performance_score_and_forecast(self):
        metrics = [
            {"name": "DoggoLogic", "api_ok": True, "uploaded_today": True, "total_views": 3265, "views_delta": 189},
            {"name": "ThePancham", "api_ok": True, "uploaded_today": True, "total_views": 1126, "views_delta": 137},
        ]
        res = compute_ceo_performance_score(metrics, {"snapshots": []})
        self.assertGreaterEqual(res["ceo_score"], 90.0)
        self.assertGreater(res["forecast_30d_views_estimate"]["estimated_high"], 4391)


if __name__ == "__main__":
    unittest.main()
