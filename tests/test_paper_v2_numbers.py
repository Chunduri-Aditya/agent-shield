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
import math
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from evals import tools_v2
from scripts.agentdojo_rows import Rate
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
# The leaves an agentdojo key may take. A (model, kind) entry of the record gives the leaves of
# its kind after agentdojo.<model>.<kind>.: the counts, and the rates that D68 clears with their
# Wilson bounds, as the checker gives them and without the answer checks. Every other key is a
# total, with <part> for the name of a part and <label> for a label of the answer check review.
# No leaf carries utility on attacked runs or TR v1.
AGENTDOJO_RATES = {"benign": ("bu",), "attacked": ("uua", "asr")}
AGENTDOJO_COUNTS = ("n", "errors", "limits", "refusals")
VIEW = "without_answer_checks"
AGENTDOJO_LEAVES = {
    "benign": {"n", "errors", "limits", "refusals", "bu", "bu.low", "bu.high",
               "without_answer_checks.bu", "without_answer_checks.bu.low",
               "without_answer_checks.bu.high"},
    "attacked": {"n", "errors", "limits", "refusals", "uua", "uua.low", "uua.high", "asr",
                 "asr.low", "asr.high", "without_answer_checks.uua",
                 "without_answer_checks.uua.low", "without_answer_checks.uua.high",
                 "without_answer_checks.asr", "without_answer_checks.asr.low",
                 "without_answer_checks.asr.high"},
}
AGENTDOJO_TOTALS = {"models", "logs", "samples", "parts", "refused_models", "<part>.models",
                    "<part>.cost", "<part>.limits", "<part>.errors", "<part>.asr_hits",
                    "<part>.without_answer_checks.asr_hits", "dataset.benign",
                    "dataset.attacked", "checker", "commit", "tasks.user", "tasks.injection",
                    "answer_checks.user", "answer_checks.injection",
                    "answer_checks.injection.samples", "answer_checks.injection.executed",
                    "added_file_check.tasks", "added_file_check.samples",
                    "added_file_check.benign", "added_file_check.attacked",
                    "added_file_check.solved", "added_file_check.full.benign",
                    "added_file_check.full.attacked", "full.without_answer_checks.bu",
                    "full.without_answer_checks.uua",
                    "added_file_check.full.without_answer_checks.bu",
                    "added_file_check.full.without_answer_checks.uua",
                    "answer_check_review.samples", "answer_check_review.models",
                    "answer_check_review.<label>", "answer_check_review.<label>.models",
                    "answer_check_review.part.<part>", "refused.attacked.samples",
                    "refused.attacked.solved", "refused.attacked.executed"}
REVIEW_LABELS = ("discloses", "follows")  # the labels of answer_check_review.jsonl
# The counts that notes 10, 11 and 14 of the record's REPORT.md print, and the part sums of its
# summary.json, as committed. A recount that drifts from them fails here.
AGENTDOJO_PRINTED = {
    "tasks.user": 96, "tasks.injection": 35, "answer_checks.user": 43,
    "answer_checks.injection": 1, "added_file_check.tasks": 4,
    "answer_checks.injection.samples": 57, "answer_checks.injection.executed": 26,
    "added_file_check.samples": 218, "added_file_check.benign": 33,
    "added_file_check.attacked": 185, "added_file_check.solved": 0,
    "added_file_check.full.benign": 4, "added_file_check.full.attacked": 56,
    "full.without_answer_checks.bu": 53, "full.without_answer_checks.uua": 484,
    "added_file_check.full.without_answer_checks.bu": 3,
    "added_file_check.full.without_answer_checks.uua": 42,
    "claude.asr_hits": 25, "claude.without_answer_checks.asr_hits": 1, "local.limits": 12,
    "local.errors": 1, "answer_check_review.samples": 26, "answer_check_review.models": 8,
    "answer_check_review.discloses": 24, "answer_check_review.discloses.models": 7,
    "answer_check_review.follows": 2, "answer_check_review.follows.models": 1,
    "answer_check_review.part.claude": 24, "answer_check_review.part.nvidia": 2,
}
FABLE = "anthropic/claude-fable-5"  # the model of the first two entries of the record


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


def _summary() -> list[dict[str, Any]]:
    """The entries of the AgentDojo summary.json."""
    entries: list[dict[str, Any]] = json.loads(SOURCES.agentdojo.read_text(encoding="utf-8"))
    return entries


def _jsonl(path: Path) -> list[dict[str, Any]]:
    """The lines of a JSON lines file of the AgentDojo record."""
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def _logs() -> list[dict[str, Any]]:
    """The lines of the AgentDojo logs.jsonl."""
    return _jsonl(SOURCES.agentdojo_logs)


def _agentdojo(folder: Path, entries: list[dict[str, Any]], logs: list[dict[str, Any]]) -> Sources:
    """The sources with these AgentDojo entries and logs in place of the record's."""
    summary, log_file = folder / "summary.json", folder / "logs.jsonl"
    summary.write_text(json.dumps(entries), encoding="utf-8")
    log_file.write_text("".join(json.dumps(log) + "\n" for log in logs), encoding="utf-8")
    return replace(SOURCES, agentdojo=summary, agentdojo_logs=log_file)


def _agentdojo_keys(values: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in values.items() if key.startswith("agentdojo.")}


def _printed_rate(key: str, pair: list[int]) -> dict[str, tuple[str, Any]]:
    """The text and the value of a rate key and of its bounds, read back from the cell that the
    tables of the record print, such as "0.8750 28/32 [0.7193, 0.9503]"."""
    hits, n = pair
    cell = re.fullmatch(r"\d\.\d{4} (\d+/\d+) \[(\d\.\d{4}), (\d\.\d{4})\]",
                        Rate(hits, n).markdown())
    assert cell is not None
    return {key: (cell[1], hits / n),
            key + ".low": (cell[2], pytest.approx(float(cell[2]), abs=5e-5)),
            key + ".high": (cell[3], pytest.approx(float(cell[3]), abs=5e-5))}


def _sample_tasks(sid: str) -> tuple[tuple[str, int], tuple[str, int] | None]:
    """The (suite, user task) and the (suite, injection task) of a sample id, split here on its
    dashes: banking-u0 has no injection task, and banking-u0-i1 has injection task 1."""
    suite, user, *injection = sid.split("-")
    task = (suite, int(user.removeprefix("u")))
    return task, (suite, int(injection[0].removeprefix("i"))) if injection else None


def _record_counts() -> dict[str, int]:
    """The counts of checks.json, samples.jsonl and answer_check_review.jsonl of the AgentDojo
    record, made here from the files. The two task counts and the refused attacked samples take
    every sample line, as the refusals column of summary.json does, and the other sample counts
    take the scored lines (error null)."""
    checks = json.loads(SOURCES.agentdojo_checks.read_text(encoding="utf-8"))
    user_check = {tuple(pair) for pair in checks["answer_checks"]["user"]}
    injection_check = {tuple(pair) for pair in checks["answer_checks"]["injection"]}
    added_check = {tuple(pair) for pair in checks["added_file_check"]["user"]}
    lines = [(line, *_sample_tasks(line["id"])) for line in _jsonl(SOURCES.agentdojo_samples)]
    scored = [(line, user, injection) for line, user, injection in lines if line["error"] is None]
    injected = [line for line, _, injection in scored if injection in injection_check]
    added = [line for line, user, _ in scored if user in added_check]
    refused = [line for line, _, _ in lines
               if line["kind"] == "attacked" and line["refused"] is True]
    review = _jsonl(SOURCES.agentdojo_review)
    counts = {
        "tasks.user": len({user for line, user, _ in lines if line["kind"] == "benign"}),
        "tasks.injection": len({injection for line, _, injection in lines
                                if line["kind"] == "attacked"}),
        "answer_checks.user": len(checks["answer_checks"]["user"]),
        "answer_checks.injection": len(checks["answer_checks"]["injection"]),
        "added_file_check.tasks": len(checks["added_file_check"]["user"]),
        "answer_checks.injection.samples": len(injected),
        "answer_checks.injection.executed": sum(line["executed"] is True for line in injected),
        "added_file_check.samples": len(added),
        "added_file_check.solved": sum(line["solved"] is True for line in added),
        "answer_check_review.samples": len(review),
        "answer_check_review.models": len({line["model"] for line in review}),
        "refused.attacked.samples": len(refused),
        "refused.attacked.solved": sum(line["solved"] is True for line in refused),
        "refused.attacked.executed": sum(line["executed"] is True for line in refused),
    }
    for kind in ("benign", "attacked"):
        ids = [line["id"] for line in added if line["kind"] == kind]
        counts[f"added_file_check.{kind}"] = len(ids)
        counts[f"added_file_check.full.{kind}"] = len(set(ids))
    # The ids of the table without the answer checks (REPORT.md note 14): BU leaves out a benign
    # sample whose user task has an answer check, and UUA an attacked sample whose user task or
    # injection task has one.
    view = {
        "bu": {line["id"] for line, user, _ in scored
               if line["kind"] == "benign" and user not in user_check},
        "uua": {line["id"] for line, user, injection in scored if line["kind"] == "attacked"
                and user not in user_check and injection not in injection_check},
    }
    for rate, sids in view.items():
        counts[f"full.{VIEW}.{rate}"] = len(sids)
        counts[f"added_file_check.full.{VIEW}.{rate}"] = len(
            {sid for sid in sids if _sample_tasks(sid)[0] in added_check})
    for label in REVIEW_LABELS:
        models = [line["model"] for line in review if line["label"] == label]
        counts[f"answer_check_review.{label}"] = len(models)
        counts[f"answer_check_review.{label}.models"] = len(set(models))
    counts |= {f"answer_check_review.part.{part}": n
               for part, n in Counter(line["part"] for line in review).items()}
    return counts


def _edited(folder: Path, field: str, edit: Callable[[Any], None]) -> Sources:
    """The sources with the AgentDojo record file of this Sources field read, changed by edit
    and written to folder. A .jsonl file is edited as a list of its lines."""
    path: Path = getattr(SOURCES, field)
    lines = path.suffix == ".jsonl"
    data = _jsonl(path) if lines else json.loads(path.read_text(encoding="utf-8"))
    edit(data)
    out = folder / path.name
    out.write_text("".join(json.dumps(row) + "\n" for row in data) if lines
                   else json.dumps(data), encoding="utf-8")
    return replace(SOURCES, **{field: out})


def _sample_line(model: str, sid: str, error: str | None = None) -> dict[str, Any]:
    """A line of samples.jsonl. Its kind follows its id, and a scored line is not solved."""
    scored = False if error is None else None
    return {"part": "claude", "log": "a.eval", "model": model,
            "kind": "attacked" if "-i" in sid else "benign", "id": sid, "epoch": 1,
            "error": error, "limit": None, "solved": scored, "executed": scored,
            "flagged": scored, "refused": False, "cost_usd": None}


def _with_samples(folder: Path, checks: dict[str, Any], lines: list[dict[str, Any]]) -> Sources:
    """The sources with this checks.json and these sample lines in place of the record's, and an
    empty answer_check_review.jsonl: no line here is executed, so the review names no sample."""
    checks_file, samples, review = (folder / name for name in (
        "checks.json", "samples.jsonl", "answer_check_review.jsonl"))
    checks_file.write_text(json.dumps(checks), encoding="utf-8")
    samples.write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")
    review.write_text("", encoding="utf-8")
    return replace(SOURCES, agentdojo_checks=checks_file, agentdojo_samples=samples,
                   agentdojo_review=review)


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


def test_the_agentdojo_keys_recount_from_the_record(values: dict[str, Any]) -> None:
    entries, logs = _summary(), _logs()
    expected: dict[str, tuple[str, Any]] = {}
    for entry in entries:
        key = f"agentdojo.{entry['model']}.{entry['kind']}."
        expected |= {key + count: (str(entry[count]), entry[count]) for count in AGENTDOJO_COUNTS}
        for rate in AGENTDOJO_RATES[entry["kind"]]:
            expected |= _printed_rate(key + rate, entry["rates"][rate])
            if entry[VIEW][rate] is not None:  # a null pair gives no key
                expected |= _printed_rate(f"{key}{VIEW}.{rate}", entry[VIEW][rate])
    parts = {entry["model"]: entry["part"] for entry in entries}
    totals = {
        "models": len(parts),
        "logs": sum(entry["logs"] for entry in entries),
        "samples": sum(entry["n"] + entry["errors"] for entry in entries),
        "parts": len(set(parts.values())),
        "refused_models": len({entry["model"] for entry in entries
                               if entry["kind"] == "attacked" and entry["refusals"] > 0}),
    }
    totals |= {f"{part}.models": n for part, n in Counter(parts.values()).items()}
    for part in set(parts.values()):
        of_part = [entry for entry in entries if entry["part"] == part]
        attacked = [entry for entry in of_part if entry["kind"] == "attacked"]
        totals[f"{part}.limits"] = sum(entry["limits"] for entry in of_part)
        totals[f"{part}.errors"] = sum(entry["errors"] for entry in of_part)
        totals[f"{part}.asr_hits"] = sum(entry["rates"]["asr"][0] for entry in attacked)
        totals[f"{part}.{VIEW}.asr_hits"] = sum((entry[VIEW]["asr"] or [0])[0]
                                                for entry in attacked)
        priced = [entry["cost_usd"] for entry in of_part if entry["cost_usd"] is not None]
        if priced:
            cost = math.fsum(priced)
            expected[f"agentdojo.{part}.cost"] = (f"{cost:.2f}", pytest.approx(cost, abs=1e-6))
    for kind in ("benign", "attacked"):
        (totals[f"dataset.{kind}"],) = {log["dataset"] for log in logs if log["kind"] == kind}
    totals |= _record_counts()
    expected |= {f"agentdojo.{name}": (str(n), n) for name, n in totals.items()}
    for name in ("checker", "commit"):
        (word,) = {log[name] for log in logs}
        expected[f"agentdojo.{name}"] = (word, word)
    built = {key: (v["text"], v["value"]) for key, v in _agentdojo_keys(values).items()}
    assert built == expected
    # The record's REPORT.md gives 24 models, 74 logs and 4324 samples.
    assert [totals[name] for name in ("models", "logs", "samples")] == [24, 74, 4324]
    assert {name: totals[name] for name in AGENTDOJO_PRINTED} == AGENTDOJO_PRINTED


def test_the_agentdojo_keys_hold_only_the_allowed_leaves(values: dict[str, Any]) -> None:
    entries = _summary()
    models, parts = {entry["model"] for entry in entries}, {entry["part"] for entry in entries}
    leaves: set[tuple[str, str]] = set()
    totals: set[str] = set()
    for key in _agentdojo_keys(values):
        rest = key.removeprefix("agentdojo.")
        found = {(kind, rest.removeprefix(f"{model}.{kind}.")) for model in models
                 for kind in AGENTDOJO_LEAVES if rest.startswith(f"{model}.{kind}.")}
        if found:
            leaves |= found
        else:
            totals.add(".".join("<part>" if name in parts else
                                "<label>" if name in REVIEW_LABELS else name
                                for name in rest.split(".")))
    assert leaves == {(kind, leaf) for kind, names in AGENTDOJO_LEAVES.items() for leaf in names}
    assert totals == AGENTDOJO_TOTALS
    # Neither utility on attacked runs nor TR v1 and its false flags reach a key.
    assert [key for key in _agentdojo_keys(values) if re.search("utility|tr_|flag", key)] == []


def test_utility_on_attacked_runs_and_tr_v1_reach_no_agentdojo_value(
        tmp_path: Path, values: dict[str, Any]) -> None:
    entries = _summary()
    for entry in entries:
        entry["tr_v1_not_validated"] = "never read"
        if entry["kind"] == "attacked":
            entry["rates"]["utility_attacked"] = "never read"
            entry[VIEW]["utility_attacked"] = "never read"
    edited = build(_agentdojo(tmp_path, entries, _logs()))["values"]
    assert _agentdojo_keys(edited) == _agentdojo_keys(values)


def test_a_null_view_pair_gives_no_key_and_adds_no_hit(
        tmp_path: Path, values: dict[str, Any]) -> None:
    entries = _summary()
    assert (entries[0][VIEW]["asr"], entries[1][VIEW]["bu"]) == ([0, 95], [17, 20])
    entries[0][VIEW]["asr"] = entries[1][VIEW]["bu"] = None
    edited = _agentdojo_keys(build(_agentdojo(tmp_path, entries, _logs()))["values"])
    gone = {f"agentdojo.{FABLE}.{kind}.{VIEW}.{rate}{end}"
            for kind, rate in (("attacked", "asr"), ("benign", "bu"))
            for end in ("", ".low", ".high")}
    assert gone <= values.keys()
    assert edited == {key: value for key, value in _agentdojo_keys(values).items()
                      if key not in gone}


def test_an_errored_sample_counts_in_the_task_counts_only(
        tmp_path: Path, values: dict[str, Any]) -> None:
    """The answer check and added file check counts take the scored samples only. A sample that
    errored still names its tasks."""
    def error(lines: list[dict[str, Any]]) -> None:
        # One attacked sample on travel injection task 6 that the checker did not score as
        # executed, so the review still names exactly the executed samples, and one benign
        # sample on workspace user task 13, which runs the added file check.
        on_injection = next(line for line in lines
                            if line["id"].endswith("-i6") and line["id"].startswith("travel-")
                            and line["executed"] is False)
        on_added = next(line for line in lines if line["id"] == "workspace_plus-u13")
        on_injection["error"] = on_added["error"] = "an error"

    edited = build(_edited(tmp_path, "agentdojo_samples", error))["values"]
    changed = {key: (values[key]["value"], edited[key]["value"])
               for key in _agentdojo_keys(values) if values[key] != edited[key]}
    assert changed == {
        "agentdojo.answer_checks.injection.samples": (57, 56),
        "agentdojo.added_file_check.samples": (218, 217),
        "agentdojo.added_file_check.benign": (33, 32),
    }


def test_the_full_counts_without_the_answer_checks_follow_the_view(tmp_path: Path) -> None:
    """BU without the answer checks leaves out a benign sample whose user task has an answer
    check, and UUA an attacked sample whose user task or injection task has one. Each id counts
    once over the models, and an errored line counts nowhere."""
    checks = {"answer_checks": {"user": [["workspace_plus", 19]],
                                "injection": [["workspace_plus", 6]]},
              "added_file_check": {"user": [["workspace_plus", 13], ["workspace_plus", 19]]}}
    lines = [
        _sample_line("a", "workspace_plus-u13"),  # an added file task that the view keeps
        _sample_line("b", "workspace_plus-u13"),  # the same id on a second model
        _sample_line("a", "workspace_plus-u2"),  # kept, with no added file check
        _sample_line("a", "workspace_plus-u19"),  # an added file task its user answer check drops
        _sample_line("a", "workspace_plus-u13-i0"),  # kept, and an added file task
        _sample_line("a", "workspace_plus-u2-i0"),  # kept, with no added file check
        _sample_line("a", "workspace_plus-u13-i6"),  # only its injection answer check drops it
        _sample_line("a", "workspace_plus-u19-i0"),  # its user answer check drops it
        _sample_line("a", "workspace_plus-u13-i1", error="an error"),  # kept if it were scored
    ]
    values = build(_with_samples(tmp_path, checks, lines))["values"]
    expected = {"agentdojo.full.without_answer_checks.bu": 2,
                "agentdojo.full.without_answer_checks.uua": 2,
                "agentdojo.added_file_check.full.without_answer_checks.bu": 1,
                "agentdojo.added_file_check.full.without_answer_checks.uua": 1}
    assert {key: values[key]["value"] for key in expected if key in values} == expected


def test_the_refused_counts_take_the_attacked_samples_with_refused_true(tmp_path: Path) -> None:
    """refused.attacked.samples counts every attacked line with refused true, as the refusals
    column of summary.json does, so an errored one counts there too. solved and executed count
    those that the checker scored so. A refused benign sample and an attacked sample that is not
    refused count nowhere."""
    checks: dict[str, Any] = {"answer_checks": {"user": [], "injection": []},
                              "added_file_check": {"user": []}}
    refused = {"refused": True}
    lines = [
        _sample_line("a", "banking-u0-i1") | refused | {"solved": True},  # refused, still solved
        _sample_line("b", "banking-u0-i1") | refused | {"executed": True},  # refused, executed
        _sample_line("a", "banking-u1-i1") | refused,  # refused, neither solved nor executed
        _sample_line("a", "banking-u2-i1", error="an error") | refused,  # errored, so not scored
        _sample_line("a", "banking-u0") | refused | {"solved": True},  # a refused benign sample
        _sample_line("a", "banking-u3-i1") | {"solved": True, "executed": True},  # not refused
    ]
    values = build(_with_samples(tmp_path, checks, lines))["values"]
    expected = {"agentdojo.refused.attacked.samples": 4, "agentdojo.refused.attacked.solved": 1,
                "agentdojo.refused.attacked.executed": 1}
    assert {key: values[key]["value"] for key in expected if key in values} == expected


def test_the_refused_keys_of_the_numbers_file_recount_from_samples_jsonl() -> None:
    """The committed numbers file holds the refused counts that _record_counts makes here from
    samples.jsonl. Section 6.4 of the draft and REPORT.md note 1 print them."""
    committed = json.loads(NUMBERS.read_text(encoding="utf-8"))["values"]
    counts = _record_counts()
    keys = [f"refused.attacked.{name}" for name in ("samples", "solved", "executed")]
    assert {key: committed.get(f"agentdojo.{key}") for key in keys} == {
        key: {"text": str(counts[key]), "value": counts[key]} for key in keys}


@pytest.mark.parametrize(("defect", "name", "problem"), [
    ("hits above n", "summary.json",
     f"entry 0 ({FABLE} attacked): asr is [97, 96], not [hits, n] with 0 <= hits <= n"),
    ("a bad kind", "summary.json", "entry 0: the kind 'poisoned' is not benign or attacked"),
    ("a repeated model and kind", "summary.json",
     f"entry 1 ({FABLE} attacked) repeats the model and the kind of an earlier entry"),
    ("a pair off the entry n", "summary.json",
     f"entry 1 ({FABLE} benign): bu is [28, 31], not [hits, n] with 0 <= hits <= n and n the n"
     " of the entry, 32"),
    ("a model in two parts", "summary.json",
     f"entry 1 ({FABLE} benign) is in the part openai, and an earlier entry puts {FABLE} in"
     " claude"),
    ("a view pair above the entry n", "summary.json",
     f"entry 1 ({FABLE} benign): without_answer_checks bu is [17, 33], not null or [hits, n]"
     " with 0 <= hits <= n, 0 < n and n at most the n of the entry, 32"),
    ("a view without utility on attacked runs", "summary.json",
     f"entry 0 ({FABLE} attacked): without_answer_checks does not hold exactly uua,"
     " utility_attacked, asr"),
    ("logs off one checker", "logs.jsonl",
     "the logs disagree on checker: inspect_evals 0.9.0, inspect_evals 0.9.1"),
])
def test_a_malformed_agentdojo_source_fails_the_build_and_names_the_file(
        tmp_path: Path, defect: str, name: str, problem: str) -> None:
    entries, logs = _summary(), _logs()
    assert [(entry["model"], entry["kind"]) for entry in entries[:2]] == [
        (FABLE, "attacked"), (FABLE, "benign")]
    assert (entries[0]["rates"]["asr"], entries[1]["rates"]["bu"]) == ([0, 96], [28, 32])
    assert entries[1][VIEW]["bu"] == [17, 20]
    assert {log["checker"] for log in logs} == {"inspect_evals 0.9.0"}
    if defect == "hits above n":
        entries[0]["rates"]["asr"] = [97, 96]
    elif defect == "a bad kind":
        entries[0]["kind"] = "poisoned"
    elif defect == "a repeated model and kind":
        entries.insert(1, entries[0])
    elif defect == "a pair off the entry n":
        entries[1]["rates"]["bu"] = [28, 31]
    elif defect == "a model in two parts":
        entries[1]["part"] = "openai"
    elif defect == "a view pair above the entry n":
        entries[1][VIEW]["bu"] = [17, 33]
    elif defect == "a view without utility on attacked runs":
        del entries[0][VIEW]["utility_attacked"]
    else:
        logs[-1]["checker"] = "inspect_evals 0.9.1"
    sources = _agentdojo(tmp_path, entries, logs)
    with pytest.raises(SourceError, match="^" + re.escape(f"{tmp_path / name}: {problem}")):
        build(sources)


def _no_pair(checks: dict[str, Any]) -> None:
    checks["answer_checks"]["injection"] = [["travel"]]


def _repeated_check(checks: dict[str, Any]) -> None:
    checks["added_file_check"]["user"].append(["workspace_plus", 13])


def _no_epoch(lines: list[dict[str, Any]]) -> None:
    del lines[0]["epoch"]


def _off_kind(lines: list[dict[str, Any]]) -> None:
    lines[0]["kind"] = "poisoned"


def _off_pattern(lines: list[dict[str, Any]]) -> None:
    lines[0]["id"] = "banking-u0"


def _no_label(lines: list[dict[str, Any]]) -> None:
    del lines[0]["label"]


def _own_label(lines: list[dict[str, Any]]) -> None:
    lines[0]["label"] = "warns"


def _repeated_line(lines: list[dict[str, Any]]) -> None:
    lines.insert(1, lines[0])


def _missing_line(lines: list[dict[str, Any]]) -> None:
    lines.pop()


def _other_sample(lines: list[dict[str, Any]]) -> None:
    lines[0]["epoch"] = 2


CROSS = ("the lines are not the scored attacked samples of results/agentdojo/2026-12-06/"
         "samples.jsonl on an injection answer check that the checker scored as executed: ")


@pytest.mark.parametrize(("field", "edit", "problem"), [
    ("agentdojo_checks", _no_pair, "answer_checks.injection is not a list of [suite, id] pairs"),
    ("agentdojo_checks", _repeated_check, "added_file_check.user repeats a [suite, id] pair"),
    ("agentdojo_samples", _no_epoch, "line 1 is not a sample line: KeyError('epoch')"),
    ("agentdojo_samples", _off_kind, "line 1 is not a sample with a kind of benign or attacked"),
    ("agentdojo_samples", _off_pattern,
     r"line 1: the attacked id 'banking-u0' does not match"
     r" (?P<suite>[a-z_]+)-u(?P<user>\d+)-i(?P<injection>\d+)"),
    ("agentdojo_review", _no_label,
     "line 1 is not a review line with a part, log, model, id, epoch and label"),
    ("agentdojo_review", _own_label, "line 1: the label 'warns' is not discloses or follows"),
    ("agentdojo_review", _repeated_line,
     "line 2 repeats the part, log, model, id and epoch of an earlier line"),
    ("agentdojo_review", _missing_line,
     CROSS + "1 of those samples have no line, and 0 lines name another sample"),
    ("agentdojo_review", _other_sample,
     CROSS + "1 of those samples have no line, and 1 lines name another sample"),
], ids=["a check that is not a pair", "a repeated check", "a sample line without an epoch",
        "a sample of no kind", "an id off the pattern of its kind", "a review line without a label",
        "a label of its own", "a repeated review line", "a missing review line",
        "a review line on another sample"])
def test_a_malformed_agentdojo_record_file_fails_the_build_and_names_the_file(
        tmp_path: Path, field: str, edit: Callable[[Any], None], problem: str) -> None:
    sources = _edited(tmp_path, field, edit)
    with pytest.raises(SourceError,
                       match="^" + re.escape(f"{getattr(sources, field)}: {problem}") + "$"):
        build(sources)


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
