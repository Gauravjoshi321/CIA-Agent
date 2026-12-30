import subprocess

import pytest

from agent.tools.edit import edit_file
from agent.tools.read import git_diff, list_dir, read_file, search


@pytest.fixture
def repo(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "money.py").write_text("def f():\n    return 1\n", encoding="utf-8", newline="")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_money.py").write_text("assert f() == 1\n", encoding="utf-8", newline="")
    (tmp_path / ".venv").mkdir()
    (tmp_path / ".venv" / "junk.py").write_text("return 1\n", encoding="utf-8")
    return tmp_path


def test_read_file(repo):
    assert read_file(repo, "src/money.py") == "def f():\n    return 1\n"


def test_reading_tests_is_allowed(repo):
    # the agent must READ tests to understand them; it just can't EDIT them
    assert "assert" in read_file(repo, "tests/test_money.py")


def test_read_file_errors(repo):
    assert read_file(repo, "nope.py").startswith("error")
    assert read_file(repo, "../outside.py").startswith("error")


def test_list_dir_skips_venv(repo):
    assert list_dir(repo) == "src/\ntests/"


def test_search_finds_lines_and_skips_venv(repo):
    assert search(repo, "return 1") == "src/money.py:2: return 1"


def test_search_no_matches(repo):
    assert search(repo, "zzz").startswith("no matches")


def test_git_diff_shows_the_agents_edit(repo):
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@t"]
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run([*git, "add", "src", "tests"], cwd=repo, check=True)
    subprocess.run([*git, "commit", "-qm", "init"], cwd=repo, check=True)
    assert git_diff(repo) == "(no changes)"

    edit_file(repo, "src/money.py", "return 1", "return 2")
    diff = git_diff(repo)
    assert "-    return 1" in diff
    assert "+    return 2" in diff
