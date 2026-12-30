"""Talks to GitHub: download a CI run's log, push the fix branch, open the pull request.

Uses the fine-grained token from .env (GITHUB_TOKEN) and the repo name (GITHUB_REPO, "owner/name").
The token is never put in a URL or printed: git gets it through a one-off auth header.
"""

import base64
import io
import os
import subprocess
import zipfile
from pathlib import Path

import httpx
from dotenv import load_dotenv

load_dotenv()

API = "https://api.github.com"
BOT_NAME = "ci-fix-agent"
BOT_EMAIL = "ci-fix-agent@users.noreply.github.com"


def _token() -> str:
    return os.environ["GITHUB_TOKEN"]


def repo_name() -> str:
    return os.environ["GITHUB_REPO"]


def clone_url() -> str:
    return f"https://github.com/{repo_name()}.git"


def _headers() -> dict:
    return {
        "Authorization": f"Bearer {_token()}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def _git_auth() -> list[str]:
    """`git -c ...` args that send the token as a header, so it never lands in a URL or .git/config."""
    basic = base64.b64encode(f"x-access-token:{_token()}".encode()).decode()
    return ["-c", f"http.https://github.com/.extraheader=AUTHORIZATION: basic {basic}"]


def _git(workdir: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *_git_auth(), *args], cwd=workdir, capture_output=True, text=True, check=False
    )
    if result.returncode != 0:
        raise RuntimeError(f"git {args[0]} failed: {result.stderr.strip()}")
    return result.stdout


def clone(branch: str, workdir: Path) -> None:
    """Clone one branch of the GitHub repo into workdir (an empty folder)."""
    _git(workdir.parent, "clone", "--quiet", "--branch", branch, clone_url(), str(workdir))


def download_log(run_id: int) -> str:
    """Return the full text log of a CI run. GitHub serves it as a zip, one .txt per job."""
    url = f"{API}/repos/{repo_name()}/actions/runs/{run_id}/logs"
    response = httpx.get(url, headers=_headers(), follow_redirects=True, timeout=60)
    response.raise_for_status()
    with zipfile.ZipFile(io.BytesIO(response.content)) as zf:
        # top-level .txt files are the whole job logs; files in sub-folders are per-step copies
        names = sorted(n for n in zf.namelist() if n.endswith(".txt") and "/" not in n)
        names = names or sorted(n for n in zf.namelist() if n.endswith(".txt"))
        return "\n".join(zf.read(n).decode("utf-8", errors="replace") for n in names)


def push_fix(workdir: Path, fix_branch: str, message: str) -> None:
    """Commit everything the agent changed onto a new branch and push it to GitHub."""
    _git(workdir, "checkout", "-b", fix_branch)
    _git(workdir, "add", "-A")
    _git(workdir, "-c", f"user.name={BOT_NAME}", "-c", f"user.email={BOT_EMAIL}", "commit", "-m", message)
    _git(workdir, "push", "--quiet", clone_url(), fix_branch)


def open_pr(fix_branch: str, base: str, title: str, body: str) -> str:
    """Open a pull request fix_branch -> base. Returns the PR's web URL."""
    response = httpx.post(
        f"{API}/repos/{repo_name()}/pulls",
        headers=_headers(),
        json={"title": title, "head": fix_branch, "base": base, "body": body},
        timeout=30,
    )
    response.raise_for_status()
    return response.json()["html_url"]
