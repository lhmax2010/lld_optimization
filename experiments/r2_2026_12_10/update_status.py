#!/usr/bin/env python3
"""Record R2 task transitions without changing earlier experiment evidence."""
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

if len(sys.argv) != 4 or sys.argv[1] not in {f"D{i}" for i in range(1, 8)}:
    raise SystemExit("usage: update_status.py D1..D7 STATUS conclusion")
task, status, conclusion = sys.argv[1:]
if status not in {"RUNNING", "PASS", "PARTIAL", "FAIL", "BLOCKED", "SKIPPED"}:
    raise SystemExit("invalid status")
path = Path(__file__).with_name("STATUS.json")
data = json.loads(path.read_text()) if path.exists() else {f"D{i}": {"status": "NOT_STARTED"} for i in range(1, 6)}
item = data.setdefault(task, {"status": "NOT_STARTED"})
now = datetime.now(ZoneInfo("America/Los_Angeles")).isoformat(timespec="seconds")
item["started_at" if status == "RUNNING" else "ended_at"] = now
item["status"] = status
item["conclusion"] = conclusion
item["commit_sha"] = os.environ.get("TASK_COMMIT_SHA", item.get("commit_sha"))
tmp = path.with_suffix(".json.tmp")
tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
tmp.replace(path)
