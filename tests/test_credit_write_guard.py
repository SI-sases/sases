import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SERVICES = ROOT / "core" / "services"

# Legacy fallbacks only: these branches run when an old task/packet/stake has
# no ledger escrow account. New code must use credit_ledger_service.
EXPECTED = {
    "group_red_packet_service.py": 3,
    "group_task_service.py": 5,
    "group_service.py": 1,
}


def test_no_new_direct_credit_writes():
    counts = {}
    for path in SERVICES.glob("*.py"):
        if path.name == "credit_ledger_service.py":
            continue
        text = path.read_text(encoding="utf-8")
        count = len(re.findall(r"UPDATE\s+(users|groups)\s+SET\s+credits\s*=", text, re.I))
        if count:
            counts[path.name] = count
    assert counts == EXPECTED, (
        "direct credit writes changed; migrate new paths to credit_ledger_service: "
        + repr(counts)
    )
