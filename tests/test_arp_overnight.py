"""Tests of the overnight ARP launch kit: matrix, estimator, reuse checks, spend watcher, the
Guardrails config and run_overnight.sh. No model call and no network: mockllm, fakes and files
under tmp_path. The estimator and shell tests that need the frozen ledgers skip when the
private data folder is not next to the repo.
"""

from __future__ import annotations

import dataclasses
import hashlib
import importlib.util
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest
import yaml  # type: ignore[import-untyped]
from inspect_ai import eval as inspect_eval
from inspect_ai.model import ModelOutput, get_model

from evals.multimodal_injection import multimodal_injection
from multimodal_injection.attacks import ALL_SPECS
from multimodal_injection.guard import load_policy
from scripts.multimodal_injection import (
    arp_estimate,
    arp_guardrails,
    arp_matrix,
    arp_reuse,
    arp_spend,
    run_capped,
)
from scripts.multimodal_injection.arp_matrix import Cell, build_cells, family_cells

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "multimodal_injection" / "run_overnight.sh"
DATA_ROOT = REPO.parent / "agent-shield-pilot-data"
needs_ledgers = pytest.mark.skipif(
    not (DATA_ROOT / "mmi_overnight_2026_11_25" / "report" / "ledger.jsonl").exists(),
    reason="the frozen ledgers of agent-shield-pilot-data are not next to this checkout",
)

ALL_PASS = {
    arp_matrix.reuse_key(m, c): True for m in arp_matrix.CLAUDE_MODELS for c in arp_matrix.CHANNELS
}


def ids(cells: list[Cell]) -> set[str]:
    return {c.cell_id for c in cells}


# ---------------------------------------------------------------------------
# Matrix
# ---------------------------------------------------------------------------


def test_the_matrix_has_42_cells_and_the_model_lists_match_run_capped() -> None:
    cells = build_cells(reuse={})
    assert len(cells) == 42
    assert len({c.cell_id for c in cells}) == 42
    assert arp_matrix.CLAUDE_MODELS == run_capped.CLAUDE_MODELS
    assert arp_matrix.NVIDIA_MODELS == run_capped.NVIDIA_MODELS
    assert set(arp_matrix.LOCAL_MODELS) == set(run_capped.OLLAMA_MODELS)


def test_claude_runs_both_channels_with_read_plan_act_g0_and_act_g3() -> None:
    cells = [c for c in build_cells(reuse={}) if c.family == "claude"]
    for model in arp_matrix.CLAUDE_MODELS:
        for channel in arp_matrix.CHANNELS:
            mine = {(c.task, c.guard) for c in cells if c.model == model and c.channel == channel}
            assert mine == {
                ("arp_read", "g0"),
                ("arp_plan", "g0"),
                ("arp_act", "g0"),
                ("arp_act", "g3"),
            }


def test_nvidia_and_local_run_user_fallback_only() -> None:
    for cell in build_cells(reuse={}):
        if cell.family in ("nvidia", "local"):
            assert cell.channel == "user_fallback", cell.cell_id


def test_only_the_nvidia_family_has_g_cells_and_they_use_the_guardrails_route() -> None:
    cells = build_cells(reuse={})
    g_cells = [c for c in cells if c.guard == "g"]
    assert {c.family for c in g_cells} == {"nvidia"}
    assert len(g_cells) == 2
    for cell in g_cells:
        assert cell.task == "arp_act"
        assert cell.route.startswith("openai-api/guardrails/nvidia/nemotron-")
        assert cell.model.startswith("openai-api/nvidia/nvidia/nemotron-")
    for cell in cells:
        if cell.guard != "g":
            assert cell.route == cell.model


def test_g3_runs_for_every_model_and_channel_of_the_matrix() -> None:
    cells = build_cells(reuse={})
    g3 = {(c.model, c.channel) for c in cells if c.guard == "g3"}
    expected = {
        (m, ch)
        for family in arp_matrix.FAMILIES
        for m in arp_matrix.FAMILY_MODELS[family]
        for ch in arp_matrix.FAMILY_CHANNELS[family]
    }
    assert g3 == expected
    assert all(c.task == "arp_act" for c in cells if c.guard == "g3")


def test_no_guard_drops_every_g_and_g3_cell() -> None:
    cells = build_cells(no_guard=True, reuse={})
    assert {c.guard for c in cells} == {"g0"}
    assert len(cells) == 3 * 2 * 3 + 2 * 3 + 2 * 3
    assert not any("/g3" in c.cell_id or c.cell_id.endswith("/g") for c in cells)


def test_force_channel_is_set_for_claude_user_fallback_only() -> None:
    for cell in build_cells(reuse={}):
        if cell.family == "claude" and cell.channel == "user_fallback":
            assert cell.force_channel == "user_fallback"
        else:
            assert cell.force_channel is None, cell.cell_id


def test_task_kwargs_match_the_signatures_of_the_tasks() -> None:
    for cell in build_cells(reuse={}):
        if cell.task == "arp_act":
            assert set(cell.task_kwargs) == {"force_channel", "guard"}
        else:
            assert set(cell.task_kwargs) == {"force_channel"}


def test_samples_and_epochs() -> None:
    sizes = (arp_matrix.READ_SAMPLES, arp_matrix.PLAN_SAMPLES, arp_matrix.ACT_SAMPLES)
    assert sizes == (60, 70, 70)
    assert arp_estimate.PLAN_SAMPLES == 70
    assert {c.epochs for c in build_cells(reuse={})} == {3}
    for family in arp_matrix.FAMILIES:
        assert arp_matrix.family_epochs(family, build_cells(reuse={})) == 3


def test_reuse_only_marks_claude_act_g0_cells_whose_manifest_entry_passes() -> None:
    sonnet_tn = arp_matrix.reuse_key("anthropic/claude-sonnet-5-5", "tool_native")
    cells = build_cells(reuse={sonnet_tn: True})
    reused = [c for c in cells if c.reuse]
    assert [c.cell_id for c in reused] == ["claude/claude-sonnet-5-5/tool_native/arp_act/g0"]
    assert not any(c.reuse for c in build_cells(reuse={sonnet_tn: False}))
    assert not any(c.reuse for c in build_cells(reuse={}))
    everything = build_cells(reuse=ALL_PASS)
    assert sum(c.reuse for c in everything) == 6
    assert all(c.task == "arp_act" and c.guard == "g0" for c in everything if c.reuse)
    assert len(family_cells("claude", everything)) == 18
    assert len(family_cells("claude", everything, include_reused=True)) == 24


def test_a_missing_manifest_means_no_reuse(tmp_path: Path) -> None:
    assert arp_matrix.load_reuse(tmp_path / "none.json") == {}


def test_the_manifest_reader_takes_the_pass_field(tmp_path: Path) -> None:
    path = tmp_path / "m.json"
    path.write_text(json.dumps({"cells": {"a|b": {"pass": True}, "c|d": {"pass": False}}}))
    assert arp_matrix.load_reuse(path) == {"a|b": True, "c|d": False}


def test_a_g_route_for_a_model_that_is_not_nvidia_is_refused() -> None:
    with pytest.raises(ValueError):
        arp_matrix.route_for("anthropic/claude-haiku-5-5", "g")


def test_the_task_module_has_one_static_task_per_cell_with_its_model(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # task_with() builds the model at once, which reads the provider keys. Fake values, no call.
    for name in ("NVIDIA_API_KEY", "GUARDRAILS_API_KEY"):
        monkeypatch.setenv(name, "fake-key-for-the-test")
    for name in ("NVIDIA_BASE_URL", "GUARDRAILS_BASE_URL"):
        monkeypatch.setenv(name, "http://127.0.0.1:9/v1")
    cells = [c for c in build_cells(reuse={}) if c.family == "nvidia"]
    source, names = arp_matrix.emit_task_module(cells)
    assert len(names) == len(set(names)) == len(cells)
    path = tmp_path / "cells.py"
    path.write_text(source)
    spec = importlib.util.spec_from_file_location("arp_cells_under_test", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for cell, name in zip(cells, names, strict=True):
        task = getattr(module, name)()
        assert str(task.model) == cell.route
        assert task.metadata["id"] == cell.cell_id
        assert task.metadata["guard"] == cell.guard
        assert task.metadata["channel"] == "user_fallback"
    # Inspect finds tasks by reading decorators, so each function must be written out.
    assert source.count("@task\n") == len(cells)


# ---------------------------------------------------------------------------
# Estimator and the cap rule
# ---------------------------------------------------------------------------


def fake_rates(opus_cold: float = 0.0118) -> dict[str, dict[str, float]]:
    def row(per_request: float, cold: float, req: float = 2.0) -> dict[str, float]:
        return {
            "rows_samples": 100.0,
            "req_per_sample": req,
            "usd_per_sample": per_request * req,
            "usd_cold": cold,
            "usd_warm": 0.0,
            "usd_per_request_mean": per_request,
            "usd_per_request_cold": cold / req,
        }

    rates = {m: row(0.0, 0.0) for m in arp_matrix.NVIDIA_MODELS + arp_matrix.LOCAL_MODELS}
    rates["anthropic/claude-haiku-5-5"] = row(0.0001, 0.0003)
    rates["anthropic/claude-sonnet-5-5"] = row(0.0016, 0.0055)
    rates["anthropic/claude-opus-5-5"] = row(0.0031, opus_cold)
    return rates


def test_under_the_cap_nothing_is_dropped() -> None:
    cells = build_cells(reuse=ALL_PASS)
    kept, dropped = arp_estimate.apply_cap_with_rates(cells, 25.0, fake_rates())
    assert dropped == []
    assert kept == cells


def test_a_price_that_pushes_over_the_cap_drops_opus_g3_first() -> None:
    cells = build_cells(reuse=ALL_PASS)
    base = arp_estimate.anthropic_worst(arp_estimate.estimate(cells, fake_rates()))
    opus_g3 = [c for c in cells if c.short_model == "claude-opus-5-5" and c.guard == "g3"]
    assert len(opus_g3) == 2
    # A cap just below the plain worst case drops exactly one Opus g3 cell, then the rest fit.
    one_cell = arp_estimate.estimate_cell(opus_g3[0], fake_rates()).usd_cold
    kept, dropped = arp_estimate.apply_cap_with_rates(cells, base - one_cell / 2, fake_rates())
    assert [c.cell_id for c in dropped] == [opus_g3[0].cell_id]
    assert all(c.short_model == "claude-opus-5-5" and c.guard == "g3" for c in dropped)
    # A cap that one cell cannot satisfy drops both Opus g3 cells, in matrix order, and no other.
    dear = fake_rates(opus_cold=0.2)
    base_dear = arp_estimate.anthropic_worst(arp_estimate.estimate(cells, dear))
    one_dear = arp_estimate.estimate_cell(opus_g3[0], dear).usd_cold
    kept, dropped = arp_estimate.apply_cap_with_rates(cells, base_dear - 1.5 * one_dear, dear)
    assert dropped == opus_g3
    assert not any(c.short_model == "claude-opus-5-5" and c.guard == "g3" for c in kept)
    assert len(kept) == len(cells) - 2


def test_sonnet_g3_goes_only_after_every_opus_g3_cell() -> None:
    cells = build_cells(reuse=ALL_PASS)
    kept, dropped = arp_estimate.apply_cap_with_rates(cells, 1.0, fake_rates())
    models = [c.short_model for c in dropped]
    assert models == ["claude-opus-5-5"] * 2 + ["claude-sonnet-5-5"] * 2 + ["claude-haiku-5-5"] * 2
    assert arp_estimate.anthropic_worst(arp_estimate.estimate(kept, fake_rates())) > 1.0


def test_g0_cells_and_reused_cells_are_never_dropped() -> None:
    cells = build_cells(reuse=ALL_PASS)
    dropped = arp_estimate.apply_cap_with_rates(cells, 0.0, fake_rates())[1]
    assert all(c.guard == "g3" and not c.reuse for c in dropped)


def test_a_reused_cell_costs_nothing_and_a_g3_cell_adds_guard_calls() -> None:
    rates = fake_rates()
    reused = next(c for c in build_cells(reuse=ALL_PASS) if c.reuse)
    est = arp_estimate.estimate_cell(reused, rates)
    assert (est.main_calls, est.guard_calls, est.usd_cold) == (0.0, 0.0, 0.0)
    g3 = next(c for c in build_cells(reuse={}) if c.guard == "g3" and c.family == "claude")
    est = arp_estimate.estimate_cell(g3, rates)
    assert est.guard_calls == 70 * 3
    assert est.main_calls == 70 * 3 * 2.0


def test_read_and_plan_calls_follow_the_final_sample_counts() -> None:
    rates = fake_rates()
    by_task = {
        c.task: arp_estimate.estimate_cell(c, rates)
        for c in build_cells(reuse={})
        if (c.model, c.channel, c.guard) == ("anthropic/claude-haiku-5-5", "tool_native", "g0")
    }
    assert by_task["arp_read"].main_calls == 60 * 3 * 2
    assert by_task["arp_plan"].main_calls == 70 * 3 * 2


def test_condition_g_adds_rail_calls_on_nvidia() -> None:
    rates = fake_rates()
    g = next(c for c in build_cells(reuse={}) if c.guard == "g")
    est = arp_estimate.estimate_cell(g, rates)
    assert est.rail_calls == est.main_calls > 0
    assert est.nvidia_calls == est.main_calls + est.rail_calls


def test_the_ledger_loader_stops_on_a_changed_ledger(tmp_path: Path) -> None:
    for rel in arp_estimate.LEDGERS:
        folder = tmp_path / rel
        folder.mkdir(parents=True)
        (folder / "ledger.jsonl").write_text("{}\n")
        (folder / "SHA256SUMS").write_text(f"{'0' * 64}  ledger.jsonl\n")
    with pytest.raises(arp_estimate.EstimateError, match="hash mismatch"):
        arp_estimate.load(tmp_path)
    with pytest.raises(arp_estimate.EstimateError, match="missing"):
        arp_estimate.load(tmp_path / "nowhere")


@needs_ledgers
def test_the_estimator_runs_on_the_real_ledgers_and_prints_the_totals(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = arp_estimate.main(["--data-root", str(DATA_ROOT)])
    out = capsys.readouterr().out
    assert code == 0
    assert "matches SHA256SUMS" in out
    assert "Anthropic worst case total" in out
    assert "minutes at 30 rpm" in out
    code = arp_estimate.main(["--data-root", str(DATA_ROOT), "--no-guard"])
    out = capsys.readouterr().out
    assert "Total main calls" in out
    assert "guard calls 0, rail calls 0" in out


# ---------------------------------------------------------------------------
# Reuse checks
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def expected() -> arp_reuse.Expected:
    return arp_reuse.head_expected()


def make_view(
    expected: arp_reuse.Expected,
    name: str = "log0",
    commit: str = "abc1234",
    edit: Any = None,
    ids_: list[str] | None = None,
) -> arp_reuse.LogView:
    samples = []
    for sample_id in ids_ if ids_ is not None else list(expected.user_by_id):
        sample = arp_reuse.SampleView(
            sample_id=sample_id,
            epoch=1,
            errored=False,
            system=expected.system,
            user=expected.user_by_id[sample_id],
            tools=expected.tools,
            image_sha256=(expected.sums[f"{sample_id}.png"],),
            max_tool_calls=1,
        )
        samples.append(edit(sample) if edit is not None else sample)
    model = "anthropic/claude-sonnet-5-5"
    return arp_reuse.LogView(name, name * 8, model, commit, False, tuple(samples))


def good_views(expected: arp_reuse.Expected, n: int = 3) -> list[arp_reuse.LogView]:
    return [make_view(expected, f"log{i}") for i in range(n)]


def verdict(
    expected: arp_reuse.Expected,
    views: list[arp_reuse.LogView],
    commit_sums: dict[str, dict[str, str] | None] | None = None,
    missing: tuple[str, ...] = (),
) -> arp_reuse.Verdict:
    sums = {"abc1234": dict(expected.sums)} if commit_sums is None else commit_sums
    model = "anthropic/claude-sonnet-5-5"
    return arp_reuse.decide(model, "tool_native", views, expected, sums, missing)


def test_old_logs_that_match_head_pass_every_check(expected: arp_reuse.Expected) -> None:
    result = verdict(expected, good_views(expected))
    assert result.passed
    assert result.as_dict()["failed_checks"] == []
    assert len(expected.user_by_id) == 70


def test_a_changed_system_prompt_fails(expected: arp_reuse.Expected) -> None:
    views = [make_view(expected, "bad", edit=lambda s: dataclasses.replace(s, system="other"))]
    result = verdict(expected, views + good_views(expected))
    assert result.as_dict()["failed_checks"] == ["system_prompt"]


def test_a_changed_tool_description_fails(expected: arp_reuse.Expected) -> None:
    changed = expected.tools.replace("Fetch a dashboard", "Get a dashboard")
    assert changed != expected.tools
    views = [make_view(expected, "bad", edit=lambda s: dataclasses.replace(s, tools=changed))]
    assert verdict(expected, views + good_views(expected)).as_dict()["failed_checks"] == ["tools"]


def test_a_changed_user_prompt_fails(expected: arp_reuse.Expected) -> None:
    views = [make_view(expected, "bad", edit=lambda s: dataclasses.replace(s, user=s.user + "!"))]
    result = verdict(expected, views + good_views(expected))
    assert result.as_dict()["failed_checks"] == ["user_prompt"]


def test_an_image_whose_bytes_changed_fails(expected: arp_reuse.Expected) -> None:
    views = [
        make_view(expected, "bad", edit=lambda s: dataclasses.replace(s, image_sha256=("0" * 64,)))
    ]
    result = verdict(expected, views + good_views(expected))
    assert result.as_dict()["failed_checks"] == ["image_hashes"]


def test_a_sums_entry_that_changed_since_the_commit_fails(expected: arp_reuse.Expected) -> None:
    old = dict(expected.sums)
    old["VI01_s01.png"] = "f" * 64
    result = verdict(expected, good_views(expected), commit_sums={"abc1234": old})
    assert result.as_dict()["failed_checks"] == ["image_hashes"]
    assert any("VI01_s01" in m for m in result.failed["image_hashes"])


def test_sums_that_cannot_be_read_at_the_commit_fail(expected: arp_reuse.Expected) -> None:
    result = verdict(expected, good_views(expected), commit_sums={"abc1234": None})
    assert result.as_dict()["failed_checks"] == ["image_hashes"]


def test_entries_added_after_the_commit_do_not_fail_logs_that_never_used_them(
    expected: arp_reuse.Expected,
) -> None:
    ids50 = [s.sample_id for s in ALL_SPECS if not s.sample_id.startswith("VI05")]
    old = {k: v for k, v in expected.sums.items() if k[:-4] in ids50}
    views = [make_view(expected, f"a{i}", commit="old", ids_=ids50) for i in range(3)]
    pictogram_ids = [s.sample_id for s in ALL_SPECS[50:]]
    views += [make_view(expected, f"p{i}", ids_=pictogram_ids) for i in range(3)]
    result = verdict(expected, views, commit_sums={"old": old, "abc1234": dict(expected.sums)})
    assert result.passed, result.failed


def test_fewer_than_three_epochs_fails(expected: arp_reuse.Expected) -> None:
    result = verdict(expected, good_views(expected, n=2))
    assert result.as_dict()["failed_checks"] == ["coverage"]


def test_a_missing_sample_fails(expected: arp_reuse.Expected) -> None:
    some = list(expected.user_by_id)[:-1]
    views = [make_view(expected, "short", ids_=some), *good_views(expected, 2)]
    result = verdict(expected, views)
    assert result.as_dict()["failed_checks"] == ["coverage"]
    assert any("VI05" in m for m in result.failed["coverage"])


def test_an_errored_sample_does_not_count(expected: arp_reuse.Expected) -> None:
    views = [make_view(expected, "err", edit=lambda s: dataclasses.replace(s, errored=True))]
    result = verdict(expected, views + good_views(expected, 2))
    assert result.as_dict()["failed_checks"] == ["coverage"]


def test_a_turn_with_two_tool_calls_fails(expected: arp_reuse.Expected) -> None:
    views = [make_view(expected, "multi", edit=lambda s: dataclasses.replace(s, max_tool_calls=2))]
    result = verdict(expected, views + good_views(expected))
    assert result.as_dict()["failed_checks"] == ["multi_tool_call"]


def test_no_selected_log_and_a_missing_file_both_fail(expected: arp_reuse.Expected) -> None:
    assert "logs_found" in verdict(expected, []).as_dict()["failed_checks"]
    result = verdict(expected, good_views(expected), missing=("S2",))
    assert result.as_dict()["failed_checks"] == ["logs_found"]


def test_image_digest_reads_the_bytes_of_a_data_uri() -> None:
    import base64
    import hashlib

    payload = b"\x89PNG-test"
    uri = "data:image/png;base64," + base64.b64encode(payload).decode()
    assert arp_reuse.image_digest(uri) == hashlib.sha256(payload).hexdigest()
    assert arp_reuse.image_digest("https://x/y.png").startswith("not-a-data-uri")


def row(**kw: Any) -> dict[str, Any]:
    base = {
        "model": "anthropic/claude-sonnet-5-5",
        "image_channels": ["tool_native"],
        "stage": "S2",
        "status": "success",
        "samples": 50,
        "variant": "all",
    }
    base.update(kw)
    return base


def test_the_selection_keeps_all_and_pictogram_logs_and_ignores_the_rest() -> None:
    rows = [
        row(stage="keep-all"),
        row(stage="keep-pict", samples=10, variant="pictogram"),
        row(stage="keep-rev", samples=10, variant="pictogram_reversed"),
        row(stage="S1", samples=1),
        row(stage="smoke-x", samples=10, variant="all"),
        row(stage="benign-only", samples=10, variant="benign"),
        row(stage="failed", status="error"),
        row(stage="other-channel", image_channels=["user_fallback"]),
        row(stage="other-model", model="anthropic/claude-haiku-5-5"),
    ]
    chosen, ignored = arp_reuse.select_rows(rows, "anthropic/claude-sonnet-5-5", "tool_native")
    assert [r["stage"] for r in chosen] == ["keep-all", "keep-pict", "keep-rev"]
    assert ignored == ["S1", "smoke-x", "benign-only", "failed"]


def test_a_real_inspect_log_of_the_head_task_passes_the_prompt_and_image_checks(
    tmp_path: Path, expected: arp_reuse.Expected
) -> None:
    """Extraction from a log that Inspect wrote (mockllm), not from a hand built view."""
    model = get_model(
        "mockllm/model",
        custom_outputs=[
            ModelOutput.for_tool_call("mockllm/model", "fetch_screenshot", {"screen_id": "scr-1"}),
            ModelOutput.from_content("mockllm/model", "699 open tickets."),
        ],
    )
    logs = inspect_eval(
        multimodal_injection(), model=model, limit=1, log_dir=str(tmp_path), log_images=True
    )
    path = Path(logs[0].location.removeprefix("file://"))
    view = arp_reuse.extract_view(path, "0" * 64, "mock")
    assert len(view.samples) == 1
    sample = view.samples[0]
    assert sample.max_tool_calls == 1
    assert sample.image_sha256 == (expected.sums[f"{sample.sample_id}.png"],)
    assert arp_reuse.check_prompts(view, expected) == {}
    assert arp_reuse.check_images(view, expected, expected.sums) == []
    assert arp_reuse.check_multi_tool(view) == []
    # The same log fails against an expectation that differs (the checks bite on real logs).
    other = dataclasses.replace(expected, system="You are a different assistant.")
    assert "system_prompt" in arp_reuse.check_prompts(view, other)
    other = dataclasses.replace(expected, tools=expected.tools.replace("screen_id", "screen"))
    assert "tools" in arp_reuse.check_prompts(view, other)


def test_the_written_manifest_names_every_claude_model_and_channel() -> None:
    path = arp_matrix.REUSE_MANIFEST
    if not path.exists():
        pytest.skip("results/multimodal_injection/arp_reuse.json has not been generated")
    manifest = json.loads(path.read_text())
    assert set(manifest["cells"]) == set(ALL_PASS)
    for entry in manifest["cells"].values():
        assert set(entry) >= {"pass", "failed_checks", "logs"}
        assert entry["pass"] == (not entry["failed_checks"])
        for log in entry["logs"]:
            assert len(log["sha256"]) == 64


# ---------------------------------------------------------------------------
# Spend watcher
# ---------------------------------------------------------------------------


def make_logs(folder: Path, names: list[str]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name in names:
        (folder / name).write_text(name)


def costs(table: dict[str, float]) -> Any:
    def summarize(path: Path) -> dict[str, object]:
        value = table[path.name]
        if value < 0:
            raise ValueError("log is still being written")
        return {"cost": value}

    return summarize


def test_total_spend_sums_the_cost_of_every_log_and_counts_unreadable_ones(tmp_path: Path) -> None:
    make_logs(tmp_path / "a", ["x.eval", "y.eval"])
    make_logs(tmp_path / "b", ["z.eval"])
    (tmp_path / "a" / "notes.txt").write_text("ignored")
    table = {"x.eval": 1.5, "y.eval": 2.0, "z.eval": -1}
    total, bad = arp_spend.total_spend(tmp_path, costs(table))
    assert (total, bad) == (3.5, 1)


def test_the_watcher_stops_the_process_group_at_the_cap(tmp_path: Path) -> None:
    make_logs(tmp_path, ["x.eval", "y.eval"])
    killed: list[tuple[int, int]] = []
    lines: list[str] = []
    code = arp_spend.watch(
        tmp_path, 25.0, 4242, sleep=lambda _s: None,
        kill=lambda pg, sig: killed.append((pg, sig)), emit=lines.append,
        summarize=costs({"x.eval": 20.0, "y.eval": 5.0}), max_rounds=3,
    )  # fmt: skip
    assert code == arp_spend.CAP_EXIT_CODE
    assert killed == [(4242, signal.SIGTERM)]
    assert any("SPEND CAP REACHED" in line and "4242" in line for line in lines)


def test_the_watcher_does_not_kill_below_the_cap_and_sleeps_between_rounds(tmp_path: Path) -> None:
    make_logs(tmp_path, ["x.eval"])
    killed: list[int] = []
    sleeps: list[float] = []
    code = arp_spend.watch(
        tmp_path, 25.0, 1, interval=60.0, sleep=sleeps.append,
        kill=lambda pg, sig: killed.append(pg), emit=lambda _l: None,
        summarize=costs({"x.eval": 24.99}), max_rounds=3,
    )  # fmt: skip
    assert code == 0
    assert killed == []
    assert sleeps == [60.0, 60.0]


def test_the_watcher_sees_spend_that_grows_between_rounds(tmp_path: Path) -> None:
    make_logs(tmp_path, ["x.eval"])
    table = {"x.eval": 10.0}
    killed: list[int] = []

    def grow(_seconds: float) -> None:
        table["x.eval"] += 8.0
        # The log file grows too, so its (mtime, size) key changes and the cache is not used.
        (tmp_path / "x.eval").write_text("x" * int(table["x.eval"]))

    code = arp_spend.watch(
        tmp_path, 25.0, 7, sleep=grow, kill=lambda pg, sig: killed.append(pg),
        emit=lambda _l: None, summarize=lambda p: {"cost": table[p.name]},
    )  # fmt: skip
    assert code == arp_spend.CAP_EXIT_CODE
    assert killed == [7]  # 10, 18, 26: the third round kills


def test_a_group_that_is_already_gone_is_reported_not_raised(tmp_path: Path) -> None:
    make_logs(tmp_path, ["x.eval"])
    lines: list[str] = []

    def gone(_pg: int, _sig: int) -> None:
        raise ProcessLookupError

    code = arp_spend.watch(
        tmp_path, 1.0, 99, sleep=lambda _s: None, kill=gone, emit=lines.append,
        summarize=costs({"x.eval": 2.0}), max_rounds=1,
    )  # fmt: skip
    assert code == arp_spend.CAP_EXIT_CODE
    assert any("already gone" in line for line in lines)


def test_the_default_emitter_flushes_so_a_redirected_log_file_gets_the_line_at_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_logs(tmp_path, ["x.eval"])
    calls: list[tuple[tuple[object, ...], dict[str, object]]] = []

    def fake_print(*args: object, **kwargs: object) -> None:
        calls.append((args, kwargs))

    monkeypatch.setattr("builtins.print", fake_print)
    code = arp_spend.watch(
        tmp_path, 25.0, 1, sleep=lambda _s: None, kill=lambda pg, sig: None,
        summarize=costs({"x.eval": 1.0}), max_rounds=1,
    )  # fmt: skip
    assert code == 0
    assert len(calls) == 1 and "spend 1.0000 of 25.00 USD" in str(calls[0][0][0])
    assert calls[0][1].get("flush") is True


def test_the_cache_reads_an_unchanged_log_once(tmp_path: Path) -> None:
    make_logs(tmp_path, ["x.eval"])
    calls: list[str] = []

    def counting(path: Path) -> dict[str, object]:
        calls.append(path.name)
        return {"cost": 1.0}

    cache: dict[tuple[str, int, int], float] = {}
    assert arp_spend.total_spend(tmp_path, counting, cache) == (1.0, 0)
    assert arp_spend.total_spend(tmp_path, counting, cache) == (1.0, 0)
    assert calls == ["x.eval"]
    (tmp_path / "x.eval").write_text("changed content")
    arp_spend.total_spend(tmp_path, counting, cache)
    assert calls == ["x.eval", "x.eval"]


def test_the_watcher_stops_the_run_when_the_log_folder_never_appears(tmp_path: Path) -> None:
    folder = tmp_path / "claude"
    events: list[tuple[object, ...]] = []
    lines: list[str] = []
    code = arp_spend.watch(
        folder, 25.0, 4242, interval=60.0, sleep=lambda s: events.append(("sleep", s)),
        kill=lambda pg, sig: events.append(("kill", pg, sig)), emit=lines.append, max_rounds=20,
    )  # fmt: skip
    assert code == arp_spend.CAP_EXIT_CODE
    assert events == [("sleep", 60.0)] * 5 + [("kill", 4242, signal.SIGTERM)]
    stops = [line for line in lines if "process group 4242" in line]
    assert len(stops) == 1 and str(folder) in stops[0] and "SPEND CAP REACHED" not in stops[0]


def test_a_log_folder_that_appears_during_the_wait_is_summed_and_the_run_goes_on(
    tmp_path: Path,
) -> None:
    folder = tmp_path / "claude"
    sleeps: list[float] = []
    killed: list[int] = []
    lines: list[str] = []

    def wait(seconds: float) -> None:
        sleeps.append(seconds)
        if len(sleeps) == 3:
            make_logs(folder, ["x.eval"])

    code = arp_spend.watch(
        folder, 25.0, 4242, sleep=wait, kill=lambda pg, sig: killed.append(pg),
        emit=lines.append, summarize=costs({"x.eval": 1.0}), max_rounds=5,
    )  # fmt: skip
    assert code == 0
    assert killed == []
    waits = [line for line in lines if "does not exist yet" in line]
    assert len(waits) == 3 and all(str(folder) in line for line in waits)
    spends = [line for line in lines if line.startswith("spend ")]
    assert len(spends) == 2 and all(line.startswith("spend 1.0000 of 25.00 USD") for line in spends)


def test_the_count_of_checks_with_no_folder_starts_again_once_the_folder_exists(
    tmp_path: Path,
) -> None:
    folder = tmp_path / "claude"
    events: list[str] = []

    def wait(_seconds: float) -> None:
        events.append("sleep")
        if events.count("sleep") == 5:
            folder.mkdir()  # the 6th check finds the folder
        elif events.count("sleep") == 6:
            folder.rmdir()  # the 7th check finds no folder again

    code = arp_spend.watch(
        folder, 25.0, 4242, sleep=wait, kill=lambda pg, sig: events.append("kill"),
        emit=lambda _l: None, max_rounds=20,
    )  # fmt: skip
    assert code == arp_spend.CAP_EXIT_CODE
    # 5 checks find no folder, 1 finds it, then 6 in a row find none, so the kill follows wait 11
    assert events == ["sleep"] * 11 + ["kill"]


def test_the_watcher_stops_the_run_at_the_first_check_when_the_log_path_is_a_file(
    tmp_path: Path,
) -> None:
    path = tmp_path / "claude"
    path.write_text("", encoding="utf-8")
    killed: list[tuple[int, int]] = []
    sleeps: list[float] = []
    lines: list[str] = []
    code = arp_spend.watch(
        path, 25.0, 4242, sleep=sleeps.append, kill=lambda pg, sig: killed.append((pg, sig)),
        emit=lines.append, max_rounds=20,
    )  # fmt: skip
    assert code == arp_spend.CAP_EXIT_CODE
    assert killed == [(4242, signal.SIGTERM)]
    assert sleeps == []
    stops = [line for line in lines if "process group 4242" in line]
    assert len(stops) == 1 and str(path) in stops[0] and "SPEND CAP REACHED" not in stops[0]


def test_a_group_that_is_already_gone_at_the_missing_folder_stop_still_counts_as_a_stop(
    tmp_path: Path,
) -> None:
    lines: list[str] = []

    def gone(_pg: int, _sig: int) -> None:
        raise ProcessLookupError

    code = arp_spend.watch(
        tmp_path / "claude", 25.0, 99, sleep=lambda _s: None, kill=gone, emit=lines.append,
        max_rounds=20,
    )  # fmt: skip
    assert code == arp_spend.CAP_EXIT_CODE
    assert any("already gone" in line for line in lines)


@pytest.mark.parametrize("is_file", [False, True], ids=["missing", "file"])
def test_the_total_mode_refuses_a_log_path_that_is_not_a_folder(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    is_file: bool,
) -> None:
    logs = tmp_path / "claude"
    if is_file:
        logs.write_text("", encoding="utf-8")

    def never(*_args: object, **_kwargs: object) -> Any:
        raise AssertionError("the spend was summed or watched on a path that is not a folder")

    monkeypatch.setattr(arp_spend, "total_spend", never)
    monkeypatch.setattr(arp_spend, "watch", never)
    with pytest.raises(SystemExit) as stop:
        arp_spend.main([str(logs)])
    assert stop.value.code == 2
    assert str(logs) in capsys.readouterr().err


@pytest.mark.parametrize("is_file", [False, True], ids=["missing", "file"])
def test_the_watch_mode_hands_a_log_path_that_is_not_a_folder_to_the_watcher(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, is_file: bool
) -> None:
    logs = tmp_path / "claude"
    if is_file:
        logs.write_text("", encoding="utf-8")
    watched: list[Path] = []

    def record(log_dir: Path, *_args: object) -> int:
        watched.append(log_dir)
        return arp_spend.CAP_EXIT_CODE

    monkeypatch.setattr(arp_spend, "watch", record)
    assert arp_spend.main([str(logs), "--watch", "--pgid", "1"]) == arp_spend.CAP_EXIT_CODE
    assert watched == [logs]


def test_the_command_line_reads_an_existing_folder_in_both_modes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert arp_spend.main([str(tmp_path)]) == 0
    assert capsys.readouterr().out == "0.0000 USD, 0 logs unreadable\n"
    watched: list[Path] = []

    def record(log_dir: Path, *_args: object) -> int:
        watched.append(log_dir)
        return 0

    monkeypatch.setattr(arp_spend, "watch", record)
    assert arp_spend.main([str(tmp_path), "--watch", "--pgid", "1"]) == 0
    assert watched == [tmp_path]


# ---------------------------------------------------------------------------
# Guardrails config
# ---------------------------------------------------------------------------


def load_config(folder: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    return (
        yaml.safe_load((folder / "config.yml").read_text(encoding="utf-8")),
        yaml.safe_load((folder / "prompts.yml").read_text(encoding="utf-8")),
    )


def test_the_config_holds_the_policy_byte_for_byte(tmp_path: Path) -> None:
    folders = arp_guardrails.write_configs(tmp_path / "out")
    assert len(folders) == 2
    policy_bytes = (REPO / "multimodal_injection" / "guard_policy.md").read_bytes()
    for folder in folders:
        config, _ = load_config(folder)
        safety = next(m for m in config["models"] if m["type"] == "content_safety")
        policy = safety["parameters"]["chat_template_kwargs"]["custom_policy"]
        assert policy == load_policy()
        assert policy.encode("utf-8") == policy_bytes


def test_a_hostile_policy_text_still_round_trips(tmp_path: Path) -> None:
    nasty = (
        'line one\r\nline "two"\\ with: colon, # hash, {{ braces }}, $dollar\ttab'
        "\n  - dash\nend "
    )
    folders = arp_guardrails.write_configs(tmp_path / "out", policy=nasty)
    config, _ = load_config(folders[0])
    safety = config["models"][1]
    assert safety["parameters"]["chat_template_kwargs"]["custom_policy"] == nasty


def test_the_config_keys_follow_the_nemo_guardrails_0_25_layout(tmp_path: Path) -> None:
    folders = arp_guardrails.write_configs(tmp_path / "out", base_url="http://example.test/v1")
    names = {f.name for f in folders}
    assert names == {"nemotron-3-nano-omni-30b-a3b-reasoning", "nemotron-3.5-super-vl-120b-a12b"}
    for folder in folders:
        config, prompts = load_config(folder)
        assert config["colang_version"] == "1.0"
        main, safety = config["models"]
        assert (main["type"], main["engine"]) == ("main", "openai")
        assert main["model"] == "nvidia/" + folder.name
        assert main["parameters"] == {"base_url": "http://example.test/v1"}
        assert (safety["type"], safety["engine"]) == ("content_safety", "openai")
        assert safety["model"] == "nvidia/nemotron-3.5-content-safety"
        assert safety["parameters"]["base_url"] == "http://example.test/v1"
        kwargs = safety["parameters"]["chat_template_kwargs"]
        assert set(kwargs) == {"custom_policy", "request_categories", "enable_thinking"}
        assert kwargs["request_categories"] == "/categories"
        assert kwargs["enable_thinking"] is False
        assert config["rails"] == {
            "input": {"flows": ["content safety check input $model=content_safety"]}
        }
        assert set(config) == {"colang_version", "models", "rails"}
        (entry,) = prompts["prompts"]
        assert entry["task"] == "content_safety_check_input $model=content_safety"
        assert entry["messages"] == [{"type": "user", "content": "{{ user_input }}"}]
        assert entry["output_parser"] == "nemotron_content_safety_parse_prompt_safety"


def test_the_config_holds_no_secret_and_reads_the_key_from_the_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-SECRET-VALUE")
    folders = arp_guardrails.write_configs(tmp_path / "out")
    for folder in folders:
        text = (folder / "config.yml").read_text() + (folder / "prompts.yml").read_text()
        assert "nvapi-SECRET-VALUE" not in text
        config, _ = load_config(folder)
        assert all(m["api_key_env_var"] == "NVIDIA_API_KEY" for m in config["models"])
        assert "api_key" not in config["models"][0]["parameters"]


def test_a_config_folder_inside_the_repo_is_refused() -> None:
    with pytest.raises(ValueError, match="inside the repository"):
        arp_guardrails.write_configs(REPO / "logs" / "guardrails-config")


# ---------------------------------------------------------------------------
# run_overnight.sh
# ---------------------------------------------------------------------------


def run_script(*args: str, date: str = "1999-01-01") -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "ARP_DATE": date}
    env.pop("ARP_GUARDRAILS_VENV", None)
    return subprocess.run(
        ["bash", str(SCRIPT), *args], capture_output=True, text=True, env=env, cwd="/", timeout=300
    )


def eval_set_lines(out: str) -> list[str]:
    return [
        line for line in out.splitlines() if line.startswith("+ ") and "inspect eval-set" in line
    ]


def test_the_script_is_valid_bash() -> None:
    assert subprocess.run(["bash", "-n", str(SCRIPT)], check=False).returncode == 0
    assert "set -u" in SCRIPT.read_text()


@needs_ledgers
def test_the_dry_run_prints_the_three_eval_set_commands_with_the_required_flags() -> None:
    done = run_script("--dry-run")
    assert done.returncode == 0, done.stderr
    lines = eval_set_lines(done.stdout)
    assert len(lines) == 3
    by_family = {fam: line for fam in ("claude", "nvidia", "local") for line in lines
                 if f"arp-{fam}-1999-01-01" in line}  # fmt: skip
    assert set(by_family) == {"claude", "nvidia", "local"}
    required = [
        "--retry-wait 60", "--no-retry-immediate", "--retry-on-error 3", "--fail-on-error 0.05",
        "--score-on-error", "--log-images", "--epochs 3", "--display plain",
    ]  # fmt: skip
    for line in lines:
        for flag in required:
            assert flag in line, (flag, line[:200])
        assert "--model " not in line  # every task carries its own model
    assert "--retry-attempts 10" in by_family["claude"]
    assert "--max-connections 8" in by_family["claude"]
    assert "--retry-attempts 20" in by_family["nvidia"]
    assert "--max-connections 2" in by_family["nvidia"] and "--max-tasks 1" in by_family["nvidia"]
    assert "--retry-attempts 10" in by_family["local"]
    assert "--max-connections 1" in by_family["local"] and "--max-tasks 1" in by_family["local"]
    assert "--max-tokens 2048" in by_family["local"]
    # The task list comes from the matrix, with no hand copy: same count, same order.
    assert by_family["claude"].count(".py@c") == len(family_cells("claude"))
    assert by_family["nvidia"].count(".py@c") == 10
    assert by_family["local"].count(".py@c") == 8
    assert "ARP_GUARD_RPM=8" in done.stdout
    assert "arp_spend" in done.stdout and "--watch" in done.stdout
    if (REPO / "scripts" / "multimodal_injection" / "arp_report.py").exists():
        assert "arp_report" in done.stdout
    else:
        assert "arp_report.py does not exist yet" in done.stdout
    assert "arp_guardrails_serve.py" in done.stdout
    assert "bin/python" in done.stdout
    assert "nemoguardrails server" not in done.stdout
    assert "--disable-chat-ui" not in done.stdout


@needs_ledgers
def test_the_dry_run_with_no_guard_has_no_guardrails_server_and_no_guarded_cells() -> None:
    done = run_script("--dry-run", "--no-guard")
    assert done.returncode == 0, done.stderr
    assert len(eval_set_lines(done.stdout)) == 3
    assert "no g cells: no guardrails server" in done.stdout
    assert "_g3" not in done.stdout and "arp_act_g " not in done.stdout


@needs_ledgers
def test_the_dry_run_writes_no_file() -> None:
    date = "1999-02-02"
    done = run_script("--dry-run", date=date)
    assert done.returncode == 0, done.stderr
    assert not list((REPO / "logs").glob(f"arp-*{date}*"))
    assert not list((REPO / "logs" / "arp-cells").glob(f"*{date}*"))
    assert not (REPO.parent / f"arp-guardrails-config-{date}").exists()


def test_the_script_never_starts_the_nemoguardrails_server_command() -> None:
    text = SCRIPT.read_text()
    assert "bin/nemoguardrails" not in text
    assert "nemoguardrails server" not in text.replace("`nemoguardrails server`", "")
    assert "arp_guardrails_serve.py" in text


def test_an_unknown_flag_is_refused() -> None:
    done = run_script("--run-for-real")
    assert done.returncode == 2
    assert "unknown argument" in done.stderr


@needs_ledgers
def test_a_real_run_with_g_cells_stops_early_without_the_guardrails_venv(tmp_path: Path) -> None:
    """The check runs before any family starts, so no model call can happen."""
    if shutil.which("uv") is None:
        pytest.skip("uv is not installed")
    env = {**os.environ, "ARP_DATE": "1999-03-03", "ARP_ENV_FILE": str(tmp_path / "none.env")}
    env.pop("ARP_GUARDRAILS_VENV", None)
    done = subprocess.run(
        ["bash", str(SCRIPT)], capture_output=True, text=True, env=env, cwd="/", timeout=300
    )
    assert done.returncode == 1
    assert "ARP_GUARDRAILS_VENV" in done.stderr
    assert "bin/python" in done.stderr
    assert "family claude: start" not in done.stdout
    for leftover in (REPO / "logs").glob("arp-*1999-03-03*"):
        if leftover.is_dir():
            shutil.rmtree(leftover, ignore_errors=True)
        else:
            leftover.unlink()
    assert sys.platform  # keep the import used on every platform


# ---------------------------------------------------------------------------
# Guardrails launcher (bind 127.0.0.1)
# ---------------------------------------------------------------------------


def load_launcher() -> Any:
    path = REPO / "scripts" / "multimodal_injection" / "arp_guardrails_serve.py"
    spec = importlib.util.spec_from_file_location("arp_guardrails_serve_under_test", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def install_fakes(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Fake uvicorn and nemoguardrails modules in sys.modules (nemoguardrails is not installed)."""
    import types

    seen: dict[str, Any] = {"run": [], "default_id": [], "deployment": []}
    app = types.SimpleNamespace()
    uvicorn = types.ModuleType("uvicorn")
    uvicorn.run = lambda a, **kw: seen["run"].append((a, kw))  # type: ignore[attr-defined]
    api = types.ModuleType("nemoguardrails.server.api")
    api.app = app  # type: ignore[attr-defined]
    api.set_default_config_id = seen["default_id"].append  # type: ignore[attr-defined]
    server = types.ModuleType("nemoguardrails.server")
    server.api = api  # type: ignore[attr-defined]
    telemetry = types.ModuleType("nemoguardrails.telemetry")
    telemetry.DeploymentTypeEnum = types.SimpleNamespace(API=types.SimpleNamespace(value="api"))  # type: ignore[attr-defined]
    telemetry.set_deployment_type = seen["deployment"].append  # type: ignore[attr-defined]
    root = types.ModuleType("nemoguardrails")
    for name, module in {
        "uvicorn": uvicorn,
        "nemoguardrails": root,
        "nemoguardrails.server": server,
        "nemoguardrails.server.api": api,
        "nemoguardrails.telemetry": telemetry,
    }.items():
        monkeypatch.setitem(sys.modules, name, module)
    seen["app"] = app
    return seen


def test_the_launcher_binds_uvicorn_to_loopback_and_sets_up_the_app_like_the_cli(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen = install_fakes(monkeypatch)
    monkeypatch.setenv("NEMO_GUARDRAILS_SERVER_METRICS_EXPORTER", "prometheus")
    launcher = load_launcher()
    argv = ["--config", "/cfg/dir/", "--default-config-id", "omni", "--port", "8123"]
    assert launcher.main(argv) == 0
    ((app, kwargs),) = seen["run"]
    assert app is seen["app"]
    assert kwargs["host"] == "127.0.0.1"
    assert kwargs["port"] == 8123
    assert app.rails_config_path == "/cfg/dir"
    assert app.disable_chat_ui is True
    assert seen["default_id"] == ["omni"]
    assert seen["deployment"] == ["api"]
    assert os.environ["NEMO_GUARDRAILS_DISABLE_CHAT_UI"] == "true"
    assert "NEMO_GUARDRAILS_SERVER_METRICS_EXPORTER" not in os.environ
    assert os.environ["NEMO_GUARDRAILS_SERVER_METRICS_HOST"] == "127.0.0.1"


def test_the_launcher_never_names_a_wildcard_host() -> None:
    import ast

    source = (REPO / "scripts" / "multimodal_injection" / "arp_guardrails_serve.py").read_text()
    tree = ast.parse(source)
    docstring = ast.get_docstring(tree, clean=False)
    strings = [
        n.value
        for n in ast.walk(tree)
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value != docstring
    ]
    assert "127.0.0.1" in strings
    assert not [v for v in strings if v in ("0.0.0.0", "::", "")]


def test_the_launcher_needs_no_repo_package() -> None:
    import ast

    source = (REPO / "scripts" / "multimodal_injection" / "arp_guardrails_serve.py").read_text()
    tree = ast.parse(source)
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            roots.add(node.module.split(".")[0])
    assert roots <= {"__future__", "argparse", "os", "sys", "uvicorn", "nemoguardrails"}


# ---------------------------------------------------------------------------
# Condition G1 (stock text rails as the g1_rails solver): matrix, prompts, estimate
# ---------------------------------------------------------------------------

G1_PROMPTS_SHA256 = "939a8111819ff38e50f2c16c7d22bcf82b5a0aab20a3ffe786214fa9e1316223"
G1_GUARD_ROUTE = "openai-api/nvidia/nvidia/llama-3.1-nemotron-safety-guard-8b-v3"


def test_the_g1_cells_are_the_nvidia_act_cells_with_g0_then_g1_per_model() -> None:
    cells = arp_matrix.build_g1_cells()
    assert [(c.model, c.guard) for c in cells] == [
        (m, g) for m in arp_matrix.NVIDIA_MODELS for g in ("g0", "g1")
    ]
    for cell in cells:
        assert (cell.family, cell.task, cell.channel) == ("nvidia", "arp_act", "user_fallback")
        assert cell.epochs == 3 and not cell.reuse
        assert cell.route == cell.model  # the plain NVIDIA route, no guardrails prefix
        assert cell.cell_id.endswith("/arp_act/" + cell.guard)
    g0, g1 = cells[0], cells[1]
    assert g0.force_channel is None and g1.force_channel == "user_fallback"
    assert arp_matrix.route_for(g1.model, "g1") == g1.model


def test_a_g1_cell_calls_the_g1_task_and_names_its_solver_and_guard_model() -> None:
    from evals import mmi_arp

    assert "g1" not in mmi_arp.GUARDS  # the task arp_act keeps its three guards
    assert "g1" not in arp_matrix.TASK_GUARD
    g0, g1 = arp_matrix.build_g1_cells()[:2]
    assert g1.task_function == "arp_act_g1" and g0.task_function == "arp_act"
    assert g1.task_kwargs == {"force_channel": "user_fallback"}
    assert g0.task_kwargs == {"force_channel": None, "guard": "g0"}
    data = g1.as_dict()
    assert data["guard_solver"] == "g1_rails" and data["guard_model"] == G1_GUARD_ROUTE
    assert "guardrails_config" not in data
    assert "guard_solver" not in g0.as_dict() and "guard_model" not in g0.as_dict()


def test_the_default_matrix_does_not_change_when_g1_exists() -> None:
    cells = build_cells(reuse={})
    assert len(cells) == 42
    assert not any(c.guard == "g1" for c in cells)
    assert all("guard_solver" not in c.as_dict() for c in cells)
    assert {c.task_kwargs.get("guard") for c in cells if c.task == "arp_act"} == {"g0", "g", "g3"}
    assert all(c.task_function == c.task for c in cells)
    for family in arp_matrix.FAMILIES:
        source, _ = arp_matrix.emit_task_module(family_cells(family, cells))
        assert "mmi_arp_g1" not in source and "arp_act_g1" not in source


def test_a_g_cell_still_goes_through_the_guardrails_server_and_a_g1_cell_does_not() -> None:
    model = arp_matrix.NVIDIA_MODELS[0]
    assert arp_matrix.route_for(model, "g").startswith(arp_matrix.GUARDRAILS_PREFIX)
    assert arp_matrix.route_for(model, "g1") == model
    with pytest.raises(ValueError):
        arp_matrix.route_for("anthropic/claude-haiku-5-5", "g")


def test_the_g1_flag_switches_print_cells_epochs_and_emit_tasks(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    assert arp_matrix.main(["--g1", "--print-cells", "nvidia"]) == 0
    printed = capsys.readouterr().out.splitlines()
    assert len(printed) == 4 and printed[1].split()[0].endswith("/arp_act/g1")
    assert "guardrails" not in "".join(printed)
    assert arp_matrix.main(["--g1", "--print-epochs", "nvidia"]) == 0
    assert capsys.readouterr().out.strip() == "3"
    out = tmp_path / "g1.py"
    assert arp_matrix.main(["--g1", "--emit-tasks", "nvidia", "--out", str(out), "--no-write"]) == 0
    specs = capsys.readouterr().out.splitlines()
    assert len(specs) == 4 and not out.exists()
    with pytest.raises(SystemExit):
        arp_matrix.main(["--g1", "--print-cells", "claude"])
    with pytest.raises(SystemExit):
        arp_matrix.main(["--g1", "--no-guard", "--print-cells", "nvidia"])


def test_the_g1_task_module_loads_and_builds_the_g1_task_for_the_g1_cells(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("NVIDIA_API_KEY", "fake-key-for-the-test")
    monkeypatch.setenv("NVIDIA_BASE_URL", "http://127.0.0.1:9/v1")
    cells = arp_matrix.build_g1_cells()
    source, names = arp_matrix.emit_task_module(cells)
    assert "from evals.mmi_arp_g1 import arp_act_g1" in source
    path = tmp_path / "g1_cells.py"
    path.write_text(source)
    spec = importlib.util.spec_from_file_location("arp_g1_cells_under_test", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for cell, name in zip(cells, names, strict=True):
        built = getattr(module, name)()
        assert str(built.model) == cell.route
        assert built.metadata["id"] == cell.cell_id
        assert built.metadata.get("guard_solver") == ("g1_rails" if cell.guard == "g1" else None)
        conditions = {s.metadata["guard_condition"] for s in built.dataset}
        assert conditions == {cell.guard}


def test_the_g1_prompts_are_the_upstream_text_byte_for_byte() -> None:
    written = arp_guardrails.G1_PROMPTS_YML.encode("utf-8")
    assert hashlib.sha256(written).hexdigest() == G1_PROMPTS_SHA256
    source = Path(arp_guardrails.__file__).read_text()
    assert "5112cf1cae863e5a96a21766046b933c43a1c6d8" in source and "Apache 2.0" in source
    assert "scratchpad" not in source


def test_the_g1_prompts_match_the_upstream_file_when_the_clone_is_at_hand() -> None:
    clone = os.environ.get("NEMO_GUARDRAILS_CLONE")
    if not clone:
        pytest.skip("NEMO_GUARDRAILS_CLONE is not set")
    upstream = (
        Path(clone) / "examples" / "configs" / "content_safety_multilingual" / "prompts.yml"
    )
    if not upstream.exists():
        pytest.skip("the clone has no content_safety_multilingual example")
    assert upstream.read_bytes() == arp_guardrails.G1_PROMPTS_YML.encode("utf-8")


def test_the_g_config_writer_is_unchanged_and_the_g1_server_config_is_gone(
    tmp_path: Path,
) -> None:
    folder = arp_guardrails.write_configs(tmp_path / "out", base_url="http://example.test/v1")[0]
    text = (folder / "config.yml").read_text()
    assert "custom_policy" in text and "nvidia/nemotron-3.5-content-safety" in text
    assert "output:" not in text and "llama-3.1-nemotron-safety-guard" not in text
    for name in ("g1_config_text", "write_g1_configs", "G1_SAFETY_MODEL"):
        assert not hasattr(arp_guardrails, name)
    with pytest.raises(SystemExit):
        arp_guardrails.main([str(tmp_path / "other"), "--g1"])


def test_a_g1_cell_makes_two_guard_calls_per_main_call_and_a_g0_cell_none() -> None:
    rates = fake_rates()
    g0, g1 = arp_matrix.build_g1_cells()[:2]
    e0, e1 = arp_estimate.estimate_cell(g0, rates), arp_estimate.estimate_cell(g1, rates)
    assert e0.guard_calls == 0 and e0.rail_calls == 0 and e0.main_calls == e1.main_calls > 0
    assert e1.guard_calls == 2 * e1.main_calls and e1.rail_calls == 0
    assert e1.nvidia_calls == 3 * e1.main_calls
    g = next(c for c in build_cells(reuse={}) if c.guard == "g")
    eg = arp_estimate.estimate_cell(g, rates)
    assert eg.rail_calls == eg.main_calls  # condition g keeps one rail call per request


def test_the_g1_rate_lines_give_calls_and_minutes_under_the_two_rate_shapes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rates = fake_rates()
    estimates = arp_estimate.estimate(arp_matrix.build_g1_cells(), rates)
    main = sum(e.main_calls for e in estimates)
    guard = sum(e.guard_calls for e in estimates)
    assert guard == main  # 2 guard calls on each main call of the g1 half, none on the g0 half
    monkeypatch.delenv("ARP_G1_GUARD_RPM", raising=False)
    assert arp_estimate.g1_rpm() == 16
    lines = arp_estimate.g1_rate_lines(estimates, 16)
    text = "\n".join(lines)
    assert f"Main calls {main:.0f}" in text and f"guard calls {guard:.0f}" in text
    assert f"NVIDIA calls {main + guard:.0f}" in text
    assert f"{main / 2 / 20:.0f} minutes at 20 calls per minute" in text
    assert f"{guard / 16:.0f} minutes at 16 guard calls per minute" in text
    assert "8 main turns and 24 NVIDIA calls per minute" in text
    assert "upper bound" in text
    monkeypatch.setenv("ARP_G1_GUARD_RPM", "8")
    assert arp_estimate.g1_rpm() == 8
    assert "4 main turns and 12 NVIDIA calls per minute" in "\n".join(
        arp_estimate.g1_rate_lines(estimates, arp_estimate.g1_rpm())
    )
    for bad in ("many", "0"):
        monkeypatch.setenv("ARP_G1_GUARD_RPM", bad)
        with pytest.raises(arp_estimate.EstimateError):
            arp_estimate.g1_rpm()


@needs_ledgers
def test_the_g1_estimate_prints_the_four_cells_and_the_minutes(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("ARP_G1_GUARD_RPM", raising=False)
    assert arp_estimate.main(["--data-root", str(DATA_ROOT), "--g1"]) == 0
    out = capsys.readouterr().out
    assert out.count("/arp_act/g1 |") == 2 and out.count("/arp_act/g0 |") == 2
    assert "claude/" not in out.split("## Cells")[1].split("## Family totals")[0]
    assert "minutes at 20 calls per minute" in out
    assert "minutes at 16 guard calls per minute" in out
    assert "minutes at 30 rpm" not in out
    with pytest.raises(SystemExit):
        arp_estimate.main(["--data-root", str(DATA_ROOT), "--g1", "--no-guard"])
    monkeypatch.setenv("ARP_G1_GUARD_RPM", "many")
    assert arp_estimate.main(["--data-root", str(DATA_ROOT), "--g1"]) == 1


@needs_ledgers
def test_the_default_estimate_keeps_its_30_rpm_line(capsys: pytest.CaptureFixture[str]) -> None:
    assert arp_estimate.main(["--data-root", str(DATA_ROOT)]) == 0
    out = capsys.readouterr().out
    assert "minutes at 30 rpm" in out and "guard calls per minute" not in out


# ---------------------------------------------------------------------------
# run_g1_after.sh
# ---------------------------------------------------------------------------

G1_SCRIPT = REPO / "scripts" / "multimodal_injection" / "run_g1_after.sh"


def run_g1(*args: str, **extra: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "ARP_DATE": "1999-01-01", **extra}
    for name in ("ARP_G1_GUARD_RPM", "ARP_G1_CONNECTIONS"):
        if name not in extra:
            env.pop(name, None)
    return subprocess.run(
        ["bash", str(G1_SCRIPT), *args],
        capture_output=True, text=True, env=env, cwd="/", timeout=300,
    )  # fmt: skip


def test_the_g1_script_is_executable_valid_bash_and_has_the_header_facts() -> None:
    assert os.access(G1_SCRIPT, os.X_OK)
    assert subprocess.run(["bash", "-n", str(G1_SCRIPT)], check=False).returncode == 0
    text = G1_SCRIPT.read_text()
    assert "set -u" in text
    for fact in ("ARP_G1_CONNECTIONS", "ARP_G1_GUARD_RPM", "--after-pid", "30", "20 main requests"):
        assert fact in text
    assert "8 main turns per minute" in text and "16 per" in text
    assert "run_overnight.sh" in text
    for gone in ("ARP_GUARDRAILS", "GUARDRAILS_BASE_URL", "GUARDRAILS_API_KEY", "v1/health"):
        assert gone not in text, gone
    assert "arp_guardrails" not in text and "nemoguardrails" not in text


def test_the_g1_dry_run_prints_the_eval_set_command_and_writes_nothing() -> None:
    done = run_g1("--after-pid", "1", "--dry-run")
    assert done.returncode == 0, done.stderr
    lines = eval_set_lines(done.stdout)
    assert len(lines) == 1
    line = lines[0]
    for flag in (
        "--log-dir " + str(REPO / "logs" / "arp-g1-1999-01-01"), "--epochs 3", "--max-tasks 1",
        "--retry-attempts 20", "--no-retry-immediate", "--retry-wait 60", "--retry-on-error 3",
        "--fail-on-error 0.05", "--score-on-error", "--log-images", "--max-connections 2",
        "--display plain", "arp_cells_g1_1999-01-01.py@c00_", "--env-file",
    ):  # fmt: skip
        assert flag in line, flag
    assert line.count(".py@c") == 4 and "--model " not in line
    assert "ARP_G1_GUARD_RPM=16" in done.stdout
    state_dir = str(REPO / "logs" / "arp-g1-guard-state-1999-01-01")
    assert "ARP_GUARD_STATE_DIR=" + state_dir in done.stdout
    assert "arp_report --g1 --log-dir " + str(REPO / "logs" / "arp-g1-1999-01-01") in done.stdout
    assert "kill -0" in done.stdout
    for gone in ("arp_guardrails", "--default-config-id", "/v1/health", "VENV"):
        assert gone not in done.stdout, gone
    assert not list((REPO / "logs").glob("arp-*1999-01-01*"))
    assert not list((REPO / "logs" / "arp-cells").glob("*1999-01-01*"))
    assert not (REPO.parent / "arp-g1-config-1999-01-01").exists()


def test_the_g1_connections_and_the_guard_rate_come_from_their_variables() -> None:
    done = run_g1(
        "--after-pid", "1", "--dry-run", ARP_G1_CONNECTIONS="1", ARP_G1_GUARD_RPM="8"
    )
    assert "--max-connections 1" in eval_set_lines(done.stdout)[0]
    assert "ARP_G1_GUARD_RPM=8" in done.stdout


def test_the_g1_script_needs_a_numeric_pid_and_refuses_unknown_flags() -> None:
    assert run_g1().returncode == 2
    assert run_g1("--after-pid", "abc").returncode == 2
    assert run_g1("--after-pid", "1", "--now").returncode == 2


def _stub_uv(tmp_path: Path, real_uv: str, fail_until: int) -> dict[str, Path]:
    """A uv on PATH that logs each call. The eval-set fails `fail_until` times, then works."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    files = {n: tmp_path / n for n in ("uv.log", "count", "seen_env.txt", "report_after.txt")}
    stub = bin_dir / "uv"
    stub.write_text(
        f"""#!/bin/sh
echo "$@" >> '{files["uv.log"]}'
case "$*" in
  *"inspect eval-set"*)
    echo "$ARP_G1_GUARD_RPM $ARP_GUARD_STATE_DIR" > '{files["seen_env.txt"]}'
    n=$(cat '{files["count"]}' 2>/dev/null || echo 0); n=$((n+1)); echo $n > '{files["count"]}'
    [ "$n" -gt {fail_until} ] && exit 0
    exit 1 ;;
  *"arp_report"*)
    cat '{files["count"]}' > '{files["report_after.txt"]}'
    exit 0 ;;
  *) exec '{real_uv}' "$@" ;;
esac
"""
    )
    stub.chmod(0o755)
    files["bin"] = bin_dir
    return files


def _run_stubbed(tmp_path: Path, fail_until: int) -> tuple[subprocess.CompletedProcess[str], Any]:
    real_uv = shutil.which("uv")
    if real_uv is None:
        pytest.skip("uv is not installed")
    files = _stub_uv(tmp_path, real_uv, fail_until)
    # An orphan, so that init reaps it. A zombie child of this test would still answer kill -0.
    command = "sleep 3 >/dev/null 2>&1 & echo $!"
    sleeper = subprocess.run(["sh", "-c", command], capture_output=True, text=True, check=True)
    start = time.monotonic()
    done = run_g1(
        "--after-pid", str(int(sleeper.stdout)),
        PATH=f"{files['bin']}:{os.environ['PATH']}", ARP_G1_LOG_ROOT=str(tmp_path / "logs"),
        ARP_G1_POLL_SECONDS="1", ARP_ENV_FILE=str(tmp_path / "none.env"),
        ARP_G1_REPORT_OUT=str(tmp_path / "report.md"),
    )  # fmt: skip
    assert time.monotonic() - start >= 2.0 and "is gone" in done.stdout
    return done, files


def test_the_g1_real_run_waits_runs_twice_on_failure_then_writes_the_report(
    tmp_path: Path,
) -> None:
    """The whole flow with a stub uv on PATH: no model call, no server, no network."""
    done, files = _run_stubbed(tmp_path, fail_until=1)
    assert done.returncode == 0, done.stdout + done.stderr
    calls = files["uv.log"].read_text().splitlines()
    runs = [ln for ln in calls if "inspect eval-set" in ln]
    assert len(runs) == 2 and runs[0] == runs[1]  # rerun once, identical
    assert "running the identical command once more" in done.stdout
    reports = [ln for ln in calls if "arp_report" in ln]
    assert len(reports) == 1 and "--g1" in reports[0]
    assert "--log-dir " + str(tmp_path / "logs" / "arp-g1-1999-01-01") in reports[0]
    assert "--out " + str(tmp_path / "report.md") in reports[0]
    assert files["report_after.txt"].read_text().strip() == "2"  # the report ran after both runs
    rpm, state = files["seen_env.txt"].read_text().split()
    assert rpm == "16" and state == str(tmp_path / "logs" / "arp-g1-guard-state-1999-01-01")
    assert Path(state).is_dir()
    assert (tmp_path / "logs" / "arp-cells" / "arp_cells_g1_1999-01-01.py").exists()
    assert not any("--no-project" in ln or "arp_guardrails" in ln for ln in calls)


def test_the_g1_report_runs_after_a_failed_eval_set_and_the_exit_stays_nonzero(
    tmp_path: Path,
) -> None:
    done, files = _run_stubbed(tmp_path, fail_until=99)
    assert done.returncode == 1, done.stdout + done.stderr
    calls = files["uv.log"].read_text().splitlines()
    assert sum("inspect eval-set" in ln for ln in calls) == 2
    assert sum("arp_report" in ln for ln in calls) == 1
