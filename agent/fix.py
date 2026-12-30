import shutil
import stat
import subprocess
import tempfile
from pathlib import Path

from gh.client import clone, download_log, open_pr, push_fix
from logparse.parser import parse_log
from sandbox.runner import run_tests

from agent.loop import run_agent


def _force_delete(func, path, _exc):
    # Windows: git marks files in .git read-only, so rmtree fails without this
    Path(path).chmod(stat.S_IWRITE)
    func(path)


def fix(branch: str, run_id: int) -> None:
    # 1. WORKING COPY: never touch your real buggy_shop folder.
    #    Make a temp folder, then clone the branch into it.
    workdir = Path(tempfile.mkdtemp(prefix="cifix-"))
    try:
        _fix_in(workdir, branch, run_id)
    finally:
        # like try/finally in JS: runs on success, early return AND crash
        shutil.rmtree(workdir, onexc=_force_delete)


def _fix_in(workdir: Path, branch: str, run_id: int) -> None:
    clone(branch, workdir)

    # 2. PARSE THE CI LOG (your parser)
    parsed = parse_log(download_log(run_id).splitlines())

    # 3. BUILD THE TASK for Claude: which tests failed + the error details
    tests = "\n".join(parsed.failed_tests)
    task = f"CI failed on branch {branch}.\n\nFailing tests:\n{tests}\n\nError output:\n{parsed.details}"

    # 4. LET THE AGENT WORK (your loop)
    summary = run_agent(workdir, task)
    print("\n=== AGENT SUMMARY ===\n" + summary)

    # 5. VERIFY: code decides, not the LLM!
    result = run_tests(workdir)
    print("\n=== VERIFIED ===", "PASSED ✅" if result.passed else "FAILED ❌")

    # 6. SHOW THE CHANGE
    diff = subprocess.run(
        ["git", "diff"], cwd=workdir, capture_output=True, text=True, check=False
    ).stdout
    print("\n=== DIFF ===\n" + diff)

    # 7. PR, only if verified
    if not result.passed:
        print("Tests still fail: no PR opened.")
        return

    fix_branch = f"ci-fix/{branch.replace('/', '-')}-{run_id}"
    push_fix(workdir, fix_branch, f"Fix failing CI on {branch}")
    url = open_pr(
        fix_branch, base=branch, title=f"Fix failing CI on {branch}", body=summary
    )
    print("PR opened:", url)


if __name__ == "__main__":
    fix("bug/03", 50665130110)
