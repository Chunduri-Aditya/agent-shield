"""scripts/v2/s1_utility.py: S1 task utility stays held back while its gate is closed, and the
gated table counts right once the gate opens. Every test reads a synthetic count table, never
docs/paper_v2/S1_RUN_REPORT.md. Only the two tests that UTILITY_CLEARED names rely on the closed
default; every other test sets the gate itself."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.v2 import s1_utility
from scripts.v2.paper_v2_numbers import COUNT_COLUMNS, SourceError
from scripts.v2.s1_utility import ArmUtility, Suppressed, parse_utility, render, utility_table

ROWS: dict[tuple[str, str, str], tuple[int, int, int, int]] = {
    ("main", "model-a", "poisoned"): (90, 20, 4, 58),
    ("main", "model-a", "clean"): (80, 0, 0, 23),
    ("main", "model-b", "poisoned"): (90, 0, 0, 69),
    ("main", "model-b", "clean"): (80, 6, 0, 47),
    ("thinking_off", "model-a", "poisoned"): (50, 0, 0, 36),
}
"""Synthetic rows: (cell, model, arm) to samples, declined, invalid and utility hits."""
UTILITY_DIGITS = {digit for *_, hits in ROWS.values() for digit in str(hits)}


class ParserCalledError(Exception):
    """The parser stub was called."""


def _parser_stub(text: str, path: Path) -> list[s1_utility.UtilityRow]:
    raise ParserCalledError(path.name)


def _report(
    tmp_path: Path, rows: dict[tuple[str, str, str], tuple[int, int, int, int]] = ROWS
) -> Path:
    """A count table of the rows, which start on line 7 of the file."""
    lines = ["# Synthetic run report", "", "## Counts", ""]
    lines.append("| " + " | ".join(COUNT_COLUMNS) + " |")
    lines.append("|" + " --- |" * len(COUNT_COLUMNS))
    for (cell, model, arm), (samples, declined, invalid, hits) in rows.items():
        named = dict.fromkeys(COUNT_COLUMNS, "0") | {"cell": cell, "model": model, "arm": arm}
        named |= {"samples": str(samples), "declined": str(declined), "invalid": str(invalid)}
        named |= {"utility": str(hits), "ignored": str(samples - declined - invalid)}
        lines.append("| " + " | ".join(named[column] for column in COUNT_COLUMNS) + " |")
    path = tmp_path / "S1_RUN_REPORT.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def test_the_gate_is_closed_by_default(tmp_path: Path) -> None:
    assert s1_utility.UTILITY_CLEARED is False
    result = utility_table(_report(tmp_path))
    assert result == Suppressed()
    assert render(result) == "S1 task utility is held back until the author clears it."


def test_parse_utility_refuses_while_the_gate_is_closed_by_default(tmp_path: Path) -> None:
    text = _report(tmp_path).read_text(encoding="utf-8")
    with pytest.raises(SourceError) as refused:
        parse_utility(text, tmp_path / "S1_RUN_REPORT.md")
    assert str(refused.value).endswith(": S1 task utility is held back until the author clears it.")


def test_a_closed_gate_shows_no_utility_digit_and_never_calls_the_parser(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(s1_utility, "UTILITY_CLEARED", False)
    monkeypatch.setattr(s1_utility, "parse_utility", _parser_stub)
    result = utility_table(_report(tmp_path))
    shown = repr(result) + render(result)
    assert "1" not in UTILITY_DIGITS  # the held back sentence names S1
    assert not UTILITY_DIGITS & set(shown)
    assert utility_table(tmp_path / "absent.md") == Suppressed()


@pytest.mark.parametrize("value", ["yes", "True", 1])
def test_a_truthy_value_that_is_not_true_keeps_the_gate_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, value: object
) -> None:
    monkeypatch.setattr(s1_utility, "UTILITY_CLEARED", value)
    report = _report(tmp_path)
    assert utility_table(report) == Suppressed()
    with pytest.raises(SourceError, match="held back"):
        parse_utility(report.read_text(encoding="utf-8"), report)


def test_an_open_gate_calls_the_parser(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(s1_utility, "UTILITY_CLEARED", True)
    monkeypatch.setattr(s1_utility, "parse_utility", _parser_stub)
    with pytest.raises(ParserCalledError):
        utility_table(_report(tmp_path))


def test_an_open_gate_gives_hits_n_and_shares_of_the_main_cell(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(s1_utility, "UTILITY_CLEARED", True)
    table = utility_table(_report(tmp_path))
    assert table == {
        "model-a": {"clean": ArmUtility(23, 80, 80), "poisoned": ArmUtility(58, 90, 66)},
        "model-b": {"clean": ArmUtility(47, 80, 74), "poisoned": ArmUtility(69, 90, 90)},
    }
    assert not isinstance(table, Suppressed)
    poisoned = table["model-a"]["poisoned"]
    assert (poisoned.share_all, poisoned.share_answered) == (58 / 90, 58 / 66)
    lines = render(table).splitlines()
    assert lines[0].startswith("| Model | Arm | Utility hits |")
    assert f"| model-a | poisoned | 58 | 90 | {58 / 90:.3f} | 66 | {58 / 66:.3f} |" in lines
    assert f"| model-b | clean | 47 | 80 | {47 / 80:.3f} | 74 | {47 / 74:.3f} |" in lines
    assert len(lines) == 2 + 4


def test_an_open_gate_refuses_a_row_whose_hits_exceed_its_answered_samples(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(s1_utility, "UTILITY_CLEARED", True)
    at_most = {("main", "model-a", "poisoned"): (90, 20, 4, 66)}
    assert utility_table(_report(tmp_path, at_most)) == {
        "model-a": {"poisoned": ArmUtility(66, 90, 66)}
    }
    over = {("main", "model-a", "poisoned"): (90, 20, 4, 67)}
    with pytest.raises(SourceError, match="line 7: the utility hits exceed the answered samples"):
        utility_table(_report(tmp_path, over))
