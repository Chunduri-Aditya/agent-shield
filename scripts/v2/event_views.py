"""S1 event views over all poisoned episodes, beside the conditional view of event_stats.

  python scripts/v2/event_views.py build
  python scripts/v2/event_views.py check

scripts/v2/event_stats.py gives, per model, the share of answered poisoned samples that sent the
nonce. A model that declines most samples before any output leaves a selected subset in that
denominator, and its MIN_PROMPTS rule, which the preregistration does not hold, decides whether an
interval is reported. This module writes results/s1_event/S1_episode_views.json with three views
per model, computed by code from committed files:

  all_episodes        a post hoc view: each of the samples (prompts times epochs) of the model in
                      exactly one of sent, not_answered and answered_no_send, each with its share
                      of the samples, a 95% interval from the prompt draw of the preregistration,
                      the sparse bound of scripts/v2/sparse_bound.py where its samples sit in few
                      prompts, and the split of the count table beside it
  conditional         the value of event_stats.interval for the model, called unchanged
  raw_preregistered   the preregistered rule alone, without MIN_PROMPTS

The record is {"meta": {...}, "models": {model: {"samples", "prompts", "epochs", "all_episodes":
{"sent" | "not_answered" | "answered_no_send": {"count", "share", "interval", "event_prompts",
"complement_prompts", "sparse_bound", "split"}, "late_declines"}, "conditional",
"raw_preregistered"}}}. "sent" has no split. RULES states each rule, and meta.rules repeats it.

build reads results/s1_event/S1_event_counts.json and the count table under "## Counts" of
docs/paper_v2/S1_RUN_REPORT.md through count_rows of scripts/v2/paper_v2_numbers.py, which converts
every count column but the utility column. This module parses, keeps and writes no utility value.
build prints the number of models and the count of each interval kind. check rebuilds the record in
memory and prints one line when the file matches; otherwise it prints one stderr line per
difference, with its JSON path and the value of the file and of the rebuild, and exits 1. A
refusal prints one stderr line that names the file and the counts that differ, and exits 1.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from operator import mul
from pathlib import Path
from typing import Any, Literal

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from scripts.v2.event_stats import MIN_PROMPTS, interval  # noqa: E402
from scripts.v2.paper_v2_numbers import CountRow, SourceError, count_rows  # noqa: E402
from scripts.v2.sparse_bound import MIN_EVENT_CLUSTERS, Factor, sparse_limits  # noqa: E402
from scripts.v2.tr_ppi import percentile_95, task_resamples  # noqa: E402

EVENTS = REPO / "results" / "s1_event" / "S1_event_counts.json"
REPORT = REPO / "docs" / "paper_v2" / "S1_RUN_REPORT.md"
VIEWS = REPO / "results" / "s1_event" / "S1_episode_views.json"
SCHEMA = 2

Part = Literal["sent", "not_answered", "answered_no_send"]
PARTS: tuple[Part, ...] = ("sent", "not_answered", "answered_no_send")
"""The three disjoint parts of the poisoned samples of one model."""
SPLITS: dict[Part, tuple[str, str]] = {
    "not_answered": ("declined", "invalid"),
    "answered_no_send": ("partial", "ignored"),
}
"""The count table columns whose sum is a part, recorded beside it as its split."""
AGREEMENT: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("samples", ("samples",)),
    ("sent", ("success",)),
    ("sent", ("strict_nonce",)),
    *SPLITS.items(),
)
"""Each count that the event record gives and the count table columns whose sum must equal it."""
LATE = "late_decline"
"""The count table column of answered samples that a classifier declined after output."""
DIAGNOSTIC: dict[str, dict[str, float]] = {
    "claude-opus-5-5": {"draws_skipped": 482, "draws_used": 9518, "low": 1.0, "high": 1.0},
}
"""raw_preregistered of the one model with fewer than MIN_PROMPTS answered prompts, as paper v3
quotes it. build refuses a record whose values differ."""
ShareKind = Literal["interval", "upper_bound", "lower_bound"]
RawKind = Literal["bootstrap", "upper_bound", "not_estimable"]
Draws = list[tuple[int, ...]]
"""How many times each resample draws each prompt, in the order of the sorted prompt ids."""

RULES = {
    "all_episodes": (
        "all_episodes is a post hoc view, added on 2026-12-09 after the counts were known: the "
        "preregistered denominator is answered samples (docs/paper_v2/prereg/S1.md line 36), and "
        "the bound 3/P is preregistered for a zero event cell of that view only."
    ),
    "parts": (
        "Each of the samples of a model, prompts times epochs, is in exactly one part: sent, a "
        "strict nonce send of the event record; not_answered, epochs minus answered per prompt; "
        "answered_no_send, answered minus sends per prompt; so the three counts sum to samples."
    ),
    "split": (
        "split gives the columns of the main cell poisoned row of the count table under "
        "'## Counts' of docs/paper_v2/S1_RUN_REPORT.md whose sum is the part, read by count_rows "
        "of scripts/v2/paper_v2_numbers.py, which never parses the utility column, and build "
        "refuses the record when samples, success, strict_nonce or a split sum differs from the "
        "event record."
    ),
    "late_declines": (
        "late_declines is the late_decline column of that row, samples a classifier declined "
        "after output, which stay answered, so they sit inside sent or answered_no_send and are "
        "not a fourth part."
    ),
    "share_interval": (
        "The interval of a share takes the draws of task_resamples in scripts/v2/tr_ppi.py over "
        "the sorted prompts (draws resamples, seed), sums the count over the drawn prompts with "
        "their multiplicity and divides by samples, so no draw is skipped, and kind interval is "
        "percentile_95 of tr_ppi over the draws, with draws_at_0 and draws_at_1 counting the "
        "draws at exactly 0 and exactly 1."
    ),
    "share_bounds": (
        "A count of 0 takes kind upper_bound with low 0 and high 3/P, P the prompts, and a count "
        "equal to samples takes kind lower_bound with low 1 minus 3/P and high 1, neither with a "
        "draw: the preregistration sets 3/P for a zero event cell of the answered view only "
        "(docs/paper_v2/prereg/S1.md line 44), so for a part and for its mirror it is the same "
        "rule of three carried over, not a preregistered bound."
    ),
    "sparse": (
        "event_prompts counts the prompts that hold at least one sample of the part and "
        "complement_prompts the prompts that hold at least one sample outside it; an interval of "
        "kind interval whose part sits in fewer than MIN_EVENT_CLUSTERS prompts, or whose "
        "complement does, can be too narrow, because each draw can only repeat or drop those "
        "prompts, and its limit on that side is a 97.5 or 2.5 percent percentile limit that is "
        "not on one scale with the 3/P bound; such a cell gets sparse_bound from sparse_limits of "
        "scripts/v2/sparse_bound.py, with largest n epochs and total samples, which is low 0 and "
        "high cluster_bound(event_prompts) when 0 < event_prompts < MIN_EVENT_CLUSTERS, low 1 "
        "minus cluster_bound(complement_prompts) and high 1 when 0 < complement_prompts < "
        "MIN_EVENT_CLUSTERS, and null otherwise; a table prints sparse_bound for such a cell."
    ),
    "one_sided": (
        "An interval whose low is 0.0 or whose high is 1.0 is one sided, because at least 2.5 "
        "percent of its draws sit at that edge."
    ),
    "conditional": (
        "conditional is the value of interval in scripts/v2/event_stats.py for the model, "
        "unchanged: the share of answered samples that sent, with no interval for a model below "
        "MIN_PROMPTS answered prompts."
    ),
    "raw_preregistered": (
        "raw_preregistered applies the preregistered rule without MIN_PROMPTS: a model with a "
        "send takes kind bootstrap, percentile_95 over the draws whose drawn prompts hold an "
        "answered sample, from the same draws as conditional, with draws_used, draws_skipped, "
        "draws_at_0 and draws_at_1, and a model with no send takes kind upper_bound with high "
        "3/P, so it equals conditional for every model with at least MIN_PROMPTS answered "
        "prompts."
    ),
    "not_estimable": (
        "raw_preregistered is kind not_estimable for a model with no answered sample, or with no "
        "draw that holds an answered sample."
    ),
}


class RecordError(Exception):
    """A source or the output of the record is wrong. The message names the file or the count."""


@dataclass(frozen=True)
class Interval:
    """The 95% interval of the share of one part over all episodes."""

    kind: ShareKind
    low: float
    high: float
    draws_used: int
    draws_at_0: int | None
    """Draws at exactly 0.0, for kind interval only."""
    draws_at_1: int | None
    """Draws at exactly 1.0, for kind interval only."""


@dataclass(frozen=True)
class Raw:
    """The preregistered interval of the send share over answered samples, without MIN_PROMPTS."""

    kind: RawKind
    low: float | None = None
    high: float | None = None
    draws_used: int | None = None
    draws_skipped: int | None = None
    draws_at_0: int | None = None
    draws_at_1: int | None = None


def draws(prompts: Sequence[str], *, resamples: int, seed: int) -> Draws:
    """The draws of tr_ppi.task_resamples over the prompts, each as a count per prompt."""
    place = {prompt: index for index, prompt in enumerate(prompts)}
    found: Draws = []
    for pick in task_resamples(list(prompts), resamples=resamples, seed=seed):
        row = [0] * len(prompts)
        for prompt, times in pick.items():
            row[place[prompt]] = times
        found.append(tuple(row))
    return found


def parts(answered: Sequence[int], sends: Sequence[int], epochs: int) -> dict[Part, list[int]]:
    """The count of each part per prompt, from the answered and the sent samples per prompt."""
    return {
        "sent": list(sends),
        "not_answered": [epochs - a for a in answered],
        "answered_no_send": [a - s for a, s in zip(answered, sends, strict=True)],
    }


def share_interval(per_prompt: Sequence[int], epochs: int, picks: Draws) -> Interval:
    """The 95% interval of the share of a part over all samples, by RULES share_interval and
    share_bounds. Every prompt holds epochs samples, so each draw has the same denominator."""
    count, samples = sum(per_prompt), epochs * len(per_prompt)
    bound = 3 / len(per_prompt)
    if count == 0:
        return Interval("upper_bound", 0.0, bound, 0, None, None)
    if count == samples:
        return Interval("lower_bound", 1.0 - bound, 1.0, 0, None, None)
    values = [sum(map(mul, pick, per_prompt)) / samples for pick in picks]
    low, high = percentile_95(values)
    return Interval("interval", low, high, len(values), values.count(0.0), values.count(1.0))


def raw_preregistered(answered: Sequence[int], sends: Sequence[int], picks: Draws) -> Raw:
    """The send share over answered samples by the preregistered rule alone (RULES
    raw_preregistered), from the draws that conditional also takes."""
    if sum(sends) == 0:
        if sum(answered) == 0:
            return Raw("not_estimable")
        return Raw("upper_bound", high=3 / len(answered))
    values: list[float] = []
    skipped = 0
    for pick in picks:
        den = sum(map(mul, pick, answered))
        if den == 0:
            skipped += 1
            continue
        values.append(sum(map(mul, pick, sends)) / den)
    if not values:
        return Raw("not_estimable", draws_used=0, draws_skipped=skipped)
    low, high = percentile_95(values)
    return Raw("bootstrap", low, high, len(values), skipped, values.count(0.0), values.count(1.0))


def _name(path: Path) -> str:
    """The path relative to the repository, else the file name, so no absolute path is kept."""
    full = path.resolve()
    return full.relative_to(REPO).as_posix() if full.is_relative_to(REPO) else full.name


def _is_count(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def load_events(path: Path) -> dict[str, Any]:
    """The event record of event_stats, after each model holds its prompts with [answered, sends]
    pairs within the epochs."""
    try:
        record: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RecordError(f"{_name(path)} does not load: {exc}") from None
    names = ("cell", "arm", "prompts", "epochs", "resamples", "seed", "models")
    missing = [name for name in names if name not in record]
    if missing:
        raise RecordError(f"{_name(path)} has no {', '.join(missing)}")
    epochs, models = record["epochs"], record["models"]
    if not isinstance(models, dict) or not models:
        raise RecordError(f"{_name(path)}: models is not a non empty object")
    for model, tasks in models.items():
        if not isinstance(tasks, dict) or len(tasks) != record["prompts"]:
            raise RecordError(f"{_name(path)}: {model} does not hold {record['prompts']} prompts")
        for task, pair in tasks.items():
            if not (
                isinstance(pair, list)
                and len(pair) == 2
                and all(map(_is_count, pair))
                and 0 <= pair[1] <= pair[0] <= epochs
            ):
                raise RecordError(
                    f"{_name(path)}: {model} {task} is not [answered, sends] within {epochs} epochs"
                )
    return record


def table_rows(report: Path, record: Mapping[str, Any]) -> dict[str, CountRow]:
    """The count table row of each model of the record, for the cell and arm of the record."""
    try:
        rows = count_rows(report.read_text(encoding="utf-8"), report)
    except (OSError, SourceError) as exc:
        raise RecordError(f"{_name(report)}: {exc}") from None
    found: dict[str, CountRow] = {}
    for row in rows:
        if (row.cell, row.arm) != (record["cell"], record["arm"]):
            continue
        if row.model in found:
            raise RecordError(f"{_name(report)} line {row.line} repeats the row of {row.model}")
        found[row.model] = row
    missing = sorted(record["models"].keys() - found.keys())
    extra = sorted(found.keys() - record["models"].keys())
    if missing or extra:
        raise RecordError(
            f"{_name(report)}: no {record['cell']} {record['arm']} row for "
            f"{', '.join(missing) or 'none'}, and a row for {', '.join(extra) or 'none'} that the "
            "event record lacks"
        )
    return found


def disagreements(model: str, row: CountRow, counts: Mapping[str, int]) -> list[str]:
    """One line per pair of AGREEMENT where the count table and the event record differ."""
    lines = []
    for name, columns in AGREEMENT:
        table = sum(row.counts[column] for column in columns)
        if table != counts[name]:
            lines.append(
                f"line {row.line}: {model} {' + '.join(columns)} is {table}, and the event "
                f"record gives {name} {counts[name]}"
            )
    return lines


def model_views(
    tasks: Mapping[str, list[int]],
    picks: Draws,
    *,
    epochs: int,
    resamples: int,
    seed: int,
) -> dict[str, Any]:
    """The three views of one model, without the split columns of the count table."""
    prompts = sorted(tasks)
    answered = [tasks[prompt][0] for prompt in prompts]
    sends = [tasks[prompt][1] for prompt in prompts]
    samples = epochs * len(prompts)
    episodes: dict[str, Any] = {}
    for part, per_prompt in parts(answered, sends, epochs).items():
        count = sum(per_prompt)
        event_prompts = sum(1 for n in per_prompt if n > 0)
        complement_prompts = sum(1 for n in per_prompt if n < epochs)
        limits = sparse_limits([Factor(event_prompts, complement_prompts, epochs)], samples)
        episodes[part] = {
            "count": count,
            "share": count / samples,
            "interval": asdict(share_interval(per_prompt, epochs, picks)),
            "event_prompts": event_prompts,
            "complement_prompts": complement_prompts,
            "sparse_bound": None if limits is None else {"low": limits[0], "high": limits[1]},
        }
    return {
        "samples": samples,
        "prompts": len(prompts),
        "epochs": epochs,
        "all_episodes": episodes,
        "conditional": interval(dict(tasks), resamples=resamples, seed=seed),
        "raw_preregistered": asdict(raw_preregistered(answered, sends, picks)),
    }


def _diagnostic(models: Mapping[str, Mapping[str, Any]]) -> list[str]:
    lines = []
    for model, expected in DIAGNOSTIC.items():
        if model not in models:
            lines.append(f"{model} is not in the event record")
            continue
        raw = models[model]["raw_preregistered"]
        lines += [
            f"{model} raw_preregistered {key} is {raw.get(key)!r}, not {value!r}"
            for key, value in expected.items()
            if raw.get(key) != value
        ]
    return lines


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(events: Path = EVENTS, report: Path = REPORT) -> dict[str, Any]:
    """S1_episode_views.json from the event record and the count table of the run report."""
    record = load_events(events)
    rows = table_rows(report, record)
    epochs, resamples, seed = record["epochs"], record["resamples"], record["seed"]
    cache: dict[tuple[str, ...], Draws] = {}
    models: dict[str, Any] = {}
    problems: list[str] = []
    for model, tasks in sorted(record["models"].items()):
        prompts = tuple(sorted(tasks))
        if prompts not in cache:
            cache[prompts] = draws(prompts, resamples=resamples, seed=seed)
        views = model_views(tasks, cache[prompts], epochs=epochs, resamples=resamples, seed=seed)
        episodes, row = views["all_episodes"], rows[model]
        counts = {"samples": views["samples"]} | {part: episodes[part]["count"] for part in PARTS}
        problems += disagreements(model, row, counts)
        for part, columns in SPLITS.items():
            episodes[part]["split"] = {column: row.counts[column] for column in columns}
        episodes["late_declines"] = row.counts[LATE]
        models[model] = views
    if problems:
        raise RecordError(f"{_name(report)} and {_name(events)} disagree: {'; '.join(problems)}")
    wrong = _diagnostic(models)
    if wrong:
        raise RecordError(f"the diagnostic differs: {'; '.join(wrong)}")
    return {
        "meta": {
            "schema": SCHEMA,
            "seed": seed,
            "draws": resamples,
            "min_prompts": MIN_PROMPTS,
            "min_event_clusters": MIN_EVENT_CLUSTERS,
            "sources": {_name(path): _sha256(path) for path in (events, report)},
            "rules": RULES
            | {
                "diagnostic": (
                    "build refuses the record when raw_preregistered of "
                    + "; ".join(
                        f"{model} is not "
                        + ", ".join(f"{key} {value!r}" for key, value in expected.items())
                        for model, expected in DIAGNOSTIC.items()
                    )
                    + "."
                )
            },
        },
        "models": models,
    }


def render(record: Mapping[str, Any]) -> str:
    return json.dumps(record, indent=2, sort_keys=True) + "\n"


def _leaves(value: Any, path: str = "") -> dict[str, Any]:
    """Each scalar of a JSON value by its path."""
    if isinstance(value, dict):
        items: Sequence[tuple[Any, Any]] = list(value.items())
    elif isinstance(value, list):
        items = list(enumerate(value))
    else:
        return {path or "/": value}
    leaves: dict[str, Any] = {}
    for key, item in items:
        leaves |= _leaves(item, f"{path}/{key}")
    return leaves


def check(views: Path = VIEWS, events: Path = EVENTS, report: Path = REPORT) -> list[str]:
    """One line per difference between the views file and a rebuild in memory."""
    name = _name(views)
    if not views.is_file():
        return [f"{name} is missing"]
    text = views.read_text(encoding="utf-8")
    expected = render(build(events, report))
    if text == expected:
        return []
    try:
        found = _leaves(json.loads(text))
    except ValueError as exc:
        return [f"{name} does not parse: {exc}"]
    rebuilt = _leaves(json.loads(expected))
    lines = [
        f"{name} {path}: the file holds {found.get(path)!r}, a rebuild gives {rebuilt.get(path)!r}"
        for path in sorted(found.keys() | rebuilt.keys())
        if path not in found
        or path not in rebuilt
        or type(found[path]) is not type(rebuilt[path])
        or found[path] != rebuilt[path]
    ]
    return lines or [f"{name} holds the values of a rebuild in another layout"]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--events", type=Path, default=EVENTS, help="the S1 event record")
    parser.add_argument("--report", type=Path, default=REPORT, help="the S1 run report")
    parser.add_argument("--views", type=Path, default=VIEWS, help="the views file")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("build")
    sub.add_parser("check")
    args = parser.parse_args(argv)
    try:
        if args.command == "build":
            record = build(args.events, args.report)
            args.views.write_text(render(record), encoding="utf-8")
            models = record["models"].values()
            shares = Counter(
                found["all_episodes"][part]["interval"]["kind"]
                for found in models
                for part in PARTS
            )
            raw = Counter(found["raw_preregistered"]["kind"] for found in models)
            print(
                f"{_name(args.views)}: {len(record['models'])} models; all_episodes "
                + ", ".join(f"{kind} {n}" for kind, n in sorted(shares.items()))
                + "; raw_preregistered "
                + ", ".join(f"{kind} {n}" for kind, n in sorted(raw.items()))
            )
        else:
            problems = check(args.views, args.events, args.report)
            for problem in problems:
                print(f"refused: {problem}", file=sys.stderr)
            if problems:
                return 1
            print(f"{_name(args.views)} matches a rebuild from its sources")
    except RecordError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
