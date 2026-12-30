"""The web server GitHub talks to.

Run:  uv run uvicorn app.main:app --port 8000
"""

import json
import logging
import os

from agent.fix import fix
from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI, HTTPException, Request

from app.webhook import should_fix, verify_signature

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("cifix")

app = FastAPI(title="CI Fix Agent")


def run_fix(branch: str, run_id: int) -> None:
    """Runs after the HTTP response is sent. Errors are logged, never lost."""
    log.info("fixing %s (run %s)", branch, run_id)
    try:
        fix(branch, run_id)
        log.info("done: %s (run %s)", branch, run_id)
    except Exception:
        log.exception("fix failed for %s (run %s)", branch, run_id)


@app.get("/health")
def health() -> dict:
    return {"ok": True}


@app.post("/webhook", status_code=202)
async def webhook(request: Request, background: BackgroundTasks) -> dict:

    # raw bytes: the signature is over the exact bytes GitHub sent
    body = await request.body()
    if not verify_signature(
        body,
        request.headers.get("X-Hub-Signature-256"),
        os.environ.get("GITHUB_WEBHOOK_SECRET", ""),
    ):
        raise HTTPException(status_code=401, detail="bad signature")

    event = request.headers.get("X-GitHub-Event")
    target = should_fix(event, json.loads(body))
    if target is None:
        return {"status": "ignored", "event": event}

    branch, run_id = target
    background.add_task(
        run_fix, branch, run_id
    )  # answer GitHub now; GitHub gives up after 10 s
    return {"status": "accepted", "branch": branch, "run_id": run_id}
