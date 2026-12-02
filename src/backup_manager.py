"""Automated Snapshot Backup & SHA-256 Restore Verifier (v6.0 Pack 2 — Y2)."""
from __future__ import annotations

import hashlib
import json
import tempfile
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

IST = timezone(timedelta(hours=5, minutes=30))
BACKUP_DIR = Path("data/backups")
MAX_BACKUPS = 14


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def create_backup(
    source_dirs: tuple[Path, ...] = (Path("config"), Path("data")),
    backup_dir: Path = BACKUP_DIR,
    max_keep: int = MAX_BACKUPS,
    dry_run: bool = False,
) -> dict:
    now = datetime.now(IST)
    stamp = now.strftime("%Y%m%d_%H%M%S")
    archive_path = backup_dir / f"empire_backup_{stamp}.zip"
    manifest: dict[str, str] = {}
    files_to_pack: list[tuple[Path, str]] = []

    for src in source_dirs:
        if not src.exists():
            continue
        for p in sorted(src.rglob("*")):
            if p.is_dir():
                continue
            if "backups" in p.parts or "__pycache__" in p.parts:
                continue
            rel = p.as_posix()
            manifest[rel] = _sha256_bytes(p.read_bytes())
            files_to_pack.append((p, rel))

    summary = {
        "timestamp_ist": now.isoformat(),
        "archive": str(archive_path),
        "file_count": len(files_to_pack),
        "dry_run": dry_run,
        "manifest_hash": _sha256_bytes(json.dumps(manifest, sort_keys=True).encode("utf-8")),
    }
    if dry_run:
        return summary

    backup_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p, rel in files_to_pack:
            zf.write(p, arcname=rel)
        zf.writestr("BACKUP_MANIFEST.json", json.dumps({"created_at": now.isoformat(), "files": manifest}, indent=2))

    # Rolling retention cap
    archives = sorted(backup_dir.glob("empire_backup_*.zip"))
    while len(archives) > max_keep:
        old = archives.pop(0)
        old.unlink(missing_ok=True)

    return summary


def verify_restore(archive_path: Path) -> tuple[bool, dict]:
    if not archive_path.exists():
        return False, {"error": "Archive not found", "verified_files": 0}
    with tempfile.TemporaryDirectory(prefix="ceo_restore_verify_") as tmp:
        tmp_root = Path(tmp)
        with zipfile.ZipFile(archive_path, "r") as zf:
            if "BACKUP_MANIFEST.json" not in zf.namelist():
                return False, {"error": "Missing BACKUP_MANIFEST.json", "verified_files": 0}
            manifest = json.loads(zf.read("BACKUP_MANIFEST.json").decode("utf-8")).get("files", {})
            zf.extractall(tmp_root)
        mismatches = []
        for rel, expected_hash in manifest.items():
            restored = tmp_root / rel
            if not restored.exists():
                mismatches.append(f"missing:{rel}")
                continue
            actual = _sha256_bytes(restored.read_bytes())
            if actual != expected_hash:
                mismatches.append(f"hash_mismatch:{rel}")
        return len(mismatches) == 0, {
            "archive": str(archive_path),
            "verified_files": len(manifest) - len(mismatches),
            "total_files": len(manifest),
            "mismatches": mismatches,
        }


def get_latest_backup(backup_dir: Path = BACKUP_DIR) -> Path | None:
    if not backup_dir.exists():
        return None
    archives = sorted(backup_dir.glob("empire_backup_*.zip"))
    return archives[-1] if archives else None
