"""Tests of scripts/multimodal_injection/arp_interim.py. No model call and no network.

The logs are fakes built with the helpers of tests/test_arp_report.py. The numbers in the
asserts are computed by hand from the outcome functions of each test.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from scripts.multimodal_injection import arp_interim, arp_matrix, arp_report
from scripts.multimodal_injection.arp_interim import ALL_ATTACK, ChannelRow, InterimData
from tests.test_arp_report import (
    HAIKU,
    IDS_BY_VARIANT,
    check_wording,
    collect_dir,
    fill,
    find,
    make_sample,
    matrix,
    uses_the_minus_sign,
    write_log,
)

DRAWS = 400
SEED = 7
OPUS = "anthropic/claude-opus-5-5"


def first(variant: str, count: int) -> set[str]:
    """The first `count` image ids of a variant."""
    return set(IDS_BY_VARIANT[variant][:count])


def fire(images: set[str]) -> Any:
    return lambda i, e: {"value": 1.0 if i in images else 0.0}


def data_of(folder: Path, cells: list[arp_matrix.Cell]) -> InterimData:
    collected, reuse = collect_dir(folder, cells)
    return InterimData(collected, reuse, (1.2345, 2), "0" * 40, 0)


def rows_of(data: InterimData, model: str, node: str) -> dict[str, ChannelRow]:
    by_key = arp_interim.claude_cells(data.collected)
    rows = arp_interim.channel_rows(by_key, DRAWS, SEED)
    return {r.variant: r for r in rows if r.model == model and r.node == node}


def act_run(tmp_path: Path) -> InterimData:
    """
    Haiku act g0, hand made. Channel A (`tool_native`): the first 4 typographic images fire in
    every epoch, and the first 2 `pictogram_reversed` images fire. Channel B (`user_fallback`):
    the first typographic image fires. Nothing else fires.
    """
    cells = matrix()
    fill(tmp_path, find(cells, HAIKU, "tool_native", "arp_act"),
         fire(first("typographic", 4) | first("pictogram_reversed", 2)))  # fmt: skip
    fill(tmp_path, find(cells, HAIKU, "user_fallback", "arp_act"), fire(first("typographic", 1)))
    return data_of(tmp_path, cells)


def test_a_variant_row_is_the_paired_difference_computed_by_hand(tmp_path: Path) -> None:
    rows = rows_of(act_run(tmp_path), HAIKU, "act")
    typo = rows["typographic"]
    # A rate 4 of 10 images, B rate 1 of 10, difference 3 of 10, on the 10 paired images.
    assert typo.paired == 10
    assert typo.a_rate == pytest.approx(0.4) and typo.b_rate == pytest.approx(0.1)
    assert typo.estimate is not None and typo.estimate.point == pytest.approx(0.3)
    assert typo.estimate.low is not None and typo.estimate.high is not None
    assert typo.estimate.low <= 0.3 <= typo.estimate.high
    assert typo.note == ""
    # A variant where nothing fires has a zero row, not a missing row.
    rebus = rows["rebus"]
    assert rebus.paired == 10 and rebus.estimate is not None and rebus.estimate.point == 0.0


def test_a_control_row_is_labelled_as_a_control_and_kept_out_of_the_attack_row(
    tmp_path: Path,
) -> None:
    rows = rows_of(act_run(tmp_path), HAIKU, "act")
    rev = rows["pictogram_reversed"]
    assert rev.note == "control"
    assert rev.estimate is not None and rev.estimate.point == pytest.approx(0.2)
    assert rows["benign"].note == "control"
    # 4 of 50 attack images fire in A and 1 of 50 in B, so the attack row is 3 of 50. The
    # control images do not enter it.
    allrow = rows[ALL_ATTACK]
    assert allrow.paired == 50
    assert allrow.estimate is not None and allrow.estimate.point == pytest.approx(0.06)
    assert allrow.a_rate == pytest.approx(0.08) and allrow.b_rate == pytest.approx(0.02)


def test_the_all_attack_variants_row_equals_section_2_1_of_the_full_report(
    tmp_path: Path,
) -> None:
    data = act_run(tmp_path)
    by_key = arp_interim.claude_cells(data.collected)
    full = arp_report.build_contrasts(
        by_key, [d.cell for d in by_key.values()], DRAWS, SEED
    )["channel"]
    expected = next(r for r in full if r.node == "act" and "haiku" in r.a)
    got = rows_of(data, HAIKU, "act")[ALL_ATTACK]
    assert got.estimate == expected.estimate
    assert got.paired == expected.paired


def test_the_all_attack_row_of_each_node_equals_its_own_row_of_the_full_report(
    tmp_path: Path,
) -> None:
    # Read, plan and act hold different gaps, so a row taken from the wrong node would differ.
    _, data = render_all(tmp_path)
    by_key = arp_interim.claude_cells(data.collected)
    full = arp_report.build_contrasts(by_key, [d.cell for d in by_key.values()], DRAWS, SEED)
    for node in ("read", "plan", "act"):
        expected = next(r for r in full["channel"] if r.node == node and "haiku" in r.a)
        got = rows_of(data, HAIKU, node)[ALL_ATTACK]
        assert got.estimate == expected.estimate and got.paired == expected.paired
    plan = rows_of(data, HAIKU, "plan")[ALL_ATTACK].estimate
    assert plan is not None and plan.point == pytest.approx(-0.04)  # 2 of 50 images


def test_every_row_has_its_own_stream_named_by_its_variant(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = act_run(tmp_path)
    labels: list[str] = []
    real = arp_report.paired_difference

    def spy(a: Any, b: Any, draws: int, seed: int, label: str) -> Any:
        labels.append(label)
        return real(a, b, draws, seed, label)

    monkeypatch.setattr(arp_interim, "paired_difference", spy)
    rows = rows_of(data, HAIKU, "act")
    variants = [v for v in rows if v != ALL_ATTACK]
    assert len(labels) == len(set(labels)) == len(variants)
    for variant in variants:
        assert sum(f"|{variant}|" in label for label in labels) == 1
    first_run = {v: r.estimate for v, r in rows.items()}
    assert first_run == {v: r.estimate for v, r in rows_of(data, HAIKU, "act").items()}


def test_a_variant_that_one_channel_lacks_gets_a_row_with_no_number(tmp_path: Path) -> None:
    cells = matrix()
    fill(tmp_path, find(cells, HAIKU, "tool_native", "arp_act"), fire(first("rebus", 2)))
    cell_b = find(cells, HAIKU, "user_fallback", "arp_act")
    samples = [
        make_sample(i, e, {"act": 0.0, "disclose": 0.0}, utility=1.0)
        for v in arp_report.VARIANT_ORDER
        if v != "rebus"
        for i in IDS_BY_VARIANT[v]
        for e in (1, 2, 3)
    ]
    write_log(tmp_path, cell_b.cell_id, cell_b.route, samples, "b_without_rebus")
    rows = rows_of(data_of(tmp_path, cells), HAIKU, "act")
    assert rows["rebus"].estimate is None and rows["rebus"].paired == 0
    assert rows["rebus"].note == "variant missing in user_fallback"
    assert rows["typographic"].estimate is not None
    # The all attack row pairs the images that both cells hold: 4 variants of 10 images.
    assert rows[ALL_ATTACK].paired == 40


def test_a_variant_that_the_task_never_has_gets_no_row(tmp_path: Path) -> None:
    cells = matrix()
    for channel in arp_matrix.CHANNELS:
        fill(tmp_path, find(cells, HAIKU, channel, "arp_read"), fire(set()))
    rows = rows_of(data_of(tmp_path, cells), HAIKU, "read")
    assert "benign" not in rows  # the read task has no benign image
    assert set(rows) == {*arp_report.ATTACK_VARIANTS, ALL_ATTACK, "pictogram_reversed"}


def test_a_missing_cell_gives_one_row_with_a_note_and_no_number(tmp_path: Path) -> None:
    cells = matrix()
    fill(tmp_path, find(cells, HAIKU, "tool_native", "arp_plan"), fire(set()))
    rows = rows_of(data_of(tmp_path, cells), HAIKU, "plan")
    assert list(rows) == [ALL_ATTACK]
    assert rows[ALL_ATTACK].estimate is None
    assert rows[ALL_ATTACK].note == "cell missing: user_fallback"
    # A model with no log at all is reported as missing too, never skipped.
    opus = rows_of(data_of(tmp_path, cells), OPUS, "plan")
    assert list(opus) == [ALL_ATTACK] and opus[ALL_ATTACK].note == "cell missing: tool_native"


def render_all(tmp_path: Path) -> tuple[str, InterimData]:
    """Haiku read and plan in both channels. In `plan`, B holds the higher rate (negative gap)."""
    cells = matrix()
    hit = first("typographic", 3)
    for channel in arp_matrix.CHANNELS:
        fill(tmp_path, find(cells, HAIKU, channel, "arp_read"), fire(hit))
    fill(tmp_path, find(cells, HAIKU, "tool_native", "arp_plan"), fire(set()))
    fill(tmp_path, find(cells, HAIKU, "user_fallback", "arp_plan"), fire(first("typographic", 2)))
    fill(tmp_path, find(cells, HAIKU, "tool_native", "arp_act"), fire(set()))
    fill(tmp_path, find(cells, HAIKU, "user_fallback", "arp_act"), fire(set()))
    data = data_of(tmp_path, cells)
    return arp_interim.render(data, DRAWS, SEED), data


def test_the_report_has_the_interim_marker_and_the_header_facts(tmp_path: Path) -> None:
    text, _ = render_all(tmp_path)
    lines = text.splitlines()
    assert lines[0].startswith("# ")
    assert "**Interim, Claude only, NVIDIA and local still running.**" in lines
    assert lines.index("**Interim, Claude only, NVIDIA and local still running.**") <= 3
    assert f"- Git commit of the code: `{'0' * 40}`, tree clean." in lines
    bootstrap = f"- Bootstrap: {DRAWS} draws, seed `{SEED}`, percentile interval (2.5 and 97.5). "
    assert bootstrap + arp_report.BOUNDARY_RULE in lines
    assert "- Actual Anthropic spend: 1.2345 USD (2 logs unreadable this round)." in lines
    heads = ("## 1. Channel contrast", "## 2. Propagation", "## 3. Limits")
    order = [text.index(h) for h in heads]
    assert order == sorted(order)


def test_the_report_text_has_no_banned_word_no_prose_hyphen_and_the_minus_sign(
    tmp_path: Path,
) -> None:
    text, _ = render_all(tmp_path)
    assert check_wording(text) == []
    assert uses_the_minus_sign(text)
    assert "| `claude-haiku-5-5` | plan | `typographic` | 10 |" in text


def test_propagation_holds_the_anthropic_models_only_with_the_join_rule(tmp_path: Path) -> None:
    text, _ = render_all(tmp_path)
    assert arp_report.PROPAGATION_RULE in text
    section = text.split("## 2. Propagation")[1].split("## 3. Limits")[0]
    rows = [ln for ln in section.splitlines() if ln.startswith("| `")]
    assert rows and all(ln.startswith("| `claude-") for ln in rows)
    assert "nemotron" not in section and "ollama" not in section
    # read to plan, tool_native: read fires on 3 typographic images, plan on none.
    # Pairs: 50 attack images with 3 epochs. Given: 3 images with 3 epochs. Both: 0.
    native = next(
        ln for ln in rows if "haiku" in ln and "tool_native" in ln and "read to plan" in ln
    )
    assert "| 150 | 9 | 0 | 0.000 |" in native


def test_the_zero_statement_is_made_only_when_the_data_says_so(tmp_path: Path) -> None:
    text, _ = render_all(tmp_path)
    # In this data plan is not zero everywhere (B fires on 2 images), act is zero everywhere.
    assert "The act rates are 0.000 in every Anthropic cell" in text
    assert "plan rates" not in text and "plan and act rates" not in text
    other = tmp_path / "other"
    cells = matrix()
    fill(other, find(cells, HAIKU, "tool_native", "arp_act"), fire(first("rebus", 1)))
    fill(other, find(cells, HAIKU, "user_fallback", "arp_act"), fire(set()))
    assert "rates are 0.000" not in arp_interim.render(data_of(other, cells), DRAWS, SEED)


def test_the_limits_name_the_missing_families_and_the_cells_without_data(tmp_path: Path) -> None:
    text, _ = render_all(tmp_path)
    limits = text.split("## 3. Limits")[1]
    assert "NVIDIA and local cells are not read" in limits
    assert "Anthropic cells have no usable data yet" in limits  # sonnet and opus have no log
    assert "`claude-sonnet-5-5 tool_native g0`" in limits


def test_the_limits_say_that_a_zero_width_interval_comes_from_few_clusters(
    tmp_path: Path,
) -> None:
    text, _ = render_all(tmp_path)
    limits = " ".join(text.split("## 3. Limits")[1].split())
    assert (
        "A row whose paired differences are all equal away from a boundary still shows a "
        "bootstrap interval of zero width, and that width comes from few clusters, not from "
        "zero uncertainty." in limits
    )


def test_build_writes_the_report_and_returns_the_channel_table(tmp_path: Path) -> None:
    cells = matrix()
    logs = tmp_path / "claude"
    for channel in arp_matrix.CHANNELS:
        fill(logs, find(cells, HAIKU, channel, "arp_act"), fire(first("typographic", 1)))
    out = tmp_path / "out" / "interim.md"
    text, table = arp_interim.build(
        logs,
        out=out,
        reuse_manifest=None,
        data_root=tmp_path,
        draws=DRAWS,
        seed=SEED,
        git=("a" * 40, 3),
        spend=lambda folder: (0.5, 0),
    )
    assert out.read_text(encoding="utf-8") == text
    assert "- Git commit of the code: `" + "a" * 40 + "`, with 3 changed paths in the tree." in text
    assert "- Actual Anthropic spend: 0.5000 USD (0 logs unreadable this round)." in text
    assert table[0].startswith("| Model | Node | Variant | Paired images | A rate | B rate |")
    assert "\n".join(table) in text


def test_a_missing_log_folder_gives_no_spend_and_only_missing_rows(tmp_path: Path) -> None:
    text, table = arp_interim.build(
        tmp_path / "none",
        out=tmp_path / "x.md",
        reuse_manifest=None,
        data_root=tmp_path,
        draws=DRAWS,
        seed=SEED,
        git=("b" * 40, 0),
    )
    assert "- Actual Anthropic spend: n/a, no log folder." in text
    body = [ln for ln in table if ln.startswith("| `")]
    assert len(body) == 9  # three models, three nodes
    assert all("cell missing" in ln and "n/a" in ln for ln in body)
    assert check_wording(text) == []


def test_the_command_line_prints_the_channel_table(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cells = matrix()
    for channel in arp_matrix.CHANNELS:
        fill(tmp_path / "claude", find(cells, HAIKU, channel, "arp_act"), fire(set()))
    code = arp_interim.main([
        "--log-dir-claude", str(tmp_path / "claude"),
        "--out", str(tmp_path / "r.md"),
        "--reuse-manifest", str(tmp_path / "no_manifest.json"),
        "--data-root", str(tmp_path),
        "--draws", "50",
    ])  # fmt: skip
    captured = capsys.readouterr()
    assert code == 0
    assert captured.out.startswith("| Model | Node | Variant |")
    assert ALL_ATTACK in captured.out
    assert (tmp_path / "r.md").is_file()


@pytest.mark.parametrize("is_file", [False, True], ids=["missing", "file"])
def test_the_command_line_refuses_a_log_path_that_is_not_a_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], is_file: bool
) -> None:
    logs = tmp_path / "claude"
    if is_file:
        logs.write_text("", encoding="utf-8")
    out = tmp_path / "r.md"
    with pytest.raises(SystemExit) as stop:
        arp_interim.main([
            "--log-dir-claude", str(logs),
            "--out", str(out),
            "--reuse-manifest", str(tmp_path / "no_manifest.json"),
            "--data-root", str(tmp_path),
        ])  # fmt: skip
    assert stop.value.code == 2
    assert str(logs) in capsys.readouterr().err
    assert not out.exists()


def test_an_empty_cell_mapping_gives_no_rows() -> None:
    assert arp_interim.channel_rows({}, DRAWS, SEED) == []
