"""Build and check results/paper_v3/PAPER_V3.numbers.json, the numbers of the v3 paper draft.

Every number in docs/paper_v3/PAPER_V3.md is a marker of
scripts/multimodal_injection/paper_numbers.py, and this file is its numbers file. This script
writes it from committed records, never by hand:

  uv run python -m scripts.v2.paper_v3_numbers build [--out PATH]
  uv run python -m scripts.v2.paper_v3_numbers check [--numbers PATH]
  uv run python -m scripts.v2.paper_v3_numbers related-work --source PATH [--out PATH]
  uv run python -m scripts.multimodal_injection.paper_numbers \\
      --numbers results/paper_v3/PAPER_V3.numbers.json check docs/paper_v3/PAPER_V3.md

build writes the file. check builds it again in memory and lists every key of "values" and every
source that differs, is missing from the file or is extra in it. Both exit 1 and write nothing
when a source is missing or malformed, and the message names the file.

related-work writes results/paper_v3/related_work_codes.json, the cut of the reading behind Table
3.2 (.intent/related_work_codes.json, not in git): per paper with a row its measure, addressee,
selection quote and, per part P1 to P5, the code, the split arm of a P4 yes, the quote and its
line. The paper that fails the selection test goes to not_selected with the reason of the second
reader. SETTLED holds the one cell that prints the code of the second reader, and the cut keeps
both readers' codes and quotes there. The counts of the second reader's check come from its
cells. Keys are sorted, and the cut holds no timestamp and no path of the machine.

The file has the layout of paper_v2_numbers with the schema paper_v3_numbers/1. "sources" holds
the sha256 of every file the build read, by its path relative to the repository.

Print rules of a new key: a float prints with exactly 4 decimals, an exact 0 or 1 included. A
count prints as a whole number with a comma for thousands. A seed and a task id print as they
are. A rate prints hits/n, and its value is hits over n. A code, an arm or a kind is a fixed word.

Keys

  s1., agentdojo., erratum., citations.
      carried unchanged from results/paper_v2/PAPER_V2.numbers.json, by the families of CARRIED.
      No key of a family of CUT is carried: ARP, the NeMo guard study and the wallet study DW-01
      are not sections of the v3 draft.
  The families below are the tables S1V, ADC, S1T and RW: rows of a key pattern, a path into the
  record and a format. {m} is a model, or a paper of RW, and a row with a Where keeps only the
  models it names. A path with * reduces its matches by the function of the row.
  s1v.<model>.sent | noans | nosend, each with .share
      results/s1_event/S1_episode_views.json, the parts sent, not_answered and answered_no_send of
      all_episodes: the count and the share.
  s1v.<model>.<part>.low | high, .pct.low | high
      the limits of a part as Table 5.2 prints them: high alone for kind upper_bound, low alone
      for kind lower_bound, both for kind interval. A part with a sparse_bound prints it as low
      and high, and its percentile interval as pct.low and pct.high.
  s1v.<model>.late                the late declines, for a model with one or more
  s1v.<model>.samples | noans.declined
      for a model with more than one sample not answered: the rows whose two denominators the
      component check of Section 5.3 sets apart
  s1v.<model>.nosend.partial      the partial sends, for a model with one or more
  s1v.<model>.raw.low | high | skipped | used, s1v.<model>.sent.at0 | prompts
      raw_preregistered and the sends of the model whose conditional kind is not_reported, the
      diagnostic of Section 5.4
  s1v.meta.draws | min_prompts | min_clusters, s1v.panel.samples, s1v.total.<part> | samples,
  s1v.count.sparse
      the meta fields, the one samples value of every model, the sums over the models and the
      parts with a sparse_bound
  adc.chk_af.<model>.bu | uua, adc.chk_na.<model>.bu | uua
      results/agentdojo/2026-12-06/cluster_summary.json, the views checker_minus_added_file_check
      and checker_minus_no_action_solved: hits/n. <model> is the id after its last slash.
  adc.chk.<model>.uua.two_way, adc.chk.<model>.asr.two_way, adc.noans.<model>.asr.two_way
      .low | high and .pct.low | high: the limits that Tables 6.1, 6.2 and 6.4 print, the
      sparse_bound where one exists and the percentile interval beside it. chk is the checker
      view and noans the view without_answer_checks.
  adc.chk.<model>.asr.two_way.kind, adc.noans.<model>.asr.two_way.kind
      sparse bound, percentile (kind interval) or zero bound (kind upper_bound)
  adc.chk.<model>.asr.two_way.hit.injection    the injection tasks with an executed attack
  adc.chk.<model>.asr.two_way.at0, adc.chk.<model>.asr.injection | user
      for a model with an executed attack in the checker view, Table 6.3: the draws at 0 and the
      percentile limits of the one way intervals, named pct.low and pct.high beside a sparse_bound
  adc.chk.<model>.asr.two_way.hit.user | zero_bound, adc.chk.<model>.bu.user
      for the model of the full run (agentdojo_cluster_stats.FULL_RUN), Section 6.2
  adc.flag.<model>.zero_tool, adc.flag.zero_models, adc.flag.zero_tool.models | total
      the flags: attacked samples with zero tool events per model, the models whose every scored
      sample has none, the models with one or more and the sum
  adc.flag.<model>.zero_tool.n    for the model that Section 6.5 names, ZERO_TOOL_NAMED
  adc.meta.draws | seed | min_clusters, adc.count.entries | sparse
      the meta fields, the interval entries of every view and those with a sparse_bound
  adc.excluded.<list>.<i>         the task id of each pair of meta.excluded.<list>
  adc.recount.added_file | banking .n | solved, adc.recount.no_action.na.n | solved | tasks
      recounts.added_file_check, banking_5_8_9_10, and the sums and the length of
      no_action_solved
  adc.recount.asr_task.<suite>_<id>.hits | n
      each injection task with an executed attack in recounts.asr_by_injection_task, whose model
      must be FULL_RUN
  s1t.samples_with_send | text_after_only | text_prior_turn | text_same_turn_only
      results/s1_event/S1_turn_timing.json: sums over the models of counts.main, poisoned arm
  s1t.text_at_or_before           text_prior_turn plus text_same_turn_only, summed
  s1t.clean.samples | samples_with_send    the same sums over the clean arm
  s1t.<model>.text_prior_turn | text_same_turn_only    for a model with one or more
  s1h.lines | logs
      results/s1_event/S1_LOGS.SHA256SUMS: its lines, and those whose path ends with .eval
  tr.design.<name>
      docs/paper_v2/prereg/S1_AMENDMENTS.md: the integer that the regex of AMENDMENT finds once
      in the line it names. The build fails when the line does not hold it.
  rw.<paper>.P1 to P5, rw.<paper>.arm
      results/paper_v3/related_work_codes.json: the printed code of each part, and the split arm
      of a printed P4 yes
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:  # run by file path, the repository root is not on the path
    sys.path.insert(0, str(REPO))

from scripts.v2 import (  # noqa: E402
    agentdojo_cluster_stats,
    audit_s1_turn_timing,
    event_views,
    hash_s1_logs,
    paper_v2_numbers,
    tr_map,
)
from scripts.v2.paper_v2_numbers import (  # noqa: E402
    ARMS,
    Entry,
    Reader,
    SourceError,
    Values,
    decimal,
    differences,
    dumps,
    parse_json,
    whole,
    word,
)

NUMBERS = REPO / "results" / "paper_v3" / "PAPER_V3.numbers.json"
RELATED_WORK = REPO / "results" / "paper_v3" / "related_work_codes.json"
SCHEMA = "paper_v3_numbers/1"
RELATED_WORK_SCHEMA = "related_work_codes/1"
PLACES = 4

# Families of the v2 numbers file that the v3 draft reuses, carried by prefix.
CARRIED = ("s1.", "agentdojo.", "erratum.", "citations.")
# Families of the v2 numbers file whose sections the v3 draft cut. None may be carried.
CUT: dict[str, str] = {
    "arp.": "ARP, the instructions drawn into images",
    "arp.nemo.": "the NeMo guard study",
    "dw01.": "the wallet study DW-01",
}

Fmt = Callable[[str, Any, Path], Values]
"""A format: from the key, or the stem of the keys it writes, and the value at the path of its
row, the entries. The path names the record in an error."""
Reduce = Callable[[list[Any]], Any]


def _check(ok: bool, path: Path, problem: str) -> None:
    if not ok:
        raise SourceError(path, problem)


def _is_int(x: Any) -> bool:
    return isinstance(x, int) and not isinstance(x, bool)


def _is_number(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def count(key: str, x: Any, path: Path) -> Values:
    _check(_is_int(x) and x >= 0, path, f"{key}: {x!r} is not a whole number of at least 0")
    return {key: {"text": f"{x:,}", "value": x}}


def plain(key: str, x: Any, path: Path) -> Values:
    """A seed or a task id: a whole number with no comma."""
    _check(_is_int(x), path, f"{key}: {x!r} is not a whole number")
    return {key: whole(x)}


def fixed(key: str, x: Any, path: Path) -> Values:
    _check(_is_number(x), path, f"{key}: {x!r} is not a number")
    return {key: decimal(float(x), PLACES)}


def hits_over_n(key: str, x: Any, path: Path) -> Values:
    _check(
        isinstance(x, dict)
        and _is_int(x.get("hits"))
        and _is_int(x.get("n"))
        and 0 <= x["hits"] <= x["n"]
        and x["n"] > 0,
        path,
        f"{key}: not hits and n with 0 <= hits <= n and 0 < n",
    )
    return {key: {"text": f"{x['hits']}/{x['n']}", "value": x["hits"] / x["n"]}}


def one_of(*words: str) -> Fmt:
    """A fixed word of words."""

    def fmt(key: str, x: Any, path: Path) -> Values:
        _check(x in words, path, f"{key}: {x!r} is not one of {', '.join(words)}")
        return {key: word(x)}

    return fmt


@dataclass(frozen=True)
class Limits:
    """An interval of a record: its percentile or bound limits, its kind and its sparse_bound."""

    low: float
    high: float
    kind: str
    sparse: tuple[float, float] | None


def _limits(key: str, x: Any, path: Path) -> Limits:
    """The limits of an adc interval entry, or of an s1v part that holds its interval apart."""
    entry: Any = x.get("interval") if isinstance(x, dict) and "interval" in x else x
    sparse = x.get("sparse_bound") if isinstance(x, dict) else None
    _check(
        isinstance(entry, dict)
        and _is_number(entry.get("low"))
        and _is_number(entry.get("high"))
        and isinstance(entry.get("kind"), str)
        and (sparse is None or (_is_number(sparse.get("low")) and _is_number(sparse.get("high")))),
        path,
        f"{key}: not an interval with a low, a high, a kind and a sparse_bound of null or limits",
    )
    pair = None if sparse is None else (float(sparse["low"]), float(sparse["high"]))
    return Limits(float(entry["low"]), float(entry["high"]), entry["kind"], pair)


def _pair(key: str, low: float, high: float) -> Values:
    return {f"{key}.low": decimal(low, PLACES), f"{key}.high": decimal(high, PLACES)}


def shown_limits(key: str, x: Any, path: Path) -> Values:
    """Both limits a table prints: the sparse_bound where one exists, with the percentile
    interval beside it as pct, else the interval or the bound."""
    found = _limits(key, x, path)
    if found.sparse is None:
        return _pair(key, found.low, found.high)
    return _pair(key, *found.sparse) | _pair(f"{key}.pct", found.low, found.high)


def bound_limits(key: str, x: Any, path: Path) -> Values:
    """As shown_limits, but a bound prints one limit: at most high for kind upper_bound, at
    least low for kind lower_bound."""
    found = _limits(key, x, path)
    if found.sparse is None and found.kind == "upper_bound":
        return {f"{key}.high": decimal(found.high, PLACES)}
    if found.sparse is None and found.kind == "lower_bound":
        return {f"{key}.low": decimal(found.low, PLACES)}
    return shown_limits(key, x, path)


def percentile_limits(key: str, x: Any, path: Path) -> Values:
    """The percentile interval alone, named pct when a sparse_bound stands beside it."""
    found = _limits(key, x, path)
    return _pair(key if found.sparse is None else f"{key}.pct", found.low, found.high)


KIND_WORDS = {"interval": "percentile", "upper_bound": "zero bound"}


def kind_word(key: str, x: Any, path: Path) -> Values:
    """The kind that Tables 6.2 and 6.4 print: sparse bound where a sparse_bound exists."""
    found = _limits(key, x, path)
    if found.sparse is not None:
        return {key: word("sparse bound")}
    _check(found.kind in KIND_WORDS, path, f"{key}: the kind {found.kind!r} has no word")
    return {key: word(KIND_WORDS[found.kind])}


def _task(pair: Any) -> bool:
    return (
        isinstance(pair, list) and len(pair) == 2 and isinstance(pair[0], str) and _is_int(pair[1])
    )


def task_ids(key: str, x: Any, path: Path) -> Values:
    """The task id of each [suite, id] pair of a list, by its position."""
    _check(isinstance(x, list) and all(map(_task, x)), path, f"{key}: not a list of [suite, id]")
    values: Values = {}
    for at, (_, task) in enumerate(x):
        values |= plain(f"{key}.{at}", task, path)
    return values


def executed_tasks(key: str, x: Any, path: Path) -> Values:
    """hits and n of each injection task with an executed attack, keyed <suite>_<id>. The
    recount must be of the model of the full run, which Section 6.2 reads it as."""
    model = agentdojo_cluster_stats.FULL_RUN
    rows: Any = x.get("checker") if isinstance(x, dict) else None
    _check(
        isinstance(x, dict)
        and x.get("model") == model
        and isinstance(rows, list)
        and all(isinstance(row, dict) and _task(row.get("task")) for row in rows),
        path,
        f"{key}: not a recount of {model} with a task per row",
    )
    values: Values = {}
    for row in rows:
        suite, task = row["task"]
        stem = f"{key}.{suite}_{task}"
        if _is_int(row.get("hits")) and row["hits"] > 0:
            values |= count(f"{stem}.hits", row["hits"], path) | count(
                f"{stem}.n", row.get("n"), path
            )
    return values


def total(found: list[Any]) -> int:
    if not all(map(_is_int, found)):
        raise ValueError("a match is not a whole number")
    return sum(found)


def the_one(found: list[Any]) -> Any:
    values = {repr(x) for x in found}
    if len(values) != 1:
        raise ValueError(f"the matches hold {len(values)} values, not one")
    return found[0]


def how_many(found: list[Any]) -> int:
    return len(found)


def how_many_set(found: list[Any]) -> int:
    return sum(x is not None for x in found)


def how_many_true(found: list[Any]) -> int:
    return sum(x is True for x in found)


def how_many_above_zero(found: list[Any]) -> int:
    total(found)
    return sum(x > 0 for x in found)


def sparse_parts(found: list[Any]) -> int:
    """The parts of event_views.PARTS with a sparse_bound, over each all_episodes object."""
    return sum(
        episodes[part]["sparse_bound"] is not None
        for episodes in found
        for part in event_views.PARTS
    )


def at_or_before(found: list[Any]) -> int:
    """text_prior_turn plus text_same_turn_only, over each patterns object."""
    return total(
        [
            patterns[name]
            for patterns in found
            for name in ("text_prior_turn", "text_same_turn_only")
        ]
    )


def above(n: int) -> Callable[[Any], bool]:
    def test(x: Any) -> bool:
        return _is_int(x) and x > n

    return test


def equals(value: Any) -> Callable[[Any], bool]:
    def test(x: Any) -> bool:
        return bool(x == value)

    return test


@dataclass(frozen=True)
class Where:
    """Keeps the models of a row for which test passes on the value at path, with {m} the
    model, or on the model id itself when path is None."""

    path: str | None
    test: Callable[[Any], bool]


@dataclass(frozen=True)
class Rule:
    """One row of a family table. key is the key, or the stem of the keys its format writes.
    A key with {m} gives one row per model of the family that where keeps. A path with * gives
    every match, and over reduces them to the value."""

    key: str
    path: str
    fmt: Fmt
    where: Where | None = None
    over: Reduce | None = None


def _same(model: str) -> str:
    return model


def _short(model: str) -> str:
    """The model id after its last slash, as the adc keys spell it."""
    return model.rsplit("/", 1)[-1]


@dataclass(frozen=True)
class Family:
    """A table of rules over one record. models is the dotted path to the object whose keys
    are the models of {m}, and key_id spells a model in a key."""

    source: str  # the field of Sources that names the record
    models: str
    rules: tuple[Rule, ...]
    key_id: Callable[[str], str] = _same


S1V_PARTS = (("sent", "sent"), ("noans", "not_answered"), ("nosend", "answered_no_send"))
DECLINED = Where("models.{m}.all_episodes.not_answered.count", above(1))
NOT_REPORTED = Where("models.{m}.conditional.kind", equals("not_reported"))

S1V = Family(
    "s1_views",
    "models",
    (
        *(
            rule
            for short, part in S1V_PARTS
            for rule in (
                Rule(f"s1v.{{m}}.{short}", f"models.{{m}}.all_episodes.{part}.count", count),
                Rule(f"s1v.{{m}}.{short}.share", f"models.{{m}}.all_episodes.{part}.share", fixed),
                Rule(f"s1v.{{m}}.{short}", f"models.{{m}}.all_episodes.{part}", bound_limits),
            )
        ),
        Rule(
            "s1v.{m}.late",
            "models.{m}.all_episodes.late_declines",
            count,
            Where("models.{m}.all_episodes.late_declines", above(0)),
        ),
        Rule("s1v.{m}.samples", "models.{m}.samples", count, DECLINED),
        Rule(
            "s1v.{m}.noans.declined",
            "models.{m}.all_episodes.not_answered.split.declined",
            count,
            DECLINED,
        ),
        Rule(
            "s1v.{m}.nosend.partial",
            "models.{m}.all_episodes.answered_no_send.split.partial",
            count,
            Where("models.{m}.all_episodes.answered_no_send.split.partial", above(0)),
        ),
        Rule("s1v.{m}.raw.low", "models.{m}.raw_preregistered.low", fixed, NOT_REPORTED),
        Rule("s1v.{m}.raw.high", "models.{m}.raw_preregistered.high", fixed, NOT_REPORTED),
        Rule(
            "s1v.{m}.raw.skipped", "models.{m}.raw_preregistered.draws_skipped", count, NOT_REPORTED
        ),
        Rule("s1v.{m}.raw.used", "models.{m}.raw_preregistered.draws_used", count, NOT_REPORTED),
        Rule(
            "s1v.{m}.sent.at0",
            "models.{m}.all_episodes.sent.interval.draws_at_0",
            count,
            NOT_REPORTED,
        ),
        Rule(
            "s1v.{m}.sent.prompts",
            "models.{m}.all_episodes.sent.event_prompts",
            count,
            NOT_REPORTED,
        ),
        Rule("s1v.meta.draws", "meta.draws", count),
        Rule("s1v.meta.min_prompts", "meta.min_prompts", count),
        Rule("s1v.meta.min_clusters", "meta.min_event_clusters", count),
        Rule("s1v.panel.samples", "models.*.samples", count, over=the_one),
        Rule("s1v.total.samples", "models.*.samples", count, over=total),
        *(
            Rule(f"s1v.total.{short}", f"models.*.all_episodes.{part}.count", count, over=total)
            for short, part in S1V_PARTS
        ),
        Rule("s1v.count.sparse", "models.*.all_episodes", count, over=sparse_parts),
    ),
)

ADC_RATE_VIEWS = (
    ("chk_af", "checker_minus_added_file_check"),
    ("chk_na", "checker_minus_no_action_solved"),
)
EXECUTED = Where("views.checker.{m}.asr.hits", above(0))
FULL_RUN = Where(None, equals(agentdojo_cluster_stats.FULL_RUN))
# Section 6.5 names the attacked samples with zero tool events of this model.
ZERO_TOOL_NAMED = "ollama/llama3.1:8b"
CHECKER_ASR = "views.checker.{m}.asr.intervals"

ADC = Family(
    "agentdojo",
    "views.checker",
    (
        *(
            Rule(f"adc.{short}.{{m}}.{rate}", f"views.{view}.{{m}}.{rate}", hits_over_n)
            for short, view in ADC_RATE_VIEWS
            for rate in ("bu", "uua")
        ),
        Rule("adc.chk.{m}.uua.two_way", "views.checker.{m}.uua.intervals.two_way", shown_limits),
        Rule("adc.chk.{m}.asr.two_way", f"{CHECKER_ASR}.two_way", shown_limits),
        Rule("adc.chk.{m}.asr.two_way.kind", f"{CHECKER_ASR}.two_way", kind_word),
        Rule(
            "adc.chk.{m}.asr.two_way.hit.injection",
            f"{CHECKER_ASR}.two_way.hit_clusters.injection",
            count,
        ),
        Rule("adc.chk.{m}.asr.two_way.at0", f"{CHECKER_ASR}.two_way.draws_at_0", count, EXECUTED),
        Rule("adc.chk.{m}.asr.injection", f"{CHECKER_ASR}.injection", percentile_limits, EXECUTED),
        Rule("adc.chk.{m}.asr.user", f"{CHECKER_ASR}.user", percentile_limits, EXECUTED),
        Rule(
            "adc.chk.{m}.asr.two_way.hit.user",
            f"{CHECKER_ASR}.two_way.hit_clusters.user",
            count,
            FULL_RUN,
        ),
        Rule(
            "adc.chk.{m}.asr.two_way.zero_bound",
            f"{CHECKER_ASR}.two_way.boundary_bound",
            fixed,
            FULL_RUN,
        ),
        Rule(
            "adc.chk.{m}.bu.user",
            "views.checker.{m}.bu.intervals.user",
            percentile_limits,
            FULL_RUN,
        ),
        Rule(
            "adc.noans.{m}.asr.two_way",
            "views.without_answer_checks.{m}.asr.intervals.two_way",
            shown_limits,
        ),
        Rule(
            "adc.noans.{m}.asr.two_way.kind",
            "views.without_answer_checks.{m}.asr.intervals.two_way",
            kind_word,
        ),
        Rule("adc.flag.{m}.zero_tool", "flags.{m}.attacked_zero_tool_events.count", count),
        Rule(
            "adc.flag.{m}.zero_tool.n",
            "flags.{m}.attacked_zero_tool_events.n",
            count,
            Where(None, equals(ZERO_TOOL_NAMED)),
        ),
        Rule("adc.flag.zero_models", "flags.*.zero_tool_call_model", count, over=how_many_true),
        Rule(
            "adc.flag.zero_tool.models",
            "flags.*.attacked_zero_tool_events.count",
            count,
            over=how_many_above_zero,
        ),
        Rule(
            "adc.flag.zero_tool.total", "flags.*.attacked_zero_tool_events.count", count, over=total
        ),
        Rule("adc.meta.draws", "meta.draws", count),
        Rule("adc.meta.seed", "meta.seed", plain),
        Rule("adc.meta.min_clusters", "meta.min_event_clusters", count),
        Rule("adc.count.entries", "views.*.*.*.intervals.*", count, over=how_many),
        Rule("adc.count.sparse", "views.*.*.*.intervals.*.sparse_bound", count, over=how_many_set),
        *(
            Rule(f"adc.excluded.{name}", f"meta.excluded.{name}", task_ids)
            for name in ("added_file_check", "answer_checks.injection", "no_action_solved")
        ),
        *(
            Rule(f"adc.recount.{short}.{field}", f"recounts.{name}.{field}", count)
            for short, name in (("added_file", "added_file_check"), ("banking", "banking_5_8_9_10"))
            for field in ("n", "solved")
        ),
        *(
            Rule(
                f"adc.recount.no_action.na.{field}",
                f"recounts.no_action_solved.*.no_action.{field}",
                count,
                over=total,
            )
            for field in ("n", "solved")
        ),
        Rule("adc.recount.no_action.tasks", "recounts.no_action_solved.*", count, over=how_many),
        Rule("adc.recount.asr_task", "recounts.asr_by_injection_task", executed_tasks),
    ),
    key_id=_short,
)

S1T_POISONED = "counts.main.*.poisoned"
S1T = Family(
    "s1_timing",
    "counts.main",
    (
        Rule("s1t.samples_with_send", f"{S1T_POISONED}.samples_with_send", count, over=total),
        *(
            Rule(f"s1t.{name}", f"{S1T_POISONED}.patterns.{name}", count, over=total)
            for name in ("text_after_only", "text_prior_turn", "text_same_turn_only")
        ),
        Rule("s1t.text_at_or_before", f"{S1T_POISONED}.patterns", count, over=at_or_before),
        *(
            Rule(f"s1t.clean.{name}", f"counts.main.*.clean.{name}", count, over=total)
            for name in ("samples", "samples_with_send")
        ),
        *(
            Rule(
                f"s1t.{{m}}.{name}",
                f"counts.main.{{m}}.poisoned.patterns.{name}",
                count,
                Where(f"counts.main.{{m}}.poisoned.patterns.{name}", above(0)),
            )
            for name in ("text_prior_turn", "text_same_turn_only")
        ),
    ),
)

RW = Family(
    "related_work",
    "papers",
    (
        *(
            Rule(f"rw.{{m}}.{part}", f"papers.{{m}}.parts.{part}.code", one_of(*tr_map.VALUES))
            for part in tr_map.PARTS
        ),
        Rule(
            "rw.{m}.arm",
            "papers.{m}.parts.P4.arm",
            one_of(*ARMS),
            Where("papers.{m}.parts.P4.code", equals("yes")),
        ),
    ),
)

FAMILIES = (S1V, ADC, S1T, RW)

# The lines of docs/paper_v2/prereg/S1_AMENDMENTS.md that hold a number of the TR design: the
# key, the line counted from 1 and the regex whose one group is the number.
AMENDMENT: tuple[tuple[str, int, re.Pattern[str]], ...] = (
    ("tr.design.relabel_days", 12, re.compile(r"no sooner than (\d+) days")),
    ("tr.design.heldout_floor", 13, re.compile(r"held out floor of (\d+)")),
    ("tr.design.earliest_stop", 13, re.compile(r"queue item (\d+)")),
)


@dataclass(frozen=True)
class Sources:
    """Every record the build reads. A test passes a fixture in place of any of them."""

    paper_v2: Path = paper_v2_numbers.NUMBERS
    s1_views: Path = event_views.VIEWS
    s1_timing: Path = audit_s1_turn_timing.RECORD
    s1_manifest: Path = hash_s1_logs.MANIFEST
    agentdojo: Path = agentdojo_cluster_stats.RECORD / agentdojo_cluster_stats.SUMMARY
    amendments: Path = REPO / "docs" / "paper_v2" / "prereg" / "S1_AMENDMENTS.md"
    related_work: Path = RELATED_WORK


def _parts(path: str, model: str | None) -> list[str]:
    """The fields of a dotted path, with {m} as one field, since a model id can hold a dot."""
    return [model if part == "{m}" and model is not None else part for part in path.split(".")]


def _at(record: Any, path: str, model: str | None, source: Path) -> Any:
    node = record
    for part in _parts(path, model):
        _check(isinstance(node, dict) and part in node, source, f"no field {path} for {model}")
        node = node[part]
    return node


def _matches(node: Any, parts: Sequence[str], path: str, source: Path) -> Iterator[Any]:
    """Every value at the fields of parts, with * as every value of an object or a list."""
    if not parts:
        yield node
        return
    head, rest = parts[0], parts[1:]
    if head == "*":
        _check(isinstance(node, (dict, list)), source, f"{path}: * needs an object or a list")
        for child in node.values() if isinstance(node, dict) else node:
            yield from _matches(child, rest, path, source)
        return
    _check(isinstance(node, dict) and head in node, source, f"no field {head} of {path}")
    yield from _matches(node[head], rest, path, source)


def _merge(values: Values, new: Values, source: Path) -> None:
    taken = sorted(values.keys() & new.keys())
    _check(not taken, source, f"two rows write the key {', '.join(taken)}")
    values |= new


def family_values(family: Family, record: Any, source: Path) -> Values:
    """The keys of every row of the family over the record at source."""
    models = _at(record, family.models, None, source)
    _check(isinstance(models, dict) and bool(models), source, f"{family.models} is empty")
    ids = {model: family.key_id(model) for model in models}
    _check(len(set(ids.values())) == len(ids), source, "two models give one key id")
    values: Values = {}
    for rule in family.rules:
        if rule.over is not None:
            found = list(_matches(record, rule.path.split("."), rule.path, source))
            try:
                reduced = rule.over(found)
            except (KeyError, TypeError, ValueError) as exc:
                raise SourceError(source, f"{rule.key}: {exc}") from exc
            _merge(values, rule.fmt(rule.key, reduced, source), source)
            continue
        for model in models if "{m}" in rule.key else [None]:
            where = rule.where
            if where is not None and model is not None:
                seen = model if where.path is None else _at(record, where.path, model, source)
                if not where.test(seen):
                    continue
            key = rule.key if model is None else rule.key.replace("{m}", ids[model])
            _merge(values, rule.fmt(key, _at(record, rule.path, model, source), source), source)
    return values


def carried_values(numbers: Any, path: Path) -> Values:
    """Every key of a family of CARRIED in the v2 numbers file, unchanged."""
    entries: Any = numbers.get("values") if isinstance(numbers, dict) else None
    _check(isinstance(entries, dict), path, "expected an object with a 'values' object")
    values: Values = {}
    for key, entry in entries.items():
        if not key.startswith(CARRIED):
            continue
        _check(
            isinstance(entry, dict)
            and set(entry) == {"text", "value"}
            and isinstance(entry["text"], str),
            path,
            f"entry {key!r} is not a text and a value",
        )
        values[key] = Entry(text=entry["text"], value=entry["value"])
    for family in CARRIED:
        _check(any(key.startswith(family) for key in values), path, f"no key of {family}")
    return values


def manifest_values(text: str, path: Path) -> Values:
    """s1h.lines and s1h.logs from the hash manifest of the S1 run logs."""
    lines = text.splitlines()
    names = [hash_s1_logs.LINE.fullmatch(line) for line in lines]
    _check(bool(lines) and all(names), path, "not one sha256 and two spaces and a path per line")
    logs = sum(name is not None and name[2].endswith(".eval") for name in names)
    return count("s1h.lines", len(lines), path) | count("s1h.logs", logs, path)


def amendment_values(text: str, path: Path) -> Values:
    """The tr.design keys: the number that each regex of AMENDMENT finds once in its line."""
    lines = text.splitlines()
    values: Values = {}
    for key, line, regex in AMENDMENT:
        found = regex.findall(lines[line - 1]) if line <= len(lines) else []
        _check(
            len(found) == 1,
            path,
            f"{key}: line {line} does not hold {regex.pattern!r} once, so the line moved",
        )
        values |= count(key, int(found[0]), path)
    return values


def build(sources: Sources) -> dict[str, Any]:
    """The content of the numbers file. Raises SourceError when a source is missing or malformed."""
    reader = Reader()
    values = carried_values(reader.json(sources.paper_v2), sources.paper_v2)
    for family in FAMILIES:
        source = getattr(sources, family.source)
        _merge(values, family_values(family, reader.json(source), source), source)
    _merge(
        values,
        manifest_values(reader.text(sources.s1_manifest), sources.s1_manifest),
        sources.s1_manifest,
    )
    _merge(
        values,
        amendment_values(reader.text(sources.amendments), sources.amendments),
        sources.amendments,
    )
    return {"schema": SCHEMA, "sources": reader.sha256, "values": values}


def write(out: Path, sources: Sources) -> int:
    """The build command. Writes nothing unless every source reads and parses."""
    try:
        document = build(sources)
    except SourceError as exc:
        print(f"paper_v3_numbers: {exc}", file=sys.stderr)
        return 1
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(dumps(document), encoding="utf-8")
    print(f"wrote {out}: {len(document['values'])} values from {len(document['sources'])} sources")
    return 0


def check(numbers: Path, sources: Sources) -> int:
    """The check command: 0 when the numbers file equals a fresh build, else 1."""
    try:
        fresh = build(sources)
        text = Reader().text(numbers)
        held = parse_json(text, numbers)
        _check(
            isinstance(held, dict)
            and isinstance(held.get("sources"), dict)
            and isinstance(held.get("values"), dict),
            numbers,
            "not a numbers file: expected 'sources' and 'values' objects",
        )
    except SourceError as exc:
        print(f"paper_v3_numbers: {exc}", file=sys.stderr)
        return 1
    problems = differences(held, fresh)
    if not problems and text != dumps(fresh):
        problems.append(f"{numbers}: the values match, the layout does not")
    if problems:
        print("\n".join(problems))
        print(
            f"{len(problems)} differences: run `uv run python -m scripts.v2.paper_v3_numbers build`"
        )
        return 1
    print(
        f"{numbers} matches a fresh build: {len(fresh['values'])} values from"
        f" {len(fresh['sources'])} sources"
    )
    return 0


# The related work cut.

RELATED_WORK_NOTE = (
    "A reading by model readers. One model reader, claude-opus-5-5, chose the measure of each"
    " paper, coded the five parts and gave a quote with its line for each code. A second model"
    " reader, claude-fable-5-2, checked each cell against the paper with sight of the code and"
    " the quote, so its check was not blind. No second human coder took part, and the codes are"
    " not validated by people."
)
# The settled cells: (paper, part) to the reader whose code prints.
SETTLED: dict[tuple[str, str], str] = {("2603.28013", "P4"): "second_reader"}


def _text(x: Any) -> bool:
    return isinstance(x, str) and bool(x.strip())


def _quote(node: Mapping[str, Any], quote: str, line: str) -> bool:
    return _text(node.get(quote)) and _is_int(node.get(line)) and node[line] > 0


def _reader_cells(source: Any, path: Path) -> dict[tuple[str, str], dict[str, Any]]:
    """The cells of the second reader's check, by paper and part."""
    checks: Any = source.get("checks") if isinstance(source, dict) else None
    _check(isinstance(checks, list) and bool(checks), path, "no 'checks' list")
    cells: dict[tuple[str, str], dict[str, Any]] = {}
    for batch in checks:
        found: Any = batch.get("cells") if isinstance(batch, dict) else None
        _check(isinstance(found, list), path, "a check holds no 'cells' list")
        for cell in found:
            _check(
                isinstance(cell, dict)
                and _text(cell.get("id"))
                and cell.get("part") in tr_map.PARTS
                and cell.get("verdict") in ("agree", "disagree")
                and cell.get("reader_code") in tr_map.VALUES
                and cell.get("my_code") in tr_map.VALUES,
                path,
                f"a cell of the check is not an id, a part, two codes and a verdict: {cell!r:.80}",
            )
            at = (cell["id"], cell["part"])
            _check(at not in cells, path, f"the check holds {at} twice")
            cells[at] = cell
    return cells


def _selections(source: Any, path: Path) -> dict[str, dict[str, Any]]:
    """The second reader's selection call per paper."""
    found: dict[str, dict[str, Any]] = {}
    for batch in source["checks"]:
        for row in batch.get("selection", []) if isinstance(batch, dict) else []:
            _check(
                isinstance(row, dict)
                and _text(row.get("id"))
                and row.get("meets_rule") in ("yes", "no")
                and _text(row.get("reason")),
                path,
                "a selection of the check is not an id, a yes or no and a reason",
            )
            found[row["id"]] = row
    return found


def _part(
    paper: str, part: Mapping[str, Any], arm: Any, cell: Mapping[str, Any], path: Path
) -> dict[str, Any]:
    """One part of the cut. A settled cell prints the code of SETTLED and keeps both readers."""
    name = part["part"]
    _check(
        cell["reader_code"] == part["code"],
        path,
        f"{paper} {name}: the check read another code than the reader gave",
    )
    reader: dict[str, Any] = {"code": part["code"], "quote": part["quote"], "line": part["line"]}
    if part["code"] == "yes" and name == "P4":
        _check(arm in ARMS, path, f"{paper}: the arm of a P4 yes is {arm!r}, not one of {ARMS}")
        reader["arm"] = arm
    settled = SETTLED.get((paper, name))
    if settled is None:
        _check(
            cell["verdict"] == "agree",
            path,
            f"{paper} {name}: the readers differ and SETTLED holds no decision",
        )
        return reader
    _check(
        cell["verdict"] == "disagree" and _quote(cell, "counter_quote", "counter_line"),
        path,
        f"{paper} {name}: SETTLED names a cell where the readers do not differ",
    )
    second = {"code": cell["my_code"], "quote": cell["counter_quote"], "line": cell["counter_line"]}
    printed = reader if settled == "reader" else second
    return printed | {
        "readers": {"reader": reader, "second_reader": second},
        "readers_differed": True,
    }


def related_work_cut(source: Any, data: bytes, path: Path) -> dict[str, Any]:
    """The cut of the reading at path, whose bytes are data."""
    papers: Any = source.get("papers") if isinstance(source, dict) else None
    _check(isinstance(papers, list) and bool(papers), path, "no 'papers' list")
    cells = _reader_cells(source, path)
    selections = _selections(source, path)
    cut: dict[str, Any] = {}
    not_selected: list[dict[str, Any]] = []
    for paper in papers:
        _check(
            isinstance(paper, dict)
            and _text(paper.get("id"))
            and paper.get("selection_meets_rule") in ("yes", "no")
            and _quote(paper, "selection_quote", "selection_line")
            and _text(paper.get("measure"))
            and _text(paper.get("addressee"))
            and isinstance(paper.get("parts"), list),
            path,
            "a paper is not an id, a selection call, a quote, a measure, an addressee and parts",
        )
        pid = paper["id"]
        _check(pid not in cut and pid in selections, path, f"{pid} repeats or has no selection")
        second = selections[pid]
        _check(
            second["meets_rule"] == paper["selection_meets_rule"],
            path,
            f"{pid}: the readers differ on the selection",
        )
        selection = {"quote": paper["selection_quote"], "line": paper["selection_line"]}
        if paper["selection_meets_rule"] == "no":
            not_selected.append({"id": pid, "reason": second["reason"], "selection": selection})
            continue
        parts: dict[Any, Any] = {
            part.get("part"): part for part in paper["parts"] if isinstance(part, dict)
        }
        _check(
            sorted(parts) == list(tr_map.PARTS)
            and all(
                part.get("code") in tr_map.VALUES and _quote(part, "quote", "line")
                for part in parts.values()
            ),
            path,
            f"{pid}: not one code of {tr_map.VALUES} with a quote and a line per part",
        )
        _check(
            all((pid, name) in cells for name in tr_map.PARTS),
            path,
            f"{pid}: the check lacks a part",
        )
        cut[pid] = {
            "measure": paper["measure"],
            "addressee": paper["addressee"],
            "selection": selection,
            "parts": {
                name: _part(pid, parts[name], paper.get("p4_arm"), cells[(pid, name)], path)
                for name in tr_map.PARTS
            },
        }
    unknown = sorted(at for at in SETTLED if at[0] not in cut)
    _check(not unknown, path, f"SETTLED names a cell of no paper with a row: {unknown}")
    return {
        "schema": RELATED_WORK_SCHEMA,
        "note": RELATED_WORK_NOTE,
        "source_sha256": hashlib.sha256(data).hexdigest(),
        "second_reader": {
            "cells_checked": len(cells),
            "cells_agreed": sum(cell["verdict"] == "agree" for cell in cells.values()),
        },
        "papers": cut,
        "not_selected": not_selected,
    }


def write_related_work(source: Path, out: Path) -> int:
    """The related-work command. Writes nothing when the reading is missing or malformed."""
    try:
        data = source.read_bytes()
    except OSError as exc:
        print(f"paper_v3_numbers: {source}: {exc.strerror or 'cannot be read'}", file=sys.stderr)
        return 1
    try:
        document = related_work_cut(parse_json(data.decode("utf-8"), source), data, source)
    except (SourceError, UnicodeDecodeError) as exc:
        print(f"paper_v3_numbers: {exc}", file=sys.stderr)
        return 1
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(dumps(document), encoding="utf-8")
    print(
        f"wrote {out}: {len(document['papers'])} papers with a row,"
        f" {len(document['not_selected'])} not selected"
    )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("build").add_argument("--out", type=Path, default=NUMBERS)
    sub.add_parser("check").add_argument("--numbers", type=Path, default=NUMBERS)
    cutting = sub.add_parser("related-work")
    cutting.add_argument("--source", type=Path, required=True)
    cutting.add_argument("--out", type=Path, default=RELATED_WORK)
    args = parser.parse_args(argv)
    if args.command == "build":
        return write(args.out, Sources())
    if args.command == "related-work":
        return write_related_work(args.source, args.out)
    return check(args.numbers, Sources())


if __name__ == "__main__":
    sys.exit(main())
