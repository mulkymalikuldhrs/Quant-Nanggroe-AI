"""Auto-continue: check master plan and dispatch next action."""
import json
import os
import pathlib
import subprocess
import sys
from datetime import datetime

_masterplan_dir = os.environ.get("QNA_MASTERPLAN_DIR")
if not _masterplan_dir:
    sys.exit(
        "QNA_MASTERPLAN_DIR is not set. Point it at the Obsidian MasterPlan "
        "directory holding MASTER_PLAN.md and autonomous_log.json."
    )
plan_path = pathlib.Path(_masterplan_dir) / "MASTER_PLAN.md"
log_path = pathlib.Path(_masterplan_dir) / "autonomous_log.json"

def log(msg):
    entry = {'time': datetime.utcnow().isoformat() + 'Z', 'msg': msg}
    logs = []
    if log_path.exists():
        logs = json.loads(log_path.read_text(encoding='utf-8'))
    logs.append(entry)
    log_path.write_text(json.dumps(logs[-50:], indent=2), encoding='utf-8')
    print(msg)

log('Auto-continue check started')
# Placeholder: dispatch logic based on plan state
log('Plan check complete')
