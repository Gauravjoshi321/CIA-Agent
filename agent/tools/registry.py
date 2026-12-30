"""The tool menu we show Claude (TOOLS) and the dispatcher that runs a chosen tool (run_tool).

TOOLS   = what Claude is told it can call (name + description + JSON Schema of the inputs)
run_tool = given Claude's request (name + input), call the matching Python function
"""

from pathlib import Path

from agent.tools.edit import edit_file
from agent.tools.read import git_diff, list_dir, read_file, search
from sandbox.runner import run_tests


def _path(desc: str = "File path relative to the repo root, e.g. 'src/package/module.py'") -> dict:
    return {"type": "string", "description": desc}


TOOLS = [
    {
        "name": "list_dir",
        "description": "List files and folders in a repo directory. Folders end with '/'.",
        "input_schema": {
            "type": "object",
            "properties": {"path": _path("Folder path relative to the repo root; '.' for the root")},
            "required": ["path"],
        },
    },
    {
        "name": "read_file",
        "description": "Read a file from the repo.",
        "input_schema": {"type": "object", "properties": {"path": _path()}, "required": ["path"]},
    },
    {
        "name": "search",
        "description": "Find lines containing some plain text (not regex) in the repo's .py files. "
        "Returns 'path:line: code' lines.",
        "input_schema": {
            "type": "object",
            "properties": {"text": {"type": "string", "description": "Exact text to look for"}},
            "required": ["text"],
        },
    },
    {
        "name": "edit_file",
        "description": "Replace an exact snippet in a file. `old` must appear exactly once in the file, "
        "copied character for character (including indentation). Files under tests/ and .github/ "
        "cannot be edited.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": _path(),
                "old": {"type": "string", "description": "Exact existing text to replace"},
                "new": {"type": "string", "description": "Replacement text"},
            },
            "required": ["path", "old", "new"],
        },
    },
    {
        "name": "git_diff",
        "description": "Show the changes you have made so far.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "run_tests",
        "description": "Run the repo's test suite in a sandbox and return the pytest output. "
        "Use it to check your fix.",
        "input_schema": {"type": "object", "properties": {}},
    },
]


def _run_tests(repo: Path) -> str:
    result = run_tests(repo)
    status = "PASSED" if result.passed else ("TIMED OUT" if result.timed_out else "FAILED")
    return f"tests {status} (exit code {result.exit_code})\n{result.output[-5000:]}"


def run_tool(repo: Path, name: str, args: dict) -> str:
    """Run the tool Claude asked for. Always returns a string, never raises."""
    try:
        if name == "list_dir":
            return list_dir(repo, args["path"])
        if name == "read_file":
            return read_file(repo, args["path"])
        if name == "search":
            return search(repo, args["text"])
        if name == "edit_file":
            return edit_file(repo, args["path"], args["old"], args["new"])
        if name == "git_diff":
            return git_diff(repo)
        if name == "run_tests":
            return _run_tests(repo)
        return f"error: unknown tool {name!r}"
    except KeyError as missing:
        return f"error: missing input {missing} for tool {name!r}"
    except Exception as exc:  # a tool bug must not kill the whole run
        return f"error: {name} failed: {exc}"
