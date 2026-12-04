"""Tests for scripts/v2/check_citation_record.py.

Fixture tests build a record, a published source, a research copy and a literature library in
tmp_path, so they need neither git nor the local library. The real record tests run on the
committed record; their base and source counts depend on whether this clone holds the base
commit and the local library.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from scripts.v2.check_citation_record import main

HEADER = ("| id | kind | base line | copy line | v1.1 text | corrected text | source | source line"
          " | source quote |")
SEPARATOR = "|---|---|---|---|---|---|---|---|---|"
BASE = ("\\section{Intro}\nas shown by Doe, A. and Roe, B. (2024).\nthe rate $|x| < 1$ holds\n"
        "a sentence that the copy dropped\n")
COPY = ("% erratum box\n\\section{Intro}\nas shown by Doe, A. and Roe, B. (2024).\n"
        "the rate $|x| < 1$ holds\nFoo et al. only in the copy\n")
# Six form feeds sit before line 9, as pdftotext writes them at page breaks. A reader that
# splits on them (str.splitlines) puts the line 9 quote six lines further down.
PAPER_A = "\n".join([
    "A Fixture Paper",
    "Jane Doe, Bob Roe",
    *["\x0cpage break"] * 6,
    "we measure the attack success rate on three agents and report",
    "it for every one of the ten tasks in the fixture suite",
    "end",
]) + "\n"
PAPER_B = "Another Fixture Paper\nFoo Bar\n"
# Begins in the middle of line 9 and runs on into line 10.
QUOTE_60 = "the attack success rate on three agents and report it for ev"
QUOTE_61 = QUOTE_60 + "e"


def _row(rid: str, base: int | str, copy: int | str, text: str, source: str, line: int,
         quote: str) -> str:
    return (f"| {rid} | error | {base} | {copy} | `{text}` | `fixed` | {source} | {line} |"
            f" `{quote}` |")


# C1 quotes a whole line, C2 holds a bar inside backticks and a quote that crosses a line
# break after the form feeds, and C3 is a row with no base line.
C1 = _row("C1", 2, 3, "Doe, A. and Roe, B.", "2401.00001", 2, "Jane Doe, Bob Roe")
C2 = _row("C2", 3, 4, "$|x| < 1$", "2401.00001", 9, QUOTE_60)
C3 = _row("C3", "none", 5, "Foo et al.", "2401.00002", 1, "Another Fixture Paper")
PASSING = "rows 3 | base checked 2 skipped 0 | copy checked 3 | source checked 3 skipped 0"
MISSING_REF = "f" * 40  # a commit that no clone holds


def _record(first: list[str], second: list[str], header: str = HEADER) -> str:
    # C1 sits on record line 5, C2 on line 6, C3 on line 12.
    return "\n".join(["# Fixture record", "", header, SEPARATOR, *first, "",
                      "Prose between the tables.", "", HEADER, SEPARATOR, *second]) + "\n"


def _world(tmp: Path, record: str) -> list[str]:
    """Write the fixture files and return the options that point the checker at them."""
    (tmp / "record.md").write_text(record, encoding="utf-8")
    (tmp / "base.tex").write_text(BASE, encoding="utf-8")
    (tmp / "copy.tex").write_text(COPY, encoding="utf-8")
    for paper_id, text in (("2401.00001", PAPER_A), ("2401.00002", PAPER_B)):
        (tmp / "library" / paper_id).mkdir(parents=True)
        (tmp / "library" / paper_id / "paper.txt").write_text(text, encoding="utf-8")
    return ["--record", str(tmp / "record.md"), "--base-file", str(tmp / "base.tex"),
            "--copy", str(tmp / "copy.tex"), "--library", str(tmp / "library")]


def _run(argv: list[str], capsys: pytest.CaptureFixture[str]) -> tuple[int, list[str]]:
    code = main(argv)
    return code, capsys.readouterr().out.splitlines()


def _fails(out: list[str]) -> list[str]:
    return [line for line in out if line.startswith("FAIL")]


def test_fixture_quotes_sit_on_the_limit() -> None:
    assert (len(QUOTE_60), len(QUOTE_61)) == (60, 61)


@pytest.mark.parametrize("first", [
    pytest.param([C1, C2], id="whole line and crossing quotes"),
    pytest.param([_row("C1", 2, 3, "Doe, A. and Roe, B.", "2401.00001", 2, "Bob Roe"), C2],
                 id="quote begins mid line"),
])
def test_a_correct_record_passes(tmp_path: Path, capsys: pytest.CaptureFixture[str],
                                 first: list[str]) -> None:
    code, out = _run(_world(tmp_path, _record(first, [C3])), capsys)
    assert out == [f"{PASSING} | failures 0"]
    assert code == 0


@pytest.mark.parametrize(("first", "second", "header", "rows", "failure"), [
    pytest.param([_row("C1", 3, 3, "Doe, A. and Roe, B.", "2401.00001", 2, "Jane Doe, Bob Roe"),
                  C2], [C3], HEADER, 3, "FAIL C1 base line 3: ", id="wrong base line"),
    pytest.param([C1, _row("C2", 3, 3, "$|x| < 1$", "2401.00001", 9, QUOTE_60)], [C3], HEADER,
                 3, "FAIL C2 copy line 3: ", id="wrong copy line"),
    pytest.param([_row("C1", 2, 3, "Doe, A. and Roe, B.", "2401.00001", 1, "Jane Doe, Bob Roe"),
                  C2], [C3], HEADER, 3, "FAIL C1 source line 1: ",
                 id="quote begins one line later"),
    pytest.param([C1, _row("C2", 3, 4, "$|x| < 1$", "2401.00001", 10, QUOTE_60)], [C3], HEADER,
                 3, "FAIL C2 source line 10: ", id="line holds only the quote's tail"),
    pytest.param([C1, _row("C2", 3, 4, "$|x| < 1$", "2401.00001", 9, QUOTE_61)], [C3], HEADER,
                 3, "FAIL C2 source line 9: the quote has 61 characters", id="quote over 60"),
    pytest.param([C1, C2], [C3, C1], HEADER, 4,
                 "FAIL C1 record line 13: the id repeats (first at record line 5)",
                 id="repeated id"),
    pytest.param([C1, C2.replace(" `fixed` |", "", 1)], [C3], HEADER, 2,
                 "FAIL record line 6: 8 cells, expected 9", id="wrong cell count"),
    pytest.param([_row("C1", 2, 3, " ", "2401.00001", 2, "Jane Doe, Bob Roe"), C2], [C3],
                 HEADER, 2, "FAIL record line 5: v1.1 text '` `' is empty", id="empty text"),
    pytest.param([C1, C2], [_row("C3", "none", "none", "Foo et al.", "2401.00002", 1,
                                 "Another Fixture Paper")], HEADER, 2,
                 "FAIL record line 12: base line and copy line are both none",
                 id="base and copy both none"),
    pytest.param([C1, C2], [C3], HEADER.replace("base line", "line", 1), 1,
                 "FAIL record line 3: the table header is not", id="wrong header"),
])
def test_a_wrong_record_fails(tmp_path: Path, capsys: pytest.CaptureFixture[str],
                              first: list[str], second: list[str], header: str, rows: int,
                              failure: str) -> None:
    code, out = _run(_world(tmp_path, _record(first, second, header)), capsys)
    fails = _fails(out)
    assert len(fails) == 1 and fails[0].startswith(failure), out
    assert out[-1].startswith(f"rows {rows} |") and out[-1].endswith("| failures 1"), out
    assert code == 1


def test_a_row_without_a_copy_line_gets_no_copy_check(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # The text is in base line 4 and nowhere in the copy, as when the copy dropped a sentence.
    dropped = _row("C4", 4, "none", "the copy dropped", "2401.00002", 2, "Foo Bar")
    code, out = _run(_world(tmp_path, _record([C1, C2, dropped], [C3])), capsys)
    assert out == ["rows 4 | base checked 3 skipped 0 | copy checked 3 | source checked 4"
                   " skipped 0 | failures 0"]
    assert code == 0


def test_a_missing_paper_in_a_library_fails(tmp_path: Path,
                                            capsys: pytest.CaptureFixture[str]) -> None:
    argv = _world(tmp_path, _record([C1, C2], [C3]))
    (tmp_path / "library" / "2401.00002" / "paper.txt").unlink()
    code, out = _run(argv, capsys)
    fails = _fails(out)
    assert len(fails) == 1 and fails[0].startswith("FAIL C3 source line 1: "), out
    assert fails[0].endswith("paper.txt is missing"), out
    assert out[-1] == f"{PASSING} | failures 1"
    assert code == 1


def test_a_missing_library_skips_and_strict_fails_the_skips(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    argv = [*_world(tmp_path, _record([C1, C2], [C3])), "--library", str(tmp_path / "absent")]
    skipped = "rows 3 | base checked 2 skipped 0 | copy checked 3 | source checked 0 skipped 3"
    code, out = _run(argv, capsys)
    assert (code, out) == (0, [f"{skipped} | failures 0"])
    code, out = _run([*argv, "--strict"], capsys)
    assert [line.split(":")[0] for line in _fails(out)] == [
        "FAIL C1 source line 2", "FAIL C2 source line 9", "FAIL C3 source line 1"]
    assert all("skipped" in line for line in _fails(out)), out
    assert out[-1] == f"{skipped} | failures 3"
    assert code == 1


def test_a_missing_base_commit_skips_and_strict_fails_the_skips(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    world = _world(tmp_path, _record([C1, C2], [C3]))
    at = world.index("--base-file")
    argv = [*world[:at], *world[at + 2:], "--base-ref", MISSING_REF]
    skipped = "rows 3 | base checked 0 skipped 2 | copy checked 3 | source checked 3 skipped 0"
    code, out = _run(argv, capsys)
    assert (code, out) == (0, [f"{skipped} | failures 0"])
    code, out = _run([*argv, "--strict"], capsys)
    assert _fails(out) == [
        "FAIL C1 base line 2: skipped, the base commit is not in this clone",
        "FAIL C2 base line 3: skipped, the base commit is not in this clone"], out
    assert out[-1] == f"{skipped} | failures 2"
    assert code == 1


def test_the_quote_limit_holds_without_a_library(tmp_path: Path,
                                                 capsys: pytest.CaptureFixture[str]) -> None:
    long_quote = _row("C2", 3, 4, "$|x| < 1$", "2401.00001", 9, QUOTE_61)
    argv = [*_world(tmp_path, _record([C1, long_quote], [C3])),
            "--library", str(tmp_path / "absent")]
    code, out = _run(argv, capsys)
    assert _fails(out) == ["FAIL C2 source line 9: the quote has 61 characters, the limit is 60"]
    assert code == 1


def test_a_record_with_no_row_fails(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, out = _run(_world(tmp_path, "# Fixture record\n\nNo table here.\n"), capsys)
    assert out == ["FAIL record: no row parses", "rows 0 | base checked 0 skipped 0 | copy"
                   " checked 0 | source checked 0 skipped 0 | failures 1"]
    assert code == 1


def _have_base_commit(repo_root: Path) -> bool:
    return subprocess.run(["git", "cat-file", "-e", "0fa6e62"], cwd=repo_root,
                          capture_output=True, timeout=30, check=False).returncode == 0


def test_the_real_record_passes(repo_root: Path) -> None:
    base = "base checked 18 skipped 0" if _have_base_commit(repo_root) else (
        "base checked 0 skipped 18")
    source = ("source checked 21 skipped 0"
              if (repo_root / "docs" / "research" / "literature").is_dir()
              else "source checked 0 skipped 21")
    proc = subprocess.run([sys.executable, "-m", "scripts.v2.check_citation_record"],
                          cwd=repo_root, capture_output=True, text=True, timeout=120,
                          check=False)
    assert proc.stdout.splitlines() == [
        f"rows 21 | {base} | copy checked 19 | {source} | failures 0"], proc.stdout + proc.stderr
    assert proc.returncode == 0


def test_a_planted_wrong_line_in_the_real_record_fails(
        repo_root: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    text = (repo_root / "docs" / "paper_v2" / "V1_2_CITATION_CORRECTIONS.md").read_text(
        encoding="utf-8")
    planted = text.replace("| C1 | error | 980 | 1085 |", "| C1 | error | 980 | 1086 |", 1)
    assert planted != text
    (tmp_path / "record.md").write_text(planted, encoding="utf-8")
    code, out = _run(["--record", str(tmp_path / "record.md")], capsys)
    fails = _fails(out)
    assert len(fails) == 1 and fails[0].startswith("FAIL C1 copy line 1086: "), out
    assert code == 1


def test_a_base_commit_missing_from_the_clone_skips_the_base_checks(
        capsys: pytest.CaptureFixture[str]) -> None:
    code, out = _run(["--base-ref", MISSING_REF], capsys)
    assert "| base checked 0 skipped 18 |" in out[-1], out
    assert code == 0


def test_git_runs_without_the_callers_git_variables(
        repo_root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str]) -> None:
    if not _have_base_commit(repo_root):
        pytest.skip("the base commit is not in this clone")
    # A GIT_DIR that reached git would point it at an empty folder, and every base check
    # would skip.
    monkeypatch.setenv("GIT_DIR", str(tmp_path))
    code, out = _run([], capsys)
    assert "| base checked 18 skipped 0 |" in out[-1], out
    assert code == 0


def test_a_base_ref_that_reads_as_a_git_option_is_refused() -> None:
    with pytest.raises(SystemExit) as stop:
        main(["--base-ref=--output=x"])
    assert stop.value.code == 2
