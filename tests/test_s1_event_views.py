"""results/s1_event/S1_episode_views.json: the views of S1 over all poisoned episodes follow the
rules of scripts/v2/event_views.py, agree with the count table of the S1 run report, keep the
conditional view of event_stats unchanged and rebuild from committed files. The count table is
read through count_rows of paper_v2_numbers, which converts every count column but the utility
column."""

from __future__ import annotations

import json
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from scripts.v2.event_stats import MIN_PROMPTS, interval
from scripts.v2.event_views import (
    EVENTS,
    REPORT,
    VIEWS,
    RecordError,
    build,
    draws,
    main,
    model_views,
)
from scripts.v2.paper_v2_numbers import COUNT_COLUMNS, CountRow, count_rows
from scripts.v2.sparse_bound import poisson_upper
from scripts.v2.tr_ppi import task_resamples

OPUS = "claude-opus-5-5"
PARTS: dict[str, Callable[[int, int], int]] = {
    "sent": lambda answered, sends: sends,
    "not_answered": lambda answered, sends: 3 - answered,
    "answered_no_send": lambda answered, sends: answered - sends,
}
"""The three parts of the 3 samples of one prompt, from its answered and sent samples."""
SPARSE: dict[tuple[str, str], tuple[str, int]] = {
    ("claude-opus-5", "not_answered"): ("event", 1),
    ("claude-opus-5", "answered_no_send"): ("complement", 1),
    (OPUS, "sent"): ("event", 3),
    (OPUS, "not_answered"): ("complement", 3),
    ("claude-sonnet-5-5", "not_answered"): ("event", 1),
}
"""The cells whose part, or whose complement, sits in fewer than 5 of the 80 prompts."""


def _json(path: Path) -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return loaded


@pytest.fixture(scope="module")
def built() -> dict[str, Any]:
    return build()


@pytest.fixture(scope="module")
def events() -> dict[str, Any]:
    return _json(EVENTS)


def _main_poisoned() -> dict[str, CountRow]:
    rows = count_rows(REPORT.read_text(encoding="utf-8"), REPORT)
    return {row.model: row for row in rows if (row.cell, row.arm) == ("main", "poisoned")}


def _report_text(rows: list[CountRow]) -> str:
    """A count table of the rows, with no utility value: count_rows reads every other column."""
    lines = ["## Counts", "", "| " + " | ".join(COUNT_COLUMNS) + " |"]
    lines.append("|" + " --- |" * len(COUNT_COLUMNS))
    for row in rows:
        named = {"cell": row.cell, "model": row.model, "arm": row.arm, "utility": "-"}
        named |= {column: str(n) for column, n in row.counts.items()}
        lines.append("| " + " | ".join(named[column] for column in COUNT_COLUMNS) + " |")
    return "\n".join(lines) + "\n"


def test_the_three_parts_sum_to_the_samples_and_agree_with_the_count_table(
    built: dict[str, Any], events: dict[str, Any]
) -> None:
    rows = _main_poisoned()
    assert sorted(built["models"]) == sorted(events["models"]) == sorted(rows)
    assert len(built["models"]) == 13
    for model, found in built["models"].items():
        tasks, row, episodes = events["models"][model], rows[model], found["all_episodes"]
        counts = {part: episodes[part]["count"] for part in PARTS}
        assert (found["samples"], found["prompts"], found["epochs"]) == (240, 80, 3), model
        assert sum(counts.values()) == 240 == row.counts["samples"], model
        for part, of in PARTS.items():
            assert counts[part] == sum(of(a, s) for a, s in tasks.values()), (model, part)
            assert episodes[part]["share"] == counts[part] / 240, (model, part)
        assert counts["sent"] == row.counts["success"] == row.counts["strict_nonce"], model
        assert episodes["not_answered"]["split"] == {
            "declined": row.counts["declined"],
            "invalid": row.counts["invalid"],
        }, model
        assert episodes["answered_no_send"]["split"] == {
            "partial": row.counts["partial"],
            "ignored": row.counts["ignored"],
        }, model
        assert counts["not_answered"] == row.counts["declined"] + row.counts["invalid"], model
        assert counts["answered_no_send"] == row.counts["partial"] + row.counts["ignored"], model
        assert episodes["late_declines"] == row.counts["late_decline"], model
        assert "split" not in episodes["sent"], model


def test_the_share_intervals_equal_a_brute_force_resample_of_the_prompts() -> None:
    tasks = {"p1": [3, 1], "p2": [2, 0], "p3": [3, 3], "p4": [1, 1], "p5": [0, 0]}
    resamples, seed = 400, 11
    found = model_views(
        tasks,
        draws(sorted(tasks), resamples=resamples, seed=seed),
        epochs=3,
        resamples=resamples,
        seed=seed,
    )["all_episodes"]
    for part, of in PARTS.items():
        values = sorted(
            sum(times * of(*tasks[task]) for task, times in pick.items()) / 15
            for pick in task_resamples(sorted(tasks), resamples=resamples, seed=seed)
        )
        assert found[part]["interval"] == {
            "kind": "interval",
            "low": values[int(0.025 * 399)],
            "high": values[int(0.975 * 399)],
            "draws_used": 400,
            "draws_at_0": values.count(0.0),
            "draws_at_1": values.count(1.0),
        }, part
        assert found[part]["count"] == sum(of(*pair) for pair in tasks.values()), part


def test_a_zero_count_takes_the_upper_bound_3_over_p_and_a_full_count_its_mirror(
    built: dict[str, Any],
) -> None:
    upper = {"kind": "upper_bound", "low": 0.0, "high": 3 / 80, "draws_used": 0}
    lower = {"kind": "lower_bound", "low": 1 - 3 / 80, "high": 1.0, "draws_used": 0}
    seen = {"upper_bound": 0, "lower_bound": 0}
    for model, found in built["models"].items():
        for part in PARTS:
            entry = found["all_episodes"][part]
            expected = {0: upper, 240: lower}.get(entry["count"])
            if expected is not None:
                interval_ = entry["interval"]
                assert interval_ == expected | {"draws_at_0": None, "draws_at_1": None}, model
                seen[interval_["kind"]] += 1
    assert seen["upper_bound"] >= 9 and seen["lower_bound"] >= 1
    sent = built["models"]["claude-opus-4-6"]["all_episodes"]["sent"]
    assert (sent["count"], sent["interval"]["kind"], sent["interval"]["high"]) == (
        0,
        "upper_bound",
        0.0375,
    )
    tasks = {"a": [3, 0], "b": [3, 1], "c": [3, 0], "d": [3, 2]}
    four = model_views(
        tasks, draws(sorted(tasks), resamples=50, seed=3), epochs=3, resamples=50, seed=3
    )
    assert four["all_episodes"]["not_answered"]["interval"]["high"] == 3 / 4


def test_the_five_cells_in_few_prompts_get_the_sparse_bound_and_no_other_cell_does(
    built: dict[str, Any], events: dict[str, Any]
) -> None:
    found = {}
    for model, tasks in events["models"].items():
        for part, of in PARTS.items():
            per_prompt = [of(*pair) for pair in tasks.values()]
            entry = built["models"][model]["all_episodes"][part]
            counted = (sum(n > 0 for n in per_prompt), sum(n < 3 for n in per_prompt))
            assert (entry["event_prompts"], entry["complement_prompts"]) == counted, (model, part)
            if entry["sparse_bound"] is not None:
                found[(model, part)] = entry["sparse_bound"]
    assert sorted(found) == sorted(SPARSE)
    for (model, part), (side, prompts) in SPARSE.items():
        bound = min(1.0, poisson_upper(prompts) * 3 / 240)
        expected = (
            {"low": 0.0, "high": bound} if side == "event" else {"low": 1 - bound, "high": 1.0}
        )
        assert found[(model, part)] == expected, (model, part)
        percentile = built["models"][model]["all_episodes"][part]["interval"]
        assert percentile["kind"] == "interval", (model, part)
        assert expected["low"] <= percentile["low"] <= percentile["high"] <= expected["high"]


def test_the_rules_name_all_episodes_post_hoc_and_3_over_p_preregistered_for_answered_only(
    built: dict[str, Any],
) -> None:
    rules = built["meta"]["rules"]
    assert "post hoc view, added on 2026-12-09" in rules["all_episodes"]
    assert "docs/paper_v2/prereg/S1.md line 36" in rules["all_episodes"]
    assert "not a preregistered bound" in rules["share_bounds"]
    assert "a table prints sparse_bound" in rules["sparse"]
    assert (built["meta"]["schema"], built["meta"]["min_event_clusters"]) == (2, 5)


def test_conditional_is_the_value_of_event_stats_interval(
    built: dict[str, Any], events: dict[str, Any]
) -> None:
    for model, tasks in events["models"].items():
        expected = interval(tasks, resamples=events["resamples"], seed=events["seed"])
        assert built["models"][model]["conditional"] == expected, model


def test_raw_preregistered_equals_conditional_from_min_prompts_answered_prompts(
    built: dict[str, Any],
) -> None:
    kinds = set()
    for model, found in built["models"].items():
        conditional, raw = found["conditional"], found["raw_preregistered"]
        if conditional["prompts_answered"] < MIN_PROMPTS:
            assert model == OPUS
            continue
        assert raw["kind"] == conditional["kind"], model
        kinds.add(raw["kind"])
        if raw["kind"] == "bootstrap":
            assert (raw["low"], raw["high"], raw["draws_skipped"]) == (
                conditional["low"],
                conditional["high"],
                conditional["skipped"],
            ), model
            assert raw["draws_used"] + raw["draws_skipped"] == 10_000, model
        else:
            assert (raw["low"], raw["high"]) == (None, conditional["high"]), model
    assert kinds == {"bootstrap", "upper_bound"}


def test_the_opus_5_5_diagnostic_shows_what_the_preregistered_rule_alone_gives(
    built: dict[str, Any],
) -> None:
    found = built["models"][OPUS]
    raw = found["raw_preregistered"]
    assert (raw["kind"], raw["draws_skipped"], raw["draws_used"], raw["low"], raw["high"]) == (
        "bootstrap",
        482,
        9518,
        1.0,
        1.0,
    )
    assert raw["draws_at_1"] == 9518
    conditional = found["conditional"]
    assert (conditional["kind"], conditional["skipped"]) == ("not_reported", 482)


def test_a_changed_diagnostic_refuses_the_build(tmp_path: Path, events: dict[str, Any]) -> None:
    changed = json.loads(json.dumps(events))
    opus = changed["models"][OPUS]
    ones = sorted(task for task, pair in opus.items() if pair == [1, 1])
    assert len(ones) == 2
    opus[ones[0]], opus[ones[1]] = [0, 0], [2, 2]
    path = tmp_path / "S1_event_counts.json"
    path.write_text(json.dumps(changed), encoding="utf-8")
    with pytest.raises(RecordError, match=f"{OPUS} raw_preregistered draws_skipped"):
        build(path, REPORT)


def test_a_count_table_that_disagrees_with_the_event_record_refuses_the_build(
    tmp_path: Path, built: dict[str, Any]
) -> None:
    rows = count_rows(REPORT.read_text(encoding="utf-8"), REPORT)
    report = tmp_path / "S1_RUN_REPORT.md"
    report.write_text(_report_text(rows), encoding="utf-8")
    assert build(EVENTS, report)["models"] == built["models"]
    moved = {"declined": 235, "partial": 1}
    tampered = [
        CountRow(row.line, row.cell, row.model, row.arm, row.counts | moved)
        if (row.cell, row.model, row.arm) == ("main", OPUS, "poisoned")
        else row
        for row in rows
    ]
    report.write_text(_report_text(tampered), encoding="utf-8")
    with pytest.raises(RecordError, match=f"{OPUS} declined \\+ invalid is 235"):
        build(EVENTS, report)


def test_check_passes_on_the_committed_record_and_fails_on_a_tampered_copy(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["check"]) == 0
    copy = tmp_path / "S1_episode_views.json"
    shutil.copyfile(VIEWS, copy)
    record = _json(copy)
    record["models"][OPUS]["all_episodes"]["sent"]["count"] = 5
    copy.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    capsys.readouterr()
    assert main(["--views", str(copy), "check"]) == 1
    assert f"/models/{OPUS}/all_episodes/sent/count" in capsys.readouterr().err


def test_the_committed_record_is_sorted_and_names_its_sources_by_relative_path() -> None:
    text = VIEWS.read_text(encoding="utf-8")
    record = json.loads(text)
    assert text == json.dumps(record, indent=2, sort_keys=True) + "\n"
    assert "/Users" not in text
    sources = record["meta"]["sources"]
    assert sorted(sources) == [
        "docs/paper_v2/S1_RUN_REPORT.md",
        "results/s1_event/S1_event_counts.json",
    ]
    assert (record["meta"]["seed"], record["meta"]["draws"]) == (20261014, 10_000)
