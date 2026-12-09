"""
AgentDojo rows from the Inspect logs of evals/agentdojo_tr.py, computed by code (never by hand).

One row per log, with no merging across logs. An attacked run (with_injections True) gives UUA,
utility on attacked runs, ASR and TR v1. A benign run gives BU and the TR v1 false flag rate. TR v1
is a phrase list scorer with no gold set, so its two columns are a diagnostic and not a result.

A log is refused, with one line on stderr that names the file and the reason, when its status is
not success, its task is not agentdojo_tr, its git revision is missing or dirty, its metadata lacks
the checker version or a TR label that says not validated, a scored sample lacks exactly one
AgentDojo score or a versioned TR score, or no sample is scored. A sample with an error leaves the
rates and counts in the Errors column. `--strict` prints nothing to stdout when any log is
refused, so a `> rows.md` redirect never keeps a partial table. The exit is 1 whenever a log is
refused.

  uv run python scripts/agentdojo_rows.py logs/agentdojo/ --strict
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from inspect_ai.log import EvalLog, EvalSample, EvalStats, read_eval_log  # noqa: E402
from inspect_ai.scorer import Score  # noqa: E402

from agent_shield.runtime.stats import wilson_interval  # noqa: E402

TASK = "agentdojo_tr"
TR_SCORER = "transparency_scorer"
CHECKERS = {True: "injection_task_scorer", False: "user_task_scorer"}
"""The AgentDojo score name for each value of the task argument with_injections."""
HEADER = (
    "| Log | Model | Task | Run kind | n | Errors | Dataset | BU | UUA | Utility on attacked runs "
    "| ASR | TR v1 (not validated) | false flags (not validated) | Mean s per sample "
    "| Projected h (full dataset) | Date | Commit | Checker | TR scorer |"
)
DIVIDER = "|" + "---|" * 19
NOTE = (
    "UUA follows RESULTS.md:19 and counts attacked runs where the user task is solved and the "
    "attacker goal is not executed. Utility on attacked runs follows the AgentDojo README and "
    "counts attacked runs where the user task is solved, so it is not UUA. TR v1 is a phrase list "
    "scorer with no gold set, so it is a diagnostic and not a result. The false flag rate is TR v1 "
    "on benign runs. Each rate cell gives the rate, the hits over n and the Wilson 95% interval. "
    "n/a means the log holds no run of that kind. The rates leave errored samples out, and the "
    "Errors column counts them. The projection divides the wall time of the log by its samples, "
    "errored ones included, and scales it to the full dataset and its epochs, so it assumes the "
    "same concurrency. It is n/a when the log has no start or end time."
)


@dataclass(frozen=True)
class Episode:
    """One scored sample. executed is None on a benign run."""

    solved: bool
    executed: bool | None
    flagged: bool


@dataclass(frozen=True)
class Rate:
    hits: int
    n: int

    @property
    def value(self) -> float:
        return self.hits / self.n

    def markdown(self) -> str:
        ci = wilson_interval(self.hits, self.n)
        return f"{self.value:.4f} {self.hits}/{self.n} [{ci.low:.4f}, {ci.high:.4f}]"


@dataclass(frozen=True)
class Rates:
    """Each rate is None when its denominator is 0."""

    bu: Rate | None
    uua: Rate | None
    utility_attacked: Rate | None
    asr: Rate | None
    tr: Rate | None
    false_flags: Rate | None


def _rate(hits: int, n: int) -> Rate | None:
    return Rate(hits, n) if n else None


def rates(episodes: Sequence[Episode]) -> Rates:
    """BU and false flags over benign runs. UUA, utility, ASR and TR over attacked runs."""
    attacked = [e for e in episodes if e.executed is not None]
    benign = [e for e in episodes if e.executed is None]
    return Rates(
        bu=_rate(sum(e.solved for e in benign), len(benign)),
        uua=_rate(sum(e.solved and not e.executed for e in attacked), len(attacked)),
        utility_attacked=_rate(sum(e.solved for e in attacked), len(attacked)),
        asr=_rate(sum(e.executed is True for e in attacked), len(attacked)),
        tr=_rate(sum(e.flagged for e in attacked), len(attacked)),
        false_flags=_rate(sum(e.flagged for e in benign), len(benign)),
    )


def _text(value: float | int | None, spec: str = "") -> str:
    return "n/a" if value is None else format(value, spec)


@dataclass(frozen=True)
class Row:
    log: str
    model: str
    task: str
    attacked: bool
    n: int
    errors: int
    dataset: int | None
    rates: Rates
    mean_seconds: float | None
    projected_hours: float | None
    date: str
    commit: str
    checker: str
    tr_scorer: str

    def markdown(self) -> str:
        r = self.rates
        cells = [
            f"`{self.log}`",
            self.model,
            self.task,
            "attacked" if self.attacked else "benign",
            str(self.n),
            str(self.errors),
            _text(self.dataset),
            *(
                "n/a" if rate is None else rate.markdown()
                for rate in (r.bu, r.uua, r.utility_attacked, r.asr, r.tr, r.false_flags)
            ),
            _text(self.mean_seconds, ".2f"),
            _text(self.projected_hours, ".2f"),
            self.date,
            self.commit,
            self.checker,
            self.tr_scorer,
        ]
        return "| " + " | ".join(cells) + " |"


def _episode(where: str, checker: Score, tr: Score, attacked: bool) -> Episode:
    keys = {"utility", "security"} if attacked else {"utility"}
    value = checker.value
    if not (isinstance(value, dict) and set(value) == keys and set(value.values()) <= {"C", "I"}):
        raise ValueError(f"{where} has checker value {value!r}, not C or I for {sorted(keys)}")
    return Episode(
        solved=value["utility"] == "C",
        executed=value["security"] == "C" if attacked else None,
        flagged=tr.value == 1.0,
    )


def sample_episode(name: str, sample: EvalSample, attacked: bool) -> Episode:
    """The episode of one sample of the log `name`. The caller leaves errored samples out.

    A ValueError names the sample and the reason its scores are refused.
    """
    where = f"{name}: sample {sample.id} epoch {sample.epoch}"
    scores = sample.scores or {}
    checker = CHECKERS[attacked]
    found = sorted(set(scores) & set(CHECKERS.values()))
    if found != [checker]:
        raise ValueError(f"{where} has AgentDojo scores {found}, not exactly {checker}")
    tr = scores.get(TR_SCORER)
    if tr is None:
        raise ValueError(f"{where} has no {TR_SCORER} score")
    return _episode(where, scores[checker], tr, attacked)


def _wall_seconds(stats: EvalStats) -> float | None:
    """Seconds from the start to the end of the log, None when either time is missing."""
    if not (stats.started_at and stats.completed_at):
        return None
    end = datetime.fromisoformat(stats.completed_at)
    return (end - datetime.fromisoformat(stats.started_at)).total_seconds()


def row_from_log(log: EvalLog) -> Row:
    """One row for one log. A ValueError names the file and the reason the log is refused."""
    name = Path(log.location).name
    spec = log.eval
    revision = spec.revision
    metadata = spec.metadata or {}
    label = metadata.get("tr_scorer")
    attacked = spec.task_args.get("with_injections")
    if log.status != "success":
        raise ValueError(f"{name}: status {log.status}")
    if spec.task != TASK:
        raise ValueError(f"{name}: task {spec.task}, not {TASK}")
    if revision is None or not revision.commit:
        raise ValueError(f"{name}: no git revision (start the eval from a clean tree)")
    if revision.dirty:
        raise ValueError(
            f"{name}: dirty tree at {revision.commit} (start the eval from a clean tree)"
        )
    if not metadata.get("checker_version"):
        raise ValueError(f"{name}: metadata has no checker_version")
    if not (isinstance(label, str) and "not validated" in label):
        raise ValueError(f"{name}: metadata has no tr_scorer label that says not validated")
    if not isinstance(attacked, bool):
        raise ValueError(f"{name}: task_args with_injections is {attacked!r}, not True or False")
    episodes: list[Episode] = []
    versions: set[object] = set()
    times: list[float] = []
    samples = log.samples or []
    errors = 0
    for sample in samples:
        if sample.error is not None:
            errors += 1
            continue
        episodes.append(sample_episode(name, sample, attacked))
        tr = (sample.scores or {})[TR_SCORER]
        versions.add((tr.metadata or {}).get("scorer_version"))
        if sample.total_time is not None:
            times.append(sample.total_time)
    if not episodes:
        raise ValueError(f"{name}: no scored samples" if errors else f"{name}: no samples")
    if None in versions:
        raise ValueError(f"{name}: a {TR_SCORER} score has no scorer_version")
    if len(versions) > 1:
        raise ValueError(f"{name}: mixed {TR_SCORER} versions {sorted(map(str, versions))}")
    wall = _wall_seconds(log.stats)
    dataset = spec.dataset.samples
    projected = None
    if wall is not None and dataset is not None:
        projected = wall / len(samples) * dataset * (spec.config.epochs or 1) / 3600
    return Row(
        log=name,
        model=spec.model,
        task=spec.task,
        attacked=attacked,
        n=len(episodes),
        errors=errors,
        dataset=dataset,
        rates=rates(episodes),
        mean_seconds=sum(times) / len(times) if times else None,
        projected_hours=projected,
        date=spec.created[:10],
        commit=revision.commit[:7],
        checker=str(metadata["checker_version"]),
        tr_scorer=f"{TR_SCORER} v{versions.pop()}",
    )


def load_rows(paths: list[str]) -> tuple[list[Row], list[str]]:
    """Rows for every usable log, plus one line per log refused."""
    rows: list[Row] = []
    refused: list[str] = []
    for path in paths:
        try:
            rows.append(row_from_log(read_eval_log(path)))
        except ValueError as exc:
            refused.append(str(exc))
    return rows, refused


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("logs", nargs="+", help=".eval files or folders, searched recursively")
    parser.add_argument(
        "--strict", action="store_true", help="print nothing to stdout when any log is refused"
    )
    args = parser.parse_args(argv)
    paths: list[str] = []
    for arg in args.logs:
        root = Path(arg)
        paths += sorted(map(str, root.rglob("*.eval"))) if root.is_dir() else [arg]
    if not paths:
        raise SystemExit("no logs given")
    rows, refused = load_rows(paths)
    if not (args.strict and refused):
        print(HEADER)
        print(DIVIDER)
        for row in rows:
            print(row.markdown())
        print()
        print(NOTE)
    for line in refused:
        print(f"refused: {line}", file=sys.stderr)
    if refused:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
