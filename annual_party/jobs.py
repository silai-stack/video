from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


def fingerprint(payload: dict) -> str:
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def save_job(jobs_dir: Path, record: dict) -> Path:
    jobs_dir.mkdir(parents=True, exist_ok=True)
    path = jobs_dir / f"{record['shot_id']}_{record['fingerprint']}.json"
    record["updated_at"] = datetime.now(timezone.utc).isoformat()
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def find_by_fingerprint(jobs_dir: Path, fingerprint_value: str, statuses: set[str]) -> dict | None:
    if not jobs_dir.exists():
        return None
    for path in jobs_dir.glob("*.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("fingerprint") == fingerprint_value and data.get("status") in statuses:
            return data
    return None


def find_success(jobs_dir: Path, fingerprint_value: str) -> dict | None:
    return find_by_fingerprint(jobs_dir, fingerprint_value, {"SUCCEEDED"})


def find_inflight(jobs_dir: Path, fingerprint_value: str) -> dict | None:
    return find_by_fingerprint(jobs_dir, fingerprint_value, {"SUBMITTING", "PENDING", "RUNNING"})
