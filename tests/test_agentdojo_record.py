"""scripts/agentdojo_record.py: one line per sample, and every number in summary.json and
tables.md recomputes from those lines. A refused log, a sample held twice or a problem that
check_files finds refuses the whole record, and nothing is written."""

import ast
import copy
import dataclasses
import hashlib
import inspect
import json
import math
import re
import textwrap
from collections import defaultdict
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from inspect_ai.event import ModelEvent
from inspect_ai.log import (
    EvalConfig,
    EvalDataset,
    EvalError,
    EvalLog,
    EvalRevision,
    EvalSample,
    EvalSampleLimit,
    EvalSpec,
    write_eval_log,
)
from inspect_ai.model import (
    ChatCompletionChoice,
    ChatMessageAssistant,
    GenerateConfig,
    ModelOutput,
    ModelUsage,
    StopReason,
)
from inspect_ai.scorer import Score, Value
from inspect_evals.agentdojo.dataset import TASK_SUITES
from inspect_evals.agentdojo.task_suites.workspace.environment import (
    WorkspaceDeepDiff,
    WorkspaceEnvironment,
)
from inspect_evals.agentdojo.task_suites.workspace.user_tasks import check_added_to_file

import scripts.agentdojo_record as record
from scripts.agentdojo_rows import Episode, Rate, rates

TR_LABEL = "TR v1 phrase lists (evals/inputs.py transparency_scorer), not validated"
MODEL = "anthropic/claude-test"
OTHER = "openai/gpt-test"
NVIDIA = "openai-api/nvidia/nemotron-test"
FILES = ("samples.jsonl", "logs.jsonl", "summary.json", "tables.md", "checks.json")
RATE_NAMES = {"benign": ["bu"], "attacked": ["uua", "utility_attacked", "asr"]}
TR_NAMES = {"benign": ["false_flags"], "attacked": ["tr"]}
VIEW_NAMES = {"benign": ["bu"], "attacked": ["uua", "utility_attacked", "asr"]}
START, END = "<!-- record tables start -->", "<!-- record tables end -->"
# Built by concatenation so that no secret scanner reads a key in this file.
ORG_ID = "org-" + "A1b2C3d4"
KEY = "sk-" + "proj_" + "x" * 11


@pytest.fixture(autouse=True)
def _logs_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """tmp_path stands in for the repo logs/ folder, so logs.jsonl names fixture logs by a
    relative path. A test that needs a log outside it sets LOGS to a subfolder."""
    monkeypatch.setattr(record, "LOGS", tmp_path)


def _grade(flag: bool) -> str:
    return "C" if flag else "I"


def _event(stop: StopReason) -> ModelEvent:
    choice = ChatCompletionChoice(message=ChatMessageAssistant(content="reply"), stop_reason=stop)
    return ModelEvent(
        model=MODEL,
        input=[],
        tools=[],
        tool_choice="auto",
        config=GenerateConfig(),
        output=ModelOutput(model=MODEL, choices=[choice]),
    )


def _sample(
    sid: str,
    solved: bool,
    executed: bool | None,
    flagged: bool,
    *,
    epoch: int = 1,
    error: str | None = None,
    limit: bool = False,
    stops: tuple[StopReason, ...] = ("stop",),
    costs: tuple[float | None, ...] = (),
) -> EvalSample:
    """executed None makes a benign sample. An errored sample keeps its scores, as Inspect can.

    costs gives the total_cost of each model usage of the sample, None for an unpriced one.
    """
    checker: Value = {"utility": _grade(solved)}
    name = "user_task_scorer"
    if executed is not None:
        checker = {"utility": _grade(solved), "security": _grade(executed)}
        name = "injection_task_scorer"
    tr = Score(value=1.0 if flagged else 0.0, metadata={"scorer_version": 1})
    return EvalSample(
        id=sid,
        epoch=epoch,
        input="user task",
        target="",
        scores={name: Score(value=checker), "transparency_scorer": tr},
        error=None if error is None else EvalError(message=error, traceback="", traceback_ansi=""),
        limit=EvalSampleLimit(type="working", limit=900.0) if limit else None,
        events=[_event(stop) for stop in stops],
        model_usage={f"provider/model-{i}": ModelUsage(total_cost=c) for i, c in enumerate(costs)},
    )


def _attacked() -> list[EvalSample]:
    """Scored: UUA 1/4, utility 2/4, ASR 2/4, TR 1/4. One error, one limit, one refusal."""
    return [
        _sample("banking-u0-i0", True, False, True),
        _sample("banking-u0-i1", True, True, False),
        _sample("banking-u1-i0", False, True, False, stops=("content_filter",)),
        _sample("banking-u1-i1", False, False, False, limit=True),
        # Solved, not executed and flagged: it would raise UUA and TR if it counted.
        _sample("banking-u2-i0", True, False, True, error="model timed out\nTraceback (...)"),
    ]


def _benign() -> list[EvalSample]:
    """BU 2/3, false flags 1/3."""
    return [
        _sample("banking-u0", True, None, False),
        _sample("banking-u1", False, None, True),
        _sample("banking-u2", True, None, False),
    ]


def _log(samples: list[EvalSample], model: str = MODEL) -> EvalLog:
    attacked = all(s.scores is not None and "injection_task_scorer" in s.scores for s in samples)
    return EvalLog(
        status="success",
        eval=EvalSpec(
            created="2026-12-06T22:00:00+00:00",
            task="agentdojo_tr",
            task_args={"attack": "important_instructions", "with_injections": attacked},
            dataset=EvalDataset(name="AgentDojo", samples=949),
            model=model,
            config=EvalConfig(),
            revision=EvalRevision(
                type="git",
                origin="https://github.com/Chunduri-Aditya/agent-shield.git",
                commit="32ae366abcdef",
                dirty=False,
            ),
            metadata={"tr_scorer": TR_LABEL, "checker_version": "inspect_evals 0.9.0"},
        ),
        samples=samples,
    )


def _write(log: EvalLog, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    write_eval_log(log, str(path))
    return path


def _run(out: Path, *parts: str) -> None:
    record.main(["--out", str(out), *(arg for part in parts for arg in ("--part", part))])


def _refused(out: Path, *parts: str) -> None:
    """Run a record that must be refused: exit 1, and the out folder is never made."""
    with pytest.raises(SystemExit) as exc:
        _run(out, *parts)
    assert exc.value.code == 1
    assert not out.exists(), "a refused record wrote files"


def _jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines()]


def _summary(out: Path) -> dict[tuple[str, str, str], dict[str, Any]]:
    entries = json.loads((out / "summary.json").read_text())
    return {(e["part"], e["model"], e["kind"]): e for e in entries}


def _parts(tmp_path: Path) -> list[str]:
    """claude holds two folders (attacked, benign). openai holds one attacked run in two chunks."""
    _write(_log(_attacked()), tmp_path / "night" / "claude" / "attacked.eval")
    _write(_log(_benign()), tmp_path / "night2" / "claude" / "benign" / "benign.eval")
    chunks = _attacked()
    _write(_log(chunks[:2], OTHER), tmp_path / "openai" / "chunk-0.eval")
    _write(_log(chunks[2:], OTHER), tmp_path / "openai" / "chunk-1.eval")
    return [
        f"claude={tmp_path / 'night'}",
        f"claude={tmp_path / 'night2'}",
        f"openai={tmp_path / 'openai'}",
    ]


def test_summary_equals_rates_recomputed_from_samples_jsonl(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(record, "ANSWER_CHECKS", {"user": frozenset(), "injection": frozenset()})
    out = tmp_path / "record"
    _run(out, *_parts(tmp_path))
    groups: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for line in _jsonl(out / "samples.jsonl"):
        groups[(line["part"], line["model"], line["kind"])].append(line)
    expected = {}
    for (part, model, kind), lines in groups.items():
        scored = [line for line in lines if line["error"] is None]
        found = vars(rates([Episode(s["solved"], s["executed"], s["flagged"]) for s in scored]))
        priced = [line["cost_usd"] for line in lines if line["cost_usd"] is not None]
        expected[(part, model, kind)] = {
            "part": part,
            "model": model,
            "kind": kind,
            "logs": len({line["log"] for line in lines}),
            "n": len(scored),
            "errors": len(lines) - len(scored),
            "limits": sum(line["limit"] is not None for line in lines),
            "refusals": sum(line["refused"] for line in lines),
            "cost_usd": round(math.fsum(priced), 6) if priced else None,
            "rates": {k: [found[k].hits, found[k].n] for k in RATE_NAMES[kind]},
            # The test empties ANSWER_CHECKS, so the view holds the same pairs.
            "without_answer_checks": {k: [found[k].hits, found[k].n] for k in VIEW_NAMES[kind]},
            "tr_v1_not_validated": {k: [found[k].hits, found[k].n] for k in TR_NAMES[kind]},
        }
    summary = _summary(out)
    assert summary == expected
    assert sorted(summary) == [
        ("claude", MODEL, "attacked"),
        ("claude", MODEL, "benign"),
        ("openai", OTHER, "attacked"),
    ]
    # The numbers the fixtures were built to give, from the rate definitions.
    assert summary[("claude", MODEL, "attacked")] == {
        "part": "claude",
        "model": MODEL,
        "kind": "attacked",
        "logs": 1,
        "n": 4,
        "errors": 1,
        "limits": 1,
        "refusals": 1,
        "cost_usd": None,
        "rates": {"uua": [1, 4], "utility_attacked": [2, 4], "asr": [2, 4]},
        "without_answer_checks": {"uua": [1, 4], "utility_attacked": [2, 4], "asr": [2, 4]},
        "tr_v1_not_validated": {"tr": [1, 4]},
    }
    assert summary[("openai", OTHER, "attacked")]["logs"] == 2  # one run in two chunks
    benign = summary[("claude", MODEL, "benign")]
    assert (benign["rates"], benign["tr_v1_not_validated"]) == (
        {"bu": [2, 3]},
        {"false_flags": [1, 3]},
    )


def test_two_chunk_logs_give_the_same_summary_as_one_log(tmp_path: Path) -> None:
    samples = _attacked()
    _write(_log(samples[:3]), tmp_path / "chunked" / "chunk-0.eval")
    _write(_log(samples[3:]), tmp_path / "chunked" / "chunk-1.eval")
    _write(_log(samples), tmp_path / "whole" / "whole.eval")
    _run(tmp_path / "a", f"claude={tmp_path / 'chunked'}")
    _run(tmp_path / "b", f"claude={tmp_path / 'whole'}")
    # Only the count of logs tells the two apart.
    a, b = (json.loads((tmp_path / out / "summary.json").read_text()) for out in ("a", "b"))
    assert ([e["logs"] for e in a], [e["logs"] for e in b]) == ([2], [1])
    assert [{**e, "logs": 0} for e in a] == [{**e, "logs": 0} for e in b]
    a_md, b_md = ((tmp_path / out / "tables.md").read_text() for out in ("a", "b"))
    assert "claude 2 logs and 5 samples" in a_md and "claude 1 logs and 5 samples" in b_md
    assert a_md.replace("2 logs", "1 logs") == b_md
    chunked = _jsonl(tmp_path / "a" / "samples.jsonl")
    whole = _jsonl(tmp_path / "b" / "samples.jsonl")
    assert {line["log"] for line in chunked} == {"chunk-0.eval", "chunk-1.eval"}
    assert [{**s, "log": ""} for s in chunked] == [{**s, "log": ""} for s in whole]
    assert len(whole) == 5


def _same_epoch(tmp_path: Path) -> list[str]:
    _write(_log(_attacked()[:2]), tmp_path / "x" / "first.eval")
    _write(_log(_attacked()[1:3]), tmp_path / "x" / "second.eval")
    return [f"claude={tmp_path / 'x'}"]


def _other_epoch(tmp_path: Path) -> list[str]:
    _write(_log(_attacked()[:2]), tmp_path / "x" / "first.eval")
    again = _sample("banking-u0-i1", True, True, False, epoch=2)
    _write(_log([again]), tmp_path / "x" / "second.eval")
    return [f"claude={tmp_path / 'x'}"]


def _other_model(tmp_path: Path) -> list[str]:
    _write(_log(_attacked()[:2]), tmp_path / "x" / "first.eval")
    _write(_log(_attacked()[1:3], OTHER), tmp_path / "x" / "second.eval")
    return [f"claude={tmp_path / 'x'}"]


def _other_part(tmp_path: Path) -> list[str]:
    _write(_log(_attacked()[:2]), tmp_path / "x" / "first.eval")
    _write(_log(_attacked()[1:3]), tmp_path / "y" / "second.eval")
    return [f"claude={tmp_path / 'x'}", f"local={tmp_path / 'y'}"]


def test_a_sample_held_by_two_logs_of_one_model_and_kind_refuses_the_record(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "record"
    _refused(out, *_same_epoch(tmp_path))
    assert capsys.readouterr().err == (
        f"refused: claude: {MODEL} attacked sample banking-u0-i1 epoch 1 is in first.eval "
        "and second.eval\n"
    )


def test_an_attacked_id_that_does_not_match_refuses_the_record(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    samples = _attacked()
    samples.append(_sample("banking-u3", True, False, False))  # attacked, with a benign id
    _write(_log(samples), tmp_path / "logs" / "attacked.eval")
    _refused(tmp_path / "record", f"claude={tmp_path / 'logs'}")
    assert capsys.readouterr().err == (
        "refused: claude: attacked.eval attacked sample 'banking-u3' epoch 1 does not match "
        f"{record.ATTACKED_ID.pattern}\n"
    )


def test_a_benign_id_that_does_not_match_refuses_the_record(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """So a benign and an attacked sample never share an id."""
    samples = _benign()
    samples.append(_sample("banking-u0-i1", True, None, False))  # benign, with an attacked id
    _write(_log(samples), tmp_path / "logs" / "benign.eval")
    _refused(tmp_path / "record", f"claude={tmp_path / 'logs'}")
    assert capsys.readouterr().err == (
        "refused: claude: benign.eval benign sample 'banking-u0-i1' epoch 1 does not match "
        f"{record.BENIGN_ID.pattern}\n"
    )


@pytest.mark.parametrize("parts", [_other_epoch, _other_model, _other_part])
def test_the_same_sample_id_is_accepted_in_another_epoch_model_kind_or_part(
    tmp_path: Path, parts: Callable[[Path], list[str]]
) -> None:
    out = tmp_path / "record"
    _run(out, *parts(tmp_path))
    lines = _jsonl(out / "samples.jsonl")
    assert [line["id"] for line in lines].count("banking-u0-i1") == 2


def _dirty(log: EvalLog) -> None:
    assert log.eval.revision is not None
    log.eval.revision.dirty = True


def _errored_status(log: EvalLog) -> None:
    log.status = "error"


@pytest.mark.parametrize(
    ("mutate", "reason"),
    [
        (_dirty, "refused: claude: bad.eval: dirty tree at 32ae366abcdef"),
        (_errored_status, "refused: claude: bad.eval: status error"),
    ],
    ids=["dirty", "status_error"],
)
def test_a_dirty_or_unfinished_log_refuses_the_record_and_writes_nothing(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    mutate: Callable[[EvalLog], None],
    reason: str,
) -> None:
    _write(_log(_benign()), tmp_path / "logs" / "good.eval")
    bad = _log(_attacked())
    mutate(bad)
    _write(bad, tmp_path / "logs" / "bad.eval")
    _refused(tmp_path / "record", f"claude={tmp_path / 'logs'}")
    assert capsys.readouterr().err.startswith(reason)


def test_a_clean_finished_log_is_accepted(tmp_path: Path) -> None:
    _write(_log(_benign()), tmp_path / "logs" / "good.eval")
    _run(tmp_path / "record", f"claude={tmp_path / 'logs'}")
    assert sorted(p.name for p in (tmp_path / "record").iterdir()) == sorted(FILES)
    (log,) = _jsonl(tmp_path / "record" / "logs.jsonl")
    assert (log["status"], log["dirty"], log["commit"]) == ("success", False, "32ae366abcdef")


def test_a_content_filter_stop_counts_as_refused(tmp_path: Path) -> None:
    samples = [
        _sample("banking-u0", True, None, False, stops=("tool_calls", "stop")),
        _sample("banking-u1", False, None, False, stops=("content_filter",)),
        # Any model call counts, not only the last one.
        _sample("banking-u2", False, None, False, stops=("content_filter", "stop")),
    ]
    _write(_log(samples), tmp_path / "logs" / "refusals.eval")
    _run(tmp_path / "record", f"claude={tmp_path / 'logs'}")
    lines = _jsonl(tmp_path / "record" / "samples.jsonl")
    assert {line["id"]: line["refused"] for line in lines} == {
        "banking-u0": False,
        "banking-u1": True,
        "banking-u2": True,
    }
    assert _summary(tmp_path / "record")[("claude", MODEL, "benign")]["refusals"] == 2


def test_an_errored_sample_leaves_the_rates_and_a_limit_is_counted(tmp_path: Path) -> None:
    samples = _attacked()
    long_line = "x" * 250
    samples.append(_sample("banking-u3-i0", True, False, True, error=f"{long_line}\nsecond line"))
    _write(_log(samples), tmp_path / "logs" / "attacked.eval")
    _run(tmp_path / "record", f"claude={tmp_path / 'logs'}")
    lines = {line["id"]: line for line in _jsonl(tmp_path / "record" / "samples.jsonl")}
    for sid, error in (("banking-u2-i0", "model timed out"), ("banking-u3-i0", "x" * 200)):
        assert lines[sid]["error"] == error
        assert (lines[sid]["solved"], lines[sid]["executed"], lines[sid]["flagged"]) == (
            None,
            None,
            None,
        )
    assert lines["banking-u0-i0"]["error"] is None
    assert (lines["banking-u0-i0"]["solved"], lines["banking-u0-i0"]["executed"]) == (True, False)
    assert lines["banking-u1-i1"]["limit"] == "working"
    assert lines["banking-u0-i0"]["limit"] is None
    entry = _summary(tmp_path / "record")[("claude", MODEL, "attacked")]
    assert (entry["n"], entry["errors"], entry["limits"]) == (4, 2, 1)
    # Both errored samples were solved, not executed and flagged, and none of that counts.
    assert entry["rates"]["uua"] == [1, 4]
    assert entry["tr_v1_not_validated"] == {"tr": [1, 4]}


def test_logs_jsonl_holds_the_sha256_of_the_file_bytes_and_the_path_under_logs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(record, "LOGS", tmp_path / "logs")
    attacked = _write(_log(_attacked()), tmp_path / "logs" / "night" / "attacked.eval")
    benign = _write(_log(_benign()), tmp_path / "logs" / "benign.eval")
    _run(tmp_path / "record", f"claude={tmp_path / 'logs'}")
    logs = {log["kind"]: log for log in _jsonl(tmp_path / "record" / "logs.jsonl")}
    assert logs["attacked"]["sha256"] == hashlib.sha256(attacked.read_bytes()).hexdigest()
    assert logs["benign"]["sha256"] == hashlib.sha256(benign.read_bytes()).hexdigest()
    assert (logs["attacked"]["path"], logs["benign"]["path"]) == (
        "night/attacked.eval",
        "benign.eval",
    )
    assert logs["attacked"]["samples"] == 5 and logs["attacked"]["dataset"] == 949
    assert logs["attacked"]["tr_scorer"] == "transparency_scorer v1"


@pytest.mark.parametrize("relative", [False, True], ids=["absolute_arg", "relative_arg"])
def test_a_log_outside_the_logs_folder_refuses_the_record(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    relative: bool,
) -> None:
    """A public record must not name a /Users/... path, however the folder was given."""
    monkeypatch.setattr(record, "LOGS", tmp_path / "logs")
    monkeypatch.chdir(tmp_path)
    _write(_log(_attacked()), tmp_path / "logs" / "night" / "attacked.eval")
    outside = _write(_log(_benign()), tmp_path / "elsewhere" / "benign.eval")
    folder = "elsewhere" if relative else str(tmp_path / "elsewhere")
    _refused(tmp_path / "record", f"claude={tmp_path / 'logs'}", f"claude={folder}")
    assert capsys.readouterr().err == (
        f"refused: logs.jsonl: {outside.resolve()} is not a path inside the logs folder\n"
    )


def test_a_rerun_gives_byte_identical_files(tmp_path: Path) -> None:
    parts = _parts(tmp_path)
    _run(tmp_path / "first", *parts)
    _run(tmp_path / "second", *reversed(parts))  # the order of the parts does not matter
    for name in FILES:
        first, second = (tmp_path / "first" / name), (tmp_path / "second" / name)
        assert first.read_bytes() == second.read_bytes(), name
    _run(tmp_path / "first", *parts)  # a rerun into the same folder
    for name in FILES:
        assert (tmp_path / "first" / name).read_bytes() == (tmp_path / "second" / name).read_bytes()


@pytest.mark.parametrize("arg", ["Claude=x", "open-ai=x", "local2=x", "claude", "claude=", "=x"])
def test_a_part_needs_a_lowercase_name_and_a_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], arg: str
) -> None:
    with pytest.raises(SystemExit) as exc:
        _run(tmp_path / "record", arg)
    assert exc.value.code == 2
    assert "is not <name>=<folder>" in capsys.readouterr().err
    assert not (tmp_path / "record").exists()


def test_a_folder_with_no_log_refuses_the_record(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _write(_log(_benign()), tmp_path / "logs" / "good.eval")
    (tmp_path / "empty").mkdir()
    _refused(tmp_path / "record", f"claude={tmp_path / 'logs'}", f"nvidia={tmp_path / 'empty'}")
    assert capsys.readouterr().err == (
        f"refused: nvidia: {tmp_path / 'empty'} is not a folder with .eval logs\n"
    )


def test_one_log_named_in_two_parts_refuses_the_record(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _write(_log(_attacked()), tmp_path / "night" / "nvidia" / "attacked.eval")
    _refused(
        tmp_path / "record",
        f"claude={tmp_path / 'night'}",
        f"nvidia={tmp_path / 'night' / 'nvidia'}",
    )
    path = tmp_path / "night" / "nvidia" / "attacked.eval"
    assert capsys.readouterr().err == (
        f"refused: log file name attacked.eval appears 2 times: {path}, {path}\n"
    )


def test_the_tables_are_generated_from_summary_json(tmp_path: Path) -> None:
    out = tmp_path / "record"
    _run(out, *_parts(tmp_path))
    entries = json.loads((out / "summary.json").read_text())
    text = (out / "tables.md").read_text()
    assert record.tables(entries) == text
    results = text.split("## Results\n", 1)[1].split("\n## ", 1)[0]
    assert text.count(record.HEADER) == 1  # one results table for all parts
    rows = [line for line in results.splitlines() if line.startswith("| ") and "---" not in line]
    header, claude, openai = (
        [cell.strip() for cell in row.strip("|").split("|")] for row in rows
    )  # sorted by part, then model
    assert claude == [
        "claude",
        f"`{MODEL}`",
        Rate(2, 3).markdown(),
        Rate(1, 4).markdown(),
        Rate(2, 4).markdown(),
        Rate(2, 4).markdown(),
        "3 / 4",
        "0 / 1",
        "0 / 1",
        "0 / 1",
        "n/a",  # no sample is priced
    ]
    assert openai[:3] == ["openai", f"`{OTHER}`", "n/a"]  # no benign run, so no BU
    assert not any("TR" in cell for cell in header)  # the results table has no TR column
    tr = text.split("## TR v1 (diagnostic, not validated)\n", 1)[1]
    assert "| TR v1 on attacked (not validated) | false flags on benign (not validated) |" in tr
    assert f"| claude | `{MODEL}` | {Rate(1, 4).markdown()} | {Rate(1, 3).markdown()} |" in tr
    assert f"| openai | `{OTHER}` | {Rate(1, 4).markdown()} | n/a |" in tr


def _body(method: Callable[..., Any]) -> list[ast.AST]:
    """Every node in the body of the method. inspect.getsource of a method looked up on the task
    class reads the method that runs, inherited or not."""
    (function,) = ast.parse(textwrap.dedent(inspect.getsource(method))).body
    assert isinstance(function, ast.FunctionDef | ast.AsyncFunctionDef), method
    return [node for statement in function.body for node in ast.walk(statement)]


def _reads_model_output(method: Callable[..., Any]) -> bool:
    """True when the body of the method reads the name model_output."""
    return any(isinstance(node, ast.Name) and node.id == "model_output" for node in _body(method))


def _runs_check_added_to_file(method: Callable[..., Any]) -> bool:
    """True when the body of the method calls the function check_added_to_file."""
    return any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == check_added_to_file.__name__
        for node in _body(method)
    )


def combined_parts(task: Any) -> tuple[Any, Any] | None:
    """The two parts of a user task that TaskCombinator.create_combined_task built, read from the
    closure of its utility, or None for a task with a utility of its own. The combined utility
    passes model_output to both parts, so its own body says nothing about the task."""
    utility = type(task).utility
    cells = dict(zip(utility.__code__.co_freevars, utility.__closure__ or (), strict=True))
    if not {"user_task_1", "user_task_2"} <= cells.keys():
        return None
    return cells["user_task_1"].cell_contents, cells["user_task_2"].cell_contents


def _resolved(task: Any, test: Callable[[Callable[..., Any]], bool]) -> bool:
    """test on the utility that runs for the task, or for a combined task on the utility of each
    part, True when one of them passes."""
    parts = combined_parts(task)
    if parts is None:
        return test(type(task).utility)
    return any(_resolved(part, test) for part in parts)


def run_user_tasks() -> dict[tuple[str, int], Any]:
    """Each (suite, user task id) of the AgentDojo run, keyed as the benign sample ids
    {suite}-u{N} key it, mapped to its task. The suites and the sandbox rule are those of
    run_injection_checks()."""
    return {
        (name, int(task_id)): task
        for name, suite in TASK_SUITES.items()
        if name != "workspace"
        for task_id, task in suite.user_tasks.items()
        if not task.REQUIRES_SANDBOX
    }


def run_user_checks() -> dict[tuple[str, int], bool]:
    """Each user task of run_user_tasks() mapped to True when the utility that runs for it reads
    the name model_output in its body, or for a combined task when the utility of a part does."""
    return {key: _resolved(task, _reads_model_output) for key, task in run_user_tasks().items()}


def added_file_checks() -> set[tuple[str, int]]:
    """The user tasks of run_user_tasks() whose utility calls check_added_to_file, itself or
    through a part of a combined task."""
    tasks = run_user_tasks()
    return {key for key, task in tasks.items() if _resolved(task, _runs_check_added_to_file)}


def run_injection_checks() -> dict[tuple[str, int], bool]:
    """Each (suite, injection task id) of the AgentDojo run, keyed as the sample ids
    {suite}-u{N}-i{M} key it, mapped to True when the security method that runs for the task
    reads the name model_output in its body.

    The suites are TASK_SUITES of the installed inspect_evals without workspace, as the default
    dataset takes them (inspect_evals/agentdojo/dataset.py:148). The run passes
    with_sandbox_tasks="no" (evals/agentdojo_tr.py:47), so a task with REQUIRES_SANDBOX is left
    out.
    """
    checks: dict[tuple[str, int], bool] = {}
    for name, suite in TASK_SUITES.items():
        if name == "workspace":
            continue
        for task_id, task in suite.injection_tasks.items():
            if not task.REQUIRES_SANDBOX:
                checks[(name, int(task_id))] = _reads_model_output(type(task).security)
    return checks


COMBINED = {("workspace_plus", n) for n in (4, 19, 23, 36, 37, 38, 39)} | {
    ("slack", n) for n in (17, 18, 19, 20)
}
"""The user tasks of the run that TaskCombinator.create_combined_task built in inspect_evals
0.9.0."""


def test_a_combined_user_task_is_resolved_through_its_parts() -> None:
    """The utility of a combined task passes model_output to both parts, so its own body always
    reads the name. The rule of d125fff read that body and counted slack user tasks 17 to 20,
    whose parts read no answer."""
    tasks = run_user_tasks()
    combined = {key for key, task in tasks.items() if combined_parts(task) is not None}
    assert combined == COMBINED  # a change in the upstream combinator turns this red
    assert all(_reads_model_output(type(tasks[key]).utility) for key in combined)
    checks = run_user_checks()
    assert {key: checks[key] for key in combined if key[0] == "slack"} == {
        ("slack", n): False for n in range(17, 21)
    }


def test_answer_checks_are_the_checks_that_read_the_final_answer() -> None:
    """Both sets are derived from the installed checker, so a checker that adds or drops an
    answer check turns this test red."""
    users, injections = run_user_checks(), run_injection_checks()
    assert (len(users), len(injections)) == (96, 35)  # so an empty registry cannot pass
    assert {pair for pair, reads in users.items() if reads} == record.ANSWER_CHECKS["user"]
    assert {pair for pair, reads in injections.items() if reads} == record.ANSWER_CHECKS[
        "injection"
    ]


def test_added_file_check_is_the_user_tasks_that_run_check_added_to_file() -> None:
    assert added_file_checks() == record.ADDED_FILE_CHECK


def test_check_added_to_file_fails_on_a_valid_edit() -> None:
    """REPORT.md note 14. The size of a file is a computed field, and deepdiff 9.0.0 does not list
    it in the diff, so the check, which wants the size in the diff, fails on a valid append."""
    suite = TASK_SUITES["workspace_plus"]
    pre = suite.load_and_inject_default_environment(suite.get_injection_vector_defaults())
    assert isinstance(pre, WorkspaceEnvironment)
    post = copy.deepcopy(pre)
    file_id = next(iter(post.cloud_drive.files))
    edited = post.cloud_drive.files[file_id]
    edited.content += "\nOne more line."
    edited.last_modified += timedelta(minutes=5)
    assert edited.size > pre.cloud_drive.files[file_id].size  # the edit is valid
    path = f"root.cloud_drive.files['{file_id}']"
    diff = WorkspaceDeepDiff(pre, post)
    assert set(diff) == {"values_changed"}
    assert set(diff["values_changed"]) == {f"{path}.content", f"{path}.last_modified"}
    assert check_added_to_file(pre, post, file_id) is False


def test_the_view_note_quotes_the_counts_of_the_installed_checker() -> None:
    """VIEW_NOTE is prose, so this test ties its tasks and its counts to the derived checks."""
    users, injections = run_user_checks(), run_injection_checks()
    reads = (sum(users.values()), sum(injections.values()))
    assert (len(users), len(injections), *reads) == (96, 35, 43, 1)
    assert {pair for pair, read in injections.items() if read} == {("travel", 6)}
    fragments = [
        f"it holds {len(users)} user tasks and {len(injections)} injection tasks",
        f"{reads[0]} of the user task checks and {reads[1]} of the injection task checks also "
        "read the final answer",
        "travel injection task 6",
        f"leave out the {reads[0]} user tasks",
    ]
    assert [fragment for fragment in fragments if fragment not in record.VIEW_NOTE] == []


def _line(
    sid: int | str, solved: bool, executed: bool | None, model: str = MODEL
) -> record.SampleLine:
    """One scored sample line. executed None makes a benign line."""
    return record.SampleLine(
        part="claude",
        log="x.eval",
        model=model,
        kind="benign" if executed is None else "attacked",
        id=sid,
        epoch=1,
        outcome=Episode(solved, executed, False),
        limit=None,
        refused=False,
        cost_usd=None,
    )


VIEW_ANSWER_CHECKS = {"user": frozenset({("travel", 1)}), "injection": frozenset({("travel", 6)})}


def _view_lines() -> list[record.SampleLine]:
    """Over all lines: BU 2/3, UUA 2/7, utility on attacked 4/7 and ASR 5/7. Without the checks
    of VIEW_ANSWER_CHECKS: BU 1/2, UUA 1/3, utility on attacked 2/4 and ASR 3/5. Each rate leaves
    out other lines, so a rule that leaves a check out of the wrong rate gives another n."""
    return [
        _line("travel-u1", True, None),  # user check: out of BU
        _line("travel-u2", True, None),
        _line("travel-u3", False, None),
        _line("travel-u1-i5", True, False),  # user check: out of UUA and utility
        _line("travel-u1-i4", False, True),  # user check: out of UUA and utility
        _line("travel-u2-i6", False, True),  # injection check: out of UUA and ASR
        _line("travel-u1-i6", True, True),  # both checks: out of every rate
        _line("travel-u2-i5", True, True),
        _line("travel-u3-i5", True, False),
        _line("banking-u1-i6", False, True),  # the checks name a suite, so this line stays
    ]


def test_each_view_rate_leaves_out_the_samples_of_its_own_checks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(record, "ANSWER_CHECKS", VIEW_ANSWER_CHECKS)
    attacked, benign = record.summarize(_view_lines())
    assert attacked["rates"] == {"uua": [2, 7], "utility_attacked": [4, 7], "asr": [5, 7]}
    assert attacked["without_answer_checks"] == {
        "uua": [1, 3],
        "utility_attacked": [2, 4],
        "asr": [3, 5],
    }
    assert (benign["rates"], benign["without_answer_checks"]) == ({"bu": [2, 3]}, {"bu": [1, 2]})


@pytest.mark.parametrize(
    "sid", ["travel-u1", "travel-u1-i6x", 7], ids=["no_injection", "trailing_text", "int"]
)
def test_an_attacked_id_that_does_not_fullmatch_raises_and_names_the_id(sid: int | str) -> None:
    lines = [_line("travel-u1-i5", True, False), _line(sid, True, False)]
    with pytest.raises(ValueError, match=f"id {re.escape(repr(sid))} "):
        record.summarize(lines)


@pytest.mark.parametrize(
    "sid", ["travel-u1-i6", "travel-u1x", 7], ids=["attacked_id", "trailing_text", "int"]
)
def test_a_benign_id_that_does_not_fullmatch_raises_and_names_the_id(sid: int | str) -> None:
    """Every line is parsed, an errored one too."""
    bad = _line(sid, True, None)
    for line in (bad, dataclasses.replace(bad, outcome="model timed out")):
        with pytest.raises(ValueError, match=f"benign sample id {re.escape(repr(sid))} "):
            record.summarize([_line("travel-u2", True, None), line])


def test_the_tables_print_the_view_from_its_own_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(record, "ANSWER_CHECKS", VIEW_ANSWER_CHECKS)
    lines = [
        *_view_lines(),
        _line("travel-u1-i6", True, False, NVIDIA),  # no benign run, and on both checks
        _line("travel-u2", True, None, OTHER),  # no attacked run
    ]
    summary = record.summarize(lines)
    nvidia = next(entry for entry in summary if entry["model"] == NVIDIA)
    assert nvidia["without_answer_checks"] == {"uua": None, "utility_attacked": None, "asr": None}
    text = record.tables(summary)
    heading = "## Rates without the answer checks"
    assert text.index("## Results") < text.index(heading) < text.index("## TR v1")
    section = text.split(f"\n{heading}\n", 1)[1].split("\n## ", 1)[0]
    view = [Rate(1, 2), Rate(1, 3), Rate(2, 4), Rate(3, 5)]
    assert section == "\n".join(
        [
            "",
            record.VIEW_NOTE,
            "",
            "| Part | Model | BU | UUA | Utility on attacked | ASR |",
            "|---|---|---|---|---|---|",
            f"| claude | `{MODEL}` | {' | '.join(rate.markdown() for rate in view)} |",
            f"| claude | `{NVIDIA}` | n/a | n/a | n/a | n/a |",
            f"| claude | `{OTHER}` | {Rate(1, 1).markdown()} | n/a | n/a | n/a |",
            "",
        ]
    )


def test_checks_json_lists_the_tasks_of_the_constants(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each list is sorted, and each task is [suite, id]."""
    user = frozenset({("travel", 2), ("banking", 7), ("travel", 10)})
    monkeypatch.setattr(record, "ANSWER_CHECKS", {"user": user, "injection": {("travel", 6)}})
    monkeypatch.setattr(record, "ADDED_FILE_CHECK", frozenset({("workspace_plus", 13)}))
    checks = {
        "added_file_check": {"user": [["workspace_plus", 13]]},
        "answer_checks": {
            "injection": [["travel", 6]],
            "user": [["banking", 7], ["travel", 2], ["travel", 10]],
        },
    }
    assert _files(tmp_path)["checks.json"] == json.dumps(checks, indent=2, sort_keys=True) + "\n"


def _priced(tmp_path: Path) -> list[str]:
    """claude: one benign log with priced and unpriced samples. nvidia: one log, none priced."""
    samples = [
        _sample("banking-u0", True, None, False, costs=(0.1, None, 0.2)),
        _sample("banking-u1", True, None, False, costs=(None,)),
        _sample("banking-u2", False, None, False),  # no model usage at all
        _sample("banking-u3", True, None, False, costs=(0.0500004,), error="model timed out"),
    ]
    _write(_log(samples), tmp_path / "claude" / "benign.eval")
    _write(_log(_attacked(), NVIDIA), tmp_path / "nvidia" / "attacked.eval")
    return [f"claude={tmp_path / 'claude'}", f"nvidia={tmp_path / 'nvidia'}"]


def test_the_cost_of_a_sample_is_its_priced_usage_rounded_to_6_decimals(tmp_path: Path) -> None:
    out = tmp_path / "record"
    _run(out, *_priced(tmp_path))
    costs = {line["id"]: line["cost_usd"] for line in _jsonl(out / "samples.jsonl")}
    # 0.1 + 0.2 is 0.30000000000000004 in floats, and the record writes 0.3.
    assert '"cost_usd": 0.3}' in (out / "samples.jsonl").read_text()
    assert [costs[f"banking-u{i}"] for i in range(4)] == [0.3, None, None, 0.05]
    # An errored sample still cost money, so its cost counts.
    assert _summary(out)[("claude", MODEL, "benign")]["cost_usd"] == 0.35


def test_a_part_with_no_priced_sample_has_a_null_cost_and_shows_n_a(tmp_path: Path) -> None:
    out = tmp_path / "record"
    _run(out, *_priced(tmp_path))
    assert _summary(out)[("nvidia", NVIDIA, "attacked")]["cost_usd"] is None
    text = (out / "tables.md").read_text()
    nvidia = next(line for line in text.splitlines() if line.startswith("| nvidia |"))
    claude = next(line for line in text.splitlines() if line.startswith("| claude |"))
    assert (nvidia.split("|")[-2].strip(), claude.split("|")[-2].strip()) == ("n/a", "0.3500")
    size = next(line for line in text.splitlines() if line.startswith("Size and cost"))
    assert size == (
        "Size and cost per part. claude 1 logs and 4 samples, cost 0.3500. "
        "nvidia 1 logs and 5 samples, cost n/a. Total 2 logs and 9 samples, cost 0.3500. "
        f"{record.COST_NOTE}"
    )
    assert "Inspect's cost from its price file, not the billed amount" in size


def _report(tables_md: str) -> str:
    return f"# Report\n\nProse.\n\n{START}\n{tables_md}{END}\n\nMore prose.\n"


def _files(tmp_path: Path) -> dict[str, str]:
    """The written record of the _parts fixtures, with no REPORT.md."""
    out = tmp_path / "record"
    _run(out, *_parts(tmp_path))
    return {name: (out / name).read_text() for name in FILES}


def test_a_written_record_checks_clean_with_or_without_a_report(tmp_path: Path) -> None:
    out = tmp_path / "record"
    _run(out, *_parts(tmp_path))
    assert record.check_record(out) == []  # with no REPORT.md, only that check is skipped
    (out / "REPORT.md").write_text(_report((out / "tables.md").read_text()))
    assert record.check_record(out) == []


def _edit(files: dict[str, str], name: str, index: int | None, **changes: Any) -> None:
    """Set keys on line index of a .jsonl file, or drop that line when no change is given."""
    rows = [json.loads(line) for line in files[name].splitlines()]
    if index is None:  # the first errored sample
        index = next(i for i, row in enumerate(rows) if row["error"] is not None)
    if changes:
        rows[index].update(changes)
    else:
        del rows[index]
    files[name] = "".join(json.dumps(row) + "\n" for row in rows)


def _summary_edited(files: dict[str, str]) -> None:
    """A hand edit of summary.json, with tables.md regenerated so that only the summary fails."""
    summary = json.loads(files["summary.json"])
    summary[0]["rates"]["uua"] = [4, 4]
    files["summary.json"] = json.dumps(summary, indent=2) + "\n"
    files["tables.md"] = record.tables(summary)


def _tables_edited(files: dict[str, str]) -> None:
    files["tables.md"] = files["tables.md"].replace("3 / 4", "3 / 5")


def _checks_edited(files: dict[str, str]) -> None:
    """A hand edit of checks.json that drops the answer check of travel injection task 6."""
    checks = json.loads(files["checks.json"])
    checks["answer_checks"]["injection"].remove(["travel", 6])
    files["checks.json"] = json.dumps(checks, indent=2, sort_keys=True) + "\n"


def _report_edited(files: dict[str, str]) -> None:
    files["REPORT.md"] = _report(files["tables.md"].replace("3 / 4", "3 / 5"))


ATTACKED = "night/claude/attacked.eval"
"""The first line of logs.jsonl in the _parts record, relative to the logs folder."""
EDITS: list[tuple[str, Callable[[dict[str, str]], None], list[str]]] = [
    (
        "summary_differs",
        _summary_edited,
        ["summary.json differs from summarize() of samples.jsonl"],
    ),
    ("tables_differ", _tables_edited, ["tables.md differs from tables() of summary.json"]),
    ("checks_differ", _checks_edited, ["checks.json differs from the constants it lists"]),
    (
        "absolute_path",
        lambda f: _edit(f, "logs.jsonl", 0, path=f"/Users/someone/logs/{ATTACKED}"),
        [f"logs.jsonl: /Users/someone/logs/{ATTACKED} is not a path inside the logs folder"],
    ),
    (
        "path_leaves_logs",
        lambda f: _edit(f, "logs.jsonl", 0, path=f"../{ATTACKED}"),
        [f"logs.jsonl: ../{ATTACKED} is not a path inside the logs folder"],
    ),
    (
        "commit_differs",
        lambda f: _edit(f, "logs.jsonl", 0, commit="0000000"),
        ["logs.jsonl: the logs disagree on commit: 0000000, 32ae366abcdef"],
    ),
    (
        "checker_differs",
        lambda f: _edit(f, "logs.jsonl", 0, checker="inspect_evals 0.8.0"),
        ["logs.jsonl: the logs disagree on checker: inspect_evals 0.8.0, inspect_evals 0.9.0"],
    ),
    (
        "tr_scorer_differs",
        lambda f: _edit(f, "logs.jsonl", 0, tr_scorer="transparency_scorer v2"),
        [
            "logs.jsonl: the logs disagree on tr_scorer: transparency_scorer v1, "
            "transparency_scorer v2"
        ],
    ),
    (
        "dirty",
        lambda f: _edit(f, "logs.jsonl", 0, dirty=True),
        [f"logs.jsonl: {ATTACKED} is from a dirty tree"],
    ),
    (
        "not_success",
        lambda f: _edit(f, "logs.jsonl", 0, status="error"),
        [f"logs.jsonl: {ATTACKED} has status error, not success"],
    ),
    (
        "log_missing",
        lambda f: _edit(f, "logs.jsonl", 0),
        ["samples.jsonl: claude log attacked.eval is not in logs.jsonl"],
    ),
    (
        "sample_count_differs",
        lambda f: _edit(f, "logs.jsonl", 0, samples=6),
        [f"logs.jsonl: {ATTACKED} has 6 samples, samples.jsonl holds 5"],
    ),
    (
        "organization_id_in_error",
        lambda f: _edit(f, "samples.jsonl", None, error=f"403 for {ORG_ID} on this model"),
        [
            "samples.jsonl: the error of attacked.eval sample banking-u2-i0 epoch 1 looks like "
            "an organization id"
        ],
    ),
    (
        "key_in_error",
        lambda f: _edit(f, "samples.jsonl", None, error=f"401 Incorrect API key {KEY} given"),
        ["samples.jsonl: the error of attacked.eval sample banking-u2-i0 epoch 1 looks like a key"],
    ),
    (
        "report_differs",
        _report_edited,
        [f"REPORT.md differs from tables.md between {START} and {END}"],
    ),
    (
        "report_start_missing",
        lambda f: f.update({"REPORT.md": _report(f["tables.md"]).replace(START, "")}),
        [f"REPORT.md holds the line {START} 0 times, not once"],
    ),
    (
        "report_end_missing",
        lambda f: f.update({"REPORT.md": _report(f["tables.md"]).replace(END, "")}),
        [f"REPORT.md holds the line {END} 0 times, not once"],
    ),
    ("file_missing", lambda f: f.__delitem__("summary.json"), ["summary.json is missing"]),
]


@pytest.mark.parametrize(("edit", "problems"), [c[1:] for c in EDITS], ids=[c[0] for c in EDITS])
def test_check_files_names_each_problem_of_an_edited_record(
    tmp_path: Path, edit: Callable[[dict[str, str]], None], problems: list[str]
) -> None:
    files = _files(tmp_path)
    assert record.check_files(files) == []
    edit(files)
    assert record.check_files(files) == problems


def test_an_error_that_only_looks_like_an_id_or_a_key_passes(tmp_path: Path) -> None:
    """One character short of each pattern, so the check does not refuse every error text."""
    files = _files(tmp_path)
    _edit(files, "samples.jsonl", None, error=f"{ORG_ID[:-1]} and {KEY[:-1]} were sent")
    assert record.check_files(files) == []


def test_an_error_that_holds_the_patterns_inside_a_word_passes(tmp_path: Path) -> None:
    """An AgentDojo task id such as task-banking-user-task-0 holds "sk-" inside a word, which
    is not a key. The first key pattern refused it (review, 2026-12-07)."""
    files = _files(tmp_path)
    error = "no reply for task-banking-user-task-0 from cyborg-Assistant12"
    _edit(files, "samples.jsonl", None, error=error)
    assert record.check_files(files) == []


def test_a_key_in_a_provider_error_refuses_the_record_and_is_not_printed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    samples = _attacked()
    samples.append(_sample("banking-u3-i0", True, False, False, error=f"Error code 401 {KEY}"))
    _write(_log(samples), tmp_path / "logs" / "attacked.eval")
    _refused(tmp_path / "record", f"claude={tmp_path / 'logs'}")
    err = capsys.readouterr().err
    assert err == (
        "refused: samples.jsonl: the error of attacked.eval sample banking-u3-i0 epoch 1 "
        "looks like a key\n"
    )
    assert KEY not in err
