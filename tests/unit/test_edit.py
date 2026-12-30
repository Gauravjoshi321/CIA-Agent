import pytest

from agent.tools.edit import edit_file


@pytest.fixture
def repo(tmp_path):
    """A tiny fake repo in a temp folder (pytest deletes it afterwards)."""
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "money.py").write_text("def f():\n    return 1\n", encoding="utf-8", newline="")
    (tmp_path / "src" / "dup.py").write_text("x = 1\nx = 1\n", encoding="utf-8", newline="")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_money.py").write_text("assert True\n", encoding="utf-8")
    (tmp_path / ".github").mkdir()
    (tmp_path / ".github" / "ci.yml").write_text("on: push\n", encoding="utf-8")
    return tmp_path


# --- the core -------------------------------------------------------------

def test_replaces_snippet_and_keeps_lf_line_endings(repo):
    result = edit_file(repo, "src/money.py", "return 1", "return 2")
    assert result.startswith("ok")
    assert (repo / "src" / "money.py").read_bytes() == b"def f():\n    return 2\n"


def test_missing_file(repo):
    assert edit_file(repo, "src/nope.py", "a", "b").startswith("error")


def test_snippet_not_found(repo):
    assert edit_file(repo, "src/money.py", "return 99", "x").startswith("error")


def test_snippet_twice_is_refused_and_file_untouched(repo):
    result = edit_file(repo, "src/dup.py", "x = 1", "x = 2")
    assert result.startswith("error")
    assert (repo / "src" / "dup.py").read_text(encoding="utf-8") == "x = 1\nx = 1\n"


def test_empty_old_is_refused(repo):
    assert edit_file(repo, "src/money.py", "", "x").startswith("error")


# --- guardrails -----------------------------------------------------------

def test_cannot_escape_the_repo(repo):
    assert edit_file(repo, "../outside.py", "a", "b").startswith("error")


@pytest.mark.parametrize(
    "path",
    [
        "tests/test_money.py",
        "./tests/test_money.py",
        "src/../tests/test_money.py",
        ".github/ci.yml",
    ],
)
def test_tests_and_ci_are_protected(repo, path):
    result = edit_file(repo, path, "assert True" if "test" in path else "on: push", "x")
    assert "not allowed" in result


def test_a_file_merely_named_tests_something_is_allowed(repo):
    (repo / "testsuite.py").write_text("y = 1\n", encoding="utf-8", newline="")
    assert edit_file(repo, "testsuite.py", "y = 1", "y = 2").startswith("ok")
