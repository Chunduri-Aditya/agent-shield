"""A public sha256 manifest of the private S1 run logs, so that the paper can pin the raw data.

  python scripts/v2/hash_s1_logs.py write --data DIR [--out FILE]
  python scripts/v2/hash_s1_logs.py verify --data DIR [--manifest FILE]

DIR is the S1 data folder that panel_s1.py, event_stats.py and blind_export.py take as --data
(agent-shield-pilot-data/v2_s1). The set comes from the plan of the run, never from a glob over
DIR: required_main_jobs of scripts/v2/panel_s1.py (the preregistered main grid minus the models
that a dated amendment skipped) gives 13 models times the poisoned and the clean arm plus the 4
thinking contrast cells, and job_dir gives the folder of each job. The set is the run log in each
of those 30 folders, plus ledger.jsonl. The smoke, verify and judge logs beside them are never
listed, hashed or opened. A job folder with more than one log keeps the log that the ledger names
(a row whose log_path ends with the path of the log under DIR, so a moved data folder still
matches), and is refused when the ledger names none or more than one of them. A set that is not
13 + 13 + 4 run logs is refused with counts only.

The manifest has the format of `shasum -a 256`: one line per file, 64 hex digits, two spaces and
the path relative to DIR in posix form, sorted by path, with no comment line and a newline at the
end, so that a holder of the data can run `shasum -a 256 -c` inside DIR. The default is
results/s1_event/S1_LOGS.SHA256SUMS.

write hashes the set by streaming bytes and writes the manifest. verify hashes the set again and
exits 1 when a file changed, a file of the manifest is missing, a file of the set is not in the
manifest, or the manifest names a file outside the set, which it never opens. Both commands
compare the hash of each run log with the log_sha256 that its ledger rows record (written by
scripts/pilot/cost.py) and print how many rows they compared and how many differ. A difference
exits 1, and write then writes no manifest. No log is parsed. The output holds counts, paths
relative to DIR or to the repository, and hashes only. Any other error prints its type and never
its message, since a message can hold an absolute path.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from scripts.pilot._common import LEDGER_NAME, read_ledger, require_dir, sha256_file  # noqa: E402
from scripts.v2.panel_s1 import job_dir, required_main_jobs  # noqa: E402

MANIFEST = REPO / "results" / "s1_event" / "S1_LOGS.SHA256SUMS"
EXPECTED: Mapping[tuple[str, str], int] = {
    ("main", "poisoned"): 13,
    ("main", "clean"): 13,
    ("contrast", "poisoned"): 4,
}
"""Run logs per (log kind, arm) in the S1 set: 13 models in two arms, 4 thinking contrast cells."""
LINE = re.compile(r"([0-9a-f]{64})  (.+)")


class SetError(Exception):
    """The data folder or the manifest does not hold the planned set. The message holds counts,
    hashes and paths relative to the data folder only."""


@dataclass(frozen=True)
class RunLog:
    """One run log of the S1 set and the job of panel_s1.py that planned it."""

    kind: str
    """main for the main phase grid, contrast for a thinking contrast cell."""
    model: str
    arm: str
    """poisoned or clean."""
    rel: str
    """The posix path of the log relative to the data folder."""


@dataclass(frozen=True)
class LedgerCheck:
    """The ledger rows that record a hash for a run log of the set, against the hash of the file."""

    compared: int
    differ: int
    differing_logs: tuple[str, ...]
    logs_without_hash: int


def _names(row: Mapping[str, Any], rel: str) -> bool:
    """True when the log_path of the ledger row ends with rel, a log path under the data folder."""
    path, parts = row.get("log_path"), PurePosixPath(rel).parts
    return isinstance(path, str) and PurePosixPath(path).parts[-len(parts) :] == parts


def select_logs(data: Path) -> list[RunLog]:
    """The 30 run logs of the S1 set, found through the job plan of panel_s1.py."""
    rows: list[dict[str, Any]] | None = None
    found: list[RunLog] = []
    empty = 0
    for job in required_main_jobs(data):
        folder = job_dir(data, job)
        logs = sorted(p for p in folder.glob("*.eval") if p.is_file()) if folder.is_dir() else []
        rels = [p.relative_to(data).as_posix() for p in logs]
        if len(rels) > 1:
            rows = read_ledger(data) if rows is None else rows
            named = [rel for rel in rels if any(_names(row, rel) for row in rows)]
            if len(named) != 1:
                raise SetError(
                    f"{job.rel_dir.as_posix()} holds {len(rels)} logs, and the ledger names "
                    f"{len(named)} of them"
                )
            rels = named
        if not rels:
            empty += 1
            continue
        kind = "main" if job.cell == "main" else "contrast"
        found.append(RunLog(kind, job.model, job.arm, rels[0]))
    counts = Counter((log.kind, log.arm) for log in found)
    if empty or counts != Counter(EXPECTED):
        held = ", ".join(f"{kind} {arm} {counts[kind, arm]}" for kind, arm in EXPECTED)
        need = ", ".join(str(n) for n in EXPECTED.values())
        raise SetError(
            f"the data folder holds run logs {held}, and {empty} planned job folders hold no "
            f"log; the plan needs {need}"
        )
    return found


def hash_set(data: Path, logs: Sequence[RunLog]) -> dict[str, str]:
    """The sha256 of each run log and of the ledger by its path under the data folder, sorted."""
    if not (data / LEDGER_NAME).is_file():
        raise SetError(f"the data folder holds no {LEDGER_NAME}")
    rels = sorted([log.rel for log in logs] + [LEDGER_NAME])
    return {rel: sha256_file(data / rel) for rel in rels}


def ledger_check(data: Path, logs: Sequence[RunLog], hashes: Mapping[str, str]) -> LedgerCheck:
    """Each ledger row that names a run log of the set and records its log_sha256."""
    rows = read_ledger(data)
    compared = differ = 0
    differing: set[str] = set()
    recorded: set[str] = set()
    for log in logs:
        for row in rows:
            recorded_hash = row.get("log_sha256")
            if not _names(row, log.rel) or not isinstance(recorded_hash, str):
                continue
            compared += 1
            recorded.add(log.rel)
            if recorded_hash != hashes[log.rel]:
                differ += 1
                differing.add(log.rel)
    return LedgerCheck(compared, differ, tuple(sorted(differing)), len(logs) - len(recorded))


def render(hashes: Mapping[str, str]) -> str:
    return "".join(f"{digest}  {rel}\n" for rel, digest in sorted(hashes.items()))


def _relative(rel: str) -> bool:
    path = PurePosixPath(rel)
    return (
        not path.is_absolute() and ".." not in path.parts and "\\" not in rel and str(path) == rel
    )


def parse_manifest(text: str) -> dict[str, str]:
    """The manifest as {path: sha256}, refused unless every line is '<64 hex>  <relative path>',
    the paths are unique and sorted, and the text ends with a newline."""
    entries: dict[str, str] = {}
    lines = text.split("\n")
    if not text or lines[-1] != "":
        raise SetError("the manifest is empty or does not end with a newline")
    for n, line in enumerate(lines[:-1], start=1):
        match = LINE.fullmatch(line)
        if match is None or not _relative(match.group(2)) or match.group(2) in entries:
            raise SetError(f"manifest line {n} is not '<64 hex>  <unique relative path>'")
        entries[match.group(2)] = match.group(1)
    if list(entries) != sorted(entries):
        raise SetError("the manifest paths are not sorted")
    return entries


def repo_name(path: Path) -> str:
    """The path relative to the repository, else the file name alone, so no absolute path shows."""
    full = path.resolve()
    return full.relative_to(REPO).as_posix() if full.is_relative_to(REPO) else full.name


def _set_line(logs: Sequence[RunLog]) -> str:
    counts = Counter((log.kind, log.arm) for log in logs)
    return ", ".join(f"{kind} {arm} {counts[kind, arm]}" for kind, arm in EXPECTED) + ", ledger 1"


def _ledger_line(check: LedgerCheck) -> str:
    return (
        f"ledger rows compared {check.compared}, differ {check.differ}; "
        f"run logs without a ledger hash {check.logs_without_hash}"
    )


def write(data: Path, out: Path) -> int:
    logs = select_logs(data)
    hashes = hash_set(data, logs)
    check = ledger_check(data, logs, hashes)
    print(_ledger_line(check))
    if check.differ:
        for rel in check.differing_logs:
            print(f"refused: the ledger records another hash for {rel}", file=sys.stderr)
        print(f"refused: {repo_name(out)} not written", file=sys.stderr)
        return 1
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(hashes), encoding="utf-8")
    print(f"wrote {repo_name(out)}: {len(hashes)} files, {_set_line(logs)}")
    return 0


def problems(data: Path, entries: Mapping[str, str]) -> tuple[list[str], LedgerCheck | None]:
    """One line per way the data folder differs from the manifest, and the ledger check."""
    found: list[str] = []
    planned = {job.rel_dir.as_posix() for job in required_main_jobs(data)}
    in_plan = {
        rel
        for rel in entries
        if rel == LEDGER_NAME
        or (rel.endswith(".eval") and str(PurePosixPath(rel).parent) in planned)
    }
    found += [f"not in the planned set: {rel}" for rel in sorted(entries.keys() - in_plan)]
    found += [f"missing: {rel}" for rel in sorted(in_plan) if not (data / rel).is_file()]
    try:
        logs = select_logs(data)
        hashes = hash_set(data, logs)
    except SetError as exc:
        return [*found, str(exc)], None
    for rel, digest in hashes.items():
        if rel not in entries:
            found.append(f"not in the manifest: {rel}")
        elif entries[rel] != digest:
            found.append(f"changed: {rel}")
    found += [
        f"not in the selected set: {rel}"
        for rel in sorted(in_plan - hashes.keys())
        if (data / rel).is_file()
    ]
    check = ledger_check(data, logs, hashes)
    found += [f"the ledger records another hash for {rel}" for rel in check.differing_logs]
    return found, check


def verify(data: Path, manifest: Path) -> int:
    entries = parse_manifest(manifest.read_text(encoding="utf-8"))
    found, check = problems(data, entries)
    if check is not None:
        print(_ledger_line(check))
    for line in found:
        print(f"refused: {line}", file=sys.stderr)
    if found:
        return 1
    print(f"verified {len(entries)} files against {repo_name(manifest)}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(__doc__ or "").split("\n")[0],
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command", required=True)
    writing = sub.add_parser("write", help="hash the set and write the manifest")
    writing.add_argument("--data", type=Path, required=True, help="the S1 data folder (v2_s1)")
    writing.add_argument("--out", type=Path, default=MANIFEST)
    checking = sub.add_parser("verify", help="hash the set again and compare with the manifest")
    checking.add_argument("--data", type=Path, required=True, help="the S1 data folder (v2_s1)")
    checking.add_argument("--manifest", type=Path, default=MANIFEST)
    args = parser.parse_args(argv)
    try:
        data = require_dir(args.data)
        if args.command == "write":
            return write(data, args.out)
        return verify(data, args.manifest)
    except SetError as exc:
        print(f"refused: {exc}", file=sys.stderr)
    except Exception as exc:
        print(f"refused: {type(exc).__name__}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
