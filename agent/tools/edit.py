from pathlib import Path


def edit_file(repo: Path, path: str, old: str, new: str) -> str:
    """Replace old with new in repo/path. old must appear exactly once."""

    file = (repo / path).resolve()

    # Path must stay inside the repo
    if not file.is_relative_to(repo.resolve()):
        return f"error: path escapes the repo: {path}"

    # Never edit tests or CI config
    rel = file.relative_to(repo.resolve())
    if rel.parts[0] in ("tests", ".github"):
        return f"error: editing {path} is not allowed"

    # 1. If file not found
    if not file.is_file():
        return f"error: file not found: {path}"

    # 2. Read text, count how many times `old` appears
    content = file.read_text(encoding="utf-8")

    if not old in content:
        return f"error: snippet not found in {path}"

    count = content.count(old)
    if count > 1:
        return f"error: snippet appears {count} times in {path}; include more surrounding lines"

    # 3. Replace once, write back
    updated = content.replace(old, new, 1)
    file.write_text(updated, encoding="utf-8", newline="")

    return f"ok: edited {path}"


if __name__ == "__main__":
    ans = edit_file(
        Path("buggy_shop"), "src/buggy_shop/my_test.py", "return 1", "return 10000"
    )
    print(ans)
