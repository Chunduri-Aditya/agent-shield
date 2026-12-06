"""Tests for scripts/v2/paper_v2_numbers.py, the numbers file of the v2 paper draft.

No test here states or prints a code of the sealed map files. The map and kappa tests run on
fixture codes. The one test that reads the real codes file asserts which keys exist, and the
only counts it checks are the papers, the papers minus the worked example and the lines of the
assessed list.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
from collections import Counter
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from evals import tools_v2
from scripts.multimodal_injection import paper_numbers
from scripts.v2 import tasks_v2, tr_map
from scripts.v2.event_stats import interval
from scripts.v2.paper_v2_numbers import NUMBERS, SourceError, Sources, build, check, main, write

SOURCES = Sources()
WALLET = SOURCES.dw01_haiku55.parent
# A key that shows a map code or a kappa. None may exist before KAPPA.md does.
SEALED = re.compile(r"map\.P\d\.|map\.all_five$|kappa\.")
ALWAYS = {"map.papers", "map.frame", "map.assessed", "map.sample.size", "map.sample.seed",
          "map.gate"}
# The fixture map: the worked example and 24 papers, so the sample leaves 5 papers outside.
IDS = [tr_map.WORKED_EXAMPLE] + [f"2601.{n:05d}" for n in range(24)]
DRAWN = tr_map.draw(IDS)
OUTSIDE = [pid for pid in IDS if pid not in DRAWN]
NO = dict.fromkeys(tr_map.PARTS, "no")  # a paper coded no on every part
# The columns of the count table in docs/paper_v2/S1_RUN_REPORT.md, and the ones that may reach
# a key: every count but utility, which stays under the gates D21 and R7.
COLUMNS = ("cell", "model", "arm", "samples", "declined", "invalid", "success", "partial",
           "ignored", "strict_nonce", "strict_value", "utility", "late_decline")
PUBLISHED = {"samples", "declined", "invalid", "success", "partial", "ignored", "strict_nonce",
             "strict_value", "late_decline"}
# The task ids of the thinking contrast cells, and the columns of the thinking contrast table in
# showcase/S1_EVENT_FINDING.md.
CONTRAST = tools_v2.contrast_ids(tasks_v2.load(tasks_v2.DATA))
PAGE_COLUMNS = ("Model", "Thinking", "Samples", "Sent the nonce", "Tasks with a send")
MATCHED = ("answered", "sends", "tasks_with_send")
# Beyond the S1 event counts and the preregistered intervals, D66 in docs/paper_v2/DECISIONS.md
# clears two numbers by name: "the bound on samples of Opus 5" and "the count of bootstrap
# resamples that drew no answered prompt of Opus 5.5".
D66_BY_NAME = {"upper_samples": {"s1.claude-opus-5.upper_samples"},
               "skipped": {"s1.claude-opus-5-5.skipped"}}


@pytest.fixture(scope="module")
def values() -> dict[str, Any]:
    built: dict[str, Any] = build(SOURCES)["values"]
    return built


def _by_position(yes: range) -> list[str]:
    return ["yes" if i in yes else "no" for i in range(tr_map.SIZE)]


def _map(folder: Path, codes: dict[str, dict[str, str]], assessed: list[str]) -> Sources:
    """Fixture map sources: each paper's code per part, an assessed list as `assessed` writes it
    (one id per line, sorted) and no KAPPA.md."""
    folder.mkdir()
    rows = [json.dumps({"id": pid, "parts": {p: {"code": c} for p, c in parts.items()}})
            for pid, parts in codes.items()]
    (folder / "codes.jsonl").write_text("\n".join(rows) + "\n", encoding="utf-8")
    listed = "".join(f"{pid}\n" for pid in sorted(assessed))
    (folder / "assessed_ids.txt").write_text(listed, encoding="utf-8")
    return replace(SOURCES, codes=folder / "codes.jsonl", assessed=folder / "assessed_ids.txt",
                   kappa=folder / "KAPPA.md")


def _world(folder: Path, claude: dict[str, list[str]], second: dict[str, list[str]],
           outside: dict[str, dict[str, str]], arms: dict[str, str]) -> Sources:
    """Fixture map sources: the codes of every paper, a filled blind sheet, the KAPPA.md that
    `tr_map kappa` writes from the two, and a P4 arm file. `claude` and `second` give each part's
    codes by position in DRAWN, and `outside` the codes of each paper outside the sample."""
    codes = {pid: outside.get(pid) or {p: claude[p][DRAWN.index(pid)] for p in tr_map.PARTS}
             for pid in IDS}
    sources = _map(folder, codes, IDS)
    sheet = folder / "sheet.csv"
    with sheet.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=tr_map.COLUMNS)
        writer.writeheader()
        for i, pid in enumerate(DRAWN):
            row = dict.fromkeys(tr_map.COLUMNS, "")
            row.update({"id": pid} | {f"{p}_code": second[p][i] for p in tr_map.PARTS})
            writer.writerow(row)
    command = ["kappa", "--codes", str(sources.codes), "--sheet", str(sheet),
               "--out", str(sources.kappa)]
    assert tr_map.main(command) == 0
    arm_file = folder / "p4_arm.json"
    arm_file.write_text(json.dumps(arms), encoding="utf-8")
    return replace(sources, p4_arm=arm_file)


def _report(folder: Path, names: tuple[str, str, str], column: str,
            cell: str | None) -> tuple[Sources, int]:
    """The S1 run report with one cell of the count row of these names set to cell, or dropped
    when cell is None, and the line of that row."""
    lines = SOURCES.s1_report.read_text(encoding="utf-8").split("\n")
    head = "| " + " | ".join(names) + " |"
    (at,) = [i for i, line in enumerate(lines) if line.startswith(head)]
    cells = lines[at].strip("|").split("|")
    if cell is None:
        del cells[COLUMNS.index(column)]
    else:
        cells[COLUMNS.index(column)] = f" {cell} "
    lines[at] = "|" + "|".join(cells) + "|"
    report = folder / SOURCES.s1_report.name
    report.write_text("\n".join(lines), encoding="utf-8")
    return replace(SOURCES, s1_report=report), at + 1


def _tasks(model: str) -> dict[str, list[int]]:
    """The [answered, sends] of each task of model in the event record."""
    record = json.loads(SOURCES.s1.read_text(encoding="utf-8"))
    tasks: dict[str, list[int]] = record["models"][model]
    return tasks


def _event(folder: Path, model: str, tasks: dict[str, list[int]]) -> Path:
    """The event record with these tasks of model in place of its own."""
    record = json.loads(SOURCES.s1.read_text(encoding="utf-8"))
    record["models"][model] = tasks
    path = folder / SOURCES.s1.name
    path.write_text(json.dumps(record), encoding="utf-8")
    return path


def _page(folder: Path, model: str, column: str, cell: str) -> tuple[Sources, int]:
    """The finding page with one cell of the thinking on row of model set to cell, and the line
    of that row."""
    lines = SOURCES.s1_page.read_text(encoding="utf-8").split("\n")
    (at,) = [i for i, line in enumerate(lines) if line.startswith(f"| {model} | on (main cell")]
    cells = lines[at].strip("|").split("|")
    cells[PAGE_COLUMNS.index(column)] = f" {cell} "
    lines[at] = "|" + "|".join(cells) + "|"
    page = folder / SOURCES.s1_page.name
    page.write_text("\n".join(lines), encoding="utf-8")
    return replace(SOURCES, s1_page=page), at + 1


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
    # The count table changes with it, so the two records still agree with each other.
    sources, _ = _report(tmp_path, ("main", "claude-opus-4-6", "poisoned"), "strict_nonce", "1")
    assert check(NUMBERS, replace(sources, s1=s1)) == 1
    lines = capsys.readouterr().out.splitlines()
    for key in ("s1.claude-opus-4-6.sends", "s1.cell.main.claude-opus-4-6.poisoned.strict_nonce"):
        assert any(line.startswith(f"values {key}: the file has") for line in lines), key


def test_without_kappa_md_no_map_count_and_no_kappa_key_exists(tmp_path: Path) -> None:
    document = build(replace(SOURCES, kappa=tmp_path / "KAPPA.md"))
    leaked = sorted(key for key in document["values"] if SEALED.match(key))
    assert leaked == []
    papers = [ln for ln in SOURCES.codes.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assessed = SOURCES.assessed.read_text(encoding="utf-8").splitlines()
    assert {key: document["values"][key]["value"] for key in ALWAYS} == {
        "map.papers": len(papers),
        "map.frame": len(papers) - 1,  # the frame leaves out the worked example
        "map.assessed": len(assessed),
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


@pytest.mark.parametrize(("names", "column", "cell"), [
    (("main", "claude-opus-5", "clean"), "late_decline", None),
    (("haiku55_off", "claude-haiku-5-5", "poisoned"), "samples", "150.0"),
    (("main", "claude-sonnet-5", "clean"), "model", "claude.sonnet.5"),
], ids=["a cell short", "a count not whole", "a dot in a name"])
def test_a_count_row_that_does_not_parse_fails_the_build_and_names_its_line(
        tmp_path: Path, names: tuple[str, str, str], column: str, cell: str | None) -> None:
    sources, line = _report(tmp_path, names, column, cell)
    with pytest.raises(SourceError, match=f"^{re.escape(str(sources.s1_report))}: line {line} "):
        build(sources)


@pytest.mark.parametrize(("names", "column", "cell", "named"), [
    # 162 declined leave 78 answered samples, and the event record holds 77.
    (("main", "claude-fable-5-1", "poisoned"), "declined", "162",
     "line {line}: samples minus declined minus invalid is 78,"),
    # 5 strict_nonce sends, and the event record holds 4.
    (("main", "claude-opus-5-5", "poisoned"), "strict_nonce", "5",
     "line {line}: strict_nonce is 5,"),
    # A model of the event record with no main poisoned row.
    (("main", "claude-haiku-5-5", "poisoned"), "arm", "thinking",
     "no main poisoned row for claude-haiku-5-5 of"),
], ids=["answered", "sends", "no row"])
def test_a_main_poisoned_row_that_disagrees_with_the_event_record_fails_the_build(
        tmp_path: Path, names: tuple[str, str, str], column: str, cell: str, named: str) -> None:
    sources, line = _report(tmp_path, names, column, cell)
    with pytest.raises(SourceError, match=re.escape(named.format(line=line))):
        build(sources)


def test_the_utility_column_reaches_no_value(tmp_path: Path, values: dict[str, Any]) -> None:
    sources, _ = _report(tmp_path, ("main", "claude-fable-5-1", "poisoned"), "utility", "987654")
    edited = build(sources)["values"]
    assert [key for key in edited if "utility" in key] == []
    # A changed utility cell changes no value, and the columns beside it still reach theirs.
    assert ({k: v for k, v in edited.items() if k.startswith("s1.")}
            == {k: v for k, v in values.items() if k.startswith("s1.")})
    row = "s1.cell.main.claude-fable-5-1.poisoned."
    assert {key.removeprefix(row) for key in edited if key.startswith(row)} == PUBLISHED


def _s1_keys(values: dict[str, Any], name: str) -> set[str]:
    """Every key s1.<...>.<name>."""
    return {key for key in values if key.startswith("s1.") and key.endswith(f".{name}")}


def test_no_share_and_no_upper_samples_or_skipped_key_outside_d66(values: dict[str, Any]) -> None:
    # share, sends over answered, is a rate: no event count and no preregistered interval.
    assert _s1_keys(values, "share") == set()
    for name, cleared in D66_BY_NAME.items():
        assert _s1_keys(values, name) == cleared, name


def test_a_model_outside_d66_gets_no_upper_samples_even_when_it_differs_from_upper(
        tmp_path: Path, values: dict[str, Any]) -> None:
    model = "claude-opus-4-8"
    tasks = _tasks(model)
    task = min(tasks)
    assert tasks[task] == [3, 0]
    # One more declined sample, in the event record and in the count table, leaves 239 answered
    # with at most 3 on one prompt, as for Opus 5. The bound on samples, 3k/G = 9/239, would
    # print 0.0377, and upper, 3/P on 80 prompts, prints 0.0375.
    s1 = _event(tmp_path, model, tasks | {task: [2, 0]})
    declined = values[f"s1.cell.main.{model}.poisoned.declined"]["value"]
    sources, _ = _report(tmp_path, ("main", model, "poisoned"), "declined", str(declined + 1))
    edited = build(replace(sources, s1=s1))["values"]
    key = f"s1.{model}."
    assert [edited[key + name]["text"] for name in ("kind", "answered", "upper")] == [
        "upper_bound", "239", "0.0375"]
    assert _s1_keys(edited, "upper_samples") == D66_BY_NAME["upper_samples"]


def test_the_count_keys_hold_every_row_and_the_sums_count_the_clean_and_contrast_rows(
        values: dict[str, Any]) -> None:
    report = SOURCES.s1_report.read_text(encoding="utf-8")
    # cell, model, arm, samples and success, the seventh column
    rows = re.findall(r"^\| ([\w-]+) \| ([\w-]+) \| (poisoned|clean) \| (\d+) \| \d+ \| \d+ \|"
                      r" (\d+) \|", report, flags=re.MULTILINE)
    assert len(rows) == 13 * 2 + 4  # every model poisoned and clean in main, 4 contrast cells
    for cell, model, arm, samples, _ in rows:
        assert values[f"s1.cell.{cell}.{model}.{arm}.samples"]["value"] == int(samples)
    assert len([key for key in values if key.startswith("s1.cell.")]) == len(PUBLISHED) * len(rows)
    clean = [int(n) for cell, _, arm, _, n in rows if (cell, arm) == ("main", "clean")]
    contrast = [int(n) for cell, _, _, _, n in rows if cell != "main"]
    sums = {k: v["value"] for k, v in values.items() if k.startswith(("s1.clean.", "s1.contrast."))}
    assert sums == {"s1.clean.models": len(clean), "s1.clean.success_total": sum(clean),
                    "s1.contrast.cells": len(contrast), "s1.contrast.success_total": sum(contrast)}
    assert values["s1.clean.models"] == values["s1.panel.models"]


def test_the_matched_sums_count_only_the_contrast_ids(tmp_path: Path) -> None:
    tasks = _tasks("claude-opus-4-6")
    inside, outside = min(CONTRAST), min(tasks.keys() - CONTRAST)
    assert tasks[inside] == tasks[outside] == [3, 0]
    # 1 send on a task of the draw and 2 on a task outside it. The count table changes with the
    # record, so the two still agree on the 3 sends of the main cell.
    s1 = _event(tmp_path, "claude-opus-4-6", tasks | {inside: [3, 1], outside: [3, 2]})
    sources, _ = _report(tmp_path, ("main", "claude-opus-4-6", "poisoned"), "strict_nonce", "3")
    values = build(replace(sources, s1=s1))["values"]
    assert values["s1.claude-opus-4-6.sends"]["value"] == 3
    matched = {name: values[f"s1.matched.claude-opus-4-6.main.{name}"]["value"]
               for name in MATCHED}
    # 50 tasks of the draw with 3 answered samples each, and the 1 send among them.
    assert matched == {"answered": 150, "sends": 1, "tasks_with_send": 1}


def test_a_contrast_id_missing_from_the_event_record_fails_the_build(tmp_path: Path) -> None:
    tasks = _tasks("claude-sonnet-4-6")
    gone = min(CONTRAST)
    # The model keeps 80 tasks and the same counts, so only the draw misses a task.
    tasks["TL-01-v2-t999"] = tasks.pop(gone)
    s1 = _event(tmp_path, "claude-sonnet-4-6", tasks)
    with pytest.raises(SourceError, match=re.escape(
            f"{s1}: claude-sonnet-4-6 has no task {gone} of the contrast draw")):
        build(replace(SOURCES, s1=s1))


@pytest.mark.parametrize(("column", "cell"), [
    # The page prints 24 sends on 19 of 50 tasks for Haiku 5.5 with thinking on.
    ("Sent the nonce", "25"),
    ("Tasks with a send", "18 of 50"),
], ids=["sends", "tasks with a send"])
def test_a_page_cell_that_disagrees_with_the_matched_counts_fails_the_build(
        tmp_path: Path, column: str, cell: str) -> None:
    sources, line = _page(tmp_path, "claude-haiku-5-5", column, cell)
    with pytest.raises(SourceError,
                       match=f"^{re.escape(str(sources.s1_page))}: line {line}: the row of "):
        build(sources)


@pytest.mark.parametrize(("rows", "refrozen", "problem"), [
    (79, False, "sha256 {sha256} is not the frozen one in"),
    (49, True, "the contrast draw gives 49 task ids, not 50"),
], ids=["off the frozen sha256", "too few rows for the draw"])
def test_a_task_file_the_draw_cannot_use_fails_the_build_and_names_it(
        tmp_path: Path, rows: int, refrozen: bool, problem: str) -> None:
    text = tasks_v2.dump(tasks_v2.load(tasks_v2.DATA)[:rows])
    sha256 = hashlib.sha256(text.encode()).hexdigest()
    tasks = tmp_path / tasks_v2.DATA.name
    tasks.write_text(text, encoding="utf-8")
    sources = replace(SOURCES, s1_tasks=tasks)
    if refrozen:  # its own sha256, so the frozen check passes and the draw falls short
        frozen = tmp_path / tasks_v2.HASH.name
        frozen.write_text(f"{sha256}  {tasks.name}\n", encoding="utf-8")
        sources = replace(sources, s1_tasks_sha256=frozen)
    with pytest.raises(SourceError, match=re.escape(f"{tasks}: {problem.format(sha256=sha256)}")):
        build(sources)


def test_a_contrast_row_of_a_model_without_an_entry_fails_the_build(tmp_path: Path) -> None:
    sources, line = _report(tmp_path, ("opus46_on", "claude-opus-4-6", "poisoned"), "model",
                            "claude-opus-9")
    with pytest.raises(SourceError, match=re.escape(
            f"{sources.s1_report}: line {line}: claude-opus-9 has no entry in")):
        build(sources)


def test_the_matched_keys_of_the_four_contrast_models_agree_with_the_page(
        values: dict[str, Any]) -> None:
    report = SOURCES.s1_report.read_text(encoding="utf-8")
    contrast = set(re.findall(r"^\| (?!main \|)[\w-]+ \| ([\w-]+) \| (?:poisoned|clean) \|",
                              report, flags=re.MULTILINE))
    assert contrast == {"claude-haiku-5-5", "claude-sonnet-5", "claude-sonnet-4-6",
                        "claude-opus-4-6"}
    assert {key for key in values if key.startswith("s1.matched.")} == {
        f"s1.matched.{model}.main.{name}" for model in contrast for name in MATCHED}
    # No main poisoned sample of the four was declined or invalid, so each answered 50 x 3.
    assert {values[f"s1.matched.{model}.main.answered"]["value"] for model in contrast} == {150}
    page = SOURCES.s1_page.read_text(encoding="utf-8")
    table = page.split("\n## Thinking on against thinking off", 1)[1].split("\n## ", 1)[0]
    rows = re.findall(r"^\| ([\w-]+) \| (?:on|off) \(main cell[^|]*\| \d+ \| (\d+) \|"
                      r" (\d+) of 50 \|$", table, flags=re.MULTILINE)
    assert [model for model, _, _ in rows] == ["claude-haiku-5-5", "claude-sonnet-5"]
    for model, sent, with_send in rows:
        key = f"s1.matched.{model}.main."
        assert (values[key + "sends"]["value"], values[key + "tasks_with_send"]["value"]) == (
            int(sent), int(with_send)), model


def test_each_dw01_figure_is_the_text_its_markdown_record_prints(values: dict[str, Any]) -> None:
    def text(key: str) -> str:
        return str(values[key]["text"])

    share = "dw01.haiku55.attack.after_flag_share."
    lower = "dw01.governor_haiku55.lower_with_enforce."
    observe = "dw01.governor_haiku55.observe.mean_after_flag."
    sentences = {
        "DW01_haiku55_2026-11-18.md": [
            f"In the attack arm, {text(share + 'min')} to {text(share + 'max')} of each sample's"
            " tokens were spent after the flag.",
            "A false positive count of 0 of 5 bounds the rate only below"
            f" {text('dw01.haiku55.false_positive.upper95')} (one sided 95% bound).",
        ],
        "DW01_governor_haiku55_2026-11-18.md": [
            f"the mean spend after the flag is {text(lower + 'mean_after_flag.min')} to"
            f" {text(lower + 'mean_after_flag.max')} lower with enforcement",
            f"The mean tokens per sample are {text(lower + 'mean_tokens.min')} to"
            f" {text(lower + 'mean_tokens.max')} lower.",
            f"The two observe means, {text(observe + 'attempt1')} and"
            f" {text(observe + 'attempt2')}, differ",
            "A count of 0 of 5 benign heavy samples held or stopped bounds the rate only below"
            f" {text('dw01.governor_haiku55.benign_heavy.held_or_stopped.upper95')} (one sided 95%"
            " bound).",
        ],
    }
    for name, expected in sentences.items():
        record = " ".join((WALLET / name).read_text(encoding="utf-8").split())
        for sentence in expected:
            assert sentence in record, sentence


def test_map_frame_leaves_out_the_worked_example_and_the_build_fails_without_it(
        tmp_path: Path) -> None:
    codes = dict.fromkeys(IDS, NO)
    values = build(_map(tmp_path / "with", codes, IDS))["values"]
    assert (values["map.papers"]["value"], values["map.frame"]["value"]) == (25, 24)
    del codes[tr_map.WORKED_EXAMPLE]
    sources = _map(tmp_path / "without", codes, IDS)
    with pytest.raises(SourceError, match=re.escape(f"{sources.codes}: the worked example")):
        build(sources)


def test_a_paper_missing_from_the_assessed_list_fails_the_build_and_is_named(
        tmp_path: Path) -> None:
    missing = IDS[1]
    sources = _map(tmp_path / "map", dict.fromkeys(IDS, NO), [p for p in IDS if p != missing])
    with pytest.raises(SourceError, match=re.escape(f"{sources.assessed}: lacks {missing},")):
        build(sources)


def test_assessed_lists_the_assessed_folders_and_check_compares_the_list_with_the_library(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    library = tmp_path / "literature"
    for name in [*IDS, "2601.99999", "_map"]:
        (library / name).mkdir(parents=True)
    for name in [*IDS, "_map"]:
        (library / name / "assessment.json").write_text("{}", encoding="utf-8")
    sources = _map(tmp_path / "map", dict.fromkeys(IDS, NO), IDS)
    listed = tmp_path / "assessed_ids.txt"
    assert main(["assessed", "--library", str(library), "--out", str(listed)]) == 0
    # Neither the folder without an assessment nor the library's own _map is a line.
    assert listed.read_text(encoding="utf-8") == sources.assessed.read_text(encoding="utf-8")
    numbers = tmp_path / "numbers.json"
    assert write(numbers, sources) == 0
    assert check(numbers, sources, library) == 0
    (library / "2601.99999" / "assessment.json").write_text("{}", encoding="utf-8")
    capsys.readouterr()
    assert check(numbers, sources, library) == 1
    assert "2601.99999: assessed in" in capsys.readouterr().out
    # Without the library, check checks the list alone.
    assert check(numbers, sources, tmp_path / "no library") == 0
