"""Integration & End-to-End Tests for Master Empire CEO v6.0 Pack 2 (Y10)."""
import json
import tempfile
import unittest
from pathlib import Path

from src.analytics_map import load_capability_map, metric_is_available, summarize_capability_map
from src.task_queue import enqueue_task, lease_next_task, complete_task, fail_task, queue_summary
from src.backup_manager import create_backup, verify_restore
from src.publish_verifier import verify_channel_publishing
from src.resource_cfo import forecast_zero_cost_quotas
from src.repo_drift_auditor import run_repo_drift_audit
from src.canary_deployer import start_canary_rollout, evaluate_canary
from src.rollback_controller import evaluate_and_rollback
from src.dependency_intel import audit_requirements_text
from src.health_monitor import compute_system_health, log_structured


class TestV6Pack2Reliability(unittest.TestCase):
    def test_analytics_capability_map_all_8_channels(self):
        summary = summarize_capability_map()
        self.assertEqual(summary["total_channels"], 8)
        self.assertEqual(summary["youtube_data_v3_ready"], 8)
        self.assertTrue(metric_is_available("DoggoLogic", "total_views"))
        self.assertFalse(metric_is_available("DoggoLogic", "rpm_usd"))

    def test_durable_queue_idempotency_and_dlq(self):
        with tempfile.TemporaryDirectory() as tmp:
            qp = Path(tmp) / "q.json"
            dlq = Path(tmp) / "dlq.json"
            t1 = enqueue_task("retry_workflow", "Roughly Smart", {"run_id": 1}, idempotency_key="k1", max_retries=2, queue_path=qp)
            t2 = enqueue_task("retry_workflow", "Roughly Smart", {"run_id": 1}, idempotency_key="k1", max_retries=2, queue_path=qp)
            self.assertEqual(t1["task_id"], t2["task_id"])

            leased = lease_next_task(queue_path=qp)
            self.assertIsNotNone(leased)
            fail_task(leased["task_id"], "timeout1", queue_path=qp, dlq_path=dlq)

            # Force immediate retry due time for test
            data = json.loads(qp.read_text(encoding="utf-8"))
            data["tasks"][0]["next_attempt_at"] = "2020-01-01T00:00:00+05:30"
            qp.write_text(json.dumps(data), encoding="utf-8")

            leased2 = lease_next_task(queue_path=qp)
            dead = fail_task(leased2["task_id"], "timeout2", queue_path=qp, dlq_path=dlq)
            self.assertEqual(dead["status"], "DEAD_LETTER")
            stats = queue_summary(queue_path=qp, dlq_path=dlq)
            self.assertEqual(stats["dead_letter"], 1)

    def test_backup_and_sha256_restore_verifier(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            cfg = tmp_p / "config"
            cfg.mkdir()
            (cfg / "sample.json").write_text('{"ok": true}', encoding="utf-8")
            bkp_dir = tmp_p / "backups"
            info = create_backup(source_dirs=(cfg,), backup_dir=bkp_dir, dry_run=False)
            self.assertEqual(info["file_count"], 1)
            ok, detail = verify_restore(Path(info["archive"]))
            self.assertTrue(ok)
            self.assertEqual(detail["verified_files"], 1)

    def test_publish_verifier_detects_private_and_overdue(self):
        sample = [
            {"name": "DoggoLogic", "api_ok": True, "privacy": "public", "latest_title": "Good", "hours_since_upload": 5.0, "max_hours": 26.0},
            {"name": "PanchamDocs", "api_ok": True, "privacy": "private", "latest_title": "Stuck", "hours_since_upload": 30.0, "max_hours": 26.0},
        ]
        res = verify_channel_publishing(sample)
        self.assertEqual(res["verified_count"], 1)
        self.assertEqual(res["failed_count"], 1)
        self.assertIn("not_public:private", res["anomalies"][0]["issues"])

    def test_resource_cfo_zero_cost_forecast(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfo_p = Path(tmp) / "cfo.json"
            ok_rep = forecast_zero_cost_quotas(day_of_month=10, cfo_path=cfo_p)
            self.assertEqual(ok_rep["budget_inr"], 0)
            self.assertEqual(ok_rep["overall_risk"], "LOW")

            crit_rep = forecast_zero_cost_quotas(
                daily_usage={"youtube_api_units_daily": 9500.0},
                day_of_month=10,
                cfo_path=cfo_p,
            )
            self.assertEqual(crit_rep["overall_risk"], "CRITICAL")
            self.assertTrue(len(crit_rep["throttle_recommendations"]) >= 1)

    def test_repo_drift_audit_clean_config(self):
        res = run_repo_drift_audit(check_env_pats=False)
        self.assertEqual(res["channels_audited"], 8)
        self.assertEqual(res["drift_score"], 100)
        self.assertEqual(res["findings_count"], 0)

    def test_canary_promote_and_block_plus_auto_rollback_e2e(self):
        with tempfile.TemporaryDirectory() as tmp:
            cp = Path(tmp) / "canary.json"
            fp = Path(tmp) / "flags.json"
            rp = Path(tmp) / "rb.json"
            fp.write_text(json.dumps({"auto_directives_enabled": True, "self_coding_pr_enabled": True}), encoding="utf-8")

            start_canary_rollout("chg_001", canary_channel="FlickMind", path=cp)
            eval_fail = evaluate_canary(canary_failed_runs=1, security_incidents_sev12=0, publish_ok=False, path=cp)
            self.assertEqual(eval_fail["status"], "BLOCKED_CANARY_FAILED")
            self.assertFalse(eval_fail["promote_fleet"])

            rb = evaluate_and_rollback(failed_channels_count=1, sev1_incidents=0, canary_blocked=True, flags_path=fp, rollback_path=rp)
            self.assertTrue(rb["triggered"])
            updated_flags = json.loads(fp.read_text(encoding="utf-8"))
            self.assertFalse(updated_flags["auto_directives_enabled"])

            start_canary_rollout("chg_002", canary_channel="FlickMind", path=cp)
            eval_ok = evaluate_canary(canary_failed_runs=0, security_incidents_sev12=0, publish_ok=True, path=cp)
            self.assertEqual(eval_ok["status"], "PROMOTED_TO_FLEET")
            self.assertTrue(eval_ok["promote_fleet"])

    def test_dependency_intel_and_composite_health(self):
        dep = audit_requirements_text("requests==2.32.3\noauth2client==4.1.3\nPillow\n")
        self.assertEqual(dep["total_packages"], 3)
        self.assertEqual(dep["pinned"], 2)
        self.assertTrue(any(a["severity"] == "HIGH" for a in dep["advisories"]))

        with tempfile.TemporaryDirectory() as tmp:
            lp = Path(tmp) / "sys.jsonl"
            log_structured("test", "e2e_check", log_path=lp)
            self.assertTrue(lp.exists())

        h = compute_system_health(
            publish_report={"failed_count": 0},
            cfo_report={"overall_risk": "LOW"},
            drift_report={"findings_count": 0},
            queue_stats={"dead_letter": 0},
            backup_verified=True,
            security_leaks=0,
            audit_chain_ok=True,
        )
        self.assertEqual(h["health_score"], 100)
        self.assertEqual(h["status"], "HEALTHY")


if __name__ == "__main__":
    unittest.main()
