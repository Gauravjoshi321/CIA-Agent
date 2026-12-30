from pathlib import Path

from logparse.parser import clean_line, parse_log

SAMPLE = Path(__file__).parents[2] / "logparse" / "sample" / "bug03_ci.log"


def test_clean_line_strips_timestamp_and_colors():
    raw = "2026-12-20T18:46:06.0494022Z \x1b[36;1muv sync --locked\x1b[0m"
    assert clean_line(raw) == "uv sync --locked"


def test_real_bug03_log_finds_the_8_failing_tests():
    parsed = parse_log(SAMPLE.read_text(encoding="utf-8").splitlines())
    assert len(parsed.failed_tests) == 8
    assert parsed.failed_tests[0] == "tests/test_coupons.py::test_percent_coupon"
    assert "E   AssertionError" in parsed.details
    assert "FAILURES" not in parsed.details  # header line itself is excluded


def test_import_error_log_falls_back_to_the_tail():
    # bug/08 style: pytest can't even collect, so no FAILED lines, no FAILURES section
    lines = [f"2026-12-20T18:46:06.0000000Z setup line {i}" for i in range(100)]
    lines.append("2026-12-20T18:46:06.0000000Z ImportError while loading conftest")
    parsed = parse_log(lines)
    assert parsed.failed_tests == []
    assert "ImportError while loading conftest" in parsed.details
    assert "setup line 0" not in parsed.details  # only the tail, not all 101 lines
