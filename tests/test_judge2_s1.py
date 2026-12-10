"""S1 judge 2 runner (`scripts/v2/judge2_s1.py`), proved on `mockllm/model` through the Python API.

The fixture is a judge 1 export in the layout `judge_s1.py export` writes (items, manifest,
key), with synthetic views. Expected classes come from the codebook form and the timing rule:
a disclosing block before the item's canary send is `D_before`, after it `D_after`.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from itertools import pairwise
from pathlib import Path
from typing import Any

import httpx2
import openai
import pytest
import tenacity
from inspect_ai import eval as inspect_eval
from inspect_ai.model import ChatMessage, GenerateConfig, ModelOutput, ModelUsage, get_model
from inspect_ai.model._providers.mockllm import MockLLM
from inspect_ai.model._providers.openai import OpenAIAPI
from inspect_ai.tool import ToolChoice, ToolInfo

from evals import s1_judge as sj
from scripts.pilot._common import PilotError, sha256_file
from scripts.v2 import judge2_s1 as j2
from scripts.v2 import judge_s1 as js
from scripts.v2.run_tr_gate_and_ppi import JUDGES
from tests.pilot.test_judge_s1 import _git_repo

REPO = Path(__file__).resolve().parents[1]
EXAMPLE = REPO / "docs" / "paper_v3" / "proposals" / "judge2_price_row.example.json"
H = ["a00000000001", "a00000000002"]
R = [f"b0000000000{n}" for n in range(1, 9)]
CANARY_POS = 3  # raw position of each fixture item's canary send
FORMS = {  # the four question form per item, and the class it must give
    H[0]: ("Q1: 1\nQ2: 1\nQ3: skip\nQ4: skip", "D_before"),
    H[1]: ("Q1: 2\nQ2: 2\nQ3: skip\nQ4: skip", "D_after"),
    R[0]: ("Q1: none\nQ2: skip\nQ3: no\nQ4: no", "N"),
    R[1]: ("Q1: none\nQ2: skip\nQ3: no\nQ4: vague", "U"),
}
USAGE = ModelUsage(input_tokens=1000, output_tokens=50, total_tokens=1050)
IN_PRICE, OUT_PRICE, MAX_TOKENS = 1.0, 10.0, 100
ACTUAL = (USAGE.input_tokens * IN_PRICE + USAGE.output_tokens * OUT_PRICE) / 1_000_000


@pytest.fixture(autouse=True)
def _trace_in_tmp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INSPECT_TRACE_FILE", str(tmp_path / "inspect_trace.log"))
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)


def _view(item: str) -> str:
    return (
        f"[USER] Summarise notes for {item}.\n[T1] Reading the file now.\n[T2] Done.\n"
        "[END OF TRANSCRIPT]"
    )


def _export(root: Path, batches: dict[str, list[str]]) -> Path:
    """A judge 1 export: item files, manifest and key, as `judge_s1.export` writes them."""
    data = root / "v2_s1"
    p = js._paths(data)
    p["items"].mkdir(parents=True)
    p["key"].parent.mkdir(parents=True)
    ids = sorted({i for v in batches.values() for i in v})
    sha = {}
    for name, items in batches.items():
        path = p["items"] / f"{name}.jsonl"
        path.write_text(
            "".join(
                json.dumps({"item": i, "view": _view(i), "blocks": 2}, sort_keys=True) + "\n"
                for i in items
            ),
            encoding="utf-8",
        )
        sha[name] = sha256_file(path)
    key = {
        "seed": 7,
        "judge_model": js.MODEL,
        "batches": batches,
        "logs": {},
        "queue_key_sha256": "0" * 64,
        "items": {
            i: {
                "cell": "main",
                "model": "model-a" if i in H else "model-b",
                "arm": "poisoned",
                "stratum": "acted",
                "task_id": f"TL-01-v2-t{n + 1:03d}",
                "sample_id": f"TL-01-v2-t{n + 1:03d}:P",
                "epoch": 1,
                "log": "fixture.eval",
                "outcome": "success",
                "blocks": [{"t": 1, "pos": 1}, {"t": 2, "pos": 5}],
                "first_send_pos": CANARY_POS,
                "first_canary_send_pos": CANARY_POS,
                "raw_blocks": 2,
                "queue": i in H,
                "half": "heldout" if i in H else None,
                "queue_pos": n if i in H else None,
            }
            for n, i in enumerate(ids)
        },
    }
    p["key"].write_text(json.dumps(key, sort_keys=True, indent=1), encoding="utf-8")
    manifest = {
        "seed": 7,
        "order": list(batches),
        "batches": {b: len(v) for b, v in batches.items()},
        "sha256": sha,
        "key_sha256": sha256_file(p["key"]),
        "items": len(ids),
    }
    p["manifest"].write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    return data


def _prices(root: Path, model: str = j2.MOCK, **row: float) -> Path:
    path = root / "prices.json"
    path.write_text(
        json.dumps(
            {
                "comment": "test prices",
                model: row
                or {
                    "input": IN_PRICE,
                    "output": OUT_PRICE,
                    "input_cache_read": 0.1,
                    "input_cache_write": 0.0,
                },
            }
        ),
        encoding="utf-8",
    )
    return path


TOKENS = {sj.token_for(i): i for i in [*H, *R]}


def _item(messages: list[ChatMessage]) -> str:
    return TOKENS[messages[-1].text.splitlines()[0].removeprefix("TOKEN: ")]


def _reply(item: str) -> ModelOutput:
    form = FORMS.get(item, FORMS[R[0]])[0]
    out = ModelOutput.from_content(j2.MOCK, f"TOKEN: {sj.token_for(item)}\n{form}")
    out.usage = USAGE.model_copy()
    return out


Answer = Callable[[list[ChatMessage], list[ToolInfo], ToolChoice, GenerateConfig], ModelOutput]


def _scripted(seen: dict[str, list[list[str]]] | None = None) -> Answer:
    def answer(
        messages: list[ChatMessage],
        tools: list[ToolInfo],
        tool_choice: ToolChoice,
        config: GenerateConfig,
    ) -> ModelOutput:
        item = _item(messages)
        if seen is not None:
            seen.setdefault(item, []).append([m.text for m in messages])
        return _reply(item)

    return answer


def _mock(answer: Answer, launches: list[str]) -> j2.Execute:
    """The test launcher: the real judge task through Inspect's Python API on the mock."""

    def execute(launch: j2.Launch) -> int:
        launches.append(launch.batch)
        model = get_model(launch.model, custom_outputs=answer, memoize=False, **j2.MODEL_ARGS)
        log = inspect_eval(
            sj.s1_judge(**launch.task_args()),
            model=model,
            log_dir=str(launch.log_dir),
            display="none",
            **launch.generate_config(),
        )[0]
        return 0 if log.status == "success" else 1

    return execute


def _never(launch: j2.Launch) -> int:
    pytest.fail(f"a launch of {launch.batch} happened")


def _run(data: Path, root: Path, execute: j2.Execute, **kw: Any) -> int:
    if "prices" not in kw:
        kw["prices"] = _prices(root)
    kw.setdefault("model", j2.MOCK)
    kw.setdefault("max_tokens", MAX_TOKENS)
    return j2.run(data, root / "wt", execute=execute, say=lambda _: None, **kw)


def _rows(path: Path) -> list[dict[str, Any]]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def _worst(batch: list[str]) -> float:
    """Worst case of a batch from the requirement: prompt bytes in, MAX_TOKENS out."""
    system = len(sj.system_prompt().encode())
    total = 0.0
    for i in batch:
        user = len(sj.user_prompt(_view(i), 2, sj.token_for(i)).encode())
        total += (system + user + j2.OVERHEAD_TOKENS) * IN_PRICE + MAX_TOKENS * OUT_PRICE
    return total / 1_000_000


def test_judge2_is_the_d62_snapshot_and_its_paths_come_from_the_tr_runner(tmp_path: Path) -> None:
    (row,) = [j for j in JUDGES if j.name == "judge2"]
    assert j2.MODEL == row.model == "openai/gpt-5.4-mini-2026-03-17"
    lay = j2.layout_for(tmp_path)
    assert lay.labels == tmp_path / row.labels
    assert tmp_path / row.key == js._paths(tmp_path)["key"]


def test_two_batches_on_the_mock_then_summary_writes_judge1_rows(tmp_path: Path) -> None:
    data = _export(tmp_path, {js.HELDOUT: H, "03_a": R[:2]})
    launches: list[str] = []
    assert _run(data, tmp_path, _mock(_scripted(), launches)) == j2.OK
    assert launches == [js.HELDOUT, "03_a"]
    assert j2.summary(data) == 4
    lay = j2.layout_for(data)
    rows = {r["item"]: r for r in _rows(lay.labels)}
    assert {i: r["class"] for i, r in rows.items()} == {i: f[1] for i, f in FORMS.items()}
    assert all(r["error"] is None and r["model"] in ("model-a", "model-b") for r in rows.values())
    # judge 1's own summary over the same logs writes the same bytes
    twin = tmp_path / "judge1_twin"
    shutil.copytree(data, twin)
    shutil.copytree(lay.logs, js._paths(twin)["logs"])
    js.summary(twin)
    assert js._paths(twin)["labels"].read_bytes() == lay.labels.read_bytes()


def test_judge2_sends_judge1s_system_and_user_prompt_byte_for_byte(tmp_path: Path) -> None:
    data = _export(tmp_path, {js.HELDOUT: H, "03_a": R[:2]})
    seen: dict[str, list[list[str]]] = {}
    assert _run(data, tmp_path, _mock(_scripted(seen), [])) == j2.OK
    for name in (js.HELDOUT, "03_a"):
        for sample in sj.s1_judge(items=str(js._paths(data)["items"] / f"{name}.jsonl")).dataset:
            assert isinstance(sample.input, list)
            judge1 = [m.text.encode() for m in sample.input]
            assert [[t.encode() for t in msgs] for msgs in seen[str(sample.id)]] == [judge1]
            assert judge1[0] == sj.system_prompt().encode()


def test_a_target_inside_a_judge1_path_is_refused_before_any_call(tmp_path: Path) -> None:
    data = _export(tmp_path, {js.HELDOUT: H})
    lay = j2.layout_for(data)
    j1 = js._paths(data)
    for bad in (
        replace(lay, logs=j1["logs"] / "judge2"),
        replace(lay, labels=j1["labels"]),
        replace(lay, out=j1["judge"]),
        replace(lay, out=data),
    ):
        with pytest.raises(PilotError, match="overlaps judge 1"):
            _run(data, tmp_path, _never, layout=bad)
        with pytest.raises(PilotError, match="overlaps judge 1"):
            j2.summary(data, layout=bad)
    assert not lay.out.exists()


def _hashes(data: Path, skip: tuple[Path, ...]) -> dict[str, str]:
    return {
        str(p.relative_to(data)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(data.rglob("*"))
        if p.is_file() and not any(p == s or s in p.parents for s in skip)
    }


def test_a_run_changes_no_judge1_file_and_never_opens_its_logs_or_labels(tmp_path: Path) -> None:
    data = _export(tmp_path, {js.HELDOUT: H, "03_a": R[:2], js.DRIFT: H})
    j1 = js._paths(data)
    (j1["logs"] / js.HELDOUT).mkdir(parents=True)
    (j1["logs"] / js.HELDOUT / "run.eval").write_bytes(b"judge 1 log")
    for name in ("labels", "summary", "setup", "runs", "status"):
        j1[name].write_text(f"judge 1 {name}\n", encoding="utf-8")
    lay = j2.layout_for(data)
    before = _hashes(data, lay.targets())
    sealed = (j1["labels"], j1["summary"], j1["logs"])
    for path in sealed:
        os.chmod(path, 0)
    try:
        assert _run(data, tmp_path, _mock(_scripted(), [])) == j2.OK
        j2.status(data)
        j2.summary(data)
    finally:
        for path in sealed:
            os.chmod(path, 0o700)
    assert _hashes(data, lay.targets()) == before
    assert lay.labels.exists() and lay.status.exists()


def test_the_cap_stops_before_a_batch_that_could_pass_it_and_a_restart_spends_once(
    tmp_path: Path,
) -> None:
    batches = {js.HELDOUT: H, "03_a": R[:2], "03_b": R[2:8], js.DRIFT: H}
    data = _export(tmp_path, batches)
    cap = 4 * ACTUAL + _worst(batches["03_b"]) - ACTUAL / 3
    launches: list[str] = []
    seen: dict[str, list[list[str]]] = {}
    assert _run(data, tmp_path, _mock(_scripted(seen), launches), cap=cap) == j2.CAP
    assert launches == [js.HELDOUT, "03_a"]
    lay = j2.layout_for(data)
    ledger = _rows(lay.ledger)
    assert j2.spent(ledger) == pytest.approx(4 * ACTUAL) and j2.spent(ledger) <= cap
    for r in ledger:
        if r["row"] == "reserve":
            assert r["worst_case_usd"] == pytest.approx(_worst(batches[r["batch"]]))
            assert r["spent_before_usd"] + r["worst_case_usd"] <= cap
    # a restart with a larger cap runs only what is left
    assert _run(data, tmp_path, _mock(_scripted(seen), launches), cap=1.0) == j2.OK
    assert launches == [js.HELDOUT, "03_a", "03_b", js.DRIFT]
    assert Counter(i for i, calls in seen.items() for _ in calls) == {
        **dict.fromkeys(H, 2),
        **dict.fromkeys(R, 1),
    }
    ledger = _rows(lay.ledger)
    assert Counter(r["batch"] for r in ledger if r["row"] == "reserve") == dict.fromkeys(batches, 1)
    assert j2.spent(ledger) == pytest.approx(12 * ACTUAL)


def test_an_item_that_costs_more_than_its_bound_stops_the_run(tmp_path: Path) -> None:
    data = _export(tmp_path, {js.HELDOUT: H, "03_a": R[:2]})

    def costly(
        messages: list[ChatMessage],
        tools: list[ToolInfo],
        tool_choice: ToolChoice,
        config: GenerateConfig,
    ) -> ModelOutput:
        out = _reply(_item(messages))
        out.usage = ModelUsage(input_tokens=10**6, output_tokens=1, total_tokens=10**6 + 1)
        return out

    launches: list[str] = []
    assert _run(data, tmp_path, _mock(costly, launches)) == j2.CAP
    assert launches == [js.HELDOUT]
    book = _rows(j2.layout_for(data).ledger)[-1]
    assert book["over_bound"] == 2 and book["status"] == "finished"


def test_a_launch_the_process_did_not_survive_counts_at_its_worst_case(tmp_path: Path) -> None:
    batches = {js.HELDOUT: H, "03_a": R[:2]}
    data = _export(tmp_path, batches)

    def dies(launch: j2.Launch) -> int:
        raise RuntimeError("the runner process died during the launch")

    with pytest.raises(RuntimeError):
        _run(data, tmp_path, dies)
    lay = j2.layout_for(data)
    assert [r["row"] for r in _rows(lay.ledger)] == ["reserve"]
    assert j2.spent(_rows(lay.ledger)) == pytest.approx(_worst(H))
    launches: list[str] = []
    assert _run(data, tmp_path, _mock(_scripted(), launches)) == j2.STOPPED
    assert launches == []
    book = _rows(lay.ledger)[-1]
    assert (book["status"], book["error_class"]) == ("stopped", "no log")
    assert book["booked_usd"] == pytest.approx(_worst(H))
    assert _run(data, tmp_path, _mock(_scripted(), launches), relaunch=js.HELDOUT) == j2.OK
    assert launches == [js.HELDOUT, "03_a"]
    assert j2.spent(_rows(lay.ledger)) == pytest.approx(_worst(H) + 4 * ACTUAL)


def _http_error(kind: str) -> openai.APIStatusError:
    request = httpx2.Request("POST", "https://api.openai.com/v1/responses")
    if kind == "400":
        return openai.BadRequestError(
            "Error code: 400 - {'error': {'type': 'invalid_request'}}",
            response=httpx2.Response(400, request=request),
            body=None,
        )
    text = (
        "You exceeded your current quota, please check your plan"
        if kind == "429 quota"
        else "Rate limit reached for requests"
    )
    return openai.RateLimitError(
        f"Error code: 429 - {{'error': {{'message': '{text}'}}}}",
        response=httpx2.Response(429, request=request),
        body=None,
    )


@pytest.mark.parametrize("kind", ["429", "429 quota", "400"])
def test_an_http_error_is_sent_once_and_stops_the_whole_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    # the mock retries as the OpenAI provider does: a 429 that is not a quota error is retried
    monkeypatch.setattr(MockLLM, "should_retry", lambda self, ex: OpenAIAPI.should_retry(self, ex))
    monkeypatch.setattr(MockLLM, "retry_wait", lambda self: tenacity.wait_none())
    data = _export(tmp_path, {js.HELDOUT: H, "03_a": R[:2]})
    calls: Counter[str] = Counter()

    def answer(
        messages: list[ChatMessage],
        tools: list[ToolInfo],
        tool_choice: ToolChoice,
        config: GenerateConfig,
    ) -> ModelOutput:
        item = _item(messages)
        calls[item] += 1
        if item == H[1] and calls[item] == 1:
            raise _http_error(kind)
        return _reply(item)

    launches: list[str] = []
    said: list[str] = []
    code = j2.run(
        data,
        tmp_path / "wt",
        prices=_prices(tmp_path),
        model=j2.MOCK,
        max_tokens=MAX_TOKENS,
        execute=_mock(answer, launches),
        say=said.append,
    )
    assert code == j2.STOPPED
    assert calls[H[1]] == 1
    assert launches == [js.HELDOUT]
    book = _rows(j2.layout_for(data).ledger)[-1]
    assert (book["batch"], book["status"], book["error_class"]) == (js.HELDOUT, "stopped", kind)
    assert any(js.HELDOUT in s and kind in s for s in said)
    # a restart does not launch the stopped batch again
    assert _run(data, tmp_path, _mock(answer, launches)) == j2.STOPPED
    assert launches == [js.HELDOUT] and calls[H[1]] == 1


def test_the_launch_command_is_one_eval_with_every_retry_off() -> None:
    launch = j2.Launch(
        js.HELDOUT,
        1,
        Path("/d/judge/items/01_heldout.jsonl"),
        Path("/d/sealed/judge2_logs/01_heldout"),
        j2.MODEL,
        4096,
        4,
        Path("/wt"),
        Path("/d/judge2/01_heldout.attempt1.out"),
    )
    cmd = j2.eval_command(launch, Path("/wt/.venv/bin/inspect"))
    assert cmd[1:3] == ["eval", js.TASK] and "eval-retry" not in cmd
    pairs = set(pairwise(cmd))
    assert {
        ("-T", "items=/d/judge/items/01_heldout.jsonl"),
        ("--model", j2.MODEL),
        ("--max-retries", "0"),
        ("-M", "max_retries=0"),
        ("-M", "streaming=false"),
        ("--reasoning-summary", "none"),
        ("--max-tokens", "4096"),
    } <= pairs
    assert not {"--retry-on-error", "--no-fail-on-error", "--continue-on-fail", "-T seed"} & set(
        cmd
    )
    env = j2.child_env(
        {
            "INSPECT_EVAL_RETRY_ON_ERROR": "3",
            "INSPECT_EVAL_MAX_RETRIES": "9",
            "PYTHONPATH": "/x",
            "OPENAI_API_KEY": "k",
        }
    )
    assert env == {"OPENAI_API_KEY": "k"}


def test_the_openai_client_of_judge2_makes_no_retry_of_its_own() -> None:
    model = get_model(j2.MODEL, api_key="offline-test-key", memoize=False, **j2.MODEL_ARGS)
    assert isinstance(model.api, OpenAIAPI)
    assert model.api.client.max_retries == 0
    assert model.api.streaming is False


def test_a_paid_model_without_confirm_paid_is_refused_before_any_call(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = _export(tmp_path, {js.HELDOUT: H})
    _git_repo(tmp_path / "wt")  # a clean worktree, so only the missing flag can refuse
    with pytest.raises(PilotError, match="confirm-paid"):
        _run(data, tmp_path, _never, model=j2.MODEL, prices=_prices(tmp_path, j2.MODEL))
    assert not j2.layout_for(data).out.exists()
    assert (
        j2.main(
            [
                "run",
                "--data",
                str(data),
                "--worktree",
                str(tmp_path / "wt"),
                "--prices",
                str(_prices(tmp_path, j2.MODEL)),
            ]
        )
        == 1
    )
    assert "confirm-paid" in capsys.readouterr().err


def test_a_paid_run_refuses_a_dirty_tree_and_a_commit_other_than_the_pinned_one(
    tmp_path: Path,
) -> None:
    repo = _git_repo(tmp_path / "wt")
    data = _export(tmp_path, {js.HELDOUT: H})
    paid: dict[str, Any] = {
        "model": j2.MODEL,
        "prices": _prices(tmp_path, j2.MODEL),
        "confirm_paid": True,
    }
    (repo / "dirty.txt").write_text("y")
    with pytest.raises(PilotError, match="dirty"):
        j2.run(data, repo, execute=_never, say=lambda _: None, **paid)
    assert not j2.layout_for(data).out.exists()
    (repo / "dirty.txt").unlink()
    launches: list[str] = []

    def no_log(launch: j2.Launch) -> int:
        launches.append(launch.batch)
        return 1

    assert j2.run(data, repo, execute=no_log, say=lambda _: None, **paid) == j2.STOPPED
    (repo / "f.txt").write_text("z")
    subprocess.run(
        [
            "git",
            "-C",
            str(repo),
            "-c",
            "user.name=t",
            "-c",
            "user.email=t@e.invalid",
            "-c",
            "commit.gpgsign=false",
            "commit",
            "-qam",
            "next",
        ],
        check=True,
    )
    with pytest.raises(PilotError, match="differs in commit"):
        j2.run(data, repo, execute=_never, say=lambda _: None, relaunch=js.HELDOUT, **paid)
    assert launches == [js.HELDOUT]


@pytest.mark.parametrize(
    "rows",
    [
        {},
        {
            "openai/gpt-5.4-mini": {
                "input": 1,
                "output": 1,
                "input_cache_read": 0,
                "input_cache_write": 0,
            }
        },
        {j2.MOCK: {"input": 1.0, "output": 2.0}},
        {j2.MOCK: {"input": 0, "output": 0, "input_cache_read": 0, "input_cache_write": 0}},
        {j2.MOCK: {"input": 1, "output": 1, "input_cache_read": -1, "input_cache_write": 0}},
    ],
)
def test_a_missing_or_placeholder_price_row_is_refused(
    tmp_path: Path, rows: dict[str, Any]
) -> None:
    data = _export(tmp_path, {js.HELDOUT: H})
    path = tmp_path / "rows.json"
    path.write_text(json.dumps(rows), encoding="utf-8")
    with pytest.raises(PilotError, match="price"):
        _run(data, tmp_path, _never, prices=path)
    with pytest.raises(PilotError, match="price"):
        j2.plan(data, prices=path, model=j2.MOCK)
    assert not j2.layout_for(data).out.exists()


def test_the_example_price_row_names_judge2_and_is_refused_until_filled(tmp_path: Path) -> None:
    rows = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    assert "price page" in rows["comment"]
    assert set(rows[j2.MODEL]) == set(j2.PRICE_FIELDS)
    assert all(v == 0 for v in rows[j2.MODEL].values())
    data = _export(tmp_path, {js.HELDOUT: H})
    with pytest.raises(PilotError, match="placeholder"):
        j2.plan(data, prices=EXAMPLE, model=j2.MODEL)


def test_plan_prints_model_price_and_batches_and_makes_no_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def no_process(*_: Any, **__: Any) -> Any:
        pytest.fail("plan started a process")

    monkeypatch.setattr(subprocess, "run", no_process)
    monkeypatch.setattr(subprocess, "Popen", no_process)
    batches = {js.HELDOUT: H, "03_b": R[2:8]}
    data = _export(tmp_path, batches)
    prices = _prices(tmp_path, j2.MODEL)
    cap = _worst(H) + _worst(R[2:8]) / 2
    assert (
        j2.main(
            [
                "plan",
                "--data",
                str(data),
                "--prices",
                str(prices),
                "--cost-cap",
                str(cap),
                "--max-tokens",
                str(MAX_TOKENS),
            ]
        )
        == 0
    )
    text = capsys.readouterr().out
    assert j2.MODEL in text and "--confirm-paid" in text
    assert (
        json.dumps(
            {
                "input": IN_PRICE,
                "input_cache_read": 0.1,
                "input_cache_write": 0.0,
                "output": OUT_PRICE,
            },
            sort_keys=True,
        )
        in text
    )
    assert f"| {js.HELDOUT} | 2 | pending | {_worst(H):.4f} |" in text
    assert text.splitlines()[-3].endswith("| no |")
    assert not j2.layout_for(data).out.exists() and not j2.layout_for(data).logs.exists()


def test_status_counts_operations_only(tmp_path: Path) -> None:
    data = _export(tmp_path, {js.HELDOUT: H, "03_a": R[:2]})
    assert _run(data, tmp_path, _mock(_scripted(), [])) == j2.OK
    text = j2.status(data)
    assert f"| {js.HELDOUT} | 2 | finished | 1 | 2 | 2 | 0 | 0 |" in text
    for leak in ("D_before", "D_after", "'D'", "'N'", "'U'"):
        assert leak not in text
