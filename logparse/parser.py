import re
from dataclasses import dataclass
from pathlib import Path


@dataclass
class ParsedLog:
    failed_tests: list[str]
    details: str


TIMESTAMP = re.compile(r"^\S+Z ")
ANSI = re.compile(r"\x1b\[[0-9;]*m")
FAILED = re.compile(r"^FAILED (\S+)")


def clean_line(line: str) -> str:
    """Remove timestamp and ANSI color codes from a line of output."""
    line = TIMESTAMP.sub("", line)
    line = ANSI.sub("", line)
    return line


def find_failed_tests(lines: list[str]) -> list[str]:
    """Return the test ids from pytest's 'FAILED <id> - <error>' summary lines."""
    failed = []
    for line in lines:
        match = FAILED.search(line)
        if match:
            failed.append(match.group(1))
    return failed


def find_failures_section(lines: list[str]) -> list[str]:
    """Return the lines between pytest's FAILURES header and the short test summary."""
    section = []
    inside = False

    for line in lines:
        # TODO 1: if the line contains "FAILURES" between = signs  -> inside = True, skip this line
        if "FAILURES" in line and line.startswith("=") and line.endswith("="):
            inside = True
            continue
        # TODO 2: if the line contains "short test summary info"   -> stop the loop (break)
        if "short test summary info" in line:
            break
        # TODO 3: if inside -> append the line
        if inside:
            section.append(line)

    return section


def parse_log(lines: list[str]) -> ParsedLog:
    """Parse the log lines and return a ParsedLog object."""
    clean_lines = [clean_line(l) for l in lines]

    failed_tests = find_failed_tests(clean_lines)
    section = find_failures_section(clean_lines)

    if not section:
        section = clean_lines[-40:]

    details = "\n".join(section)

    return ParsedLog(failed_tests=failed_tests, details=details)


if __name__ == "__main__":
    raw = Path("logparse/sample/bug03_ci.log").read_text(encoding="utf-8")
    parsed_log = parse_log(raw.splitlines())
    print(parsed_log.failed_tests)
    print(parsed_log.details)
