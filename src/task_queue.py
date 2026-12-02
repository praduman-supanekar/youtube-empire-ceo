"""Durable Task Queue + Dead-Letter Queue (v6.0 Pack 2 — Y3)."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

IST = timezone(timedelta(hours=5, minutes=30))
QUEUE_PATH = Path("data/task_queue.json")
DLQ_PATH = Path("data/dead_letter_queue.json")


def _load_list(path: Path) -> list[dict]:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else data.get("tasks", [])
    except Exception:
        return []


def _save_list(path: Path, items: list[dict], dry_run: bool = False) -> None:
    if dry_run:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"updated_at": datetime.now(IST).isoformat(), "tasks": items[-500:]}, indent=2), encoding="utf-8")


def enqueue_task(
    task_type: str,
    target: str,
    payload: dict | None = None,
    idempotency_key: str | None = None,
    priority: int = 5,
    max_retries: int = 3,
    queue_path: Path = QUEUE_PATH,
    dry_run: bool = False,
) -> dict:
    payload = payload or {}
    if not idempotency_key:
        raw = f"{task_type}:{target}:{json.dumps(payload, sort_keys=True)}"
        idempotency_key = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]

    tasks = _load_list(queue_path)
    for existing in tasks:
        if existing.get("idempotency_key") == idempotency_key and existing.get("status") in ("PENDING", "IN_PROGRESS"):
            return existing

    now = datetime.now(IST)
    task = {
        "task_id": f"tsk_{idempotency_key}_{int(now.timestamp())}",
        "idempotency_key": idempotency_key,
        "task_type": task_type,
        "target": target,
        "payload": payload,
        "priority": int(priority),
        "status": "PENDING",
        "attempts": 0,
        "max_retries": int(max_retries),
        "next_attempt_at": now.isoformat(),
        "created_at": now.isoformat(),
        "last_error": "",
    }
    tasks.append(task)
    _save_list(queue_path, tasks, dry_run=dry_run)
    return task


def lease_next_task(queue_path: Path = QUEUE_PATH, dry_run: bool = False) -> dict | None:
    tasks = _load_list(queue_path)
    now = datetime.now(IST)
    ready = []
    for t in tasks:
        if t.get("status") != "PENDING":
            continue
        try:
            due = datetime.fromisoformat(t.get("next_attempt_at", now.isoformat()))
        except Exception:
            due = now
        if due <= now:
            ready.append(t)
    if not ready:
        return None
    ready.sort(key=lambda x: (x.get("priority", 5), x.get("created_at", "")))
    chosen = ready[0]
    chosen["status"] = "IN_PROGRESS"
    chosen["attempts"] = int(chosen.get("attempts", 0)) + 1
    chosen["leased_at"] = now.isoformat()
    _save_list(queue_path, tasks, dry_run=dry_run)
    return chosen


def complete_task(task_id: str, result: str = "ok", queue_path: Path = QUEUE_PATH, dry_run: bool = False) -> bool:
    tasks = _load_list(queue_path)
    for t in tasks:
        if t.get("task_id") == task_id:
            t["status"] = "COMPLETED"
            t["result"] = result
            t["completed_at"] = datetime.now(IST).isoformat()
            _save_list(queue_path, tasks, dry_run=dry_run)
            return True
    return False


def fail_task(
    task_id: str,
    error: str,
    queue_path: Path = QUEUE_PATH,
    dlq_path: Path = DLQ_PATH,
    dry_run: bool = False,
) -> dict | None:
    tasks = _load_list(queue_path)
    now = datetime.now(IST)
    for idx, t in enumerate(tasks):
        if t.get("task_id") == task_id:
            t["last_error"] = str(error)[:500]
            attempts = int(t.get("attempts", 1))
            max_retries = int(t.get("max_retries", 3))
            if attempts >= max_retries:
                t["status"] = "DEAD_LETTER"
                t["dead_lettered_at"] = now.isoformat()
                dead = tasks.pop(idx)
                dlq = _load_list(dlq_path)
                dlq.append(dead)
                _save_list(queue_path, tasks, dry_run=dry_run)
                _save_list(dlq_path, dlq, dry_run=dry_run)
                return dead
            backoff_min = min(60, 2 ** attempts)
            t["status"] = "PENDING"
            t["next_attempt_at"] = (now + timedelta(minutes=backoff_min)).isoformat()
            _save_list(queue_path, tasks, dry_run=dry_run)
            return t
    return None


def queue_summary(queue_path: Path = QUEUE_PATH, dlq_path: Path = DLQ_PATH) -> dict:
    tasks = _load_list(queue_path)
    dlq = _load_list(dlq_path)
    return {
        "pending": sum(1 for t in tasks if t.get("status") == "PENDING"),
        "in_progress": sum(1 for t in tasks if t.get("status") == "IN_PROGRESS"),
        "completed": sum(1 for t in tasks if t.get("status") == "COMPLETED"),
        "dead_letter": len(dlq),
    }
