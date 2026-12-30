"""Benchmark: run the agent on every planted bug and score it.

Runs locally: no GitHub, no PRs. For each bug in bugs.yaml:
  1. clone buggy_shop's bug/NN branch into a temp folder
  2. run the tests in the sandbox  -> the failing output (same as a CI log)
  3. parse it, give it to the agent  -> agent edits the temp folder
  4. run the tests again in the sandbox  -> exit code decides "fixed", not the LLM
  5. record fixed / steps / cost / time / which files it touched

Run:  uv run python -m bench.run_bench            (all bugs)
      uv run python -m bench.run_bench 01 05      (only some)
"""

import json
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import yaml
from agent.loop import run_agent
from logparse.parser import parse_log
from sandbox.runner import run_tests

BENCH = Path(__file__).parent
RESULTS = BENCH / "results" / "results.json"


def _force_delete(func, path, _exc):
    # Windows: git marks files in .git read-only, so rmtree fails without this
    Path(path).chmod(stat.S_IWRITE)
    func(path)


def changed_files(workdir: Path) -> list[str]:
    out = subprocess.run(
        ["git", "diff", "--name-only"], cwd=workdir, capture_output=True, text=True
    )
    return out.stdout.split()


def run_one(repo: Path, bug: dict) -> dict:
    branch = f"bug/{bug['id']}"
    workdir = Path(tempfile.mkdtemp(prefix=f"cifix-bench-{bug['id']}-"))
    start = time.monotonic()
    try:
        # local clone: fast, and buggy_shop already has every bug branch
        subprocess.run(
            ["git", "clone", "-q", "--branch", branch, str(repo), str(workdir)],
            check=True,
        )

        before = run_tests(workdir)
        if before.passed:
            return {"id": bug["id"], "error": "tests already pass on this branch"}

        parsed = parse_log(before.output.splitlines())
        tests = "\n".join(parsed.failed_tests)
        task = (
            f"CI failed on branch {branch}.\n\n"
            f"Failing tests:\n{tests}\n\n"
            f"Error output:\n{parsed.details}"
        )

        usage: dict = {}
        summary = run_agent(workdir, task, usage=usage)

        after = run_tests(workdir)
        files = changed_files(workdir)
        expected_file = bug["edits"][0]["file"]
        return {
            "id": bug["id"],
            "title": bug["title"],
            "kind": bug["kind"],
            "fixed": after.passed,  # the exit code decides, not the agent
            "right_file": expected_file in files,
            "files_changed": files,
            "steps": usage.get("steps", 0),
            "cost": round(usage.get("cost", 0.0), 5),
            "seconds": round(time.monotonic() - start, 1),
            "summary": summary,
        }
    except Exception as e:  # one broken bug must not kill the whole benchmark
        return {"id": bug["id"], "error": f"{type(e).__name__}: {e}"}
    finally:
        shutil.rmtree(workdir, onexc=_force_delete)


def main() -> None:
    config = yaml.safe_load((BENCH / "bugs.yaml").read_text(encoding="utf-8"))
    repo = (BENCH.parent / config["repo"]).resolve()

    only = sys.argv[1:]  # e.g. ["01", "05"]
    bugs = [b for b in config["bugs"] if not only or b["id"] in only]

    results = []
    for bug in bugs:
        print(f"\n========== bug {bug['id']}: {bug['title']} ==========")
        results.append(run_one(repo, bug))

    RESULTS.write_text(json.dumps(results, indent=2), encoding="utf-8")

    # ----- scoreboard -----
    print("\n\nbug  fixed  right file  steps  cost      time")
    for r in results:
        if "error" in r:
            print(f"{r['id']}   ERROR  {r['error']}")
            continue
        print(
            f"{r['id']}   {'yes' if r['fixed'] else 'NO ':5}  "
            f"{'yes' if r['right_file'] else 'no ':10}  {r['steps']:<5}  "
            f"${r['cost']:<8.4f} {r['seconds']}s"
        )

    ok = [r for r in results if "error" not in r]
    fixed = sum(r["fixed"] for r in ok)
    if ok:
        avg_cost = sum(r["cost"] for r in ok) / len(ok)
        avg_steps = sum(r["steps"] for r in ok) / len(ok)
        print(
            f"\nFixed {fixed}/{len(results)}  |  avg ${avg_cost:.4f} per bug  |  "
            f"avg {avg_steps:.1f} steps  |  total ${sum(r['cost'] for r in ok):.4f}"
        )
    print(f"Details: {RESULTS}")


if __name__ == "__main__":
    main()
