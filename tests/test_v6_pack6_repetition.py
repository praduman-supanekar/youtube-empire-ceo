"""Unit tests for v6.0.1 8-Channel Repetition Auditor & Auto-Ban Bridge."""
import unittest
from src.repetition_auditor import audit_channel_titles, run_repetition_audit


class TestV6Pack6Repetition(unittest.TestCase):
    def test_flickmind_exact_and_near_duplicates_flagged_critical(self):
        titles = [
            "One Observation Saves Him 😱 #Shorts",
            "Revenge on the Rooftop: Dating Her Step-Mom 😈 #Shorts",
            "One Observation Saves Him 😱 #Shorts",
            "One Observation Saves Him 🔎 #Shorts",
            "One Question, One Clue Saves Him 🧩 #Shorts",
            "Deadly Job Interview Puzzle 😱 #Shorts",
            "One Observation Saves Him 🧠 #Shorts",
        ]
        res = audit_channel_titles("FlickMind", titles)
        self.assertEqual(res["status"], "CRITICAL")
        self.assertTrue(any("One Observation Saves Him" in t for t in res["banned_titles"]))
        self.assertEqual(res["exact_duplicates"][0]["count"], 4)

    def test_clean_channel_passes(self):
        titles = [
            "Why Sailors Feared Point Nemo #Shorts",
            "The 1972 Andes Survival Miracle #Shorts",
            "How Roman Concrete Self-Heals #Shorts",
            "The Spy Who Fooled Two Empires #Shorts",
        ]
        res = audit_channel_titles("PanchamDocs", titles)
        self.assertEqual(res["status"], "CLEAN")
        self.assertEqual(res["banned_titles"], [])

    def test_run_repetition_audit_attaches_to_metrics_and_formats_report(self):
        metrics = [
            {
                "name": "FlickMind",
                "api_ok": True,
                "recent_titles": [
                    "One Observation Saves Him 😱 #Shorts",
                    "One Observation Saves Him 🧠 #Shorts",
                    "One Observation Saves Him 🔎 #Shorts",
                ],
            },
            {
                "name": "PanchamDocs",
                "api_ok": True,
                "recent_titles": [
                    "72 Days Adrift at Sea #Shorts",
                    "The Hidden Bunker Under Berlin #Shorts",
                ],
            },
        ]
        out = run_repetition_audit(metrics, dry_run=True)
        self.assertEqual(out["critical_count"], 1)
        self.assertEqual(out["clean_count"], 1)
        self.assertEqual(metrics[0]["repetition_audit"]["status"], "CRITICAL")
        self.assertTrue(any("FlickMind" in line for line in out["report_lines"]))


if __name__ == "__main__":
    unittest.main()
