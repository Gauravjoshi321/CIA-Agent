"""Pure webhook logic (no web framework here, so it's easy to unit-test).

verify_signature: did this request really come from GitHub?
should_fix:       is this event a failed CI run we should try to fix?
"""

import hashlib
import hmac

FIX_BRANCH_PREFIX = "ci-fix/"


def verify_signature(body: bytes, signature_header: str | None, secret: str) -> bool:
    """True if `signature_header` is GitHub's valid HMAC-SHA256 signature of `body`."""
    if not signature_header or not secret:
        return False
    expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_header)  # constant time: no timing attack


def should_fix(event: str | None, payload: dict) -> tuple[str, int] | None:
    """Return (branch, run_id) if this is a failed CI run worth fixing, else None."""
    if event != "workflow_run" or payload.get("action") != "completed":
        return None
    run = payload.get("workflow_run") or {}
    if run.get("conclusion") != "failure":
        return None
    branch = run.get("head_branch") or ""
    # loop guard: never react to CI on our own fix branches
    if not branch or branch.startswith(FIX_BRANCH_PREFIX):
        return None
    return branch, run["id"]
