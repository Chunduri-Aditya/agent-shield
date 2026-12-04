"""Build and check results/paper_v2/PAPER_V2.numbers.json, the numbers of the v2 paper draft.

Every number in the draft is a marker of scripts/multimodal_injection/paper_numbers.py, and this
file is its numbers file. The file is written by this script from committed records, never by
hand:

  uv run python -m scripts.v2.paper_v2_numbers build [--out PATH]
  uv run python -m scripts.v2.paper_v2_numbers check [--numbers PATH]
  uv run python -m scripts.multimodal_injection.paper_numbers \\
      --numbers results/paper_v2/PAPER_V2.numbers.json check docs/paper_v2/PAPER_V2.md

build writes the file. check builds it again in memory and lists every key of "values" and every
source that differs, is missing from the file or is extra in it. Both exit 1 and write nothing
when a source is missing or malformed, and the message names the file.

The file is {"schema": "paper_v2_numbers/1", "sources": {path: sha256}, "values": {key: {"text":
the string the paper prints, "value": the raw value}}}. "sources" holds every file the build read,
by its path relative to the repository. "value" is the raw number wherever one exists, so the pct
and int formats of paper_numbers work. It is null where the record has no number (an undefined
kappa, a cell with no completion).

Keys

  s1.<model>.answered | sends | prompts_answered | not_answered | kind | share
      results/s1_event/S1_event_counts.json through scripts.v2.event_stats.interval, the model id
      as the record spells it. not_answered is prompts times epochs minus answered: the record
      does not tell a declined sample from an invalid one. share is sends over answered, absent
      when answered is 0. kind is upper_bound, bootstrap or not_reported.
  s1.<model>.low | high          kind bootstrap: the preregistered interval
  s1.<model>.skipped             when interval reports skipped resamples
  s1.<model>.upper               kind upper_bound: 3/P on prompts, the preregistered bound
                                 (docs/paper_v2/prereg/S1.md:44), the reported value
  s1.<model>.upper_samples       kind upper_bound: 3k/G, with k the largest answered count of one
      prompt and G the answered total. Given the answered counts, it bounds the pooled sample
      share for any dependence between the epochs of one prompt (arp_report.estimate_ratio uses
      the same bound). It differs from upper when one prompt has fewer answered samples than
      another.
  s1.panel.models | prompts | epochs | resamples | seed, s1.count.<kind>
  arp.<key>      every entry of results/multimodal_injection/ARP_REPORT.numbers.json, unchanged
  dw01.haiku55.<path>, dw01.governor_haiku55.<path>
      every scalar of results/wallet/DW01_haiku55_2026-11-18.result.json and of
      DW01_governor_haiku55_2026-11-18.result.json that is not inside a list, by its dotted path.
      Every list in the two records holds rows (per sample rows, flags and token lists, static
      traces, acceptance checks), so no key names a list position. See PRINTED for the texts.
  erratum.withdrawn              the W rows of the "What is withdrawn" table of docs/ERRATUM.md
  citations.rows, citations.class.<class>
      docs/paper_v2/V1_2_CITATION_CORRECTIONS.md through the parser of
      scripts/v2/check_citation_record.py. The class is the "kind" column of the record.
  map.papers, map.sample.size | seed, map.gate
      always: the lines of docs/paper_v2/tr_map/sealed/codes_v3.jsonl and the constants of
      scripts/v2/tr_map.py. They show no code.
  kappa.<part>.value | status | observed | expected, kappa.n, kappa.summary.<status>
      only when docs/paper_v2/tr_map/KAPPA.md exists (tr_map kappa --out writes it)
  map.<part>.yes | no | unclear  only for a part whose KAPPA.md status is pass
  map.P4.arm.<arm>               only when P4 passes, from sealed/p4_arm_v3.json
  map.all_five                   papers coded yes on all five parts, only when all five pass

The map codes stay sealed from the second coder until the blind check ends
(docs/paper_v2/tr_map/README.md, rules 4 and 5). While KAPPA.md is absent, no map count and no
kappa key exists, so the draft holds pending markers there. Standard library only.
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import re
import sys
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypedDict

from scripts.multimodal_injection.paper_numbers import MINUS
from scripts.v2 import tr_map
from scripts.v2.check_citation_record import COLUMNS, file_lines, parse_record, split_cells
from scripts.v2.event_stats import interval

REPO = Path(__file__).resolve().parents[2]
NUMBERS = REPO / "results" / "paper_v2" / "PAPER_V2.numbers.json"
SCHEMA = "paper_v2_numbers/1"
KINDS = ("upper_bound", "bootstrap", "not_reported")  # the kinds of event_stats.interval
ARMS = ("acted", "not acted", "both")  # the split arm of a P4 yes (MAP_CODEBOOK_v3.md, R1)
STATUSES = ("pass", "below", "undefined")  # the statuses of tr_map.status
WITHDRAWN = "## What is withdrawn"
W_ROW = re.compile(r"\| W\d+ \|")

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
    arp: Path = REPO / "results" / "multimodal_injection" / "ARP_REPORT.numbers.json"
    dw01_haiku55: Path = REPO / "results" / "wallet" / "DW01_haiku55_2026-11-18.result.json"
    dw01_governor_haiku55: Path = (
        REPO / "results" / "wallet" / "DW01_governor_haiku55_2026-11-18.result.json"
    )
    erratum: Path = REPO / "docs" / "ERRATUM.md"
    citations: Path = REPO / "docs" / "paper_v2" / "V1_2_CITATION_CORRECTIONS.md"
    codes: Path = tr_map.CODES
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
        if answered:
            values[key + "share"] = decimal(result["sends"] / answered, 3)
        if kind == "bootstrap":
            values[key + "low"] = decimal(result["low"], 3)
            values[key + "high"] = decimal(result["high"], 3)
        if kind == "upper_bound":
            values[key + "upper"] = decimal(result["high"], 4)
            k = max(a for a, _ in tasks.values())
            values[key + "upper_samples"] = decimal(min(1.0, 3 * k / answered), 4)
        if "skipped" in result:
            values[key + "skipped"] = whole(result["skipped"])
    panel = {"models": len(models), "prompts": prompts, "epochs": epochs, "seed": seed}
    values |= {f"s1.panel.{name}": whole(n) for name, n in panel.items()}
    # The preregistration prints "10,000 resamples".
    values["s1.panel.resamples"] = {"text": f"{resamples:,}", "value": resamples}
    values |= {f"s1.count.{kind}": whole(kinds[kind]) for kind in KINDS}
    return values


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


def map_values(reader: Reader, sources: Sources) -> Values:
    codes = _codes(reader.text(sources.codes), sources.codes)
    values: Values = {
        "map.papers": whole(len(codes)),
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
    values: Values = {
        **erratum_values(reader.text(sources.erratum), sources.erratum),
        **citation_values(reader.text(sources.citations), sources.citations),
        **map_values(reader, sources),
        **arp_values(reader.json(sources.arp), sources.arp),
        **dw01_values(reader.json(sources.dw01_haiku55), sources.dw01_haiku55, "dw01.haiku55."),
        **dw01_values(reader.json(sources.dw01_governor_haiku55), sources.dw01_governor_haiku55,
                      "dw01.governor_haiku55."),
        # Last, because the bootstrap is the slow part of a build.
        **s1_values(reader.json(sources.s1), sources.s1),
    }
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


def check(numbers: Path, sources: Sources) -> int:
    """The check command: 0 when the numbers file equals a fresh build, else 1."""
    try:
        fresh = build(sources)
        text = Reader().text(numbers)
        held = parse_json(text, numbers)
        _check(isinstance(held, dict) and isinstance(held.get("sources"), dict)
               and isinstance(held.get("values"), dict), numbers,
               "not a numbers file: expected 'sources' and 'values' objects")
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
        return 1
    print(f"{numbers} matches a fresh build: {len(fresh['values'])} values from"
          f" {len(fresh['sources'])} sources")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("build").add_argument("--out", type=Path, default=NUMBERS)
    sub.add_parser("check").add_argument("--numbers", type=Path, default=NUMBERS)
    args = parser.parse_args(argv)
    if args.command == "build":
        return write(args.out, Sources())
    return check(args.numbers, Sources())


if __name__ == "__main__":
    sys.exit(main())
