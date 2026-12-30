"""Run the cloud UI with a single trusted preview origin."""

import os
import sys
from pathlib import Path

if __name__ == "__main__":
    os.chdir(Path(__file__).resolve().parent)
    options = [
        "--server.address=0.0.0.0",
        "--server.port=3000",
        "--server.headless=true",
        "--server.fileWatcherType=none",
    ]
    host = os.getenv("CODEX_PREVIEW_HOST")
    if not host and os.getenv("CODESPACE_NAME"):
        domain = os.environ.get(
            "GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN", "app.github.dev"
        )
        host = f"{os.environ['CODESPACE_NAME']}-3000.{domain}"
    if host:
        options.extend(
            [
                f"--browser.serverAddress={host}",
                "--browser.serverPort=443",
                f"--server.corsAllowedOrigins=https://{host}",
            ]
        )
    os.execv(
        sys.executable, [sys.executable, "-m", "streamlit", "run", "app.py", *options]
    )
