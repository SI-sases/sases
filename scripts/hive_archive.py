"""Archive old Hive inbox events."""
from __future__ import annotations
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.services.hive_event_service import archive_events


def main() -> int:
    print(json.dumps(archive_events(days=30), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
