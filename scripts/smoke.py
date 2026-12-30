"""Run from the repository root with the desktop interpreter and local API running."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps/desktop"))
from api_client import api_origin, check_health  # noqa: E402

result = check_health(api_origin())
print(result)
if result != "Connected":
    sys.exit(1)
