"""Try the suite with no tenants: `make demo`.

Starts the local stand-ins for Jamf Pro and Snipe-IT from tools/screenshots/mock_services.py
(made-up Macs, nothing leaves your machine), writes a throwaway config, and runs
`model-sync --check-only` and `model-sync --dry-run` through the real CLI. Nothing is changed:
the mocks only answer reads, and the dry run writes nothing.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "screenshots"))
import mock_services  # noqa: E402

JAMF_PORT, SNIPE_PORT = 8101, 8102
CONFIG = f"""jamf:
  base_url: "http://127.0.0.1:{JAMF_PORT}"
  username: "demo"
  password: "demo"
snipeit:
  base_url: "http://127.0.0.1:{SNIPE_PORT}"
  api_token: "demo"
"""


def main() -> int:
    servers = [
        mock_services.serve(mock_services.JamfHandler, JAMF_PORT),
        mock_services.serve(mock_services.SnipeHandler, SNIPE_PORT),
    ]
    for server in servers:
        threading.Thread(target=server.serve_forever, daemon=True).start()
    code = 0
    try:
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "config.yaml"
            config.write_text(CONFIG, encoding="utf-8")
            for flag in ("--check-only", "--dry-run"):
                print(f"\n$ python src/main.py model-sync {flag}   (demo data)\n", flush=True)
                proc = subprocess.run(
                    [sys.executable, "src/main.py", "-c", str(config), "-l", os.devnull, "model-sync", flag],
                    cwd=ROOT,
                )
                code = code or proc.returncode
    finally:
        for server in servers:
            server.shutdown()
    return code


if __name__ == "__main__":
    sys.exit(main())
