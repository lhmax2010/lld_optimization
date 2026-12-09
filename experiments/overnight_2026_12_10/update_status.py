#!/usr/bin/env python3
"""Update one unattended-task status atomically, using Los Angeles time."""
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

if len(sys.argv) != 4 or sys.argv[1] not in {f"T{i}" for i in range(1, 8)}:
    raise SystemExit("usage: update_status.py T1..T7 STATUS one-line-conclusion")
task, status, conclusion = sys.argv[1:]
if status not in {"RUNNING", "PASS", "PARTIAL", "FAIL", "BLOCKED", "SKIPPED"}:
    raise SystemExit("invalid status")
path = Path(__file__).with_name("STATUS.json")
data = json.loads(path.read_text()) if path.exists() else {f"T{i}": {"status": "NOT_STARTED"} for i in range(1, 8)}
item = data[task]
now = datetime.now(ZoneInfo("America/Los_Angeles")).isoformat(timespec="seconds")
if status == "RUNNING":
    item["started_at"] = now
else:
    item["ended_at"] = now
item["status"] = status
item["conclusion"] = conclusion
item["commit_sha"] = os.environ.get("TASK_COMMIT_SHA", item.get("commit_sha"))
tmp = path.with_suffix(".json.tmp")
tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
tmp.replace(path)
