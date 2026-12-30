"""Private, single-worker API for the local demo."""

import os
from pathlib import Path

from fastapi import FastAPI

from agent.model import Model
from agent.service import Reply, Turn, run

app = FastAPI(title="Census Desk")
root = Path(os.getenv("SESSIONS_DIR", "workspace/sessions"))
url = os.getenv("MODEL_URL")
model = Model(url) if url else None


@app.get("/health")
def health():
    return {"status": "ok", "model_configured": bool(model)}


@app.post("/chat", response_model=Reply)
def chat(turn: Turn):
    return run(turn, root, model)
