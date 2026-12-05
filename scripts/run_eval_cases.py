"""Run the layered SASES eval set and write a report."""
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CASES = Path(os.environ.get("SASES_EVAL_CASES", ROOT / "tests" / "eval_cases.jsonl"))
REPORT = Path(os.environ.get("SASES_EVAL_REPORT", r"D:\SASES-Tasks\evals\eval_report.json"))

TESTS = {
    "routing": ["tests/test_session_regressions.py", "tests/test_local_path_intent.py"],
    "local_file": ["tests/test_session_regressions.py", "tests/test_external_read_tools.py"],
    "subagent": ["tests/test_agent_runtime.py", "tests/test_subagent_context.py",
                 "tests/test_conversation_hidden.py", "tests/test_agent_runtime_api.py"],
    "ledger": ["tests/test_ledger_hash_chain.py", "tests/test_ledger_append_sync.py",
               "tests/test_credit_ledger.py"],
}
MANUAL = {"ui", "hive", "ops", "quality"}


def load_cases():
    rows = []
    for line in DEFAULT_CASES.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def main():
    cases = load_cases()
    required = {"id", "domain", "title", "input", "expected", "forbidden", "priority"}
    errors = [c.get("id") for c in cases if not required <= set(c)]
    domains = sorted({c["domain"] for c in cases})
    layers = {}
    for domain in domains:
        if domain not in TESTS:
            layers[domain] = {"status": "manual", "count": sum(1 for c in cases if c["domain"] == domain)}
            continue
        proc = subprocess.run([sys.executable, "-m", "pytest", *TESTS[domain], "-q"],
                              cwd=str(ROOT), capture_output=True, text=True)
        layers[domain] = {"status": "passed" if proc.returncode == 0 else "failed",
                          "count": sum(1 for c in cases if c["domain"] == domain),
                          "tail": (proc.stdout or proc.stderr).strip().splitlines()[-1:]}
    report = {"at": datetime.now().isoformat(), "cases": len(cases), "invalid": errors,
              "domains": domains, "layers": layers}
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))
    return 0 if not errors and all(v["status"] != "failed" for v in layers.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
