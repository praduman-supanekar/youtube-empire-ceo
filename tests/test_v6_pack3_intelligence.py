"""Tests for Master Empire CEO v6.0 Pack 3 — AI Board, 8-Niche Radar & Intelligence."""
import tempfile
import unittest
from pathlib import Path

from src.opportunity_radar import rank_and_prune_competitors, run_opportunity_radar, score_outlier_videos
from src.content_genome import analyze_empire_genome
from src.audience_psychology import analyze_audience_psychology
from src.fatigue_predictor import predict_audience_fatigue
from src.video_autopsy import run_video_autopsy
from src.goal_manager import evaluate_empire_goals
from src.decision_simulator import simulate_action_scenarios, design_controlled_experiment, evaluate_controlled_experiment
from src.ai_board import convene_ai_board
from src.ceo_memory import remember_lesson, recall_channel_lessons
from src.code_review_board import review_code_diff
from src.provider_router import select_healthy_provider
from src.revenue_intel import estimate_revenue_readiness


SAMPLE_METRICS = [
    {"name": "DoggoLogic", "api_ok": True, "subs": 12, "total_views": 3400, "latest_views": 820, "latest_likes": 45, "latest_comments": 5, "privacy": "public", "latest_title": "POV: When your Shiba catches you eating cheese"},
    {"name": "PanchamDocs", "api_ok": True, "subs": 5, "total_views": 1800, "latest_views": 410, "latest_likes": 18, "latest_comments": 2, "privacy": "public", "latest_title": "What Happens If You Fall Into Jupiter?"},
    {"name": "FlickMind", "api_ok": True, "subs": 6, "total_views": 68, "latest_views": 12, "latest_likes": 0, "latest_comments": 0, "privacy": "public", "latest_title": "A Very Long Generic Movie Recap Title Without Any Curiosity Hook At All Today"},
    {"name": "Roughly Smart", "api_ok": True, "subs": 1, "total_views": 40, "latest_views": 20, "latest_likes": 1, "latest_comments": 0, "privacy": "public", "latest_title": "Why Did Roman Concrete Last 2000 Years?"},
]


class TestV6Pack3Intelligence(unittest.TestCase):
    def test_eight_niche_opportunity_radar_and_outliers(self):
        vids = [
            {"handle": "@ZackDFilms", "title": "Normal Fact 1", "views": 1000, "age_hours": 24},
            {"handle": "@ZackDFilms", "title": "Normal Fact 2", "views": 1100, "age_hours": 24},
            {"handle": "@ZackDFilms", "title": "What Happens If Earth Stops Spinning?", "views": 5500, "age_hours": 10},
        ]
        outliers = score_outlier_videos(vids, threshold=2.5)
        self.assertEqual(len(outliers), 1)
        self.assertGreaterEqual(outliers[0]["outlier_multiplier"], 5.0)

        with tempfile.TemporaryDirectory() as tmp:
            out_p = Path(tmp) / "radar.json"
            rep = run_opportunity_radar(
                out_path=out_p,
                injected_videos_by_channel={"PanchamDocs": vids},
                dry_run=False,
            )
            self.assertEqual(rep["niches_mapped"], 8)
            self.assertEqual(rep["channel_opportunities"]["PanchamDocs"]["outliers_found"], 1)
            self.assertEqual(rep["channel_opportunities"]["ThePancham"]["outliers_found"], 0)

    def test_genome_psychology_fatigue_and_autopsy(self):
        g = analyze_empire_genome(SAMPLE_METRICS)
        self.assertIn("top_winning_archetype", g)
        p = analyze_audience_psychology(SAMPLE_METRICS)
        self.assertEqual(p["channel_psychology"]["DoggoLogic"]["resonance"], "STRONG")
        f = predict_audience_fatigue(SAMPLE_METRICS, {"snapshots": []})
        self.assertEqual(f["high_risk_count"], 0)
        a = run_video_autopsy(SAMPLE_METRICS)
        self.assertGreaterEqual(a["winners_count"], 1)
        self.assertGreaterEqual(a["underperformers_count"], 1)

    def test_goals_simulator_and_controlled_experiments(self):
        goals = evaluate_empire_goals(SAMPLE_METRICS)
        self.assertEqual(goals["top_momentum_niche"], "DoggoLogic")

        sim = simulate_action_scenarios("DoggoLogic", 800, "LOW", has_outlier=True)
        self.assertEqual(sim["best_action"], "adopt_niche_outlier_topic")

        with tempfile.TemporaryDirectory() as tmp:
            ep = Path(tmp) / "exp.json"
            exp = design_controlled_experiment("exp1", "FlickMind", "3s twist hook boosts views", "old", "new", exp_path=ep)
            self.assertEqual(exp["status"], "RUNNING")

        wait_eval = evaluate_controlled_experiment([100, 110], [200, 210], min_samples=5)
        self.assertEqual(wait_eval["decision"], "CONTINUE_COLLECTING")

        win_eval = evaluate_controlled_experiment([100, 100, 100, 100, 100], [140, 150, 130, 145, 135], min_samples=5)
        self.assertEqual(win_eval["decision"], "ADOPT_TREATMENT")

    def test_ai_board_veto_and_consensus(self):
        b_ok = convene_ai_board(
            goals={"top_momentum_niche": "DoggoLogic"},
            radar={"hottest_breakouts": [{"channel": "PanchamDocs"}]},
            fatigue={"high_risk_count": 0},
            cfo={"overall_risk": "LOW"},
            health={"health_score": 100, "status": "HEALTHY"},
            security_leaks=0,
        )
        self.assertEqual(b_ok["resolution"], "SCALE_WINNING_NICHES_AT_ZERO_COST")
        self.assertEqual(b_ok["seats_count"], 5)

        b_veto = convene_ai_board(
            goals={"top_momentum_niche": "DoggoLogic"},
            radar={"hottest_breakouts": []},
            fatigue={"high_risk_count": 0},
            cfo={"overall_risk": "LOW"},
            health={"health_score": 100, "status": "HEALTHY"},
            security_leaks=1,
        )
        self.assertEqual(b_veto["resolution"], "LOCKDOWN_SECURITY_FIRST")

    def test_memory_code_review_provider_router_and_revenue(self):
        with tempfile.TemporaryDirectory() as tmp:
            mp = Path(tmp) / "mem.json"
            remember_lesson("DoggoLogic", "hook", "Shiba cheese POV outperformed 3x", mem_path=mp)
            recalled = recall_channel_lessons("DoggoLogic", mem_path=mp)
            self.assertEqual(len(recalled), 1)

        clean_pr = review_code_diff("+ def safe_helper():\n+     return 42\n")
        self.assertEqual(clean_pr["verdict"], "APPROVE")
        bad_pr = review_code_diff("+ key = 'ghp_123456789012345678901234567890'\n")
        self.assertEqual(bad_pr["verdict"], "REQUEST_CHANGES")

        route = select_healthy_provider("llm_text", {"groq": {"rate_limited": True}})
        self.assertEqual(route["selected"], "gemini_free")
        self.assertEqual(route["cost_inr"], 0)

        rev = estimate_revenue_readiness(SAMPLE_METRICS)
        self.assertEqual(rev["highest_rpm_format_channel"], "Roughly Smart")
        self.assertEqual(rev["ypp_unlocked_count"], 0)


    def test_auto_discovery_filters_small_breakouts_and_prunes_stale(self):
        candidates = [
            {"channel_id": "UC_TOO_TINY", "handle": "@tiny", "subs": 120, "video_count": 5, "sample_video_views": 50000},
            {"channel_id": "UC_MEGA", "handle": "@mega", "subs": 5_000_000, "video_count": 500, "sample_video_views": 1_000_000},
            {"channel_id": "UC_FAST_SMALL", "handle": "@fastsmall", "subs": 8_000, "video_count": 20, "sample_video_views": 320_000},
            {"channel_id": "UC_SLOW_MID", "handle": "@slowmid", "subs": 200_000, "video_count": 50, "sample_video_views": 10_000},
        ]
        ranked = rank_and_prune_competitors(candidates, max_keep=6)
        self.assertEqual(len(ranked), 2)
        self.assertEqual(ranked[0]["channel_id"], "UC_FAST_SMALL")
        self.assertEqual(ranked[0]["breakout_ratio"], 40.0)


if __name__ == "__main__":
    unittest.main()
