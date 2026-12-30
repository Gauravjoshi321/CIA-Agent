import time
from dataclasses import dataclass
from pathlib import Path

import docker

IMAGE = "ghcr.io/astral-sh/uv:python3.12-bookworm-slim"


@dataclass
class TestResult:
    passed: bool
    exit_code: int
    output: str
    timed_out: bool
    duration_s: float


def run_tests(repo_path: Path, timeout_s: int = 300) -> TestResult:
    """Run the repo's tests in a sandbox. Returns a TestResult object."""

    start = time.monotonic()

    client = docker.from_env()

    # 1. start a container from "python:3.12" that runs "sleep infinity", in the background

    volumes = {str(repo_path): {"bind": "/work", "mode": "ro"}}
    working_dir = "/work"

    container = client.containers.run(
        IMAGE,
        command="sleep infinity",
        detach=True,
        volumes=volumes,
        working_dir=working_dir,
        environment={"UV_PROJECT_ENVIRONMENT": "/tmp/venv"},
    )

    try:
        # 2. run "uv sync --locked" to install dependencies
        sync_ans = container.exec_run("uv sync --locked")

        if sync_ans.exit_code != 0:
            return TestResult(
                passed=False,
                exit_code=sync_ans.exit_code,
                output=sync_ans.output.decode("utf-8"),
                timed_out=False,
                duration_s=time.monotonic() - start,
            )

        # 3. lock the doors: unplug the container from the network before running untrusted code
        client.networks.get("bridge").disconnect(container)

        result = container.exec_run(
            f"timeout {timeout_s} uv run --no-sync pytest -q -p no:cacheprovider"
        )

        return TestResult(
            passed=result.exit_code == 0,
            exit_code=result.exit_code,
            output=result.output.decode("utf-8"),
            timed_out=result.exit_code == 124,
            duration_s=time.monotonic() - start,
        )

    finally:
        # 4. delete the container, even though it's still running
        container.remove(force=True)


if __name__ == "__main__":
    output = run_tests(Path("../buggy_shop").resolve())
    print(output)
