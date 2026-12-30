"""Read-only tools the agent uses to look around the repo.

Like edit_file, every tool returns a string (results or "error: ...") and never raises,
so the LLM can read what happened and try again.
"""

import subprocess
from pathlib import Path

MAX_CHARS = 20_000  # cap tool output so one call can't blow up the prompt (= cost)
MAX_MATCHES = 50
SKIP_DIRS = {".git", ".venv", "__pycache__", ".pytest_cache", ".ruff_cache", "node_modules"}


def _inside_repo(repo: Path, path: str) -> Path | None:
    """Resolve repo/path; return None if it escapes the repo. Reading tests/ is fine."""
    file = (repo / path).resolve()
    return file if file.is_relative_to(repo.resolve()) else None


def _cap(text: str) -> str:
    if len(text) <= MAX_CHARS:
        return text
    return text[:MAX_CHARS] + f"\n... [truncated, {len(text) - MAX_CHARS} more chars]"


def read_file(repo: Path, path: str) -> str:
    """Return the contents of repo/path."""
    file = _inside_repo(repo, path)
    if file is None:
        return f"error: path escapes the repo: {path}"
    if not file.is_file():
        return f"error: file not found: {path}"
    return _cap(file.read_text(encoding="utf-8", errors="replace"))


def list_dir(repo: Path, path: str = ".") -> str:
    """List a folder: sub-folders end with '/'. Skips .git, .venv, caches."""
    folder = _inside_repo(repo, path)
    if folder is None:
        return f"error: path escapes the repo: {path}"
    if not folder.is_dir():
        return f"error: not a directory: {path}"
    names = []
    for entry in sorted(folder.iterdir()):
        if entry.name in SKIP_DIRS:
            continue
        names.append(entry.name + "/" if entry.is_dir() else entry.name)
    return "\n".join(names) or "(empty)"


def search(repo: Path, text: str) -> str:
    """Find lines containing `text` (plain text, not regex) in the repo's .py files.

    Returns lines like  src/shop/money.py:12: return amount * ...
    """
    if not text:
        return "error: search text must not be empty"
    root = repo.resolve()
    hits = []
    for file in sorted(root.rglob("*.py")):
        rel = file.relative_to(root)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        for n, line in enumerate(file.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if text in line:
                hits.append(f"{rel.as_posix()}:{n}: {line.strip()}")
                if len(hits) >= MAX_MATCHES:
                    return "\n".join(hits) + f"\n... [stopped at {MAX_MATCHES} matches]"
    return "\n".join(hits) or f"no matches for {text!r}"


def git_diff(repo: Path) -> str:
    """Show what the agent has changed so far (uncommitted changes)."""
    result = subprocess.run(
        ["git", "diff"], cwd=repo, capture_output=True, text=True, encoding="utf-8", check=False
    )
    if result.returncode != 0:
        return f"error: git diff failed: {result.stderr.strip()}"
    return _cap(result.stdout) or "(no changes)"
