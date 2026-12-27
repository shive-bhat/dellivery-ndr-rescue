"""Regenerates web/proof_data.json from the real eval sets and the 300-sample replay.
    python scripts/make_proof.py [sample_conversations.jsonl]
The 'first run' figures are the ones logged before any fix, copied from README/AI_LOG; everything else is measured now."""
import io
import json
import re
import subprocess
import sys
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from evals import run_eval  # noqa: E402

FIRST_RUN = {"frozen": {"total": 76, "acceptable": 73, "wrong": 2}, "frozen2": {"total": 55, "acceptable": 51, "wrong": 2}, "frozen3": {"total": 63, "acceptable": 61, "wrong": 2}, "frozen4": {"total": 61, "acceptable": 60, "wrong": 1}}
LABELS = {"heldout": "Held-out set 1", "frozen": "Frozen set 1", "frozen2": "Frozen set 2", "frozen3": "Frozen set 3", "frozen4": "Frozen set 4", "tuning": "Look-alike fixes"}

sets = []
for name in ("heldout", "frozen", "frozen2", "frozen3", "frozen4", "tuning"):
    r = run_eval.run(verbose=False, name=name)
    got, want = r["acted_when_action_expected"].split("/")
    sets.append({"name": name, "label": LABELS[name], "total": r["total"], "correct": r["correct"], "safe_handoff": r["safe_miss"], "wrong": r["wrong"], "acted": int(got), "expected_acts": int(want), "first_run": FIRST_RUN.get(name)})

sample = sys.argv[1] if len(sys.argv) > 1 else "/home/claude/packx/sample_conversations.jsonl"
out = subprocess.run([sys.executable, "-m", "evals.replay_cost", sample], cwd=ROOT, capture_output=True, text=True).stdout
m = re.search(r"(\d+) conversations, (\d+) messages sent, (\d+) rescued \(([\d.]+)%", out)
cost = {"conversations": int(m[1]), "messages": int(m[2]), "rescued": int(m[3]), "rescued_pct": float(m[4])}
cost["inr_low"] = float(re.search(r"Rs 0\.145/message: Rs ([\d.]+)", out)[1]) if re.search(r"Rs 0\.145/message: Rs ([\d.]+)", out) else None
cost["inr_high"] = float(re.search(r"Rs 0\.8/message: Rs ([\d.]+)", out)[1])
reasons = [{"reason": a, "rescued": int(b), "total": int(c)} for a, b, c in re.findall(r"^\s+([A-Z_]+)\s+(\d+)/(\d+) rescued", out, re.M)]
tests = subprocess.run([sys.executable, "-m", "pytest", "-q", "--co"], cwd=ROOT, capture_output=True, text=True).stdout
n = re.search(r"(\d+) tests? collected", tests)
data = {"sets": sets, "cost": cost, "reasons": reasons, "tests": int(n[1]) if n else None}
(ROOT / "web" / "proof_data.json").write_text(json.dumps(data, indent=1))
print(json.dumps(data, indent=1)[:900])
