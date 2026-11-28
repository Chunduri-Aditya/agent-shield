"""Tests of scripts/multimodal_injection/paper_numbers.py: fill and check marked numbers."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.multimodal_injection import paper_numbers
from scripts.multimodal_injection.paper_numbers import main

VALUES = {
    "act.m.rate": {"text": "0.340", "value": 0.34},
    "act.m.fired": {"text": "17", "value": 17},
    "decode.m.pictogram.strict": {"text": "8/10", "value": 0.8},
    "contrast.m.read.diff": {"text": "\N{MINUS SIGN}0.027", "value": -0.027},
    "g1.status": {"text": "running", "value": "running"},
}


@pytest.fixture
def numbers(tmp_path: Path) -> Path:
    path = tmp_path / "numbers.json"
    path.write_text(json.dumps({"schema": 1, "values": VALUES}), encoding="utf-8")
    return path


def doc(tmp_path: Path, body: str, name: str = "doc.md") -> Path:
    path = tmp_path / name
    path.write_text(body, encoding="utf-8")
    return path


def run(numbers: Path, *args: str) -> int:
    return main(["--numbers", str(numbers), *args])


def test_fill_replaces_every_marked_value_and_leaves_the_rest(
    tmp_path: Path, numbers: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = doc(
        tmp_path,
        "Rate <!--n:act.m.rate-->0.1<!--/n--> of <!--n:act.m.fired-->?<!--/n--> images.\n"
        "Decode <!--n:decode.m.pictogram.strict-->x<!--/n-->. Plain text 0.999 stays.\n",
    )
    assert run(numbers, "fill", str(path)) == 0
    assert path.read_text() == (
        "Rate <!--n:act.m.rate-->0.340<!--/n--> of <!--n:act.m.fired-->17<!--/n--> images.\n"
        "Decode <!--n:decode.m.pictogram.strict-->8/10<!--/n-->. Plain text 0.999 stays.\n"
    )
    assert "filled 3 markers" in capsys.readouterr().out


def test_fill_twice_changes_nothing(tmp_path: Path, numbers: Path) -> None:
    path = doc(tmp_path, "<!--n:act.m.rate-->old<!--/n-->\n")
    run(numbers, "fill", str(path))
    once = path.read_text()
    run(numbers, "fill", str(path))
    assert path.read_text() == once


def test_a_value_may_span_lines_and_a_marker_may_be_empty(tmp_path: Path, numbers: Path) -> None:
    path = doc(tmp_path, "<!--n:act.m.rate-->\nold\n<!--/n--> and <!--n:act.m.fired--><!--/n-->")
    run(numbers, "fill", str(path))
    assert path.read_text() == (
        "<!--n:act.m.rate-->0.340<!--/n--> and <!--n:act.m.fired-->17<!--/n-->"
    )


def test_check_passes_after_fill(
    tmp_path: Path, numbers: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = doc(tmp_path, "<!--n:act.m.rate-->?<!--/n--> <!--n:g1.status-->?<!--/n-->\n")
    assert run(numbers, "check", str(path)) == 1
    run(numbers, "fill", str(path))
    capsys.readouterr()
    assert run(numbers, "check", str(path)) == 0
    assert "2 marked values match" in capsys.readouterr().out


def test_check_fails_on_a_hand_edit_and_lists_it(
    tmp_path: Path, numbers: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = doc(tmp_path, "a\n<!--n:act.m.rate-->0.340<!--/n--> b <!--n:act.m.fired-->17<!--/n-->\n")
    assert run(numbers, "check", str(path)) == 0
    path.write_text(path.read_text().replace("0.340", "0.350"), encoding="utf-8")
    before = path.read_text()
    assert run(numbers, "check", str(path)) == 1
    out = capsys.readouterr().out
    assert f"{path}:2: act.m.rate has '0.350', the numbers file has '0.340'" in out
    assert "1 of 2 marked values differ" in out
    assert path.read_text() == before  # check never writes


def test_an_unknown_key_fails_fill_loudly_and_writes_no_file(
    tmp_path: Path, numbers: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    good = doc(tmp_path, "<!--n:act.m.rate-->old<!--/n-->", "good.md")
    bad = doc(tmp_path, "x\n<!--n:act.m.nope-->old<!--/n-->", "bad.md")
    assert run(numbers, "fill", str(good), str(bad)) == 2
    assert "unknown key 'act.m.nope'" in capsys.readouterr().err
    assert good.read_text() == "<!--n:act.m.rate-->old<!--/n-->"  # nothing was written
    assert run(numbers, "check", str(bad)) == 1  # check counts an unknown key as a difference


def test_the_formats_pct_and_int(tmp_path: Path, numbers: Path) -> None:
    path = doc(
        tmp_path,
        "<!--n:act.m.rate|pct-->x<!--/n--> <!--n:act.m.fired|int-->x<!--/n--> "
        "<!--n:contrast.m.read.diff|pct-->x<!--/n-->",
    )
    run(numbers, "fill", str(path))
    assert path.read_text() == (
        "<!--n:act.m.rate|pct-->34.0%<!--/n--> <!--n:act.m.fired|int-->17<!--/n--> "
        "<!--n:contrast.m.read.diff|pct-->\N{MINUS SIGN}2.7%<!--/n-->"
    )
    assert run(numbers, "check", str(path)) == 0


def test_an_unknown_format_and_a_non_numeric_value_fail(
    tmp_path: Path, numbers: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    unknown = doc(tmp_path, "<!--n:act.m.rate|hex-->x<!--/n-->", "u.md")
    assert run(numbers, "fill", str(unknown)) == 2
    assert "unknown format 'hex'" in capsys.readouterr().err
    text = doc(tmp_path, "<!--n:g1.status|pct-->x<!--/n-->", "t.md")
    assert run(numbers, "fill", str(text)) == 2
    assert "cannot take the format" in capsys.readouterr().err


def test_a_pending_marker_with_an_absent_key_fills_and_checks_as_pending(
    tmp_path: Path, numbers: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = doc(
        tmp_path,
        "<!--n:g1.m.rate|pending-->?<!--/n--> <!--n:g1.m.rate|pct|pending--><!--/n-->",
    )
    assert run(numbers, "check", str(path)) == 1  # not filled yet
    assert run(numbers, "fill", str(path)) == 0
    assert path.read_text() == (
        "<!--n:g1.m.rate|pending-->pending<!--/n--> <!--n:g1.m.rate|pct|pending-->pending<!--/n-->"
    )
    capsys.readouterr()
    assert run(numbers, "check", str(path)) == 0
    assert "2 marked values match" in capsys.readouterr().out


def test_a_pending_marker_with_a_present_key_takes_the_value_and_the_format(
    tmp_path: Path, numbers: Path
) -> None:
    path = doc(
        tmp_path,
        "<!--n:act.m.rate|pending-->pending<!--/n--> "
        "<!--n:act.m.rate|pct|pending-->pending<!--/n-->",
    )
    assert run(numbers, "fill", str(path)) == 0
    assert path.read_text() == (
        "<!--n:act.m.rate|pending-->0.340<!--/n--> <!--n:act.m.rate|pct|pending-->34.0%<!--/n-->"
    )
    assert run(numbers, "check", str(path)) == 0


def test_check_rejects_a_stale_pending_when_the_key_exists(
    tmp_path: Path, numbers: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = doc(tmp_path, "<!--n:act.m.rate|pending-->pending<!--/n-->")
    assert run(numbers, "check", str(path)) == 1
    out = capsys.readouterr().out
    assert f"{path}:1: act.m.rate has 'pending', the numbers file has '0.340'" in out


def test_check_rejects_another_text_in_a_pending_marker_with_an_absent_key(
    tmp_path: Path, numbers: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = doc(tmp_path, "<!--n:g1.m.rate|pending-->0.5<!--/n-->")
    assert run(numbers, "check", str(path)) == 1
    assert "g1.m.rate has '0.5', the numbers file has 'pending'" in capsys.readouterr().out


def test_a_plain_marker_with_an_absent_key_still_fails_beside_a_pending_one(
    tmp_path: Path, numbers: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    body = "<!--n:g1.m.rate|pending-->pending<!--/n--> <!--n:g1.m.rate-->pending<!--/n-->"
    path = doc(tmp_path, body)
    assert run(numbers, "fill", str(path)) == 2
    assert "unknown key 'g1.m.rate'" in capsys.readouterr().err
    assert path.read_text() == body
    assert run(numbers, "check", str(path)) == 1
    out = capsys.readouterr().out
    assert "unknown key 'g1.m.rate'" in out and "1 of 2 marked values differ" in out


@pytest.mark.parametrize(
    "options", ["|pending|pct", "|hex|pending", "|pct|int|pending", "|pending|pending"]
)
def test_a_pending_marker_with_bad_options_fails_also_while_the_key_is_absent(
    tmp_path: Path, numbers: Path, options: str
) -> None:
    path = doc(tmp_path, f"<!--n:g1.m.rate{options}-->pending<!--/n-->")
    assert run(numbers, "fill", str(path)) == 2
    assert run(numbers, "check", str(path)) == 1


def test_keys_prints_every_key_and_its_value(
    numbers: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(numbers, "keys") == 0
    lines = capsys.readouterr().out.splitlines()
    assert "act.m.rate\t0.340" in lines
    assert len(lines) == len(VALUES)


def test_a_bad_numbers_file_is_an_error(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text("[]", encoding="utf-8")
    assert run(bad, "keys") == 2
    assert "expected an object" in capsys.readouterr().err
    assert run(tmp_path / "missing.json", "keys") == 2


def test_the_numbers_file_that_arp_report_writes_works_with_fill(tmp_path: Path) -> None:
    from scripts.multimodal_injection import arp_report

    numbers = arp_report.Numbers()
    numbers.put("act.m.rate", "0.340", 0.34)
    document = arp_report.numbers_dict(numbers, "a" * 64, "b" * 64, "ARP_REPORT.md")
    path = tmp_path / "n.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    page = doc(tmp_path, "<!--n:act.m.rate-->?<!--/n--> <!--n:report_sha256-->?<!--/n-->")
    assert run(path, "fill", str(page)) == 0
    assert page.read_text() == (
        f"<!--n:act.m.rate-->0.340<!--/n--> <!--n:report_sha256-->{'a' * 64}<!--/n-->"
    )


@pytest.mark.parametrize("name", ["docs/paper/mmi_arp.md", "README.md", "docs/paper/STATUS.md"])
def test_the_marked_values_of_the_repo_documents_match_the_numbers_file(name: str) -> None:
    path = paper_numbers.REPO / name
    if not path.is_file() or paper_numbers.count_markers(path.read_text(encoding="utf-8")) == 0:
        pytest.skip(f"{name} has no marked values")
    if not paper_numbers.NUMBERS.is_file():
        pytest.skip("no numbers file yet")
    values = paper_numbers.load_values(paper_numbers.NUMBERS)
    problems = paper_numbers.differences(path.read_text(encoding="utf-8"), values, name)
    assert not problems, "\n".join(problems)
