# ci-fix-agent

A bot that fixes failing CI. When a GitHub Actions run fails, it:

1. downloads the log and reads it
2. lets a Claude agent find and fix the bug in a fresh clone
3. re-runs the tests in a locked-down Docker sandbox
4. opens a pull request, only if the tests now pass

A human reviews and merges the PR. The bot never touches the broken branch directly.

```
CI fails on bug/02 → webhook → agent fixes it → tests pass in Docker → PR "Fix failing CI on bug/02"
```

## How it works

```mermaid
flowchart LR
    GH[GitHub Actions<br/>run fails] -- workflow_run webhook --> API[FastAPI /webhook<br/>verify HMAC, reply 202]
    API -- background task --> FIX[fix&#40;branch, run_id&#41;]
    FIX --> CLONE[clone branch<br/>into temp folder]
    FIX --> LOG[download log zip<br/>parse failing tests]
    CLONE --> AGENT
    LOG --> AGENT[Agent loop<br/>Claude + 6 tools]
    AGENT -- run_tests --> SANDBOX[Docker sandbox<br/>read-only, no network]
    AGENT --> VERIFY[re-run tests<br/>exit code decides]
    VERIFY -- passed --> PR[push ci-fix/* branch<br/>open PR]
    VERIFY -- failed --> STOP[no PR]
```

| Step | Code | What happens |
|---|---|---|
| Webhook | [app/main.py](app/main.py), [app/webhook.py](app/webhook.py) | Checks the `X-Hub-Signature-256` HMAC, acts only on `workflow_run` + `completed` + `failure`, ignores `ci-fix/*` branches (so the bot never fixes its own PRs), answers 202 at once and does the work in the background (GitHub gives up after 10 s) |
| Fetch | [gh/client.py](gh/client.py) | Clones the failing branch into a temp folder and downloads the run's log zip. The token goes to git as an HTTP header, never inside a URL |
| Parse | [logparse/parser.py](logparse/parser.py) | Strips timestamps and ANSI colours, pulls out the `FAILED <test>` lines and the pytest FAILURES section. Falls back to the last 40 lines when there isn't one (e.g. an ImportError at collection) |
| Agent | [agent/loop.py](agent/loop.py), [agent/tools/](agent/tools/), [agent/prompts/system.md](agent/prompts/system.md) | A hand-written tool-use loop: call Claude, run the tools it asks for, send back results, repeat until it stops (max 30 steps). Tools: `list_dir`, `read_file`, `search`, `edit_file`, `run_tests`, `git_diff` |
| Sandbox | [sandbox/runner.py](sandbox/runner.py) | Runs the tests in a throwaway container: repo mounted read-only, dependencies installed, then **network cut** before any repo code runs, with a timeout. The container is always removed |
| Verify + PR | [agent/fix.py](agent/fix.py) | Re-runs the tests itself. **The exit code decides whether it worked, not the LLM.** Then it pushes `ci-fix/<branch>-<run_id>` and opens a PR into the broken branch, with the agent's root-cause summary as the description |

## Safety decisions

- **Edit on the host, execute in the sandbox.** The agent edits files in a temp clone. Only test execution, which runs untrusted code, happens in Docker.
- **The agent can't cheat.** `edit_file` refuses anything under `tests/` or `.github/`, and checks the *resolved* path, so `src/../tests/x.py` and `../../etc` are both rejected. Reading tests is allowed: least privilege means broad read, narrow write.
- **Tools never raise.** Errors come back to the model as text (`error: snippet not found`), so it can correct itself instead of crashing the loop.
- **A human merges.** The bot only proposes. No PR is opened unless the sandbox run passes.
- **Secrets** live in `.env` (gitignored). The GitHub token is a fine-grained token with only: Contents rw (clone/push), Pull requests rw (open PR), Actions read (download logs).

## Results

Tested against [buggy_shop](https://github.com/Gauravjoshi321/CIA-Agent), a small Python shop app with 8 planted bugs, each on its own branch (`bug/01`–`bug/08`; the answer key is [bench/bugs.yaml](bench/bugs.yaml)).

| Bug | Kind | Fixed | Steps | Cost |
|---|---|---|---|---|
| 01: coupon min spend rejects an exact match | off-by-one comparison | ✅ | 3 | $0.0013 |
| 02: adding a product twice replaces the quantity | wrong operator | ✅ (live, via webhook → PR #2) | | |
| 03: `percent_of` forgets to divide by 100 (8 failing tests) | wrong formula | ✅ (PR #1) | 4 | $0.0021 |

Model: Claude Haiku 5.5 ($0.10 / $0.50 per 1M tokens), so a fix costs well under one cent.

Run the full benchmark (all 8 bugs, locally, no PRs):

```bash
uv run python -m bench.run_bench          # all bugs
uv run python -m bench.run_bench 01 05    # some bugs
```

## Run it

Needs [uv](https://docs.astral.sh/uv/), Docker running, and Node (for the smee relay).

```bash
uv sync
cp .env.example .env    # fill in ANTHROPIC_API_KEY, GITHUB_TOKEN, GITHUB_REPO, GITHUB_WEBHOOK_SECRET, SMEE_URL
```

**One-off fix**, without a webhook:

```bash
uv run python -m agent.fix     # edit the branch / run id at the bottom of agent/fix.py
```

**Automatic mode:**

1. Create a channel at https://smee.io/new and put it in `SMEE_URL`.
2. In the target repo: Settings → Webhooks → Payload URL = the smee URL, content type `application/json`, secret = `GITHUB_WEBHOOK_SECRET`, events = **Workflow runs**.
3. Start both:
   ```bash
   uv run uvicorn app.main:app --port 8000
   npx smee-client --url $SMEE_URL --target http://localhost:8000/webhook
   ```
4. Push a failing commit. A `ci-fix/...` PR appears a minute or two later.

smee is a dev-only relay. In production the FastAPI app would run on a public host and GitHub would call it directly.

**Tests:**

```bash
uv run pytest tests/unit -q     # 27 tests: parser, edit guardrails, read tools, webhook
```

## Layout

| Path | What lives there |
|---|---|
| `app/` | FastAPI webhook server |
| `agent/` | Agent loop, `fix()` pipeline, tools, system prompt |
| `sandbox/` | Docker test runner |
| `logparse/` | CI log parser (+ a real sample log) |
| `gh/` | GitHub: clone, download logs, push, open PR |
| `bench/` | Planted-bug answer key, bug planter, benchmark runner |
| `tests/` | Unit tests |

## Design choices (and what I'd do next)

- **A manual loop, not a framework.** The loop is about 40 lines, and every step is visible and debuggable. LangGraph would add little for a single agent.
- **FastAPI `BackgroundTasks`, not a queue.** That's fine for one repo. With many repos I'd move to a real queue (Redis + RQ/Celery) so fixes survive a restart and can run in parallel.
- **Next:**
  - cache the dependency install between sandbox runs
  - a dashboard of runs, costs and PRs
  - comment on the PR when the agent *can't* fix something, saying what it found
  - support test runners other than pytest
