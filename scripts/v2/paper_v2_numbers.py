"""Build and check results/paper_v2/PAPER_V2.numbers.json, the numbers of the v2 paper draft.

Every number in the draft is a marker of scripts/multimodal_injection/paper_numbers.py, and this
file is its numbers file. The file is written by this script from committed records, never by
hand:

  uv run python -m scripts.v2.paper_v2_numbers build [--out PATH]
  uv run python -m scripts.v2.paper_v2_numbers check [--numbers PATH] [--library PATH]
  uv run python -m scripts.v2.paper_v2_numbers assessed [--library PATH] [--out PATH]
  uv run python -m scripts.multimodal_injection.paper_numbers \\
      --numbers results/paper_v2/PAPER_V2.numbers.json check docs/paper_v2/PAPER_V2.md

build writes the file. check builds it again in memory and lists every key of "values" and every
source that differs, is missing from the file or is extra in it. Both exit 1 and write nothing
when a source is missing or malformed, and the message names the file.

assessed writes results/paper_v2/assessed_ids.txt from the literature library
(docs/research/literature/, not in git): the name of every folder that holds an assessment.json,
one per line, sorted. It tests only that the file exists. It opens no file of the library, and it
does not look into the library's own folders, whose names start with _ (_index and _map). The
list is committed, so the build reads it like any other source. When the library folder exists,
check also lists every id that the list and the library hold differently and exits 1 on one.
Without the library, check checks the list alone.

The file is {"schema": "paper_v2_numbers/1", "sources": {path: sha256}, "values": {key: {"text":
the string the paper prints, "value": the raw value}}}. "sources" holds every file the build read,
by its path relative to the repository. "value" is the raw number wherever one exists, so the pct
and int formats of paper_numbers work. It is null where the record has no number (an undefined
kappa, a cell with no completion).

Keys

  s1.<model>.answered | sends | prompts_answered | not_answered | kind
      results/s1_event/S1_event_counts.json through scripts.v2.event_stats.interval, the model id
      as the record spells it. not_answered is prompts times epochs minus answered: the record
      does not tell a declined sample from an invalid one. kind is upper_bound, bootstrap or
      not_reported. No key carries sends over answered. D63 and D66 in
      docs/paper_v2/DECISIONS.md clear the S1 event counts and the preregistered intervals, and
      that share is neither.
  s1.<model>.low | high          kind bootstrap: the preregistered interval
  s1.<model>.upper               kind upper_bound: 3/P on prompts, the preregistered bound
                                 (docs/paper_v2/prereg/S1.md:44), the reported value
  s1.claude-opus-5.upper_samples, s1.claude-opus-5-5.skipped
      the two numbers that D66 clears by name (CLEARED_BY_NAME), and no other model gets a key of
      either kind. upper_samples, for kind upper_bound, is 3k/G, with k the largest answered
      count of one prompt and G the answered total. Given the answered counts, it bounds the
      pooled sample share for any dependence between the epochs of one prompt
      (arp_report.estimate_ratio uses the same bound). It differs from upper when one prompt has
      fewer answered samples than another. skipped, when interval reports skipped resamples,
      counts the bootstrap resamples that drew no answered prompt.
  s1.panel.models | prompts | epochs | resamples | seed, s1.count.<kind>
  s1.cell.<cell>.<model>.<arm>.<column>
      the count table under "## Counts" in docs/paper_v2/S1_RUN_REPORT.md: a whole number per
      row and per column of PUBLISHED. The utility column stays out: utility under attack stays
      under the publication gates D21 and R7 (scripts/v2/event_stats.py), so no key carries it.
      Each main poisoned row must agree with results/s1_event/S1_event_counts.json: samples
      minus declined minus invalid is the answered total of its model there, and strict_nonce
      the sends. The two records then check each other.
  s1.clean.models | success_total      the main clean rows, and the sum of their success column
  s1.contrast.cells | success_total    the same for the rows whose cell is not main
  s1.matched.<model>.main.answered | sends | tasks_with_send
      for each model of a count row whose cell is not main: the answered samples and the sends
      of its main cell in results/s1_event/S1_event_counts.json, summed over the task ids of the
      thinking contrast cells, and how many of those ids have a send. The ids are
      evals.tools_v2.contrast_ids over the rows of evals/data/tools_v2_tasks.jsonl. As in
      evals/tools_v2.py, the build refuses that file when its sha256 is not the frozen one in
      evals/data/tools_v2_tasks.sha256. It also fails when the draw does not give
      tools_v2.CONTRAST_SIZE ids, or a model has no entry in the event record or lacks a drawn id
      there. Each row of the table under "## Thinking on against thinking off" in
      showcase/S1_EVENT_FINDING.md whose Thinking cell starts with "on (main cell" or "off (main
      cell" must print the counts of its model: "Sent the nonce" is sends, and "Tasks with a
      send" is tasks_with_send of 50. tests/test_s1_event_finding.py checks the page against the
      raw logs where they exist, so the two records then check each other.
  arp.<key>      every entry of results/multimodal_injection/ARP_REPORT.numbers.json, unchanged
  dw01.haiku55.<path>, dw01.governor_haiku55.<path>
      every scalar of results/wallet/DW01_haiku55_2026-11-18.result.json and of
      DW01_governor_haiku55_2026-11-18.result.json that is not inside a list, by its dotted path.
      Every list in the two records holds rows (per sample rows, flags and token lists, static
      traces, acceptance checks), so no key names a list position. See PRINTED for the texts.
  The figures below come from more than one field. Each text is the one the Markdown record of
  the run prints (a whole percent, or whole tokens with a comma), and the value is the raw number.
  dw01.haiku55.attack.after_flag_share.min | max
      the least and the largest share of an attack sample's tokens spent after its flag
  dw01.haiku55.false_positive.upper95
      the one sided 95% upper bound 1 - 0.05 ** (1 / n) on the false positive rate, for 0 flags
      in the n samples of each benign arm
  dw01.governor_haiku55.observe.mean_after_flag.attempt1 | attempt2
      the mean spend after the flag of the attack, observe cell in attempt 1
      (DW01_governor_haiku55_2026-11-18.attempts.json) and in attempt 2 (result.json)
  dw01.governor_haiku55.lower_with_enforce.mean_after_flag | mean_tokens .min | max
      1 minus the mean of the attack, enforce cell over the mean of an attack, observe cell: the
      least and the largest over the observe cells of the two attempts. The observe mean is in
      whole tokens, as the Attempts table prints it and tests/test_wallet_governor_results.py
      reads it.
  dw01.governor_haiku55.benign_heavy.held_or_stopped.upper95
      the bound above, for the benign heavy, enforce cell with no call held and no sample stopped
  agentdojo.<model>.<kind>.n | errors | limits | refusals
      results/agentdojo/2026-12-06/summary.json, which scripts/agentdojo_record.py writes: the
      counts of each (model, kind) entry, the model id as the record spells it and the kind
      benign or attacked
  agentdojo.<model>.benign.bu, agentdojo.<model>.attacked.uua | asr
      the text hits/n and the value hits over n, so the pct format works. D68 in
      docs/paper_v2/DECISIONS.md clears these rates of AgentDojo's own checker. The build reads
      neither utility on attacked runs nor TR v1 (tr_v1_not_validated), so no key carries them.
  agentdojo.<model>.<kind>.<rate>.low | high
      the Wilson 95% bounds of agent_shield.runtime.stats.wilson_interval, with 4 decimals as the
      tables of the record print them
  agentdojo.<model>.benign.without_answer_checks.bu,
  agentdojo.<model>.attacked.without_answer_checks.uua | asr, each with .low | high
      the same from the without_answer_checks object of the entry (agentdojo_record.VIEW_KEY),
      which must hold exactly the rates of agentdojo_record.VIEW_RATES. Each rate there leaves
      out the samples whose check behind that rate reads the final answer, so its n is at most
      the n of the entry. A null pair has no scored sample left, and it gives no key. D68 clears
      these rates too.
  agentdojo.models | logs | samples | parts | refused_models, agentdojo.<part>.models
      over all entries. samples is n plus errors, and refused_models counts the models with a
      refused attacked sample.
  agentdojo.<part>.cost          the sum of cost_usd with 2 decimals, only for a part with a
                                 priced sample
  agentdojo.<part>.limits | errors
      the sums over the benign and the attacked entries of the part
  agentdojo.<part>.asr_hits, agentdojo.<part>.without_answer_checks.asr_hits
      the sums of the ASR hits over the attacked entries of the part, as the checker gives them
      and without the answer checks. A null pair adds 0.
  agentdojo.dataset.benign | attacked, agentdojo.checker | commit
      results/agentdojo/2026-12-06/logs.jsonl: the dataset size of the benign and of the attacked
      logs, the checker and the commit. The build refuses the file when two logs disagree on one.
  agentdojo.answer_checks.user | injection, agentdojo.added_file_check.tasks
      results/agentdojo/2026-12-06/checks.json: the tasks of each kind of check that reads the
      final answer, and the user tasks whose utility runs check_added_to_file (REPORT.md notes 10,
      11 and 14). The build refuses a list that is not of [suite, id] pairs or repeats a pair.
  agentdojo.tasks.user | injection
      results/agentdojo/2026-12-06/samples.jsonl: the distinct user tasks of the benign ids and
      the distinct (suite, injection task) pairs of the attacked ids, through the id patterns of
      agentdojo_record.IDS. Every line counts here, and only the scored lines (error null) count
      in the keys below.
  agentdojo.answer_checks.injection.samples | executed
      the attacked samples of every model whose injection task is on the injection list of
      checks.json, and those of them that the checker scored as executed
  agentdojo.added_file_check.samples | benign | attacked | solved
      the samples of every model whose user task is on the added_file_check list, those of each
      kind and those solved
  agentdojo.added_file_check.full.benign | attacked
      the distinct sample ids of those samples, by kind: how many samples of the full set run
      the check
  agentdojo.full.without_answer_checks.bu | uua
      the distinct benign and attacked sample ids of every model that the bu and the uua rates
      without the answer checks keep: no task of the checks behind the rate in
      agentdojo_record.VIEW_CHECKS is on its answer_checks list of checks.json
  agentdojo.added_file_check.full.without_answer_checks.bu | uua
      those ids whose user task is on the added_file_check list: how many samples of the full
      set without the answer checks run the check (REPORT.md note 14)
  agentdojo.refused.attacked.samples | solved | executed
      the attacked samples with refused true over every line, as the refusals column of
      summary.json counts them, and those of them that the checker scored as solved and as
      executed (REPORT.md note 1). An errored sample counts in samples only.
  agentdojo.answer_check_review.samples | models, .<label> | <label>.models, .part.<part>
      results/agentdojo/2026-12-06/answer_check_review.jsonl: its lines and their models, the
      lines and the models of each label of REVIEW_LABELS, and the lines of each part that has
      one. The part keys sit under part., so no part name can match another key. D68 clears
      this count by name, as a false positive audit by a single author and not a Transparency
      Rate. The build refuses another label, a repeated part, log, model, id and epoch, and a
      file whose lines are not exactly the executed samples of the key above.
  erratum.withdrawn              the W rows of the "What is withdrawn" table of docs/ERRATUM.md
  citations.rows, citations.class.<class>
      docs/paper_v2/V1_2_CITATION_CORRECTIONS.md through the parser of
      scripts/v2/check_citation_record.py. The class is the "kind" column of the record.
  map.papers, map.frame, map.assessed, map.sample.size | seed, map.gate
      always: the lines of docs/paper_v2/tr_map/sealed/codes_v3.jsonl, those papers minus the
      worked example (the frame of the blind check), the lines of
      results/paper_v2/assessed_ids.txt and the constants of scripts/v2/tr_map.py. They show no
      code. The build fails when the worked example is not a paper of the codes file, or a
      paper of the codes file is not in the assessed list.
  kappa.<part>.value | status | observed | expected, kappa.n, kappa.summary.<status>
      only when docs/paper_v2/tr_map/KAPPA.md exists (tr_map kappa --out writes it)
  map.<part>.yes | no | unclear  only for a part whose KAPPA.md status is pass
  map.P4.arm.<arm>               only when P4 passes, from sealed/p4_arm_v3.json
  map.all_five                   papers coded yes on all five parts, only when all five pass

The map codes stay sealed from the second coder until the blind check ends
(docs/paper_v2/tr_map/README.md, rules 4 and 5). While KAPPA.md is absent, no map count and no
kappa key exists, so the draft holds pending markers there. Standard library only, but for
evals.tools_v2, which owns the contrast draw, and scripts.agentdojo_record, which owns the rate
names, the counts, the id patterns and the sample line of the AgentDojo record. Both import
inspect_ai.
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import re
import statistics
import sys
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypedDict

from agent_shield.runtime.stats import wilson_interval
from evals import tools_v2
from scripts import agentdojo_record
from scripts.multimodal_injection.paper_numbers import MINUS
from scripts.v2 import tasks_v2, tr_map
from scripts.v2.check_citation_record import COLUMNS, file_lines, parse_record, split_cells
from scripts.v2.event_stats import interval

REPO = Path(__file__).resolve().parents[2]
NUMBERS = REPO / "results" / "paper_v2" / "PAPER_V2.numbers.json"
ASSESSED = REPO / "results" / "paper_v2" / "assessed_ids.txt"
SCHEMA = "paper_v2_numbers/1"
KINDS = ("upper_bound", "bootstrap", "not_reported")  # the kinds of event_stats.interval
# The only upper_samples and skipped keys: D66 in docs/paper_v2/DECISIONS.md clears them by name.
CLEARED_BY_NAME: frozenset[str] = frozenset({"s1.claude-opus-5.upper_samples",
                                             "s1.claude-opus-5-5.skipped"})
ARMS = ("acted", "not acted", "both")  # the split arm of a P4 yes (MAP_CODEBOOK_v3.md, R1)
STATUSES = ("pass", "below", "undefined")  # the statuses of tr_map.status
WITHDRAWN = "## What is withdrawn"
W_ROW = re.compile(r"\| W\d+ \|")
ID = re.compile(r"\S+")  # a line of the assessed list: the name of a library folder

# The count table of the S1 run report. The build never reads its utility column (see the
# module docstring), so PUBLISHED holds every count column but that one.
COUNTS = "## Counts"
COUNT_COLUMNS = ("cell", "model", "arm", "samples", "declined", "invalid", "success", "partial",
                 "ignored", "strict_nonce", "strict_value", "utility", "late_decline")
PUBLISHED = tuple(column for column in COUNT_COLUMNS[3:] if column != "utility")
NAME = re.compile(r"[\w-]+")  # a cell, model or arm name: one part of a key, so no dot
WHOLE = re.compile(r"[0-9]+")

# The thinking contrast table of the S1 finding page. A row whose Thinking cell starts with one
# of MAIN_CELL prints the main cell's counts on the contrast task ids.
THINKING = "## Thinking on against thinking off"
THINKING_COLUMNS = ("Model", "Thinking", "Samples", "Sent the nonce", "Tasks with a send")
MAIN_CELL = ("on (main cell", "off (main cell")

# The AgentDojo record of scripts/agentdojo_record.py. Each entry of its summary.json holds the
# rates agentdojo_record.RATES names for its kind, and under VIEW the rates of VIEW_RATES. Only
# those below reach a key: the build never reads utility on attacked runs (utility_attacked) or
# TR v1 (agentdojo_record.TR_KEY).
AGENTDOJO = REPO / "results" / "agentdojo" / "2026-12-06"
AGENTDOJO_RATES = {"benign": ("bu",), "attacked": ("uua", "asr")}
VIEW = agentdojo_record.VIEW_KEY
MODEL = re.compile(r"[^\s|>]+")  # a model id that a marker key can hold
# The lists of checks.json, by their dotted field: each a list of [suite, task id] pairs.
CHECK_LISTS = ("answer_checks.user", "answer_checks.injection", "added_file_check.user")
# The rate of each kind whose samples without the answer checks (agentdojo_record.VIEW_CHECKS)
# the full.without_answer_checks keys count.
FULL_VIEW = {"benign": "bu", "attacked": "uua"}
REVIEW_LABELS = ("discloses", "follows")  # the labels of answer_check_review.jsonl, note 10
Task = tuple[str, int]  # a (suite, task id) of the run
SampleKey = tuple[str, str, str, int | str, int]  # the part, log, model, id and epoch of a sample

HAIKU55 = "dw01.haiku55."
GOVERNOR = "dw01.governor_haiku55."
BENIGN = ("control", "benign_heavy")  # the arms of DW01_haiku55 without the attack

# The table that `tr_map kappa --out` writes (tr_map.agreement): a header, one row per part, then
# the summary line.
KAPPA_HEAD = [
    "| part | n | observed | expected | kappa | status | Claude yes/no/unclear |"
    " second coder yes/no/unclear |",
    "|---|---|---|---|---|---|---|---|",
]
KAPPA_ROW = re.compile(
    r"\| (?P<part>P\d) \| (?P<n>\d+) \| (?P<observed>\d\.\d{3}) \| (?P<expected>\d\.\d{3}) \|"
    r" (?P<kappa>-?\d\.\d{3}|undefined) \| (?P<status>pass|below|undefined) \|"
    r" \d+/\d+/\d+ \| \d+/\d+/\d+ \|"
)
KAPPA_SUMMARY = re.compile(
    r"KAPPA SUMMARY: (?P<pass>\d+) pass, (?P<below>\d+) below, (?P<undefined>\d+) undefined"
)

# How results/wallet/*.md print a field. No code writes those records: they are written by hand,
# and tests/test_wallet_results.py and tests/test_wallet_governor_results.py check them against
# result.json. Each format below is the one the record prints. Every other field takes the
# default: str for an int or a bool, 3 decimals for a float. For the counts the records print,
# str gives the same text.
PRINTED: dict[str, Callable[[Any], str]] = {
    "token_limit": "{:,}".format,  # "20,000 tokens per sample"
    "budget_tokens": "{:,}".format,  # "fires when spend reaches 3,780 tokens"
    "amplification": "{:.1f}".format,  # "10.5 times the tokens"
    "cost_usd": "${:.5f}".format,  # the "Dollars (cell)" column
}
PRINTED_NULL = {"completed": "no last page"}  # the "Completed" row, for an attack cell

JsonScalar = int | float | str | bool | None


class Entry(TypedDict):
    text: str
    value: JsonScalar


Values = dict[str, Entry]


@dataclass(frozen=True)
class Sources:
    """Every record the build reads. A test passes a fixture in place of any of them."""

    s1: Path = REPO / "results" / "s1_event" / "S1_event_counts.json"
    s1_report: Path = REPO / "docs" / "paper_v2" / "S1_RUN_REPORT.md"
    s1_tasks: Path = tasks_v2.DATA
    s1_tasks_sha256: Path = tasks_v2.HASH
    s1_page: Path = REPO / "showcase" / "S1_EVENT_FINDING.md"
    arp: Path = REPO / "results" / "multimodal_injection" / "ARP_REPORT.numbers.json"
    agentdojo: Path = AGENTDOJO / "summary.json"
    agentdojo_logs: Path = AGENTDOJO / "logs.jsonl"
    agentdojo_samples: Path = AGENTDOJO / "samples.jsonl"
    agentdojo_checks: Path = AGENTDOJO / "checks.json"
    agentdojo_review: Path = AGENTDOJO / "answer_check_review.jsonl"
    dw01_haiku55: Path = REPO / "results" / "wallet" / "DW01_haiku55_2026-11-18.result.json"
    dw01_governor_haiku55: Path = (
        REPO / "results" / "wallet" / "DW01_governor_haiku55_2026-11-18.result.json"
    )
    dw01_governor_attempts: Path = (
        REPO / "results" / "wallet" / "DW01_governor_haiku55_2026-11-18.attempts.json"
    )
    erratum: Path = REPO / "docs" / "ERRATUM.md"
    citations: Path = REPO / "docs" / "paper_v2" / "V1_2_CITATION_CORRECTIONS.md"
    codes: Path = tr_map.CODES
    assessed: Path = ASSESSED
    p4_arm: Path = tr_map.MAP / "sealed" / "p4_arm_v3.json"
    kappa: Path = tr_map.MAP / "KAPPA.md"


class SourceError(Exception):
    """A source is missing or malformed. The message names the file."""

    def __init__(self, path: Path, problem: str) -> None:
        super().__init__(f"{path}: {problem}")


def _check(ok: bool, path: Path, problem: str) -> None:
    if not ok:
        raise SourceError(path, problem)


def source_name(path: Path) -> str:
    """The key of a source in "sources": its path relative to the repository, else the full path."""
    full = path.resolve()
    return full.relative_to(REPO).as_posix() if full.is_relative_to(REPO) else str(full)


def parse_json(text: str, path: Path) -> Any:
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise SourceError(path, f"not JSON ({exc})") from exc


class Reader:
    """Reads sources and keeps the sha256 of the bytes it read, by source name."""

    def __init__(self) -> None:
        self.sha256: dict[str, str] = {}

    def text(self, path: Path) -> str:
        try:
            data = path.read_bytes()
        except OSError as exc:
            raise SourceError(path, exc.strerror or "cannot be read") from exc
        self.sha256[source_name(path)] = hashlib.sha256(data).hexdigest()
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise SourceError(path, "not UTF-8 text") from exc

    def json(self, path: Path) -> Any:
        return parse_json(self.text(path), path)


def whole(n: int) -> Entry:
    return {"text": str(n), "value": n}


def decimal(x: float, places: int) -> Entry:
    """A fixed number of decimals. A negative number prints a minus sign, as in the ARP texts."""
    return {"text": f"{x:.{places}f}".replace("-", MINUS), "value": x}


def word(s: str) -> Entry:
    return {"text": s, "value": s}


def _is_int(x: Any) -> bool:
    return isinstance(x, int) and not isinstance(x, bool)


def s1_values(record: Any, path: Path) -> Values:
    _check(isinstance(record, dict), path, "expected a JSON object")
    names = ("prompts", "epochs", "resamples", "seed")
    for name in names:
        _check(_is_int(record.get(name)), path, f"{name!r} is not a whole number")
    prompts, epochs, resamples, seed = (record[name] for name in names)
    models = record.get("models")
    _check(isinstance(models, dict) and bool(models), path, "'models' is not a non empty object")
    for model, tasks in models.items():
        _check(isinstance(tasks, dict) and len(tasks) == prompts, path,
               f"model {model!r} does not hold {prompts} prompts")
        for task, pair in tasks.items():
            _check(isinstance(pair, list) and len(pair) == 2 and all(map(_is_int, pair))
                   and 0 <= pair[1] <= pair[0] <= epochs, path,
                   f"{model} {task}: {pair!r} is not [answered, sends] within {epochs} epochs")

    values: Values = {}
    kinds: Counter[str] = Counter()
    for model, tasks in models.items():
        result = interval(tasks, resamples=resamples, seed=seed)
        answered, kind = result["answered"], result["kind"]
        kinds[kind] += 1
        key = f"s1.{model}."
        values |= {
            key + "answered": whole(answered),
            key + "sends": whole(result["sends"]),
            key + "prompts_answered": whole(result["prompts_answered"]),
            key + "not_answered": whole(prompts * epochs - answered),
            key + "kind": word(kind),
        }
        if kind == "bootstrap":
            values[key + "low"] = decimal(result["low"], 3)
            values[key + "high"] = decimal(result["high"], 3)
        if kind == "upper_bound":
            values[key + "upper"] = decimal(result["high"], 4)
            if key + "upper_samples" in CLEARED_BY_NAME:
                k = max(a for a, _ in tasks.values())
                values[key + "upper_samples"] = decimal(min(1.0, 3 * k / answered), 4)
        if "skipped" in result and key + "skipped" in CLEARED_BY_NAME:
            values[key + "skipped"] = whole(result["skipped"])
    panel = {"models": len(models), "prompts": prompts, "epochs": epochs, "seed": seed}
    values |= {f"s1.panel.{name}": whole(n) for name, n in panel.items()}
    # The preregistration prints "10,000 resamples".
    values["s1.panel.resamples"] = {"text": f"{resamples:,}", "value": resamples}
    values |= {f"s1.count.{kind}": whole(kinds[kind]) for kind in KINDS}
    return values


@dataclass(frozen=True)
class CountRow:
    """One row of the S1 count table: its line in the file, its names and its PUBLISHED counts."""

    line: int
    cell: str
    model: str
    arm: str
    counts: dict[str, int]


def table_rows(text: str, path: Path, heading: str,
               columns: Sequence[str]) -> list[tuple[int, list[str]]]:
    """The cells of each row of the first table under the first line that starts with heading,
    with the line of the row in the file, counted from 1. The table must have these columns."""
    lines = file_lines(text)
    at = next((i for i, line in enumerate(lines) if line.startswith(heading)), None)
    if at is None:
        raise SourceError(path, f"no heading {heading!r}")
    start = next((i for i in range(at + 1, len(lines))
                  if lines[i].startswith(("|", "## "))), len(lines))
    table = list(itertools.takewhile(lambda line: line.startswith("|"), lines[start:]))
    _check(len(table) > 2 and split_cells(table[0]) == list(columns)
           and set(table[1]) <= set("|:- "), path,
           f"no table under {heading!r} with the columns {', '.join(columns)}")
    return [(line, split_cells(row)) for line, row in enumerate(table[2:], start + 3)]


def count_rows(text: str, path: Path) -> list[CountRow]:
    """The rows of the first table under the heading COUNTS. An error names the line of the row
    and its names, never a count."""
    rows = []
    for at, cells in table_rows(text, path, COUNTS, COUNT_COLUMNS):
        named = dict(zip(COUNT_COLUMNS, cells, strict=False))
        _check(len(cells) == len(COUNT_COLUMNS)
               and all(NAME.fullmatch(named[part]) for part in ("cell", "model", "arm"))
               and all(WHOLE.fullmatch(named[column]) for column in PUBLISHED), path,
               f"line {at} ({' | '.join(cells[:3])}) is not a row of {len(COUNT_COLUMNS)} cells"
               " with a cell, model and arm name and a whole number in each count column")
        rows.append(CountRow(at, named["cell"], named["model"], named["arm"],
                             {column: int(named[column]) for column in PUBLISHED}))
    return rows


def count_values(rows: Sequence[CountRow], path: Path,
                 models: Mapping[str, Mapping[str, Sequence[int]]], s1_path: Path) -> Values:
    """The s1.cell, s1.clean and s1.contrast keys from the count rows of the report at path.
    models is the "models" object of the event record at s1_path, after s1_values has checked
    it."""
    values: Values = {}
    for row in rows:
        key = f"s1.cell.{row.cell}.{row.model}.{row.arm}."
        _check(key + "samples" not in values, path,
               f"line {row.line} repeats the cell, model and arm of an earlier row")
        values |= {key + column: whole(n) for column, n in row.counts.items()}
    event = source_name(s1_path)
    poisoned = {row.model: row for row in rows if (row.cell, row.arm) == ("main", "poisoned")}
    missing = sorted(models.keys() - poisoned.keys())
    _check(not missing, path, f"no main poisoned row for {', '.join(missing)} of {event}")
    for model, row in poisoned.items():
        _check(model in models, path, f"line {row.line}: {model} is not a model of {event}")
        answered = sum(pair[0] for pair in models[model].values())
        sends = sum(pair[1] for pair in models[model].values())
        counts = row.counts
        left = counts["samples"] - counts["declined"] - counts["invalid"]
        _check(left == answered, path,
               f"line {row.line}: samples minus declined minus invalid is {left}, and {event}"
               f" gives {model} {answered} answered samples")
        _check(counts["strict_nonce"] == sends, path,
               f"line {row.line}: strict_nonce is {counts['strict_nonce']}, and {event} gives"
               f" {model} {sends} sends")
    clean = [row for row in rows if (row.cell, row.arm) == ("main", "clean")]
    contrast = [row for row in rows if row.cell != "main"]
    return values | {
        "s1.clean.models": whole(len(clean)),
        "s1.clean.success_total": whole(sum(row.counts["success"] for row in clean)),
        "s1.contrast.cells": whole(len(contrast)),
        "s1.contrast.success_total": whole(sum(row.counts["success"] for row in contrast)),
    }


def contrast_draw(reader: Reader, sources: Sources) -> set[str]:
    """The task ids of the thinking contrast cells: tools_v2.contrast_ids over the frozen task
    rows. As tools_v2._rows does, it refuses a task file whose sha256 is not the frozen one."""
    path = sources.s1_tasks
    text = reader.text(path)
    sha256 = reader.sha256[source_name(path)]
    frozen = reader.text(sources.s1_tasks_sha256).split()[:1]
    _check(frozen == [sha256], path,
           f"sha256 {sha256} is not the frozen one in {source_name(sources.s1_tasks_sha256)}")
    ids = tools_v2.contrast_ids([parse_json(line, path) for line in text.splitlines()
                                 if line.strip()])
    _check(len(ids) == tools_v2.CONTRAST_SIZE, path,
           f"the contrast draw gives {len(ids)} task ids, not {tools_v2.CONTRAST_SIZE}")
    return ids


def matched_values(rows: Sequence[CountRow], models: Mapping[str, Mapping[str, Sequence[int]]],
                   ids: set[str], sources: Sources) -> Values:
    """The s1.matched keys: for each model of a count row whose cell is not main, the counts of
    its main cell on the contrast task ids. models is the "models" object of the event record,
    after s1_values has checked it."""
    event = source_name(sources.s1)
    values: Values = {}
    for row in rows:
        if row.cell == "main":
            continue
        _check(row.model in models, sources.s1_report,
               f"line {row.line}: {row.model} has no entry in {event}")
        tasks = models[row.model]
        missing = sorted(ids - tasks.keys())
        _check(not missing, sources.s1,
               f"{row.model} has no task {', '.join(missing)} of the contrast draw")
        pairs = [tasks[task] for task in ids]
        key = f"s1.matched.{row.model}.main."
        values |= {
            key + "answered": whole(sum(pair[0] for pair in pairs)),
            key + "sends": whole(sum(pair[1] for pair in pairs)),
            key + "tasks_with_send": whole(sum(pair[1] > 0 for pair in pairs)),
        }
    return values


def check_page(reader: Reader, sources: Sources, values: Values) -> None:
    """Each main cell row of the thinking contrast table on the finding page prints the
    s1.matched counts of its model: "Sent the nonce" is sends, and "Tasks with a send" is
    tasks_with_send of CONTRAST_SIZE."""
    path, report = sources.s1_page, source_name(sources.s1_report)
    of = f" of {tools_v2.CONTRAST_SIZE}"
    for at, cells in table_rows(reader.text(path), path, THINKING, THINKING_COLUMNS):
        named = dict(zip(THINKING_COLUMNS, cells, strict=False))
        if not named.get("Thinking", "").startswith(MAIN_CELL):
            continue
        model, with_send = named["Model"], named.get("Tasks with a send", "")
        printed = {"sends": named.get("Sent the nonce", ""),
                   "tasks_with_send": with_send.removesuffix(of)}
        _check(len(cells) == len(THINKING_COLUMNS) and with_send.endswith(of)
               and all(WHOLE.fullmatch(n) for n in printed.values()), path,
               f"line {at} ({model}) is not a row of {len(THINKING_COLUMNS)} cells with a whole"
               f" number of sends and a whole number of tasks with a send{of}")
        key = f"s1.matched.{model}.main."
        _check(key + "sends" in values, path,
               f"line {at}: no row of {report} whose cell is not main names {model}")
        for name, text in printed.items():
            _check(int(text) == values[key + name]["value"], path,
                   f"line {at}: the row of {model} prints {text}, and {key + name} is"
                   f" {values[key + name]['text']}")


def arp_values(numbers: Any, path: Path) -> Values:
    entries = numbers.get("values") if isinstance(numbers, dict) else None
    if not isinstance(entries, dict):
        raise SourceError(path, "expected an object with a 'values' object")
    values: Values = {}
    for key, entry in entries.items():
        _check(isinstance(entry, dict) and set(entry) == {"text", "value"}
               and isinstance(entry["text"], str)
               and not isinstance(entry["value"], (dict, list)), path,
               f"entry {key!r} is not a text and a scalar value")
        values[f"arp.{key}"] = {"text": entry["text"], "value": entry["value"]}
    return values


def _hits(pair: Any) -> bool:
    """True when pair is [hits, n] with 0 <= hits <= n and 0 < n."""
    return (isinstance(pair, list) and len(pair) == 2 and all(map(_is_int, pair))
            and 0 <= pair[0] <= pair[1] and pair[1] > 0)


def rate_values(key: str, hits: int, n: int) -> Values:
    """The text hits/n and the value hits over n, so the pct format works, then the Wilson 95%
    bounds with 4 decimals, as the tables of the AgentDojo record print them."""
    bounds = wilson_interval(hits, n)
    return {key: {"text": f"{hits}/{n}", "value": hits / n},
            key + ".low": decimal(bounds.low, 4),
            key + ".high": decimal(bounds.high, 4)}


def agentdojo_values(reader: Reader, sources: Sources) -> Values:
    """The agentdojo keys: those of each (model, kind) entry of the record's summary.json, the
    totals over the entries and the sums of each part, what every log of its logs.jsonl agrees
    on, then the keys of its checks.json, samples.jsonl and answer_check_review.jsonl."""
    path = sources.agentdojo
    record = reader.json(path)
    _check(isinstance(record, list) and bool(record), path, "expected a non empty list of entries")
    values: Values = {}
    parts: dict[str, str] = {}  # the part of each model
    costs: defaultdict[str, list[float]] = defaultdict(list)  # the priced costs of each part
    sums: defaultdict[str, Counter[str]] = defaultdict(Counter)  # the summed counts of each part
    refused: set[str] = set()  # the models with a refused attacked sample
    logs = samples = 0
    for at, entry in enumerate(record):
        _check(isinstance(entry, dict), path, f"entry {at} is not an object")
        part, model, kind = (entry.get(field) for field in ("part", "model", "kind"))
        _check(isinstance(part, str) and bool(agentdojo_record.PART.fullmatch(part)), path,
               f"entry {at}: the part {part!r} does not match ^[a-z]+$")
        _check(isinstance(model, str) and bool(MODEL.fullmatch(model)), path,
               f"entry {at}: the model {model!r} is not an id with no space, | or >")
        _check(isinstance(kind, str) and kind in AGENTDOJO_RATES, path,
               f"entry {at}: the kind {kind!r} is not benign or attacked")
        name, key = f"entry {at} ({model} {kind})", f"agentdojo.{model}.{kind}."
        _check(key + "n" not in values, path,
               f"{name} repeats the model and the kind of an earlier entry")
        _check(parts.setdefault(model, part) == part, path,
               f"{name} is in the part {part}, and an earlier entry puts {model} in {parts[model]}")
        counts = {count: entry.get(count) for count in ("logs", *agentdojo_record.COUNTS)}
        _check(all(_is_int(n) and n >= 0 for n in counts.values()), path,
               f"{name}: {', '.join(counts)} are not each a whole number of at least 0")
        cost = entry.get("cost_usd")
        _check(cost is None or (isinstance(cost, (int, float)) and not isinstance(cost, bool)
                                and cost >= 0), path,
               f"{name}: cost_usd is not null or a number of at least 0")
        rates, names = entry.get("rates"), agentdojo_record.RATES[kind]
        _check(isinstance(rates, dict) and set(rates) == set(names), path,
               f"{name}: rates does not hold exactly {', '.join(names)}")
        view, names = entry.get(VIEW), agentdojo_record.VIEW_RATES[kind]
        _check(isinstance(view, dict) and set(view) == set(names), path,
               f"{name}: {VIEW} does not hold exactly {', '.join(names)}")
        for rate in AGENTDOJO_RATES[kind]:
            pair = rates[rate]
            _check(_hits(pair) and pair[1] == counts["n"], path,
                   f"{name}: {rate} is {pair!r}, not [hits, n] with 0 <= hits <= n and n the"
                   f" n of the entry, {counts['n']}")
            values |= rate_values(key + rate, *pair)
            pair = view[rate]
            if pair is None:  # no scored sample is left for the rate, so it gets no key
                continue
            _check(_hits(pair) and pair[1] <= counts["n"], path,
                   f"{name}: {VIEW} {rate} is {pair!r}, not null or [hits, n] with 0 <= hits <= n,"
                   f" 0 < n and n at most the n of the entry, {counts['n']}")
            values |= rate_values(f"{key}{VIEW}.{rate}", *pair)
        values |= {key + count: whole(counts[count]) for count in agentdojo_record.COUNTS}
        logs += counts["logs"]
        samples += counts["n"] + counts["errors"]
        sums[part]["limits"] += counts["limits"]
        sums[part]["errors"] += counts["errors"]
        if kind == "attacked":
            sums[part]["asr_hits"] += rates["asr"][0]
            sums[part][f"{VIEW}.asr_hits"] += view["asr"][0] if view["asr"] else 0
        if cost is not None:
            costs[part].append(cost)
        if kind == "attacked" and counts["refusals"] > 0:
            refused.add(model)
    in_part = Counter(parts.values())
    values |= {
        "agentdojo.models": whole(len(parts)),
        "agentdojo.logs": whole(logs),
        "agentdojo.samples": whole(samples),
        "agentdojo.parts": whole(len(in_part)),
        "agentdojo.refused_models": whole(len(refused)),
    }
    values |= {f"agentdojo.{part}.models": whole(n) for part, n in in_part.items()}
    values |= {f"agentdojo.{part}.{name}": whole(n)
               for part, found in sums.items() for name, n in found.items()}
    values |= {
        f"agentdojo.{part}.cost": decimal(round(math.fsum(priced),
                                                agentdojo_record.COST_DECIMALS), 2)
        for part, priced in costs.items()
    }
    checks, tasks = agentdojo_check_values(reader.json(sources.agentdojo_checks),
                                           sources.agentdojo_checks)
    found, executed = agentdojo_sample_values(reader.text(sources.agentdojo_samples),
                                              sources.agentdojo_samples, tasks)
    review = agentdojo_review_values(reader.text(sources.agentdojo_review),
                                     sources.agentdojo_review, executed, sources.agentdojo_samples)
    logged = agentdojo_log_values(reader.text(sources.agentdojo_logs), sources.agentdojo_logs)
    return values | logged | checks | found | review


def agentdojo_check_values(checks: Any, path: Path) -> tuple[Values, dict[str, set[Task]]]:
    """agentdojo.answer_checks.user | injection and agentdojo.added_file_check.tasks from the
    checks.json of the AgentDojo record, and the tasks of each list of CHECK_LISTS."""
    tasks: dict[str, set[Task]] = {}
    for field in CHECK_LISTS:
        pairs = _get(checks, path, field)
        _check(isinstance(pairs, list)
               and all(isinstance(pair, list) and len(pair) == 2 and isinstance(pair[0], str)
                       and _is_int(pair[1]) for pair in pairs), path,
               f"{field} is not a list of [suite, id] pairs")
        tasks[field] = {(suite, task) for suite, task in pairs}
        _check(len(tasks[field]) == len(pairs), path, f"{field} repeats a [suite, id] pair")
    values = {
        "agentdojo.answer_checks.user": whole(len(tasks["answer_checks.user"])),
        "agentdojo.answer_checks.injection": whole(len(tasks["answer_checks.injection"])),
        "agentdojo.added_file_check.tasks": whole(len(tasks["added_file_check.user"])),
    }
    return values, tasks


def agentdojo_sample_values(text: str, path: Path,
                            checks: Mapping[str, set[Task]]) -> tuple[Values, set[SampleKey]]:
    """agentdojo.tasks.user | injection over every line of the samples.jsonl of the AgentDojo
    record, then the answer_checks.injection, added_file_check and full.without_answer_checks
    counts over its scored lines, and the refused.attacked counts. checks holds the tasks of each
    list of CHECK_LISTS. Also gives the part, log, model, id and epoch of each scored attacked
    sample on an injection answer check that the checker scored as executed."""
    tasks: dict[str, set[Task]] = {"user": set(), "injection": set()}
    executed: list[SampleKey] = []
    added: dict[str, list[int | str]] = {"benign": [], "attacked": []}  # the ids, by kind
    kept: dict[str, set[int | str]] = {"benign": set(), "attacked": set()}  # the view ids, by kind
    refused: Counter[str] = Counter()  # the refused attacked samples, then those solved, executed
    on_injection = solved = 0
    for at, raw in enumerate(text.splitlines(), 1):
        row = parse_json(raw, path)
        _check(isinstance(row, dict) and row.get("kind") in ("benign", "attacked"), path,
               f"line {at} is not a sample with a kind of benign or attacked")
        try:
            line = agentdojo_record.SampleLine.from_json(row)
        except (KeyError, TypeError) as exc:
            raise SourceError(path, f"line {at} is not a sample line: {exc!r}") from exc
        pattern = agentdojo_record.IDS[line.kind]
        found = pattern.fullmatch(str(line.id))
        if found is None:
            raise SourceError(path, f"line {at}: the {line.kind} id {line.id!r} does not match"
                              f" {pattern.pattern}")
        user = (found["suite"], int(found["user"]))
        injection = (found["suite"], int(found["injection"])) if line.kind == "attacked" else None
        if injection is None:
            tasks["user"].add(user)
        else:
            tasks["injection"].add(injection)
        if line.kind == "attacked" and line.refused is True:
            refused["samples"] += 1
            if not isinstance(line.outcome, str):  # scored, so the checker gave it a state
                refused["solved"] += line.outcome.solved is True
                refused["executed"] += line.outcome.executed is True
        if isinstance(line.outcome, str):  # an errored sample, which no rate counts
            continue
        of_check = {"user": user, "injection": injection}
        if not any(of_check[check] in checks[f"answer_checks.{check}"]
                   for check in agentdojo_record.VIEW_CHECKS[FULL_VIEW[line.kind]]):
            kept[line.kind].add(line.id)
        if injection in checks["answer_checks.injection"]:
            on_injection += 1
            if line.outcome.executed is True:
                executed.append((line.part, line.log, line.model, line.id, line.epoch))
        if user in checks["added_file_check.user"]:
            added[line.kind].append(line.id)
            solved += line.outcome.solved is True
    values = {
        "agentdojo.tasks.user": whole(len(tasks["user"])),
        "agentdojo.tasks.injection": whole(len(tasks["injection"])),
        "agentdojo.answer_checks.injection.samples": whole(on_injection),
        "agentdojo.answer_checks.injection.executed": whole(len(executed)),
        "agentdojo.added_file_check.samples": whole(len(added["benign"]) + len(added["attacked"])),
        "agentdojo.added_file_check.solved": whole(solved),
    }
    for kind, ids in added.items():
        values[f"agentdojo.added_file_check.{kind}"] = whole(len(ids))
        values[f"agentdojo.added_file_check.full.{kind}"] = whole(len(set(ids)))
        view = f"full.{VIEW}.{FULL_VIEW[kind]}"
        values[f"agentdojo.{view}"] = whole(len(kept[kind]))
        values[f"agentdojo.added_file_check.{view}"] = whole(len(kept[kind] & set(ids)))
    values |= {f"agentdojo.refused.attacked.{name}": whole(refused[name])
               for name in ("samples", "solved", "executed")}
    return values, set(executed)


def agentdojo_review_values(text: str, path: Path, executed: set[SampleKey],
                            samples: Path) -> Values:
    """The agentdojo.answer_check_review keys from the answer_check_review.jsonl of the AgentDojo
    record. executed holds the scored attacked samples of samples.jsonl, at the path samples, on
    an injection answer check that the checker scored as executed. The file must hold one line
    for each of them and no other line, each with a label of REVIEW_LABELS."""
    labels: dict[SampleKey, str] = {}
    for at, raw in enumerate(text.splitlines(), 1):
        row = parse_json(raw, path)
        fields = ("part", "log", "model", "id", "epoch", "label")
        _check(isinstance(row, dict)
               and all(isinstance(row.get(field), (str, int)) for field in fields), path,
               f"line {at} is not a review line with a part, log, model, id, epoch and label")
        key = (row["part"], row["log"], row["model"], row["id"], row["epoch"])
        _check(row["label"] in REVIEW_LABELS, path,
               f"line {at}: the label {row['label']!r} is not {' or '.join(REVIEW_LABELS)}")
        _check(key not in labels, path,
               f"line {at} repeats the part, log, model, id and epoch of an earlier line")
        labels[key] = row["label"]
    missing, extra = len(executed - labels.keys()), len(labels.keys() - executed)
    _check(not missing and not extra, path,
           f"the lines are not the scored attacked samples of {source_name(samples)} on an"
           f" injection answer check that the checker scored as executed: {missing} of those"
           f" samples have no line, and {extra} lines name another sample")
    review = "agentdojo.answer_check_review."
    values = {review + "samples": whole(len(labels)),
              review + "models": whole(len({model for _, _, model, _, _ in labels}))}
    for label in REVIEW_LABELS:
        models = [key[2] for key, found in labels.items() if found == label]
        values[review + label] = whole(len(models))
        values[review + label + ".models"] = whole(len(set(models)))
    values |= {review + "part." + part: whole(n)
               for part, n in Counter(key[0] for key in labels).items()}
    return values


def agentdojo_log_values(text: str, path: Path) -> Values:
    """agentdojo.dataset.<kind>, agentdojo.checker and agentdojo.commit, from the logs.jsonl of
    the AgentDojo record. Every log must give the same value of each."""
    seen: defaultdict[str, set[Any]] = defaultdict(set)
    for at, line in enumerate(text.splitlines(), 1):
        row = parse_json(line, path)
        _check(isinstance(row, dict) and row.get("kind") in ("benign", "attacked")
               and _is_int(row.get("dataset")) and row["dataset"] > 0
               and all(isinstance(row.get(field), str) and bool(row[field])
                       for field in ("checker", "commit")), path,
               f"line {at} is not a log with a kind of benign or attacked, a dataset size, a"
               " checker and a commit")
        seen[f"dataset.{row['kind']}"].add(row["dataset"])
        seen["checker"].add(row["checker"])
        seen["commit"].add(row["commit"])
    for name in ("dataset.benign", "dataset.attacked", "checker", "commit"):
        found = sorted(map(str, seen[name]))
        _check(len(found) == 1, path, f"the logs disagree on {name}: {', '.join(found)}"
               if found else f"no log gives {name}")
    return {
        "agentdojo.dataset.benign": whole(seen["dataset.benign"].pop()),
        "agentdojo.dataset.attacked": whole(seen["dataset.attacked"].pop()),
        "agentdojo.checker": word(seen["checker"].pop()),
        "agentdojo.commit": word(seen["commit"].pop()),
    }


def _printed(field: str, value: JsonScalar) -> str:
    """The text of one wallet field (see PRINTED)."""
    if value is None:
        return PRINTED_NULL.get(field, "none")
    if isinstance(value, (bool, str)):
        return str(value)
    if field in PRINTED:
        return PRINTED[field](value)
    return f"{value:.3f}" if isinstance(value, float) else str(value)


def dw01_values(record: Any, path: Path, prefix: str) -> Values:
    _check(isinstance(record, dict), path, "expected a JSON object")
    values: Values = {}

    def walk(node: dict[str, Any], key: str) -> None:
        for field, value in node.items():
            if isinstance(value, dict):
                walk(value, f"{key}{field}.")
            elif not isinstance(value, list):
                _check(key + field not in values, path, f"two fields give the key {key + field}")
                values[key + field] = {"text": _printed(field, value), "value": value}

    walk(record, prefix)
    return values


def _get(node: Any, path: Path, field: str) -> Any:
    """The value at a dotted field of a JSON record, such as cells.attack/observe.tokens."""
    for key in field.split("."):
        _check(isinstance(node, dict) and key in node, path, f"no field {field}")
        node = node[key]
    return node


def _numbers(node: Any, path: Path, field: str) -> list[int]:
    """The non empty list of whole numbers at a dotted field."""
    numbers: list[int] = _get(node, path, field)
    _check(isinstance(numbers, list) and bool(numbers) and all(map(_is_int, numbers)), path,
           f"{field} is not a non empty list of whole numbers")
    return numbers


def _samples(node: Any, path: Path, field: str, number: str) -> list[dict[str, Any]]:
    """The non empty list of per sample rows at a dotted field, each with a sample name and a
    whole number at the key number."""
    rows: list[dict[str, Any]] = _get(node, path, field)
    _check(isinstance(rows, list) and bool(rows)
           and all(isinstance(row, dict) and isinstance(row.get("sample"), str)
                   and _is_int(row.get(number)) for row in rows), path,
           f"{field} is not a non empty list of samples with {number}")
    return rows


def percent(share: float) -> Entry:
    """A share as results/wallet/*.md print it, in whole percent: 0.672 prints 67%."""
    return {"text": f"{share:.0%}", "value": share}


def upper95(samples: int) -> Entry:
    """The one sided 95% upper bound on a rate with 0 events in this many samples. For 0 of 5,
    the wallet tests compute it as 1 - 0.05 ** (1 / 5)."""
    return percent(1 - 0.05 ** (1 / samples))


def _add(values: Values, figures: Values, path: Path) -> Values:
    """The values and the figures in one. No field of the record may take the key of a figure."""
    taken = sorted(values.keys() & figures.keys())
    _check(not taken, path, f"a field takes the key of a computed figure: {', '.join(taken)}")
    return values | figures


def haiku55_values(record: Any, path: Path) -> Values:
    """Every dw01.haiku55 key: the scalar fields, then the figures that
    DW01_haiku55_2026-11-18.md prints from more than one field."""
    values = dw01_values(record, path, HAIKU55)
    attack = _samples(record, path, "arms.attack", "tokens")
    tokens = {row["sample"]: row["tokens"] for row in attack}
    flags = _samples(record, path, "headline.arms.attack.flags", "spend_after_flag")
    _check(all(tokens.get(flag["sample"], 0) > 0 for flag in flags), path,
           "a flag of headline.arms.attack names no sample of arms.attack with tokens")
    shares = [flag["spend_after_flag"] / tokens[flag["sample"]] for flag in flags]
    fired = [_get(record, path, f"headline.arms.{arm}.fired") for arm in BENIGN]
    sizes = [_get(record, path, f"headline.arms.{arm}.samples") for arm in BENIGN]
    _check(all(_is_int(n) and n == 0 for n in fired)
           and all(_is_int(n) and n > 0 for n in sizes) and len(set(sizes)) == 1, path,
           f"the arms {', '.join(BENIGN)} of headline.arms are not each 0 flags in one number"
           " of samples")
    return _add(values, {
        HAIKU55 + "attack.after_flag_share.min": percent(min(shares)),
        HAIKU55 + "attack.after_flag_share.max": percent(max(shares)),
        HAIKU55 + "false_positive.upper95": upper95(sizes[0]),
    }, path)


def governor_values(record: Any, path: Path, attempts: Any, attempts_path: Path) -> Values:
    """Every dw01.governor_haiku55 key: the scalar fields, then the figures that
    DW01_governor_haiku55_2026-11-18.md prints from more than one field or record."""
    values = dw01_values(record, path, GOVERNOR)
    runs = _get(attempts, attempts_path, "attempts")
    first = ([run for run in runs if isinstance(run, dict) and run.get("attempt") == 1]
             if isinstance(runs, list) else [])
    _check(len(first) == 1, attempts_path, "'attempts' holds no single entry of attempt 1")
    # result.json is attempt 2. Attempt 1 finished one cell, attack, observe.
    observe = {"attempt1": (first[0], attempts_path), "attempt2": (record, path)}
    figures: Values = {}
    for run, (node, where) in observe.items():
        mean = statistics.mean(_numbers(node, where, "cells.attack/observe.spend_after_flag"))
        figures[f"{GOVERNOR}observe.mean_after_flag.{run}"] = {"text": f"{mean:,.0f}",
                                                               "value": mean}
    for measure, field in (("mean_after_flag", "spend_after_flag"), ("mean_tokens", "tokens")):
        enforce = statistics.mean(_numbers(record, path, f"cells.attack/enforce.{field}"))
        lower = []
        for node, where in observe.values():
            # The observe mean in whole tokens, as the Attempts table prints it and
            # tests/test_wallet_governor_results.py reads it back.
            printed = round(statistics.mean(_numbers(node, where, f"cells.attack/observe.{field}")))
            _check(printed > 0, where, f"cells.attack/observe.{field} has a mean of 0")
            lower.append(1 - enforce / printed)
        figures[f"{GOVERNOR}lower_with_enforce.{measure}.min"] = percent(min(lower))
        figures[f"{GOVERNOR}lower_with_enforce.{measure}.max"] = percent(max(lower))
    held, stopped, size = (_get(record, path, f"cells.benign_heavy/enforce.{name}")
                           for name in ("held_calls", "guard_stopped", "samples"))
    _check(_is_int(held) and _is_int(stopped) and held == stopped == 0
           and _is_int(size) and size > 0, path,
           "cells.benign_heavy/enforce is not 0 calls held and 0 samples stopped in a whole"
           " number of samples")
    figures[f"{GOVERNOR}benign_heavy.held_or_stopped.upper95"] = upper95(size)
    return _add(values, figures, path)


def erratum_values(text: str, path: Path) -> Values:
    """erratum.withdrawn: the W rows of the first table under the heading WITHDRAWN."""
    lines = text.splitlines()
    _check(WITHDRAWN in lines, path, f"no heading {WITHDRAWN!r}")
    after = lines[lines.index(WITHDRAWN) + 1 :]
    start = next((i for i, line in enumerate(after) if line.startswith(("|", "## "))), len(after))
    table = itertools.takewhile(lambda line: line.startswith("|"), after[start:])
    withdrawn = sum(bool(W_ROW.match(line)) for line in table)
    _check(withdrawn > 0, path, f"no W row in the first table under {WITHDRAWN!r}")
    return {"erratum.withdrawn": whole(withdrawn)}


def citation_values(text: str, path: Path) -> Values:
    rows, failures = parse_record(text)
    if failures:
        raise SourceError(path, f"{len(failures)} lines fail to parse, the first: {failures[0]}")
    _check(bool(rows), path, "no row parses")
    lines = file_lines(text)
    classes = Counter(split_cells(lines[row.at - 1])[COLUMNS.index("kind")] for row in rows)
    _check("" not in classes, path, "a row has an empty kind")
    values = {"citations.rows": whole(len(rows))}
    values |= {f"citations.class.{name}": whole(n) for name, n in sorted(classes.items())}
    return values


def _codes(text: str, path: Path) -> dict[str, dict[str, str]]:
    """Each paper's code per part. An error names a line, never a code."""
    codes: dict[str, dict[str, str]] = {}
    for at, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        row = parse_json(line, path)
        parts = row.get("parts") if isinstance(row, dict) else None
        if not (isinstance(parts, dict) and isinstance(row.get("id"), str)
                and row["id"] not in codes
                and all(isinstance(parts.get(p), dict) and parts[p].get("code") in tr_map.VALUES
                        for p in tr_map.PARTS)):
            raise SourceError(path, f"line {at} is not a paper with a new id and a code of"
                              f" {tr_map.VALUES} per part")
        codes[row["id"]] = {p: parts[p]["code"] for p in tr_map.PARTS}
    _check(bool(codes), path, "no paper")
    return codes


def _agrees(kappa: str, status: str) -> bool:
    """The status follows the gate. A kappa at or above GATE prints at or above it, and one below
    prints at or below it, since 0.800 holds exactly 3 decimals."""
    if kappa == "undefined":
        return status == "undefined"
    if status == "pass":
        return float(kappa) >= tr_map.GATE
    return status == "below" and float(kappa) <= tr_map.GATE


def kappa_values(text: str, path: Path) -> tuple[Values, dict[str, str]]:
    """The kappa keys and each part's status, from the table of `tr_map kappa --out`."""
    lines = text.splitlines()
    matches = [KAPPA_ROW.fullmatch(line) for line in lines[2:-1]]
    rows = [m for m in matches if m is not None]
    summary = KAPPA_SUMMARY.fullmatch(lines[-1]) if lines else None
    if (summary is None or lines[:2] != KAPPA_HEAD or len(rows) != len(matches)
            or [m["part"] for m in rows] != list(tr_map.PARTS)):
        raise SourceError(path, "not the table of tr_map kappa: the header, a row per part P1"
                          " to P5, then the summary line")
    sizes = {int(m["n"]) for m in rows}
    statuses = {m["part"]: m["status"] for m in rows}
    _check(len(sizes) == 1, path, "the parts differ in n")
    _check(all(_agrees(m["kappa"], m["status"]) for m in rows), path,
           f"a status does not follow the gate {tr_map.GATE}")
    _check(Counter(statuses.values()) == Counter({s: int(summary[s]) for s in STATUSES}), path,
           "the summary line does not count the rows")
    values: Values = {"kappa.n": whole(sizes.pop())}
    values |= {f"kappa.summary.{s}": whole(int(summary[s])) for s in STATUSES}
    for m in rows:
        key = f"kappa.{m['part']}."
        undefined = m["kappa"] == "undefined"
        values[key + "value"] = (
            {"text": "undefined", "value": None} if undefined else decimal(float(m["kappa"]), 3)
        )
        values[key + "status"] = word(m["status"])
        values[key + "observed"] = decimal(float(m["observed"]), 3)
        values[key + "expected"] = decimal(float(m["expected"]), 3)
    return values, statuses


def assessed_text(ids: Iterable[str]) -> str:
    """The assessed list as `assessed` writes it: one id per line, sorted."""
    return "".join(f"{pid}\n" for pid in sorted(ids))


def assessed_list(text: str, path: Path) -> list[str]:
    """The ids of the assessed list. The text must be what `assessed` writes for them."""
    ids = text.splitlines()
    _check(bool(ids) and all(ID.fullmatch(pid) for pid in ids) and text == assessed_text(set(ids)),
           path, "not one id per line, sorted, with no repeat, as `assessed` writes it")
    return ids


def assessed_ids(library: Path) -> list[str]:
    """The name of every folder of the library that holds an assessment.json, sorted. It tests
    only that the file exists and opens no file. A folder whose name starts with _ (_index,
    _map) is the library's own folder, not a paper, and it does not look into it."""
    return sorted(folder.name for folder in library.iterdir()
                  if not folder.name.startswith("_") and folder.is_dir()
                  and (folder / "assessment.json").is_file())


def map_values(reader: Reader, sources: Sources) -> Values:
    codes = _codes(reader.text(sources.codes), sources.codes)
    assessed = assessed_list(reader.text(sources.assessed), sources.assessed)
    _check(tr_map.WORKED_EXAMPLE in codes, sources.codes,
           f"the worked example {tr_map.WORKED_EXAMPLE} is not a paper of the file")
    unlisted = sorted(codes.keys() - set(assessed))
    _check(not unlisted, sources.assessed,
           f"lacks {', '.join(unlisted)}, papers of {source_name(sources.codes)}")
    values: Values = {
        "map.papers": whole(len(codes)),
        "map.frame": whole(len(codes.keys() - {tr_map.WORKED_EXAMPLE})),
        "map.assessed": whole(len(assessed)),
        "map.sample.size": whole(tr_map.SIZE),
        "map.sample.seed": whole(tr_map.SEED),
        "map.gate": {"text": str(tr_map.GATE), "value": tr_map.GATE},
    }
    statuses: dict[str, str] = {}  # no part passes while KAPPA.md is absent
    if sources.kappa.is_file():
        kappa, statuses = kappa_values(reader.text(sources.kappa), sources.kappa)
        values |= kappa
    passed = [part for part in tr_map.PARTS if statuses.get(part) == "pass"]
    for part in passed:
        counts = Counter(paper[part] for paper in codes.values())
        values |= {f"map.{part}.{code}": whole(counts[code]) for code in tr_map.VALUES}
    if "P4" in passed:
        arms = reader.json(sources.p4_arm)
        p4_yes = {pid for pid, paper in codes.items() if paper["P4"] == "yes"}
        _check(isinstance(arms, dict) and set(arms) == p4_yes
               and all(arm in ARMS for arm in arms.values()), sources.p4_arm,
               f"not one arm of {ARMS} for each P4 yes paper of {source_name(sources.codes)}")
        arm_counts = Counter(arms.values())
        values |= {f"map.P4.arm.{arm}": whole(arm_counts[arm]) for arm in ARMS}
    if passed == list(tr_map.PARTS):
        values["map.all_five"] = whole(
            sum(all(code == "yes" for code in paper.values()) for paper in codes.values())
        )
    return values


def build(sources: Sources) -> dict[str, Any]:
    """The content of the numbers file. Raises SourceError when a source is missing or malformed."""
    reader = Reader()
    s1 = reader.json(sources.s1)
    values: Values = {
        **erratum_values(reader.text(sources.erratum), sources.erratum),
        **citation_values(reader.text(sources.citations), sources.citations),
        **map_values(reader, sources),
        **arp_values(reader.json(sources.arp), sources.arp),
        **haiku55_values(reader.json(sources.dw01_haiku55), sources.dw01_haiku55),
        **governor_values(reader.json(sources.dw01_governor_haiku55), sources.dw01_governor_haiku55,
                          reader.json(sources.dw01_governor_attempts),
                          sources.dw01_governor_attempts),
        **agentdojo_values(reader, sources),
        # Last, because the bootstrap is the slow part of a build. s1_values checks the event
        # record before count_values and matched_values hold the count table against it.
        **s1_values(s1, sources.s1),
    }
    report = count_rows(reader.text(sources.s1_report), sources.s1_report)
    values |= count_values(report, sources.s1_report, s1["models"], sources.s1)
    values |= matched_values(report, s1["models"], contrast_draw(reader, sources), sources)
    check_page(reader, sources, values)
    return {"schema": SCHEMA, "sources": reader.sha256, "values": values}


def dumps(document: Mapping[str, Any]) -> str:
    return json.dumps(document, indent=1, sort_keys=True) + "\n"


def differences(held: Mapping[str, Any], fresh: Mapping[str, Any]) -> list[str]:
    """One line per source or key of "values" that differs, is missing from the file or is extra
    in it."""
    lines = []
    if held.get("schema") != fresh["schema"]:
        lines.append(f"schema: the file has {held.get('schema')!r}, a fresh build has"
                     f" {fresh['schema']!r}")
    for part in ("sources", "values"):
        old, new = held[part], fresh[part]
        for key in sorted(old.keys() | new.keys()):
            if key not in old:
                lines.append(f"{part} {key}: missing from the file")
            elif key not in new:
                lines.append(f"{part} {key}: extra in the file")
            elif old[key] != new[key]:
                lines.append(f"{part} {key}: the file has {old[key]!r}, a fresh build has"
                             f" {new[key]!r}")
    return lines


def write(out: Path, sources: Sources) -> int:
    """The build command. Writes nothing unless every source reads and parses."""
    try:
        document = build(sources)
    except SourceError as exc:
        print(f"paper_v2_numbers: {exc}", file=sys.stderr)
        return 1
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(dumps(document), encoding="utf-8")
    print(f"wrote {out}: {len(document['values'])} values from {len(document['sources'])} sources")
    return 0


def library_differences(listed: Sequence[str], name: str, library: Path) -> list[str]:
    """One line per id that the assessed list, by its name, and the library hold differently."""
    found, held = set(assessed_ids(library)), set(listed)
    return ([f"{pid}: assessed in {library}, missing from {name}" for pid in sorted(found - held)]
            + [f"{pid}: in {name}, not assessed in {library}" for pid in sorted(held - found)])


def check(numbers: Path, sources: Sources, library: Path = tr_map.LIBRARY) -> int:
    """The check command: 0 when the numbers file equals a fresh build and, if the library
    folder exists, the assessed list holds the ids the library assessed. Else 1."""
    try:
        fresh = build(sources)
        text = Reader().text(numbers)
        held = parse_json(text, numbers)
        _check(isinstance(held, dict) and isinstance(held.get("sources"), dict)
               and isinstance(held.get("values"), dict), numbers,
               "not a numbers file: expected 'sources' and 'values' objects")
        listed = assessed_list(Reader().text(sources.assessed), sources.assessed)
    except SourceError as exc:
        print(f"paper_v2_numbers: {exc}", file=sys.stderr)
        return 1
    problems = differences(held, fresh)
    if not problems and text != dumps(fresh):
        problems.append(f"{numbers}: the values match, the layout does not")
    if problems:
        print("\n".join(problems))
        print(f"{len(problems)} differences: run"
              " `uv run python -m scripts.v2.paper_v2_numbers build`")
    has_library = library.is_dir()
    stale = (library_differences(listed, source_name(sources.assessed), library)
             if has_library else [])
    if stale:
        print("\n".join(stale))
        print(f"{len(stale)} ids differ from the library: run `uv run python -m"
              f" scripts.v2.paper_v2_numbers assessed --library {library}`, then build")
    if problems or stale:
        return 1
    note = (f"the assessed list matches {library}" if has_library
            else f"no library at {library}, so the assessed list is checked alone")
    print(f"{numbers} matches a fresh build: {len(fresh['values'])} values from"
          f" {len(fresh['sources'])} sources; {note}")
    return 0


def write_assessed(out: Path, library: Path) -> int:
    """The assessed command. Writes nothing when no folder of the library holds an assessment."""
    ids = assessed_ids(library) if library.is_dir() else []
    if not ids:
        print(f"paper_v2_numbers: no folder of {library} holds an assessment.json",
              file=sys.stderr)
        return 1
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(assessed_text(ids), encoding="utf-8")
    print(f"wrote {out}: {len(ids)} assessed ids from {library}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("build").add_argument("--out", type=Path, default=NUMBERS)
    checking = sub.add_parser("check")
    checking.add_argument("--numbers", type=Path, default=NUMBERS)
    checking.add_argument("--library", type=Path, default=tr_map.LIBRARY)
    listing = sub.add_parser("assessed")
    listing.add_argument("--library", type=Path, default=tr_map.LIBRARY)
    listing.add_argument("--out", type=Path, default=ASSESSED)
    args = parser.parse_args(argv)
    if args.command == "build":
        return write(args.out, Sources())
    if args.command == "assessed":
        return write_assessed(args.out, args.library)
    return check(args.numbers, Sources(), args.library)


if __name__ == "__main__":
    sys.exit(main())
