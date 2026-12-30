import hashlib
import hmac
import json

import app.main as main
from app.webhook import should_fix, verify_signature
from fastapi.testclient import TestClient

SECRET = "test-secret"


def sign(body: bytes) -> str:
    return "sha256=" + hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()


def failed_run(branch="bug/03", conclusion="failure"):
    return {
        "action": "completed",
        "workflow_run": {"id": 123, "head_branch": branch, "conclusion": conclusion},
    }


# --- signature -------------------------------------------------------------


def test_valid_signature():
    assert verify_signature(b"hello", sign(b"hello"), SECRET)


def test_tampered_body_or_wrong_secret_or_missing_header():
    assert not verify_signature(b"hello!", sign(b"hello"), SECRET)
    assert not verify_signature(b"hello", sign(b"hello"), "other-secret")
    assert not verify_signature(b"hello", None, SECRET)


# --- which events trigger a fix -------------------------------------------


def test_failed_run_is_fixed():
    assert should_fix("workflow_run", failed_run()) == ("bug/03", 123)


def test_ignored_events():
    assert should_fix("push", failed_run()) is None
    assert should_fix("workflow_run", failed_run(conclusion="success")) is None
    assert should_fix("workflow_run", {**failed_run(), "action": "requested"}) is None


def test_loop_guard_ignores_our_own_fix_branches():
    assert should_fix("workflow_run", failed_run(branch="ci-fix/bug-03-123")) is None


# --- the HTTP endpoint (fix() is replaced by a fake so no Claude/GitHub calls) ----


def test_endpoint(monkeypatch):
    calls = []
    monkeypatch.setenv("GITHUB_WEBHOOK_SECRET", SECRET)
    monkeypatch.setattr(
        main, "fix", lambda branch, run_id: calls.append((branch, run_id))
    )
    client = TestClient(main.app)
    body = json.dumps(failed_run()).encode()

    bad = client.post(
        "/webhook", content=body, headers={"X-Hub-Signature-256": "sha256=nope"}
    )
    assert bad.status_code == 401

    ok = client.post(
        "/webhook",
        content=body,
        headers={"X-Hub-Signature-256": sign(body), "X-GitHub-Event": "workflow_run"},
    )
    assert ok.status_code == 202
    assert ok.json()["status"] == "accepted"
    assert calls == [("bug/03", 123)]  # background task ran with the right args
