"""Compare default and core-only tool schema payloads."""
from __future__ import annotations

import json
import os

from core.services.agent_loop import _tool_schemas


def main() -> None:
    os.environ.pop("SASES_TOOL_TIER", None)
    all_schemas = _tool_schemas(None, mode="fast")
    os.environ["SASES_TOOL_TIER"] = "core"
    core_schemas = _tool_schemas(None, mode="fast")
    print(json.dumps({
        "all_count": len(all_schemas),
        "core_count": len(core_schemas),
        "all_bytes": len(json.dumps(all_schemas, ensure_ascii=False)),
        "core_bytes": len(json.dumps(core_schemas, ensure_ascii=False)),
        "all_names": [s.get("function", {}).get("name") for s in all_schemas],
        "core_names": [s.get("function", {}).get("name") for s in core_schemas],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
