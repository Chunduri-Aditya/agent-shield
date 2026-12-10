"""The numbers file of the v3 paper draft and the related work cut behind its Table 3.2."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from scripts.multimodal_injection import paper_numbers
from scripts.v2 import paper_v3_numbers as v3
from scripts.v2.check_quotes import check_quote
from scripts.v2.paper_v2_numbers import ARMS, SourceError
from scripts.v2.tr_map import PARTS, VALUES

REPO = Path(__file__).resolve().parent.parent
DRAFT = REPO / "docs" / "paper_v3" / "PAPER_V3.md"
V2_NUMBERS = REPO / "results" / "paper_v2" / "PAPER_V2.numbers.json"
LIBRARY = Path(os.environ.get("AGENT_SHIELD_LITERATURE", REPO / "docs" / "research" / "literature"))
HAIKU = "anthropic/claude-haiku-5-5"


def _values(path: Path) -> dict[str, Any]:
    values: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))["values"]
    return values


def _new_keys(values: dict[str, Any]) -> set[str]:
    return {key for key in values if not key.startswith(v3.CARRIED)}


def test_build_writes_the_committed_file_and_check_agrees(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "numbers.json"
    assert v3.write(out, v3.Sources()) == 0
    assert out.read_bytes() == v3.NUMBERS.read_bytes()
    assert v3.check(out, v3.Sources()) == 0
    assert "matches a fresh build" in capsys.readouterr().out


def test_check_lists_a_key_that_differs_is_missing_or_is_extra(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    held = json.loads(v3.NUMBERS.read_text(encoding="utf-8"))
    held["values"]["s1v.total.sent"]["text"] = "127"
    del held["values"]["rw.2603.28013.P4"]
    held["values"]["adc.planted"] = {"text": "1", "value": 1}
    numbers = tmp_path / "numbers.json"
    numbers.write_text(json.dumps(held), encoding="utf-8")
    assert v3.check(numbers, v3.Sources()) == 1
    out = capsys.readouterr().out
    assert "values s1v.total.sent: the file has" in out
    assert "values rw.2603.28013.P4: missing from the file" in out
    assert "values adc.planted: extra in the file" in out


def test_a_changed_value_in_a_record_fails_the_check(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = v3.Sources().agentdojo
    record = json.loads(source.read_text(encoding="utf-8"))
    record["views"]["checker"][HAIKU]["asr"]["intervals"]["two_way"]["high"] = 0.0809
    planted = tmp_path / source.name
    planted.write_text(json.dumps(record), encoding="utf-8")
    assert v3.check(v3.NUMBERS, replace(v3.Sources(), agentdojo=planted)) == 1
    out = capsys.readouterr().out
    assert "values adc.chk.claude-haiku-5-5.asr.two_way.pct.high: the file has" in out


def test_the_draft_uses_every_new_key_of_a_build_and_only_keys_of_it() -> None:
    values = v3.build(v3.Sources())["values"]
    used = {match["key"] for match in paper_numbers.MARKER.finditer(DRAFT.read_text("utf-8"))}
    assert sorted(_new_keys(values) - used) == []
    assert sorted(used - values.keys()) == []


def test_every_marker_of_the_draft_matches_and_a_changed_marker_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    values = paper_numbers.load_values(v3.NUMBERS)
    assert paper_numbers.check([DRAFT], values) == 0
    planted = tmp_path / DRAFT.name
    text = DRAFT.read_text(encoding="utf-8")
    marker = "<!--n:s1v.total.noans-->401<!--/n-->"
    assert marker in text
    planted.write_text(text.replace(marker, "<!--n:s1v.total.noans-->402<!--/n-->", 1), "utf-8")
    assert paper_numbers.check([planted], values) == 1
    assert "s1v.total.noans has '402', the numbers file has '401'" in capsys.readouterr().out


def test_every_carried_key_is_the_v2_entry_and_no_key_of_a_cut_family_is_carried() -> None:
    v2, values = _values(V2_NUMBERS), _values(v3.NUMBERS)
    carried = {key: entry for key, entry in v2.items() if key.startswith(v3.CARRIED)}
    assert carried and all(values[key] == entry for key, entry in carried.items())
    for family in v3.CUT:
        assert any(key.startswith(family) for key in v2), f"no key of {family} in the v2 file"
        assert not [key for key in values if key.startswith(family)]


def test_the_records_hold_no_absolute_path() -> None:
    for path in (v3.NUMBERS, v3.RELATED_WORK):
        assert "/Users" not in path.read_text(encoding="utf-8")
    sources = json.loads(v3.NUMBERS.read_text(encoding="utf-8"))["sources"]
    assert all(not Path(name).is_absolute() and ".." not in name for name in sources)


def test_a_new_key_prints_by_the_print_rule() -> None:
    shapes = re.compile(r"[0-9]\.[0-9]{4}|[0-9]{1,3}(?:,[0-9]{3})*|[0-9]+/[0-9]+|[a-z ]+")
    values = _values(v3.NUMBERS)
    for key in _new_keys(values):
        text, value = values[key]["text"], values[key]["value"]
        assert shapes.fullmatch(text) or key == "adc.meta.seed", key
        if isinstance(value, float) and "/" not in text:
            assert text == f"{value:.4f}", key


def test_a_moved_line_of_the_amendments_fails_the_build(tmp_path: Path) -> None:
    moved = tmp_path / "S1_AMENDMENTS.md"
    moved.write_text("\n" + v3.Sources().amendments.read_text(encoding="utf-8"), "utf-8")
    with pytest.raises(SourceError, match=re.escape("tr.design.relabel_days: line 12")):
        v3.build(replace(v3.Sources(), amendments=moved))


def _cut() -> dict[str, Any]:
    cut: dict[str, Any] = json.loads(v3.RELATED_WORK.read_text(encoding="utf-8"))
    return cut


def test_the_related_work_cut_has_its_shape() -> None:
    cut = _cut()
    assert cut["schema"] == v3.RELATED_WORK_SCHEMA
    assert "No second human coder" in cut["note"]
    assert "One model reader, claude-opus-5-5," in cut["note"]
    assert "A second model reader, claude-fable-5-2," in cut["note"]
    assert len(cut["papers"]) == 11
    assert [row["id"] for row in cut["not_selected"]] == ["2612.00254"]
    assert cut["not_selected"][0]["reason"]
    checked, agreed = cut["second_reader"]["cells_checked"], cut["second_reader"]["cells_agreed"]
    assert 0 < agreed <= checked
    for paper in cut["papers"].values():
        assert paper["measure"] and paper["addressee"] and paper["selection"]["quote"]
        assert list(paper["parts"]) == list(PARTS)
        for name, part in paper["parts"].items():
            assert part["code"] in VALUES and part["quote"] and part["line"] > 0
            assert ("arm" in part) == (name == "P4" and part["code"] == "yes")
            assert part.get("arm", ARMS[0]) in ARMS
    settled = cut["papers"]["2603.28013"]["parts"]["P4"]
    assert settled["code"] == "no" and settled["readers_differed"] is True
    assert {reader["code"] for reader in settled["readers"].values()} == {"yes", "no"}


def _reading() -> dict[str, Any]:
    """A reading of one paper whose readers differ on P4, the settled cell, and one paper that
    fails the selection test."""
    parts = [{"part": name, "code": "no", "quote": f"quote {name}", "line": 10} for name in PARTS]
    parts[3]["code"] = "yes"
    papers = [
        {
            "id": "2603.28013",
            "selection_meets_rule": "yes",
            "selection_quote": "an evaluation",
            "selection_line": 1,
            "measure": "stage",
            "addressee": "other",
            "p4_arm": "not acted",
            "parts": parts,
        },
        {
            "id": "2612.00254",
            "selection_meets_rule": "no",
            "selection_quote": "an audit",
            "selection_line": 2,
            "measure": "judge",
            "addressee": "other",
            "parts": parts,
        },
    ]
    cells = [
        {
            "id": paper["id"],
            "part": part["part"],
            "reader_code": part["code"],
            "my_code": part["code"],
            "verdict": "agree",
        }
        for paper in papers
        for part in parts
    ]
    cells[3] |= {
        "my_code": "no",
        "verdict": "disagree",
        "counter_quote": "a step",
        "counter_line": 7,
    }
    selection = [
        {"id": paper["id"], "meets_rule": paper["selection_meets_rule"], "reason": "why"}
        for paper in papers
    ]
    return {"papers": papers, "checks": [{"cells": cells, "selection": selection}]}


def test_the_cut_prints_the_settled_code_and_refuses_an_unsettled_dispute(tmp_path: Path) -> None:
    source = tmp_path / "reading.json"
    source.write_text(json.dumps(_reading()), encoding="utf-8")
    out = tmp_path / "cut.json"
    assert v3.write_related_work(source, out) == 0
    cut = json.loads(out.read_text(encoding="utf-8"))
    part = cut["papers"]["2603.28013"]["parts"]["P4"]
    assert (part["code"], part["quote"], part["line"]) == ("no", "a step", 7)
    assert part["readers"]["reader"] == {
        "code": "yes",
        "arm": "not acted",
        "quote": "quote P4",
        "line": 10,
    }
    assert cut["not_selected"] == [
        {"id": "2612.00254", "reason": "why", "selection": {"quote": "an audit", "line": 2}}
    ]
    assert cut["second_reader"] == {"cells_checked": 10, "cells_agreed": 9}
    assert v3.write_related_work(source, tmp_path / "again.json") == 0
    assert (tmp_path / "again.json").read_bytes() == out.read_bytes()
    unsettled = _reading()
    unsettled["checks"][0]["cells"][0] |= {"my_code": "yes", "verdict": "disagree"}
    with pytest.raises(SourceError, match="SETTLED holds no decision"):
        v3.related_work_cut(unsettled, b"", source)


@pytest.mark.skipif(not LIBRARY.is_dir(), reason="the literature library is not in this checkout")
def test_each_quote_of_the_cut_is_found_at_its_line() -> None:
    cut = _cut()
    quotes = [(row["id"], row["selection"]) for row in cut["not_selected"]]
    for pid, paper in cut["papers"].items():
        quotes.append((pid, paper["selection"]))
        for part in paper["parts"].values():
            quotes += [(pid, part), *((pid, reader) for reader in part.get("readers", {}).values())]
    misses = [
        (pid, q["line"], why)
        for pid, q in quotes
        if (why := check_quote(pid, q["line"], q["quote"], LIBRARY, REPO)) is not None
    ]
    assert len(quotes) > 60 and misses == []


def test_the_builder_runs_by_file_path(tmp_path: Path) -> None:
    env = {name: value for name, value in os.environ.items() if name != "PYTHONPATH"}
    script = REPO / "scripts" / "v2" / "paper_v3_numbers.py"
    run = subprocess.run(
        [sys.executable, str(script), "check"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert run.returncode == 0, run.stderr
    assert "matches a fresh build" in run.stdout
