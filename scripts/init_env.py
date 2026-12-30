"""Initialize local secrets once. Never overwrite an existing configuration."""

from pathlib import Path
from secrets import token_hex

root = Path(__file__).resolve().parents[1]
template = (root / ".env.example").read_text()
for key in ("SECRET_KEY", "DEV_DB_PASSWORD", "TEST_DB_PASSWORD"):
    template = template.replace(f"{key}=\n", f"{key}={token_hex(32)}\n")
with (root / ".env").open("x") as output:
    (root / ".env").chmod(0o600)
    output.write(template)
