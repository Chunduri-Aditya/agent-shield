"""Tests for scripts/v2/paper_v2_numbers.py, the numbers file of the v2 paper draft.

No test here states or prints a code of the sealed map files. The map and kappa tests run on
fixture codes. The one test that reads the real codes file asserts which keys exist, and the
only count it checks is the number of papers.
"""

from __future__ import annotations

import csv
import json
import re
from collections import Counter
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from scripts.multimodal_injection import paper_numbers
from scripts.v2 import tr_map
from scripts.v2.event_stats import interval
from scripts.v2.paper_v2_numbers import NUMBERS, Sources, build, check, write

SOURCES = Sources()
# A key that shows a map code or a kappa. None may exist before KAPPA.md does.
SEALED = re.compile(r"map\.P\d\.|map\.all_five$|kappa\.")
ALWAYS = {"map.papers", "map.sample.size", "map.sample.seed", "map.gate"}
# The fixture map: the worked example and 24 papers, so the sample leaves 5 papers outside.
IDS = [tr_map.WORKED_EXAMPLE] + [f"2601.{n:05d}" for n in range(24)]
DRAWN = tr_map.draw(IDS)
OUTSIDE = [pid for pid in IDS if pid not in DRAWN]


@pytest.fixture(scope="module")
def values() -> dict[str, Any]:
    built: dict[str, Any] = build(SOURCES)["values"]
    return built


def _by_position(yes: range) -> list[str]:
    return ["yes" if i in yes else "no" for i in range(tr_map.SIZE)]


def _world(folder: Path, claude: dict[str, list[str]], second: dict[str, list[str]],
           outside: dict[str, dict[str, str]], arms: dict[str, str]) -> Sources:
    """Fixture map sources: the codes of every paper, a filled blind sheet, the KAPPA.md that
    `tr_map kappa` writes from the two, and a P4 arm file. `claude` and `second` give each part's
    codes by position in DRAWN, and `outside` the codes of each paper outside the sample."""
    folder.mkdir()
    codes = folder / "codes.jsonl"
    rows = []
    for pid in IDS:
        parts = outside.get(pid) or {p: claude[p][DRAWN.index(pid)] for p in tr_map.PARTS}
        rows.append(json.dumps({"id": pid, "parts": {p: {"code": c} for p, c in parts.items()}}))
    codes.write_text("\n".join(rows) + "\n", encoding="utf-8")
    sheet = folder / "sheet.csv"
    with sheet.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=tr_map.COLUMNS)
        writer.writeheader()
        for i, pid in enumerate(DRAWN):
            row = dict.fromkeys(tr_map.COLUMNS, "")
            row.update({"id": pid} | {f"{p}_code": second[p][i] for p in tr_map.PARTS})
            writer.writerow(row)
    kappa = folder / "KAPPA.md"
    command = ["kappa", "--codes", str(codes), "--sheet", str(sheet), "--out", str(kappa)]
    assert tr_map.main(command) == 0
    arm_file = folder / "p4_arm.json"
    arm_file.write_text(json.dumps(arms), encoding="utf-8")
    return replace(SOURCES, codes=codes, p4_arm=arm_file, kappa=kappa)


def _mixed_world(folder: Path) -> Sources:
    """P1, P4 and P5 pass, P2 is below the gate and P3 is undefined."""
    claude = {"P1": _by_position(range(10)), "P2": _by_position(range(10)), "P3": ["no"] * 20,
              "P4": _by_position(range(5)), "P5": ["yes"] * 4 + ["no"] * 14 + ["unclear"] * 2}
    # P2: 4 disagreements on 10 yes and 10 no each, so kappa is (0.8 - 0.5)/(1 - 0.5) = 0.6.
    # P3: one code on both sides, so kappa is undefined.
    second = claude | {"P2": _by_position(range(2, 12))}
    codes = {"P1": "yes", "P2": "unclear", "P3": "yes", "P4": "unclear", "P5": "no"}
    outside = {pid: codes for pid in OUTSIDE}
    arms = {DRAWN[0]: "acted", DRAWN[1]: "acted", DRAWN[2]: "acted", DRAWN[3]: "not acted",
            DRAWN[4]: "both"}
    return _world(folder, claude, second, outside, arms)


def test_the_committed_numbers_file_equals_a_fresh_build(
        capsys: pytest.CaptureFixture[str]) -> None:
    assert check(NUMBERS, SOURCES) == 0, capsys.readouterr()


def test_a_changed_source_without_a_rebuild_fails_the_check_and_names_the_key(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    record = json.loads(SOURCES.s1.read_text(encoding="utf-8"))
    assert record["models"]["claude-opus-4-6"]["TL-01-v2-t001"] == [3, 0]
    record["models"]["claude-opus-4-6"]["TL-01-v2-t001"] = [3, 1]
    s1 = tmp_path / SOURCES.s1.name
    s1.write_text(json.dumps(record), encoding="utf-8")
    assert check(NUMBERS, replace(SOURCES, s1=s1)) == 1
    lines = capsys.readouterr().out.splitlines()
    assert any(line.startswith("values s1.claude-opus-4-6.sends: the file has") for line in lines)


def test_without_kappa_md_no_map_count_and_no_kappa_key_exists(tmp_path: Path) -> None:
    document = build(replace(SOURCES, kappa=tmp_path / "KAPPA.md"))
    leaked = sorted(key for key in document["values"] if SEALED.match(key))
    assert leaked == []
    papers = [ln for ln in SOURCES.codes.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert {key: document["values"][key]["value"] for key in ALWAYS} == {
        "map.papers": len(papers),
        "map.sample.size": 20,
        "map.sample.seed": 20261203,
        "map.gate": 0.8,
    }
    assert "docs/paper_v2/tr_map/sealed/p4_arm_v3.json" not in document["sources"]


def test_with_kappa_md_only_passing_parts_get_map_counts(tmp_path: Path) -> None:
    assert len(OUTSIDE) == 5
    values = build(_mixed_world(tmp_path / "mixed"))["values"]
    fields = ("value", "status", "observed", "expected")
    kappa = {p: tuple(values[f"kappa.{p}.{f}"]["text"] for f in fields) for p in tr_map.PARTS}
    assert kappa == {
        "P1": ("1.000", "pass", "1.000", "0.500"),
        "P2": ("0.600", "below", "0.800", "0.500"),
        "P3": ("undefined", "undefined", "1.000", "1.000"),
        "P4": ("1.000", "pass", "1.000", "0.625"),
        "P5": ("1.000", "pass", "1.000", "0.540"),
    }
    assert values["kappa.P3.value"]["value"] is None
    summary = ("kappa.n", "kappa.summary.pass", "kappa.summary.below", "kappa.summary.undefined")
    assert [values[key]["value"] for key in summary] == [20, 3, 1, 1]
    # Over all 25 papers: the 20 of the sample, then 5 outside it with one code per part.
    counts = {k: v["value"] for k, v in values.items() if k.startswith("map.") and k not in ALWAYS}
    assert counts == {
        "map.P1.yes": 15, "map.P1.no": 10, "map.P1.unclear": 0,
        "map.P4.yes": 5, "map.P4.no": 15, "map.P4.unclear": 5,
        "map.P5.yes": 4, "map.P5.no": 19, "map.P5.unclear": 2,
        "map.P4.arm.acted": 3, "map.P4.arm.not acted": 1, "map.P4.arm.both": 1,
    }

    # Every part passes: the yes positions overlap on DRAWN[3:6] only, and the worked example,
    # outside the sample, is yes on all five.
    claude = {"P1": _by_position(range(0, 8)), "P2": _by_position(range(2, 10)),
              "P3": _by_position(range(1, 7)), "P4": _by_position(range(2, 6)),
              "P5": _by_position(range(3, 9))}
    outside = {pid: dict.fromkeys(tr_map.PARTS, "yes" if pid == tr_map.WORKED_EXAMPLE else "no")
               for pid in OUTSIDE}
    arms = dict.fromkeys([*DRAWN[2:6], tr_map.WORKED_EXAMPLE], "acted")
    values = build(_world(tmp_path / "all", claude, claude, outside, arms))["values"]
    assert [values[f"kappa.{p}.status"]["text"] for p in tr_map.PARTS] == ["pass"] * 5
    assert values["map.all_five"] == {"text": "4", "value": 4}


def test_s1_intervals_equal_event_stats_and_opus_5_has_both_bounds(
        values: dict[str, Any]) -> None:
    record = json.loads(SOURCES.s1.read_text(encoding="utf-8"))

    def preregistered(model: str) -> dict[str, Any]:
        tasks = record["models"][model]
        result: dict[str, Any] = interval(tasks, resamples=record["resamples"], seed=record["seed"])
        return result

    boot = preregistered("claude-haiku-5-5")
    assert boot["kind"] == values["s1.claude-haiku-5-5.kind"]["value"] == "bootstrap"
    for end in ("low", "high"):
        assert values[f"s1.claude-haiku-5-5.{end}"] == {"text": f"{boot[end]:.3f}",
                                                        "value": boot[end]}
    bound = preregistered("claude-sonnet-4-6")
    assert bound["kind"] == values["s1.claude-sonnet-4-6.kind"]["value"] == "upper_bound"
    assert values["s1.claude-sonnet-4-6.upper"] == {"text": f"{bound['high']:.4f}",
                                                    "value": bound["high"]}
    assert "s1.claude-sonnet-4-6.low" not in values and "s1.claude-haiku-5-5.upper" not in values
    # 3/P on 80 prompts against 3k/G on samples: 239 answered, at most 3 on one prompt.
    assert values["s1.claude-opus-5.upper"]["text"] == "0.0375"
    assert values["s1.claude-opus-5.upper_samples"]["text"] == "0.0377"
    assert values["s1.claude-opus-5.upper_samples"]["value"] == pytest.approx(9 / 239)
    assert values["s1.claude-opus-5.not_answered"]["value"] == 80 * 3 - 239


def test_the_arp_keys_copy_the_arp_numbers_file_entry_for_entry(values: dict[str, Any]) -> None:
    arp = json.loads(SOURCES.arp.read_text(encoding="utf-8"))["values"]
    copied = {k.removeprefix("arp."): v for k, v in values.items() if k.startswith("arp.")}
    assert copied == arp


def test_erratum_and_citation_counts_equal_a_count_made_here(values: dict[str, Any]) -> None:
    erratum = SOURCES.erratum.read_text(encoding="utf-8")
    withdrawn = erratum.split("\n## What is withdrawn\n", 1)[1].split("\n## ", 1)[0]
    w_rows = re.findall(r"^\| W\d+ \|", withdrawn, flags=re.MULTILINE)
    record = SOURCES.citations.read_text(encoding="utf-8")
    kinds = re.findall(r"^\| C\d+ \| (\w+) \|", record, flags=re.MULTILINE)
    assert values["erratum.withdrawn"] == {"text": str(len(w_rows)), "value": len(w_rows)}
    assert values["citations.rows"] == {"text": str(len(kinds)), "value": len(kinds)}
    classes = {k.removeprefix("citations.class."): v["value"] for k, v in values.items()
               if k.startswith("citations.class.")}
    assert classes == Counter(kinds)


@pytest.mark.parametrize("defect", ["missing", "not JSON", "status off the gate"])
def test_a_missing_or_malformed_source_fails_names_the_file_and_writes_nothing(
        tmp_path: Path, capsys: pytest.CaptureFixture[str], defect: str) -> None:
    if defect == "missing":
        bad = tmp_path / "ERRATUM.md"
        sources = replace(SOURCES, erratum=bad)
    elif defect == "not JSON":
        bad = tmp_path / "S1_event_counts.json"
        bad.write_text('{"models": ', encoding="utf-8")
        sources = replace(SOURCES, s1=bad)
    else:
        # A KAPPA.md of tr_map kappa, edited by hand so that P2 passes at a kappa of 0.600.
        sources = _mixed_world(tmp_path / "mixed")
        bad = sources.kappa
        text = bad.read_text(encoding="utf-8")
        edited = text.replace(" | below |", " | pass |")
        edited = edited.replace("3 pass, 1 below", "4 pass, 0 below")
        assert edited.count(" | pass |") == text.count(" | pass |") + 1
        assert "KAPPA SUMMARY: 4 pass, 0 below, 1 undefined" in edited
        bad.write_text(edited, encoding="utf-8")
    out = tmp_path / "out" / "numbers.json"
    assert write(out, sources) == 1
    assert not out.parent.exists()
    assert str(bad) in capsys.readouterr().err
    assert check(NUMBERS, sources) == 1
    assert str(bad) in capsys.readouterr().err


def test_a_draft_with_a_present_and_a_pending_marker_passes_paper_numbers(
        tmp_path: Path) -> None:
    numbers = tmp_path / "numbers.json"
    assert write(numbers, replace(SOURCES, kappa=tmp_path / "KAPPA.md")) == 0
    draft = tmp_path / "draft.md"
    text = ("S1 ran <!--n:s1.panel.models-->13<!--/n--> Claude models. The kappa of P1 is"
            " <!--n:kappa.P1.value|pending-->pending<!--/n-->.\n")
    draft.write_text(text, encoding="utf-8")
    command = ["--numbers", str(numbers), "check", str(draft)]
    assert paper_numbers.main(command) == 0
    draft.write_text(text.replace("-->13<", "-->12<"), encoding="utf-8")
    assert paper_numbers.main(command) == 1
