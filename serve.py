"""Start both Python processes for this single-machine demo."""

import os
import subprocess
import sys
import time
from pathlib import Path

if __name__ == "__main__":
    os.chdir(Path(__file__).resolve().parent)
    os.environ["API_URL"] = "http://127.0.0.1:8000"
    children = []
    try:
        for command in (
            ["uvicorn", "api:app", "--host", "0.0.0.0", "--port", "8000"],
            [
                "streamlit",
                "run",
                "app.py",
                "--server.address=0.0.0.0",
                "--server.headless=true",
                "--server.fileWatcherType=none",
            ],
        ):
            children.append(subprocess.Popen([sys.executable, "-m", *command]))
        while all(p.poll() is None for p in children):
            time.sleep(1)
        sys.exit(1)
    except KeyboardInterrupt:
        pass
    finally:
        for p in children:
            p.terminate()
