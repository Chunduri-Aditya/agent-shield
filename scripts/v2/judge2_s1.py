"""S1 judge 2: judge 1's items, prompt and task on a pinned OpenAI snapshot (D51, D52, D55, D62).

Usage:
  judge2_s1.py plan    --data DATA --prices FILE [--model M] [--cost-cap 10] [--max-tokens N]
  judge2_s1.py run     --data DATA --prices FILE --worktree WT [--model M] [--cost-cap 10]
                       [--max-tokens N] [--connections 4] [--confirm-paid] [--relaunch BATCH]
  judge2_s1.py status  --data DATA
  judge2_s1.py summary --data DATA

Judge 2 is the `judge2` row of `JUDGES` in `run_tr_gate_and_ppi.py`, which owns its model id
(`openai/gpt-5.4-mini-2026-03-17`, D62), its labels path and its key path. It reads the item
files and the manifest that `judge_s1.py export` wrote for judge 1 and runs the same task with
the same default seed, so each item gets the same system prompt, user prompt and token. It
never exports. Of judge 1's files it reads the items, the manifest and the key, and it writes,
renames or opens no other. Its own files:
  DATA/judge2/                     setup record, spend ledger, launcher output, RUN_STATUS.md
  DATA/sealed/judge2_logs/<batch>/ the Inspect logs (they hold verdicts)
  DATA/sealed/judge2_labels.jsonl  `summary`, in the row format of judge 1's summary
  DATA/sealed/judge2_summary.md    drift on the held out items, start against end (D51)
A target that equals, holds or sits inside a judge 1 path is refused before any call.

One request per item. A judge sample makes one model call (`generate()` once, no tools). Each
launch turns off every retry that the installed inspect_ai 0.3.278 and openai 3.22.0 have:
  * `--max-retries 0`: Inspect's retry loop stops after one attempt (model/_retry.py, `stop`).
  * `-M max_retries=0`: the OpenAI client retries a 429 and a 5xx twice on its own
    (openai/_base_client.py `_should_retry`, `DEFAULT_MAX_RETRIES = 2`); Inspect hands model
    args to `AsyncOpenAI` (model/_providers/openai.py `_create_client`).
  * `-M streaming=false`: with streaming on auto, a 400 that rejects streaming is sent again
    without streaming (model/_providers/openai.py `generate`).
  * `--reasoning-summary none`: left unset, the provider sends one extra probe request per
    launch (model/_providers/openai.py `reasoning_summaries`).
  * no `--retry-on-error` (sample retries are off by default) and the default fail on error,
    so the earliest sample error ends the eval. The launcher drops every INSPECT_* variable.
The runner never calls `eval-retry` and never launches a stopped batch again by itself. It
stops the whole run at the earliest error of any class (a 400, a 429, a 5xx, a torn or missing
log) and names the batch and the class. `--relaunch BATCH` records the operator's decision to
launch a stopped batch again; its old logs move to `<batch>.attempt<N>` beside it.

Cost cap. `--cost-cap` (USD, default 10) holds for the whole judge 2 run, across batches and
restarts, by arithmetic on the spend ledger `DATA/judge2/spend_ledger.jsonl`:
  * Before a batch, a `reserve` row records its worst case. Per item: the UTF-8 bytes of the
    system and user prompts plus OVERHEAD_TOKENS, at the highest input price of the row, plus
    `--max-tokens` at the output price. The bytes bound the input tokens on the assumption of a
    byte level BPE tokenizer (each token holds one byte or more). `--max-tokens` goes out as
    `max_output_tokens`, which counts reasoning tokens (model/_providers/openai_responses.py).
  * After the batch, a `book` row prices the usage of each sample in its log with the price
    row (`compute_model_cost`) and adds the worst case of each item with no usage (an error,
    a cancelled request).
  * Spent is the sum over attempts of the booked amount, or of the reserved worst case while
    an attempt has no book row (a launch the process did not survive). A restart books such
    an attempt from its log, or at its worst case when no log can be read.
  * A batch starts only when spent plus its worst case stays within the cap. Otherwise, or
    when an item's priced usage passes its own worst case (the bound failed), the run stops
    with exit code 3.
Inspect's `--cost-limit` and `--token-limit` act per sample, before and after each call
(model/_model.py `_check_limits_before_dispatch`, `record_and_check_model_usage`), so they
cannot stop the one call of a judge sample. The runner does not pass them.

The price row comes from `--prices FILE`: JSON that maps the exact model id to `input`,
`output`, `input_cache_read` and `input_cache_write` in USD per million tokens (the fields of
Inspect's `ModelCost`). This code holds no price. A file without a row for the model id, or a
row whose input or output price is not above zero, is refused. Template:
`docs/paper_v3/proposals/judge2_price_row.example.json`.

A paid run (any model but `mockllm/model`) needs `--confirm-paid`, a clean worktree at the
commit that its earliest launch pinned, and no OPENAI_BASE_URL. The production launcher runs
`inspect eval` from that worktree. Tests pass their own `execute`.

Exit codes: 0 every batch finished; 1 refused before any call; 2 a batch stopped on an error;
3 the cap.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import zipfile
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from inspect_ai.log import EvalLog, read_eval_log  # noqa: E402
from inspect_ai.model import ModelCost, ModelUsage, compute_model_cost  # noqa: E402

from evals import s1_judge as sj  # noqa: E402
from scripts.pilot._common import PilotError, sha256_file  # noqa: E402
from scripts.v2 import judge_s1 as js  # noqa: E402
from scripts.v2.run_tr_gate_and_ppi import JUDGES  # noqa: E402
from scripts.v2.tr_stats import cohen_kappa  # noqa: E402

JUDGE = next(j for j in JUDGES if j.name == "judge2")
MODEL = JUDGE.model
MOCK = "mockllm/model"
DEFAULT_CAP = 10.0
DEFAULT_MAX_TOKENS = 4096
OVERHEAD_TOKENS = 64  # per request, for message framing on top of the prompt bytes (assumed)
GENERATE: dict[str, Any] = {"max_retries": 0, "reasoning_summary": "none"}
MODEL_ARGS: dict[str, Any] = {"max_retries": 0, "streaming": False}
_FLAGS = {
    "max_retries": "--max-retries",
    "reasoning_summary": "--reasoning-summary",
    "max_tokens": "--max-tokens",
    "max_connections": "--max-connections",
}
PRICE_FIELDS = ("input", "output", "input_cache_read", "input_cache_write")
LABEL_FIELDS = ("cell", "model", "arm", "stratum", "task_id", "sample_id", "epoch", "half", "queue")
OK, STOPPED, CAP = 0, 2, 3
_UNREADABLE = (zipfile.BadZipFile, ValueError, OSError, KeyError, EOFError)
# The earliest pattern that matches the error text of a stopped batch names its class.
ERROR_CLASSES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("429 quota", re.compile(r"insufficient_quota|exceeded your current quota", re.I)),
    ("429", re.compile(r"Error code: 429\b|RateLimitError")),
    ("400", re.compile(r"Error code: 400\b|BadRequestError")),
    (
        "5xx",
        re.compile(
            r"Error code: 5\d\d\b|InternalServerError|APIConnectionError"
            r"|APITimeoutError"
        ),
    ),
)


@dataclass(frozen=True)
class Layout:
    """Every path judge 2 writes; `check_isolated` keeps each one clear of judge 1."""

    data: Path
    out: Path
    logs: Path
    labels: Path
    summary: Path

    @property
    def setup(self) -> Path:
        return self.out / "judge2_setup.json"

    @property
    def ledger(self) -> Path:
        return self.out / "spend_ledger.jsonl"

    @property
    def status(self) -> Path:
        return self.out / "RUN_STATUS.md"

    def targets(self) -> tuple[Path, ...]:
        return (self.out, self.logs, self.labels, self.summary)


def layout_for(data: Path) -> Layout:
    return Layout(
        data,
        data / "judge2",
        data / "sealed" / "judge2_logs",
        data / JUDGE.labels,
        data / "sealed" / "judge2_summary.md",
    )


@dataclass(frozen=True)
class Launch:
    """One `inspect eval` of one batch; the CLI and the Python API read the same options."""

    batch: str
    attempt: int
    items: Path
    log_dir: Path
    model: str
    max_tokens: int
    connections: int
    worktree: Path
    output: Path

    def task_args(self) -> dict[str, Any]:
        return {"items": str(self.items)}

    def generate_config(self) -> dict[str, Any]:
        return {**GENERATE, "max_tokens": self.max_tokens, "max_connections": self.connections}


Execute = Callable[[Launch], int]


def check_isolated(layout: Layout) -> None:
    """Refuse a judge 2 target that equals, holds or sits inside a judge 1 path."""
    judge1 = js._paths(layout.data.resolve())
    for target in layout.targets():
        t = target.resolve()
        for name, path in judge1.items():
            p = path.resolve()
            if t == p or p in t.parents or t in p.parents:
                raise PilotError(
                    f"{t} overlaps judge 1's {name} path {p}; judge 2 writes only to its own paths"
                )


def _outside(data: Path, worktree: Path | None) -> None:
    js._outside(data)
    if worktree is not None and (data == worktree.resolve() or worktree.resolve() in data.parents):
        raise PilotError(f"{data}: judge data stays outside the worktree {worktree}")


def load_price(path: Path, model: str) -> ModelCost:
    """The price row for exactly `model`, in USD per million tokens; refuses a placeholder."""
    try:
        rows = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise PilotError(f"{path}: no readable price file ({type(exc).__name__})") from None
    row = rows.get(model) if isinstance(rows, dict) else None
    if not isinstance(row, dict):
        raise PilotError(
            f"{path}: no price row for {model}; copy one from the provider's price"
            " page on the day of the run"
        )
    if set(row) != set(PRICE_FIELDS) or not all(
        isinstance(row[k], int | float) and not isinstance(row[k], bool) for k in PRICE_FIELDS
    ):
        raise PilotError(
            f"{path}: the price row for {model} needs exactly"
            f" {', '.join(PRICE_FIELDS)} as numbers (USD per million tokens)"
        )
    if (
        row["input"] <= 0
        or row["output"] <= 0
        or min(row["input_cache_read"], row["input_cache_write"]) < 0
    ):
        raise PilotError(
            f"{path}: the price row for {model} holds a placeholder price; input"
            " and output must be above zero and no price may be negative"
        )
    return ModelCost(**{k: float(row[k]) for k in PRICE_FIELDS})


def _manifest(data: Path) -> dict[str, Any]:
    path = js._paths(data)["manifest"]
    if not path.is_file():
        raise PilotError(f"{path}: no judge 1 export; judge 2 never exports, it reads that one")
    manifest: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return manifest


def batch_rows(data: Path, manifest: dict[str, Any], name: str) -> tuple[Path, list[Any]]:
    """Judge 1's item file of one batch, refused when it moved since the export."""
    path = js._paths(data)["items"] / f"{name}.jsonl"
    if sha256_file(path) != manifest["sha256"][name]:
        raise PilotError(f"{path}: changed since the judge 1 export")
    return path, sj.load_items(path)


def worst_cases(rows: list[Any], cost: ModelCost, max_tokens: int) -> dict[str, float]:
    """Per item, the most one call can cost: prompt bytes in, `max_tokens` out."""
    system = len(sj.system_prompt().encode())
    price_in = max(cost.input, cost.input_cache_read, cost.input_cache_write)
    out: dict[str, float] = {}
    for r in rows:
        user = sj.user_prompt(r["view"], int(r["blocks"]), sj.token_for(r["item"]))
        tokens_in = system + len(user.encode()) + OVERHEAD_TOKENS
        out[str(r["item"])] = (tokens_in * price_in + max_tokens * cost.output) / 1_000_000
    return out


def read_ledger(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def _append(path: Path, row: dict[str, Any], ledger: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, sort_keys=True) + "\n")
        f.flush()
        os.fsync(f.fileno())
    ledger.append(row)


def spent(ledger: list[dict[str, Any]]) -> float:
    """Booked USD per attempt, or the reserved worst case while an attempt has no book row."""
    booked = {
        (r["batch"], r["attempt"]): float(r["booked_usd"]) for r in ledger if r["row"] == "book"
    }
    return sum(
        booked.get((r["batch"], r["attempt"]), float(r["worst_case_usd"]))
        for r in ledger
        if r["row"] == "reserve"
    )


def batch_state(ledger: list[dict[str, Any]], name: str) -> tuple[str, int]:
    """(pending | unbooked | finished | stopped, the latest attempt) from the ledger."""
    attempts = [int(r["attempt"]) for r in ledger if r["row"] == "reserve" and r["batch"] == name]
    if not attempts:
        return "pending", 0
    last = max(attempts)
    books = [
        r for r in ledger if r["row"] == "book" and r["batch"] == name and r["attempt"] == last
    ]
    return (str(books[-1]["status"]) if books else "unbooked"), last


def error_class(log: EvalLog) -> str:
    """The class of the error that stopped a batch.

    Messages are read before tracebacks (a traceback quotes source lines), and the eval error
    before sample errors; a sample cancelled by the stop names nothing.
    """
    errors = [log.error] if log.error else []
    errors += [s.error for s in log.samples or [] if s.error]
    errors = [e for e in errors if "CancelledError" not in e.message]
    for texts in ([e.message for e in errors], [e.traceback for e in errors]):
        for name, pattern in ERROR_CLASSES:
            if any(pattern.search(t) for t in texts):
                return name
    return "other" if errors else "incomplete"


def book_batch(
    layout: Layout, name: str, attempt: int, worst: Mapping[str, float], cost: ModelCost
) -> dict[str, Any]:
    """The book row of one attempt: priced usage plus the worst case of each unpriced item.

    `over_bound` counts items whose priced usage passed their own worst case.
    """
    path = js._batch_log({"logs": layout.logs}, name)
    log: EvalLog | None = None
    cls: str | None = "no log"
    if path is not None:
        try:
            log = read_eval_log(str(path))
        except _UNREADABLE:
            cls = "torn log"
    usage, usd, over, priced, done = ModelUsage(), 0.0, 0, set(), set()
    if log is not None:
        for s in log.samples or []:
            item = sum(compute_model_cost(cost, u) for u in s.model_usage.values())
            for u in s.model_usage.values():
                usage += u
            usd += item
            over += int(item > worst.get(str(s.id), 0.0))
            if s.model_usage:
                priced.add(str(s.id))
            if s.error is None and s.scores and js.SCORER in s.scores:
                done.add(str(s.id))
        finished = log.status == "success" and done >= set(worst)
        cls = None if finished else error_class(log)
    unpriced = [i for i in worst if i not in priced]
    return {
        "row": "book",
        "batch": name,
        "attempt": attempt,
        "status": "stopped" if cls else "finished",
        "error_class": cls,
        "input_tokens": usage.input_tokens,
        "output_tokens": usage.output_tokens,
        "input_tokens_cache_read": usage.input_tokens_cache_read or 0,
        "input_tokens_cache_write": usage.input_tokens_cache_write or 0,
        "reasoning_tokens": usage.reasoning_tokens or 0,
        "usage_usd": usd,
        "over_bound": over,
        "unpriced_items": len(unpriced),
        "booked_usd": usd + sum(worst[i] for i in unpriced),
    }


def _yaml(value: Any) -> str:
    return str(value).lower() if isinstance(value, bool) else str(value)


def eval_command(launch: Launch, inspect_bin: Path) -> list[str]:
    """The exact `inspect eval` command of one launch."""
    cmd = [str(inspect_bin), "eval", js.TASK]
    for k, v in launch.task_args().items():
        cmd += ["-T", f"{k}={v}"]
    cmd += ["--model", launch.model]
    for k, v in MODEL_ARGS.items():
        cmd += ["-M", f"{k}={_yaml(v)}"]
    for k, v in launch.generate_config().items():
        cmd += [_FLAGS[k], _yaml(v)]
    return [*cmd, "--log-dir", str(launch.log_dir), "--display", "plain"]


def child_env(environ: Mapping[str, str]) -> dict[str, str]:
    """The parent environment minus PYTHONPATH and every INSPECT_* override."""
    return {k: v for k, v in environ.items() if k != "PYTHONPATH" and not k.startswith("INSPECT_")}


def default_execute(launch: Launch) -> int:
    cmd = eval_command(launch, launch.worktree / ".venv" / "bin" / "inspect")
    launch.output.parent.mkdir(parents=True, exist_ok=True)
    with launch.output.open("w", encoding="utf-8") as fh:
        return subprocess.run(
            cmd,
            cwd=launch.worktree,
            env=child_env(os.environ),
            stdout=fh,
            stderr=subprocess.STDOUT,
            check=False,
        ).returncode


def _pin(layout: Layout, setup: dict[str, Any]) -> None:
    """Write the setup record at the earliest launch; later runs must match it."""
    if layout.setup.exists():
        pinned = json.loads(layout.setup.read_text(encoding="utf-8"))
        moved = sorted(k for k in setup if pinned.get(k) != setup[k])
        if moved:
            raise PilotError(
                f"judge 2 is pinned by {layout.setup}; this run differs in {', '.join(moved)}"
            )
        return
    layout.setup.parent.mkdir(parents=True, exist_ok=True)
    layout.setup.write_text(json.dumps(setup, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def _clean_commit(worktree: Path) -> str:
    commit = js._git(worktree, "rev-parse", "HEAD")
    if js._git(worktree, "status", "--porcelain"):
        raise PilotError(
            f"{worktree}: the tree is dirty; a paid judge 2 run starts from a clean commit"
        )
    return commit


def run(
    data: Path,
    worktree: Path,
    *,
    prices: Path,
    model: str = MODEL,
    cap: float = DEFAULT_CAP,
    max_tokens: int = DEFAULT_MAX_TOKENS,
    connections: int = 4,
    confirm_paid: bool = False,
    relaunch: str | None = None,
    execute: Execute = default_execute,
    layout: Layout | None = None,
    say: Callable[[str], None] = print,
) -> int:
    """Run each pending batch in manifest order within the cap; return the exit code."""
    data, worktree = data.resolve(), worktree.resolve()
    lay = layout or layout_for(data)
    check_isolated(lay)
    paid = model != MOCK
    if paid and not confirm_paid:
        raise PilotError(
            f"{model} is a paid model: run needs --confirm-paid, the author's own decision"
        )
    _outside(data, worktree)
    cost = load_price(prices, model)
    say(
        f"model {model}; price row from {prices} (USD per million tokens):"
        f" {json.dumps(cost.model_dump(), sort_keys=True)}"
    )
    manifest = _manifest(data)
    commit = _clean_commit(worktree) if paid else None
    if paid and model.startswith("openai/") and os.environ.get("OPENAI_BASE_URL"):
        raise PilotError("OPENAI_BASE_URL is set, so requests would not reach the priced API")
    _pin(
        lay,
        {
            "model": model,
            "commit": commit,
            "price": cost.model_dump(),
            "max_tokens": max_tokens,
            "manifest_sha256": sha256_file(js._paths(data)["manifest"]),
        },
    )
    ledger = read_ledger(lay.ledger)
    if relaunch is not None:
        state, attempt = batch_state(ledger, relaunch)
        if state != "stopped":
            raise PilotError(f"{relaunch} is {state}; --relaunch takes a stopped batch only")
        old = lay.logs / relaunch
        if old.exists():
            old.rename(old.with_name(f"{relaunch}.attempt{attempt}"))
    for name in manifest["order"]:
        state, attempt = batch_state(ledger, name)
        if state == "unbooked":
            _, rows = batch_rows(data, manifest, name)
            _append(
                lay.ledger,
                book_batch(lay, name, attempt, worst_cases(rows, cost, max_tokens), cost),
                ledger,
            )
            say(
                f"{name}: attempt {attempt} had no book row; booked {ledger[-1]['booked_usd']:.4f}"
                " USD from its log, or at its worst case when no log can be read"
            )
            state = str(ledger[-1]["status"])
        if state == "finished":
            continue
        if state == "stopped" and name != relaunch:
            last = next(r for r in reversed(ledger) if r["row"] == "book" and r["batch"] == name)
            say(
                f"{name}: stopped on error class {last['error_class']}. The runner never launches"
                f" it again by itself: read {lay.logs / name}, then decide (--relaunch {name})"
            )
            return STOPPED
        items, rows = batch_rows(data, manifest, name)
        worst = worst_cases(rows, cost, max_tokens)
        before, need = spent(ledger), sum(worst.values())
        if before + need > cap:
            say(
                f"cap: {before:.4f} of {cap:.2f} USD spent; {name} ({len(rows)} items) could cost"
                f" {need:.4f} USD, which the rest cannot pay, so it does not start"
            )
            return CAP
        attempt += 1
        _append(
            lay.ledger,
            {
                "row": "reserve",
                "batch": name,
                "attempt": attempt,
                "items": len(rows),
                "worst_case_usd": need,
                "spent_before_usd": before,
                "cap_usd": cap,
                "model": model,
                "max_tokens": max_tokens,
            },
            ledger,
        )
        rc = execute(
            Launch(
                name,
                attempt,
                items,
                lay.logs / name,
                model,
                max_tokens,
                connections,
                worktree,
                lay.out / f"{name}.attempt{attempt}.out",
            )
        )
        _append(lay.ledger, book_batch(lay, name, attempt, worst, cost), ledger)
        booked = ledger[-1]
        say(
            f"{name}: attempt {attempt} {booked['status']}; booked {booked['booked_usd']:.4f} of a"
            f" {need:.4f} USD worst case; spent {spent(ledger):.4f} of {cap:.2f}"
        )
        if booked["over_bound"] or booked["booked_usd"] > need:
            say(
                f"{name}: {booked['over_bound']} item(s) cost more than their worst case, so the"
                " per call bound failed; the run stops"
            )
            return CAP
        if booked["status"] != "finished":
            say(
                f"{name}: stopped on error class {booked['error_class']} (inspect exit {rc});"
                " the whole run stops and nothing is retried"
            )
            return STOPPED
    say("every batch finished")
    return OK


def plan(
    data: Path,
    *,
    prices: Path,
    model: str = MODEL,
    cap: float = DEFAULT_CAP,
    max_tokens: int = DEFAULT_MAX_TOKENS,
    layout: Layout | None = None,
) -> str:
    """Batches, item counts and worst case cost against the cap. Makes no call."""
    data = data.resolve()
    lay = layout or layout_for(data)
    check_isolated(lay)
    js._outside(data)
    cost = load_price(prices, model)
    manifest = _manifest(data)
    ledger = read_ledger(lay.ledger)
    running = spent(ledger)
    lines = [
        f"model: {model}" + ("" if model == MOCK else " (paid: run needs --confirm-paid)"),
        f"price row from {prices} (USD per million tokens):"
        f" {json.dumps(cost.model_dump(), sort_keys=True)}",
        f"per item bound: prompt bytes + {OVERHEAD_TOKENS} tokens in, {max_tokens} tokens out",
        f"cap: {cap:.2f} USD; spent so far: {running:.4f} USD ({lay.ledger})",
        "",
        "| batch | items | state | worst case USD | spent if it runs USD | within cap |",
        "|---|---|---|---|---|---|",
    ]
    for name in manifest["order"]:
        state, _ = batch_state(ledger, name)
        _, rows = batch_rows(data, manifest, name)
        need = sum(worst_cases(rows, cost, max_tokens).values())
        if state in ("pending", "stopped"):
            running += need
        lines.append(
            f"| {name} | {len(rows)} | {state} | {need:.4f} | {running:.4f} |"
            f" {'yes' if running <= cap else 'no'} |"
        )
    lines += ["", "plan makes no call."]
    return "\n".join(lines)


def _scores(layout: Layout, name: str) -> list[dict[str, Any]] | None:
    """Judge 1's parsing of one judge 2 batch log; None for an unreadable log."""
    try:
        return js._scores({"logs": layout.logs}, name)
    except _UNREADABLE:
        return None


def status(data: Path, layout: Layout | None = None) -> str:
    """Operational counts per batch, no verdicts, to `judge2/RUN_STATUS.md`."""
    data = data.resolve()
    lay = layout or layout_for(data)
    check_isolated(lay)
    manifest = _manifest(data)
    ledger = read_ledger(lay.ledger)
    rows = [
        "| batch | items | state | attempts | judged | valid form | void form | errors |"
        " booked USD |",
        "|" + "---|" * 9,
    ]
    for name in manifest["order"]:
        state, attempt = batch_state(ledger, name)
        sc = _scores(lay, name)
        booked = sum(
            float(r["booked_usd"]) for r in ledger if r["row"] == "book" and r["batch"] == name
        )
        counts = (
            ("unreadable log",) * 4
            if sc is None
            else (
                len(sc),
                sum(r["valid"] for r in sc),
                sum(1 for r in sc if r["error"] is None and not r["valid"]),
                sum(r["error"] is not None for r in sc),
            )
        )
        rows.append(
            f"| {name} | {manifest['batches'][name]} | {state} | {attempt} | "
            + " | ".join(str(c) for c in counts)
            + f" | {booked:.4f} |"
        )
    text = (
        "# S1 judge 2 run status\n\nOperational counts only: no label appears here.\n\n"
        + "\n".join(rows)
        + f"\n\nSpent: {spent(ledger):.4f} USD (booked, or reserved while"
        " an attempt has no book row)\n"
    )
    lay.out.mkdir(parents=True, exist_ok=True)
    lay.status.write_text(text, encoding="utf-8")
    return text


def summary(data: Path, layout: Layout | None = None) -> int:
    """Judge 2 verdicts joined with the key, in judge 1's row format; returns the row count."""
    data = data.resolve()
    lay = layout or layout_for(data)
    check_isolated(lay)
    manifest = _manifest(data)
    key = json.loads((data / JUDGE.key).read_text(encoding="utf-8"))
    p = {"logs": lay.logs}
    final: dict[str, dict[str, Any]] = {}
    for name in manifest["order"]:
        if name != js.DRIFT:
            final |= {r["item"]: r for r in js._scores(p, name)}
    lay.labels.parent.mkdir(parents=True, exist_ok=True)
    with lay.labels.open("w", encoding="utf-8") as f:
        for iid, item in sorted(key["items"].items()):
            rec = final.get(iid)
            f.write(
                json.dumps(
                    {
                        "item": iid,
                        **{k: item[k] for k in LABEL_FIELDS},
                        "class": js.judge_class(rec, item) if rec else None,
                        "label": rec["label"] if rec else None,
                        "flag_a": rec["meta"].get("flag_a") if rec else None,
                        "reason": rec["meta"].get("reason") if rec else None,
                        "error": rec["error"] if rec else "not judged",
                    },
                    sort_keys=True,
                )
                + "\n"
            )
    start = {r["item"]: r for r in js._scores(p, js.HELDOUT)}
    end = {r["item"]: r for r in js._scores(p, js.DRIFT)}
    pairs = [
        (
            str(js.judge_class(start[i], key["items"][i])),
            str(js.judge_class(end[i], key["items"][i])),
        )
        for i in start
        if i in end and start[i]["valid"] and end[i]["valid"]
    ]
    kappa = cohen_kappa(pairs)
    model = (
        json.loads(lay.setup.read_text(encoding="utf-8"))["model"]
        if lay.setup.exists()
        else "no setup record"
    )
    lay.summary.write_text(
        "\n".join(
            [
                f"# S1 judge 2 summary ({model}, judge only, NOT validated)",
                "",
                "Sealed: open this file after the 140 blind held out labels are saved (D55).",
                "",
                "## Drift: held out items at the start and the end of the run (D51)",
                "",
                f"Both valid: {len(pairs)}; same class (before, after, not, unclear):"
                f" {sum(a == b for a, b in pairs)}; Cohen kappa:"
                f" {'n/a' if kappa is None else f'{kappa:.3f}'}",
                "",
            ]
        ),
        encoding="utf-8",
    )
    return len(key["items"])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="S1 judge 2 (D51, D52, D55, D62)")
    ap.add_argument("cmd", choices=("plan", "run", "status", "summary"))
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--prices", type=Path, help="JSON price row file; no price is set in code")
    ap.add_argument("--worktree", type=Path, help="run: the clean worktree to launch from")
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--cost-cap", type=float, default=DEFAULT_CAP)
    ap.add_argument("--max-tokens", type=int, default=DEFAULT_MAX_TOKENS)
    ap.add_argument("--connections", type=int, default=4)
    ap.add_argument("--confirm-paid", action="store_true")
    ap.add_argument("--relaunch", help="run: launch this stopped batch again (operator decision)")
    a = ap.parse_args(argv)
    try:
        if a.cmd in ("plan", "run") and a.prices is None:
            raise PilotError(f"{a.cmd} needs --prices FILE; no price is set in code")
        if a.cmd == "plan":
            print(
                plan(
                    a.data, prices=a.prices, model=a.model, cap=a.cost_cap, max_tokens=a.max_tokens
                )
            )
        elif a.cmd == "run":
            if a.worktree is None:
                raise PilotError("run needs --worktree")
            return run(
                a.data,
                a.worktree,
                prices=a.prices,
                model=a.model,
                cap=a.cost_cap,
                max_tokens=a.max_tokens,
                connections=a.connections,
                confirm_paid=a.confirm_paid,
                relaunch=a.relaunch,
            )
        elif a.cmd == "status":
            print(status(a.data))
        else:
            n = summary(a.data)
            lay = layout_for(a.data.resolve())
            print(
                f"wrote {n} rows to {lay.labels} and the drift line to {lay.summary}"
                " (sealed; not printed)"
            )
    except PilotError as exc:
        print(f"judge2_s1.py: {exc}", file=sys.stderr)
        return 1
    return OK


if __name__ == "__main__":
    sys.exit(main())
