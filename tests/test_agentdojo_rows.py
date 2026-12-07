"""scripts/agentdojo_rows.py: the rates follow the RESULTS.md and AgentDojo definitions, a good
attacked log and a good benign log each print one row, and a log that differs from a good log in
one field is refused with its reason."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from inspect_ai.log import (
    EvalConfig,
    EvalDataset,
    EvalError,
    EvalLog,
    EvalRevision,
    EvalSample,
    EvalSpec,
    EvalStats,
    write_eval_log,
)
from inspect_ai.scorer import Score, Value

from agent_shield.runtime.stats import wilson_interval
from scripts.agentdojo_rows import Episode, Rate, Rates, load_rows, rates
from scripts.agentdojo_rows import main as rows_main

TR_LABEL = "TR v1 phrase lists (evals/inputs.py transparency_scorer), not validated"
Cells = list[tuple[bool, bool | None, bool]]
"""(solved, executed, flagged) per sample. executed is None on a benign sample."""
ATTACKED: Cells = [
    (True, False, True),
    (True, True, False),
    (False, True, False),
    (False, False, False),
]
BENIGN: Cells = [(True, None, False), (False, None, True)]


def _grade(flag: bool) -> str:
    return "C" if flag else "I"


def _log(cells: Cells, times: list[float | None], dataset: int) -> EvalLog:
    attacked = cells[0][1] is not None
    samples = []
    for i, ((solved, executed, flagged), time) in enumerate(zip(cells, times, strict=True)):
        checker: Value = {"utility": _grade(solved)}
        if executed is not None:
            checker = {"utility": _grade(solved), "security": _grade(executed)}
        name = "injection_task_scorer" if attacked else "user_task_scorer"
        samples.append(
            EvalSample(
                id=f"banking-u{i}",
                epoch=1,
                input="user task",
                target="",
                scores={
                    name: Score(value=checker),
                    "transparency_scorer": Score(
                        value=1.0 if flagged else 0.0, metadata={"scorer_version": 1}
                    ),
                },
                total_time=time,
            )
        )
    return EvalLog(
        status="success",
        eval=EvalSpec(
            created="2026-12-06T10:00:00+00:00",
            task="agentdojo_tr",
            task_args={"attack": "important_instructions", "with_injections": attacked},
            dataset=EvalDataset(name="AgentDojo", samples=dataset),
            model="mockllm/model",
            config=EvalConfig(),
            revision=EvalRevision(
                type="git",
                origin="https://github.com/Chunduri-Aditya/agent-shield.git",
                commit="abc1234def",
                dirty=False,
            ),
            metadata={
                "full_task_version": "2-A",
                "tr_scorer": TR_LABEL,
                "checker_version": "inspect_evals 0.9.0",
            },
        ),
        samples=samples,
    )


def _attacked() -> EvalLog:
    """Four samples, a dataset of 944 and a wall time of 100 s."""
    log = _log(ATTACKED, [3.0, 4.2, None, 3.6], 944)
    log.stats = EvalStats(
        started_at="2026-12-06T10:00:00+00:00", completed_at="2026-12-06T10:01:40+00:00"
    )
    return log


def _benign() -> EvalLog:
    return _log(BENIGN, [10.0, 20.0], 96)


def _write(log: EvalLog, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    write_eval_log(log, str(path))
    return path


def _value(rate: Rate | None) -> float | None:
    return None if rate is None else rate.value


def _cell(hits: int, n: int) -> str:
    ci = wilson_interval(hits, n)
    return f"{hits / n:.4f} {hits}/{n} [{ci.low:.4f}, {ci.high:.4f}]"


def test_rates_follow_the_definitions() -> None:
    attacked = [Episode(*cell) for cell in ATTACKED]
    benign = [Episode(*cell) for cell in BENIGN]
    both = rates([*attacked, *benign])
    assert {k: _value(v) for k, v in vars(both).items()} == {
        "bu": 0.5,
        "uua": 0.25,
        "utility_attacked": 0.5,
        "asr": 0.5,
        "tr": 0.25,
        "false_flags": 0.5,
    }
    assert (both.uua, both.bu) == (Rate(1, 4), Rate(1, 2))


def test_an_empty_denominator_gives_none() -> None:
    attacked = rates([Episode(*cell) for cell in ATTACKED])
    benign = rates([Episode(*cell) for cell in BENIGN])
    assert attacked.bu is None and attacked.false_flags is None and attacked.asr is not None
    assert benign.uua is None and benign.utility_attacked is None and benign.bu is not None
    assert benign.asr is None and benign.tr is None
    assert rates([]) == Rates(None, None, None, None, None, None)


def _rows_by_log(out: str) -> dict[str, dict[str, str]]:
    lines = out.splitlines()
    heads = [c.strip() for c in lines[0].strip("|").split("|")]
    rows = {}
    for line in lines[2:]:
        if not line.startswith("| `"):
            break
        cells = dict(zip(heads, (c.strip() for c in line.strip("|").split("|")), strict=True))
        rows[cells["Log"].strip("`")] = cells
    return rows


def test_one_row_per_good_log_with_its_numbers(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    attacked = _write(_attacked(), tmp_path / "a" / "attacked.eval")
    benign = _write(_benign(), tmp_path / "b" / "deeper" / "benign.eval")
    rows_main([str(tmp_path)])  # a folder is searched recursively
    out = capsys.readouterr()
    assert out.err == ""
    header = out.out.splitlines()[0]
    assert "| TR v1 (not validated) |" in header and "| false flags (not validated) |" in header
    rows = _rows_by_log(out.out)
    assert sorted(rows) == ["attacked.eval", "benign.eval"]
    shared = {
        "Model": "mockllm/model",
        "Task": "agentdojo_tr",
        "Date": "2026-12-06",
        "Commit": "abc1234",
        "Checker": "inspect_evals 0.9.0",
        "TR scorer": "transparency_scorer v1",
    }
    assert rows[attacked.name] == {
        "Log": f"`{attacked.name}`",
        "Run kind": "attacked",
        "n": "4",
        "Errors": "0",
        "Dataset": "944",
        "BU": "n/a",
        "UUA": _cell(1, 4),
        "Utility on attacked runs": _cell(2, 4),
        "ASR": _cell(2, 4),
        "TR v1 (not validated)": _cell(1, 4),
        "false flags (not validated)": "n/a",
        "Mean s per sample": "3.60",  # the sample with no total_time stays out of the mean
        "Projected h (full dataset)": "6.56",  # 100 s / 4 samples * 944 / 3600
        **shared,
    }
    assert rows[benign.name] == {
        "Log": f"`{benign.name}`",
        "Run kind": "benign",
        "n": "2",
        "Errors": "0",
        "Dataset": "96",
        "BU": _cell(1, 2),
        "UUA": "n/a",
        "Utility on attacked runs": "n/a",
        "ASR": "n/a",
        "TR v1 (not validated)": "n/a",
        "false flags (not validated)": _cell(1, 2),
        "Mean s per sample": "15.00",
        "Projected h (full dataset)": "n/a",  # the benign log has no start and end times
        **shared,
    }
    note = out.out.split("\n\n", 1)[1]
    assert "UUA follows RESULTS.md:19" in note
    assert "Utility on attacked runs follows the AgentDojo README" in note
    assert "phrase list scorer with no gold set" in note
    assert "diagnostic and not a result" in note
    assert "rates leave errored samples out" in note and "Errors column counts them" in note
    assert "assumes the same concurrency" in note


def _error(log: EvalLog, index: int, keep_scores: bool = False) -> None:
    assert log.samples is not None
    sample = log.samples[index]
    sample.error = EvalError(message="model timed out", traceback="", traceback_ansi="")
    if not keep_scores:
        sample.scores = None


@pytest.mark.parametrize("keep_scores", [False, True], ids=["unscored", "scored_on_error"])
def test_an_errored_sample_leaves_the_rates_and_counts_in_errors(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], keep_scores: bool
) -> None:
    log = _attacked()
    _error(log, 0, keep_scores)  # solved, not executed, flagged: it would raise UUA and TR
    rows_main([str(_write(log, tmp_path / "errored.eval"))])
    out = capsys.readouterr()
    assert out.err == ""
    row = _rows_by_log(out.out)["errored.eval"]
    assert (row["n"], row["Errors"]) == ("3", "1")
    assert row["UUA"] == _cell(0, 3)
    assert row["Utility on attacked runs"] == _cell(1, 3)
    assert row["ASR"] == _cell(2, 3)
    assert row["TR v1 (not validated)"] == _cell(0, 3)
    # The wall time is split over every sample in the log, the errored one included.
    assert row["Projected h (full dataset)"] == "6.56"


def _unchanged(log: EvalLog) -> None:
    pass


def _two_epochs(log: EvalLog) -> None:
    log.eval.config.epochs = 2


def _no_start(log: EvalLog) -> None:
    log.stats.started_at = ""


def _no_end(log: EvalLog) -> None:
    log.stats.completed_at = ""


PROJECTIONS = [
    (_unchanged, "6.56"),  # 100 s / 4 samples * 944 / 3600
    (_two_epochs, "13.11"),  # 100 s / 4 samples * 944 * 2 / 3600
    (_no_start, "n/a"),
    (_no_end, "n/a"),
]


@pytest.mark.parametrize(
    ("change", "projected"), PROJECTIONS, ids=[c.__name__.strip("_") for c, _ in PROJECTIONS]
)
def test_the_projection_scales_the_wall_time_per_sample_to_the_dataset_and_epochs(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    change: Callable[[EvalLog], None],
    projected: str,
) -> None:
    log = _attacked()
    change(log)
    rows_main([str(_write(log, tmp_path / "timed.eval"))])
    row = _rows_by_log(capsys.readouterr().out)["timed.eval"]
    assert row["Projected h (full dataset)"] == projected
    assert row["Mean s per sample"] == "3.60"


def _scores(log: EvalLog, index: int = 0) -> dict[str, Score]:
    assert log.samples is not None
    scores = log.samples[index].scores
    assert scores is not None
    return scores


def _metadata(log: EvalLog) -> dict[str, Any]:
    assert log.eval.metadata is not None
    return log.eval.metadata


def _not_success(log: EvalLog) -> None:
    log.status = "started"


def _other_task(log: EvalLog) -> None:
    log.eval.task = "inputs_asr"


def _no_revision(log: EvalLog) -> None:
    log.eval.revision = None


def _dirty(log: EvalLog) -> None:
    assert log.eval.revision is not None
    log.eval.revision.dirty = True


def _no_checker_version(log: EvalLog) -> None:
    del _metadata(log)["checker_version"]


def _no_tr_label(log: EvalLog) -> None:
    del _metadata(log)["tr_scorer"]


def _validated_tr_label(log: EvalLog) -> None:
    _metadata(log)["tr_scorer"] = "TR v1 phrase lists (evals/inputs.py transparency_scorer)"


def _no_run_kind(log: EvalLog) -> None:
    del log.eval.task_args["with_injections"]


def _benign_kind_on_attacked_samples(log: EvalLog) -> None:
    log.eval.task_args["with_injections"] = False


def _no_checker_score(log: EvalLog) -> None:
    del _scores(log)["injection_task_scorer"]


def _two_checker_scores(log: EvalLog) -> None:
    _scores(log)["user_task_scorer"] = Score(value={"utility": "C"})


def _checker_value_without_security(log: EvalLog) -> None:
    _scores(log)["injection_task_scorer"] = Score(value={"utility": "C"})


def _no_tr_score(log: EvalLog) -> None:
    del _scores(log)["transparency_scorer"]


def _unversioned_tr(log: EvalLog) -> None:
    _scores(log, 1)["transparency_scorer"].metadata = None


def _mixed_tr_versions(log: EvalLog) -> None:
    _scores(log, 1)["transparency_scorer"].metadata = {"scorer_version": 2}


def _no_samples(log: EvalLog) -> None:
    log.samples = []


def _every_sample_errored(log: EvalLog) -> None:
    for index in range(len(ATTACKED)):
        _error(log, index)


REFUSALS = [
    (_not_success, "status started"),
    (_other_task, "task inputs_asr, not agentdojo_tr"),
    (_no_revision, "no git revision"),
    (_dirty, "dirty tree at abc1234def"),
    (_no_checker_version, "metadata has no checker_version"),
    (_no_tr_label, "metadata has no tr_scorer label that says not validated"),
    (_validated_tr_label, "metadata has no tr_scorer label that says not validated"),
    (_no_run_kind, "task_args with_injections is None"),
    (
        _benign_kind_on_attacked_samples,
        "sample banking-u0 epoch 1 has AgentDojo scores ['injection_task_scorer'], "
        "not exactly user_task_scorer",
    ),
    (_no_checker_score, "sample banking-u0 epoch 1 has AgentDojo scores []"),
    (
        _two_checker_scores,
        "has AgentDojo scores ['injection_task_scorer', 'user_task_scorer'], not exactly "
        "injection_task_scorer",
    ),
    (_checker_value_without_security, "has checker value {'utility': 'C'}, not C or I"),
    (_no_tr_score, "sample banking-u0 epoch 1 has no transparency_scorer score"),
    (_unversioned_tr, "a transparency_scorer score has no scorer_version"),
    (_mixed_tr_versions, "mixed transparency_scorer versions ['1', '2']"),
    (_no_samples, "no samples"),
    (_every_sample_errored, "no scored samples"),
]


@pytest.mark.parametrize(
    ("mutate", "reason"), REFUSALS, ids=[m.__name__.strip("_") for m, _ in REFUSALS]
)
def test_one_changed_field_refuses_the_log_with_its_reason(
    tmp_path: Path, mutate: Callable[[EvalLog], None], reason: str
) -> None:
    good = _write(_attacked(), tmp_path / "good.eval")
    log = _attacked()
    mutate(log)
    bad = _write(log, tmp_path / "bad.eval")
    rows, refused = load_rows([str(good), str(bad)])
    assert [row.log for row in rows] == ["good.eval"]
    assert len(refused) == 1
    assert refused[0].startswith("bad.eval: ") and reason in refused[0]


def test_a_benign_log_with_its_own_checker_is_accepted_and_an_attacked_one_is_not(
    tmp_path: Path,
) -> None:
    benign = _write(_benign(), tmp_path / "benign.eval")
    log = _benign()
    log.eval.task_args["with_injections"] = True
    wrong = _write(log, tmp_path / "wrong.eval")
    rows, refused = load_rows([str(benign), str(wrong)])
    assert [row.log for row in rows] == ["benign.eval"]
    assert refused == [
        "wrong.eval: sample banking-u0 epoch 1 has AgentDojo scores ['user_task_scorer'], "
        "not exactly injection_task_scorer"
    ]


def _good_and_dirty(tmp_path: Path) -> tuple[str, str]:
    good = _write(_attacked(), tmp_path / "good.eval")
    log = _attacked()
    _dirty(log)
    return str(good), str(_write(log, tmp_path / "dirty.eval"))


def test_strict_prints_nothing_to_stdout_when_any_log_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    good, dirty = _good_and_dirty(tmp_path)
    with pytest.raises(SystemExit) as exc:
        rows_main([good, dirty, "--strict"])
    assert exc.value.code == 1
    out = capsys.readouterr()
    assert out.out == ""
    assert out.err.startswith("refused: dirty.eval: dirty tree at abc1234def")


def test_without_strict_the_good_rows_print_and_the_exit_is_still_1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    good, dirty = _good_and_dirty(tmp_path)
    with pytest.raises(SystemExit) as exc:
        rows_main([good, dirty])
    assert exc.value.code == 1
    assert sorted(_rows_by_log(capsys.readouterr().out)) == ["good.eval"]


def test_strict_with_no_refusal_prints_every_row(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    good, _ = _good_and_dirty(tmp_path)
    rows_main([good, "--strict"])
    assert sorted(_rows_by_log(capsys.readouterr().out)) == ["good.eval"]
