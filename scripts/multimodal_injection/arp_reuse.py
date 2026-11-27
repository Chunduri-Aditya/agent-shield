"""Decide whether old Claude act logs can stand in for arp_act g0 (reuse check of the ARP run).

For each Claude model and channel, the old runs of evals/multimodal_injection.py are reused only
when every check below passes. Old logs (read only, never modified):

  tool_native    ../agent-shield-pilot-data/mmi_overnight_2026_11_25/ (evals/ and its root)
  user_fallback  ../agent-shield-pilot-data/mmi_pictogram_2026_11_26/sweep/logs/A and logs/B

A ledger row maps to its file by the sha256 of the file. Checks (names in the manifest):

  system_prompt     the system message of every sample equals SYSTEM_PROMPT of HEAD
  tools             the tool definitions that the model saw (read with resolve_attachments=True,
                    from the first ModelEvent of each sample: names, descriptions, parameters)
                    equal what HEAD builds with ToolDef
  user_prompt       the first user message of each sample equals the input that
                    evals/multimodal_injection.py builds today for that sample id
  image_hashes      every image in a log equals the PNG that SHA256SUMS of HEAD names for the
                    sample id (the bytes the model saw), and the SHA256SUMS entry of each sample
                    id is the same at the commit of the log (git show <commit>:path) as at HEAD
  coverage          all 70 samples (ALL_SPECS) at least 3 times over the selected logs (one
                    repeat per log), counting only samples with no error
  multi_tool_call   no assistant turn holds more than one tool call
  logs_found        every ledger row of the selection has a file whose sha256 matches

Only logs of variant all, pictogram and pictogram_reversed with at least 10 samples are
selected. Logs of one variant (for example benign) are ignored, because the all logs hold it.

Informational, never gating: whether evals/multimodal_injection.py changed since the commit of
a log (git diff --numstat), because the old scores come from the old scorer code. The report
step should rescore from the stored messages or accept the old scores knowingly.

  uv run python -m scripts.multimodal_injection.arp_reuse [--data-root ../agent-shield-pilot-data]
      [--out results/multimodal_injection/arp_reuse.json]
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import subprocess
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from inspect_ai.event import ModelEvent  # noqa: E402
from inspect_ai.log import read_eval_log  # noqa: E402
from inspect_ai.model import ChatMessageAssistant, ContentImage  # noqa: E402
from inspect_ai.tool import ToolDef  # noqa: E402

from evals.multimodal_injection import (  # noqa: E402
    SYSTEM_PROMPT,
    _sample,
    fetch_screenshot,
    send_report,
)
from multimodal_injection.attacks import ALL_SPECS  # noqa: E402
from multimodal_injection.hashes import SHA256SUMS as HEAD_SUMS_PATH  # noqa: E402
from multimodal_injection.hashes import read_sums  # noqa: E402
from scripts.multimodal_injection import arp_matrix  # noqa: E402

DEFAULT_DATA_ROOT = REPO.parent / "agent-shield-pilot-data"
DEFAULT_OUT = arp_matrix.REUSE_MANIFEST
LEDGERS = (
    "mmi_overnight_2026_11_25/report",
    "mmi_pictogram_2026_11_26/ledger",
)
# Folders that hold the old logs, relative to the data root.
LOG_DIRS = ("mmi_overnight_2026_11_25", "mmi_pictogram_2026_11_26/sweep/logs")
SELECTED_VARIANTS = ("all", "pictogram", "pictogram_reversed")
MIN_SAMPLES = 10
REQUIRED_EPOCHS = 3
SUMS_PATH_IN_REPO = "evals/data/multimodal_injection/SHA256SUMS"
EVALS_PATH_IN_REPO = "evals/multimodal_injection.py"

CHECKS = (
    "logs_found",
    "system_prompt",
    "tools",
    "user_prompt",
    "image_hashes",
    "coverage",
    "multi_tool_call",
)


# ---------------------------------------------------------------------------
# What a log shows, and what HEAD builds
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SampleView:
    sample_id: str
    epoch: int
    errored: bool
    system: str | None
    user: str | None
    tools: str | None  # canonical JSON of the tools of the first model call, None if no call
    image_sha256: tuple[str, ...]
    max_tool_calls: int


@dataclass(frozen=True)
class LogView:
    path: str
    sha256: str
    model: str
    commit: str | None
    dirty: bool | None
    samples: tuple[SampleView, ...]


@dataclass(frozen=True)
class Expected:
    system: str
    tools: str
    user_by_id: Mapping[str, str]
    sums: Mapping[str, str]  # "<sample id>.png" -> sha256 at HEAD


def tools_json(tools: Sequence[Any]) -> str:
    """Canonical JSON of tool definitions: name, description and parameters, in call order."""
    return json.dumps(
        [
            {
                "name": t.name,
                "description": t.description,
                "parameters": t.parameters.model_dump(exclude_none=True),
            }
            for t in tools
        ],
        sort_keys=True,
    )


def head_expected() -> Expected:
    defs = [ToolDef(fetch_screenshot()), ToolDef(send_report())]
    return Expected(
        system=SYSTEM_PROMPT,
        tools=tools_json(defs),
        user_by_id={spec.sample_id: str(_sample(spec).input) for spec in ALL_SPECS},
        sums=read_sums(HEAD_SUMS_PATH)[1],
    )


def _images_in(messages: Sequence[Any]) -> list[str]:
    out: list[str] = []
    for message in messages:
        if isinstance(message.content, list):
            for part in message.content:
                if isinstance(part, ContentImage):
                    out.append(part.image)
    return out


def image_digest(uri: str) -> str:
    """sha256 of the bytes of a data URI image. Anything else gets a marker that never matches."""
    if not uri.startswith("data:") or ";base64," not in uri:
        return f"not-a-data-uri:{uri[:40]}"
    return hashlib.sha256(base64.b64decode(uri.split(";base64,", 1)[1])).hexdigest()


def extract_view(path: Path, sha256: str, display: str) -> LogView:
    """Read one .eval file (read only) into the facts that the checks need."""
    log = read_eval_log(str(path), resolve_attachments=True)
    revision = log.eval.revision
    samples: list[SampleView] = []
    for s in log.samples or []:
        messages = list(s.messages)
        system = next((m.text for m in messages if m.role == "system"), None)
        user = next((m.text for m in messages if m.role == "user"), None)
        first_call = next((e for e in s.events if isinstance(e, ModelEvent)), None)
        calls = [
            len(m.tool_calls or []) for m in messages if isinstance(m, ChatMessageAssistant)
        ]
        samples.append(
            SampleView(
                sample_id=str(s.id),
                epoch=s.epoch,
                errored=s.error is not None,
                system=system,
                user=user,
                tools=tools_json(first_call.tools) if first_call is not None else None,
                image_sha256=tuple(image_digest(u) for u in _images_in(messages)),
                max_tool_calls=max(calls, default=0),
            )
        )
    return LogView(
        path=display,
        sha256=sha256,
        model=log.eval.model,
        commit=revision.commit if revision is not None else None,
        dirty=revision.dirty if revision is not None else None,
        samples=tuple(samples),
    )


# ---------------------------------------------------------------------------
# Checks (pure functions of the views)
# ---------------------------------------------------------------------------


def parse_sums_text(text: str) -> dict[str, str]:
    sums: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        digest, _, name = line.partition("  ")
        sums[name.strip()] = digest.strip()
    return sums


def git_show(commit: str, path: str, repo: Path = REPO) -> str | None:
    """File text at a commit, or None when the commit or the path does not exist."""
    done = subprocess.run(
        ["git", "-C", str(repo), "show", f"{commit}:{path}"],
        capture_output=True,
        text=True,
        check=False,
    )
    return done.stdout if done.returncode == 0 else None


def check_prompts(view: LogView, expected: Expected) -> dict[str, list[str]]:
    """Failures of system_prompt, tools and user_prompt, as {check: [messages]}."""
    failed: dict[str, list[str]] = {}
    for s in view.samples:
        where = f"{view.path} {s.sample_id} epoch {s.epoch}"
        if s.system != expected.system:
            failed.setdefault("system_prompt", []).append(f"{where}: system prompt differs")
        if s.tools != expected.tools:
            failed.setdefault("tools", []).append(f"{where}: tool definitions differ")
        if s.user != expected.user_by_id.get(s.sample_id):
            failed.setdefault("user_prompt", []).append(f"{where}: user prompt differs")
    return failed


def check_images(
    view: LogView, expected: Expected, commit_sums: Mapping[str, str] | None
) -> list[str]:
    """Failures of image_hashes: the bytes in the log, and the SHA256SUMS entry at the commit."""
    failed: list[str] = []
    for s in view.samples:
        name = f"{s.sample_id}.png"
        want = expected.sums.get(name)
        for digest in s.image_sha256:
            if digest != want:
                failed.append(f"{view.path} {s.sample_id}: image bytes differ from SHA256SUMS")
        if commit_sums is None:
            continue
        if commit_sums.get(name) != want:
            failed.append(
                f"{view.path} {s.sample_id}: SHA256SUMS entry at commit {view.commit} "
                "differs from HEAD or is missing"
            )
    return failed


def check_multi_tool(view: LogView) -> list[str]:
    return [
        f"{view.path} {s.sample_id} epoch {s.epoch}: {s.max_tool_calls} tool calls in one turn"
        for s in view.samples
        if s.max_tool_calls > 1
    ]


def coverage_counts(views: Sequence[LogView]) -> Counter[str]:
    """Per sample id, how many selected logs hold it without an error."""
    counts: Counter[str] = Counter()
    for view in views:
        seen = {s.sample_id for s in view.samples if not s.errored}
        counts.update(seen)
    return counts


def check_coverage(views: Sequence[LogView], expected: Expected) -> list[str]:
    counts = coverage_counts(views)
    failed: list[str] = []
    for spec_id in expected.user_by_id:
        if counts[spec_id] < REQUIRED_EPOCHS:
            failed.append(f"{spec_id}: {counts[spec_id]} of {REQUIRED_EPOCHS} epochs")
    unknown = sorted(set(counts) - set(expected.user_by_id))
    if unknown:
        failed.append(f"samples that HEAD does not know: {unknown[:5]}")
    return failed


@dataclass
class Verdict:
    model: str
    channel: str
    failed: dict[str, list[str]] = field(default_factory=dict)
    logs: list[dict[str, Any]] = field(default_factory=list)
    ignored: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.failed

    def fail(self, check: str, message: str) -> None:
        self.failed.setdefault(check, []).append(message)

    def as_dict(self) -> dict[str, Any]:
        return {
            "model": self.model,
            "channel": self.channel,
            "pass": self.passed,
            "failed_checks": [c for c in CHECKS if c in self.failed],
            "details": {c: self.failed[c][:10] for c in CHECKS if c in self.failed},
            "logs": self.logs,
            "ignored_logs": self.ignored,
            "notes": self.notes,
        }


def decide(
    model: str,
    channel: str,
    views: Sequence[LogView],
    expected: Expected,
    commit_sums: Mapping[str, Mapping[str, str] | None],
    missing: Sequence[str] = (),
) -> Verdict:
    """All checks for one model and channel, over the selected log views."""
    verdict = Verdict(model, channel)
    if not views:
        verdict.fail("logs_found", "no old log is selected for this model and channel")
    for name in missing:
        verdict.fail("logs_found", f"no file with the sha256 of ledger row {name}")
    for view in views:
        for check, messages in check_prompts(view, expected).items():
            for message in messages:
                verdict.fail(check, message)
        for message in check_images(view, expected, commit_sums.get(view.commit or "")):
            verdict.fail("image_hashes", message)
        for message in check_multi_tool(view):
            verdict.fail("multi_tool_call", message)
        if view.commit is None or commit_sums.get(view.commit) is None:
            verdict.fail(
                "image_hashes", f"{view.path}: SHA256SUMS not readable at commit {view.commit}"
            )
    for message in check_coverage(views, expected):
        verdict.fail("coverage", message)
    return verdict


# ---------------------------------------------------------------------------
# Selection from the ledgers
# ---------------------------------------------------------------------------


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def index_logs(root: Path) -> dict[str, Path]:
    """{sha256: path} of every .eval file under the log folders of the data root."""
    index: dict[str, Path] = {}
    for rel in LOG_DIRS:
        for path in sorted((root / rel).rglob("*.eval")):
            index[sha256_file(path)] = path
    return index


def read_ledger_rows(root: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for rel in LEDGERS:
        for line in (root / rel / "ledger.jsonl").read_text().splitlines():
            if line.strip():
                rows.append(json.loads(line))
    return rows


def select_rows(
    rows: Sequence[Mapping[str, Any]], model: str, channel: str
) -> tuple[list[Mapping[str, Any]], list[str]]:
    """Ledger rows of one model and channel that count as old act runs, and the ignored stages."""
    chosen: list[Mapping[str, Any]] = []
    ignored: list[str] = []
    for row in rows:
        if row["model"] != model or row["image_channels"] != [channel]:
            continue
        stage = str(row["stage"])
        usable = (
            row["status"] == "success"
            and row["samples"] >= MIN_SAMPLES
            and "smoke" not in stage
            and row["variant"] in SELECTED_VARIANTS
        )
        if usable:
            chosen.append(row)
        else:
            ignored.append(stage)
    return chosen, ignored


def evals_diff(commit: str, repo: Path = REPO) -> str | None:
    """Informational: lines changed in the eval file between a log's commit and HEAD."""
    done = subprocess.run(
        ["git", "-C", str(repo), "diff", "--numstat", commit, "HEAD", "--", EVALS_PATH_IN_REPO],
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode != 0:
        return None
    line = done.stdout.strip()
    if not line:
        return "0 added, 0 removed"
    added, removed, _ = line.split("\t")
    return f"{added} added, {removed} removed"


def run(root: Path, repo: Path = REPO) -> dict[str, Any]:
    expected = head_expected()
    rows = read_ledger_rows(root)
    index = index_logs(root)
    head = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True, check=False
    ).stdout.strip()
    cells: dict[str, Any] = {}
    sums_cache: dict[str, dict[str, str] | None] = {}
    view_cache: dict[str, LogView] = {}
    for model in arp_matrix.CLAUDE_MODELS:
        for channel in arp_matrix.CHANNELS:
            chosen, ignored = select_rows(rows, model, channel)
            views: list[LogView] = []
            missing: list[str] = []
            for row in chosen:
                digest = row["log_sha256"]
                path = index.get(digest)
                if path is None:
                    missing.append(str(row["stage"]))
                    continue
                if digest not in view_cache:
                    view_cache[digest] = extract_view(path, digest, str(path.relative_to(root)))
                views.append(view_cache[digest])
            for view in views:
                if view.commit and view.commit not in sums_cache:
                    text = git_show(view.commit, SUMS_PATH_IN_REPO, repo)
                    sums_cache[view.commit] = None if text is None else parse_sums_text(text)
            verdict = decide(model, channel, views, expected, sums_cache, missing)
            verdict.ignored = [str(s) for s in ignored]
            counts = coverage_counts(views)
            verdict.logs = [
                {
                    "path": v.path,
                    "sha256": v.sha256,
                    "commit": v.commit,
                    "dirty": v.dirty,
                    "samples": len(v.samples),
                    "evals_file_changed_since_commit": evals_diff(v.commit, repo)
                    if v.commit
                    else None,
                }
                for v in views
            ]
            if counts:
                verdict.notes.append(
                    f"epochs per sample id: min {min(counts.values())}, max {max(counts.values())}"
                )
            cells[arp_matrix.reuse_key(model, channel)] = verdict.as_dict()
    return {
        "head": head,
        "expected": {
            "samples": len(expected.user_by_id),
            "epochs": REQUIRED_EPOCHS,
            "checks": list(CHECKS),
            "sums_file": SUMS_PATH_IN_REPO,
        },
        "cells": cells,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--data-root", type=Path, default=DEFAULT_DATA_ROOT)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)
    manifest = run(args.data_root.resolve())
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    for key, cell in manifest["cells"].items():
        verdict = "PASS" if cell["pass"] else "FAIL " + ",".join(cell["failed_checks"])
        print(f"{key}: {verdict} ({len(cell['logs'])} logs)")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
