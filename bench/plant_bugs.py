"""Plant each bug from bugs.yaml on its own branch of buggy_shop.

For every bug:
  1. start a fresh branch `bug/NN` from `main`
  2. apply the bug's text edits (each `find` must match exactly once)
  3. check that ruff still passes and pytest now FAILS (otherwise the bug is useless)
  4. commit with a neutral message, so the commit doesn't give the answer away

Usage (from the ci-fix-agent folder):
  uv run python -m bench.plant_bugs            # plant all bugs locally
  uv run python -m bench.plant_bugs --only 03  # plant one bug
  uv run python -m bench.plant_bugs --push     # plant all, then push the branches
"""

import argparse
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent  # the ci-fix-agent folder
BUGS_FILE = Path(__file__).resolve().parent / "bugs.yaml"


def run(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    """Run a command and capture its output as text (never raises on failure)."""
    return subprocess.run(
        cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", check=False
    )


def git(repo: Path, *args: str) -> str:
    """Run a git command in the repo; stop the script if it fails."""
    result = run(["git", *args], repo)
    if result.returncode != 0:
        sys.exit(f"git {' '.join(args)} failed:\n{result.stderr}")
    return result.stdout.strip()


def apply_edit(repo: Path, edit: dict) -> None:
    """Replace `find` with `replace` in one file. `find` must occur exactly once."""
    path = repo / edit["file"]
    text = path.read_text(encoding="utf-8")
    count = text.count(edit["find"])
    if count != 1:
        sys.exit(
            f"{edit['file']}: expected 1 match for {edit['find']!r}, found {count}"
        )
    path.write_text(
        text.replace(edit["find"], edit["replace"]), encoding="utf-8", newline="\n"
    )


def failing_tests(pytest_output: str) -> list[str]:
    """Pull test ids out of pytest's short summary ('FAILED tests/x.py::name - ...')."""
    ids = []
    for line in pytest_output.splitlines():
        if line.startswith(("FAILED ", "ERROR ")):
            ids.append(line.split(" ", 1)[1].split(" - ", 1)[0])
    return ids


def plant(repo: Path, base: str, bug: dict) -> list[str]:
    branch = f"bug/{bug['id']}"
    git(repo, "checkout", "--quiet", base)
    git(repo, "checkout", "--quiet", "-B", branch)  # -B: recreate if it already exists

    for edit in bug["edits"]:
        apply_edit(repo, edit)

    lint = run(["uv", "run", "ruff", "check", "."], repo)
    if lint.returncode != 0:
        sys.exit(
            f"{branch}: ruff fails, so CI would fail on lint, not tests:\n{lint.stdout}"
        )

    tests = run(["uv", "run", "pytest", "-q", "-rfE", "-p", "no:cacheprovider"], repo)
    if tests.returncode == 0:
        sys.exit(
            f"{branch}: all tests still pass, so this bug is not caught. Fix bugs.yaml."
        )

    files = sorted({edit["file"] for edit in bug["edits"]})
    git(repo, "add", *files)
    git(
        repo,
        "commit",
        "--quiet",
        "-m",
        f"Update {', '.join(Path(f).name for f in files)}",
    )
    return failing_tests(tests.stdout)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", help="plant just this bug id, e.g. 03")
    parser.add_argument(
        "--push", action="store_true", help="push the bug branches to origin"
    )
    args = parser.parse_args()

    config = yaml.safe_load(BUGS_FILE.read_text(encoding="utf-8"))
    repo = (ROOT / config["repo"]).resolve()
    base = config["base"]

    if git(repo, "status", "--porcelain"):
        sys.exit(f"{repo} has uncommitted changes; commit or stash them first.")

    bugs = [b for b in config["bugs"] if args.only in (None, b["id"])]
    try:
        for bug in bugs:
            failures = plant(repo, base, bug)
            print(f"bug/{bug['id']}  {len(failures)} failing  {bug['title']}")
            for test_id in failures:
                print(f"    {test_id}")
    finally:
        # always leave the repo clean and on main, even if a bug failed halfway
        # (safe: we checked above that there were no uncommitted changes of yours)
        git(repo, "reset", "--hard", "--quiet")
        git(repo, "checkout", "--quiet", base)

    if args.push:
        branches = [f"bug/{b['id']}" for b in bugs]
        git(repo, "push", "--force", "origin", *branches)
        print("pushed:", ", ".join(branches))


if __name__ == "__main__":
    main()
