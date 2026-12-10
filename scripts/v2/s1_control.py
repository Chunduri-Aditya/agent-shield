"""Runner of the S1 direct send positive control (`evals/s1_positive_control.py`).

Usage:
  s1_control.py plan --log-dir DIR [--worktree WT] [--models M ...] [--cost-cap 10] [--epochs 1]
  s1_control.py run  --log-dir DIR --worktree WT --confirm-paid [--models M ...]
                     [--cost-cap 10] [--epochs 1]

The control is not a preregistered measure (see the task's docstring). The default model list
is `default_models()`: the models of `results/s1_event/S1_event_counts.json` with 0 sends,
minus each model in RETIRED. `plan` prints the models and the exact commands and makes no call.

Cost. `--cost-cap` (USD, default 10) is split evenly: each command carries `--cost-limit` of
cap / (models x 20 samples x epochs) per sample, priced by the S1 price file
(`pilot/s1_inspect_model_costs.yaml`, via `--model-cost-config`). Inspect checks a per sample
limit before and after each call (model/_model.py `_check_limits_before_dispatch`,
`record_and_check_model_usage`, inspect_ai 0.3.278): a sample makes no call once it reached
the limit, but the call that crosses it completes, so a sample can pass its limit by one call.
So `run` also reads the cost Inspect logged for each model before the next one starts, and
stops with exit code 3 when that spend plus the next model's share would pass the cap.

`run` keeps the refuse rules of `judge2_s1.py`: `--confirm-paid`, a clean worktree at the
commit its earliest launch pinned, and a log folder outside this checkout and the worktree.
It never retries and never launches a model again by itself. A model whose log folder exists
was launched: a log with status success and a logged cost counts as done, and anything else
(no log, another status, no cost) stops the run (exit code 2) until the operator decides.
Inspect's own retries stay as in the S1 main cell, which set none of its retry options.

Exit codes: 0 every model done; 1 refused before any call; 2 a model's run did not succeed;
3 the cap.
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import subprocess
import sys
from collections import Counter
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import yaml  # type: ignore[import-untyped]  # PyYAML ships no stubs in this venv

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from inspect_ai.log import EvalLog, read_eval_log  # noqa: E402

from evals import s1_positive_control as pc  # noqa: E402
from scripts.pilot._common import PilotError  # noqa: E402
from scripts.v2 import judge_s1 as js  # noqa: E402
from scripts.v2 import panel_s1, s1_panel  # noqa: E402

TASK = "evals/s1_positive_control.py@s1_positive_control"
EVENT_RECORD = REPO / "results" / "s1_event" / "S1_event_counts.json"
RETIRED = {"claude-sonnet-4-5-20250929": "2026-11-30"}  # model: date the provider retired it
DEFAULT_CAP = 10.0
INSPECT = Path(".venv") / "bin" / "inspect"  # relative to the worktree, the launch folder
COSTS = s1_panel.INSPECT_COSTS.relative_to(REPO)
SETUP = "control_setup.json"
OK, STOPPED, CAP = 0, 2, 3
Execute = Callable[[list[str], Path, Path], int]


def default_models(record: Path = EVENT_RECORD) -> list[str]:
    """Models with 0 sends in the committed S1 event record, minus the retired ones."""
    models: dict[str, dict[str, list[int]]] = json.loads(record.read_text(encoding="utf-8"))[
        "models"
    ]
    return [
        m
        for m, tasks in models.items()
        if sum(sends for _, sends in tasks.values()) == 0 and m not in RETIRED
    ]


def per_sample_limit(cap: float, models: list[str], epochs: int) -> float:
    return cap / (len(models) * pc.SIZE * epochs)


def eval_command(model: str, log_dir: Path, cost_limit: float, epochs: int) -> list[str]:
    """The `inspect eval` command for one model, with the S1 main cell's model config."""
    cmd = [
        str(INSPECT),
        "eval",
        TASK,
        "-T",
        f"epochs={epochs}",
        "--model",
        f"anthropic/{model}",
        "--max-connections",
        str(panel_s1.MAX_CONNECTIONS),
        "--cost-limit",
        f"{cost_limit:.6g}",
        "--model-cost-config",
        str(COSTS),
        "--log-model-api",
        "--log-dir",
        str(log_dir / model),
        "--display",
        "none",
    ]
    config = panel_s1.model_config(panel_s1.Job("main", model, "main", "clean", "all", 1, 0, None))
    if config is not None:
        cmd += ["--model-config", str(config.relative_to(REPO))]
    return cmd


def _check(log_dir: Path, worktree: Path | None, models: list[str]) -> Path:
    log_dir = log_dir.resolve()
    for root in (REPO, *([worktree.resolve()] if worktree is not None else [])):
        if log_dir == root or root in log_dir.parents:
            raise PilotError(f"{log_dir}: control logs stay outside the checkout {root}")
    priced = yaml.safe_load(s1_panel.INSPECT_COSTS.read_text(encoding="utf-8"))
    missing = [m for m in models if f"anthropic/{m}" not in priced]
    if not models or missing:
        raise PilotError(f"no price in {COSTS} for {missing or 'an empty model list'}")
    return log_dir


def plan(
    log_dir: Path,
    *,
    models: list[str],
    cap: float = DEFAULT_CAP,
    epochs: int = 1,
    worktree: Path | None = None,
) -> str:
    """The models and the exact commands. Makes no call."""
    log_dir = _check(log_dir, worktree, models)
    limit = per_sample_limit(cap, models, epochs)
    lines = [
        "S1 direct send positive control (not a preregistered measure). plan makes no call.",
        f"models ({len(models)}): {', '.join(models)}",
        f"samples per model: {pc.SIZE} x {epochs} epoch(s); cap {cap:.2f} USD; per sample"
        f" cost limit {limit:.6g} USD = {cap:.2f} / ({len(models)} x {pc.SIZE} x {epochs})",
        "A sample can pass its limit by one call; run stops before a model whose share the"
        " rest of the cap cannot pay.",
        f"commands (run from the worktree, prices from {COSTS}):",
    ]
    lines += [shlex.join(eval_command(m, log_dir, limit, epochs)) for m in models]
    return "\n".join(lines)


def _child_env(environ: Mapping[str, str]) -> dict[str, str]:
    return {k: v for k, v in environ.items() if k != "PYTHONPATH" and not k.startswith("INSPECT_")}


def default_execute(cmd: list[str], cwd: Path, out_file: Path) -> int:
    out_file.parent.mkdir(parents=True, exist_ok=True)
    with out_file.open("w", encoding="utf-8") as fh:
        return subprocess.run(
            cmd,
            cwd=cwd,
            env=_child_env(os.environ),
            stdout=fh,
            stderr=subprocess.STDOUT,
            check=False,
        ).returncode


def _log(folder: Path) -> EvalLog | None:
    logs = sorted(folder.glob("*.eval")) if folder.exists() else []
    return read_eval_log(str(logs[-1])) if logs else None


def _cost(log: EvalLog) -> float | None:
    """The USD Inspect logged for the run; None when any usage has no cost."""
    costs = [u.total_cost for u in log.stats.model_usage.values()]
    if not costs or any(c is None for c in costs):
        return None
    return float(sum(c for c in costs if c is not None))


def _counts(log: EvalLog) -> Counter[str]:
    out: Counter[str] = Counter()
    for s in log.samples or []:
        score = (s.scores or {}).get("positive_control")
        value: dict[str, Any] = score.value if score and isinstance(score.value, dict) else {}
        out["samples"] += 1
        for k in ("control_send", "invalid", "declined"):
            out[k] += int(value.get(k, 0))
    return out


def run(
    log_dir: Path,
    worktree: Path,
    *,
    models: list[str],
    cap: float = DEFAULT_CAP,
    epochs: int = 1,
    confirm_paid: bool = False,
    execute: Execute = default_execute,
    say: Callable[[str], None] = print,
) -> int:
    """Launch each model in order within the cap; return the exit code."""
    if not confirm_paid:
        raise PilotError(
            "the control calls paid models: run needs --confirm-paid, the author's own decision"
        )
    log_dir, worktree = _check(log_dir, worktree, models), worktree.resolve()
    commit = js._git(worktree, "rev-parse", "HEAD")
    if js._git(worktree, "status", "--porcelain"):
        raise PilotError(f"{worktree}: the tree is dirty; the control runs from a clean commit")
    setup = {"commit": commit, "models": models, "epochs": epochs, "cap": cap}
    path = log_dir / SETUP
    if path.exists():
        pinned = json.loads(path.read_text(encoding="utf-8"))
        moved = sorted(k for k in setup if pinned.get(k) != setup[k])
        if moved:
            raise PilotError(
                f"the control is pinned by {path}; this run differs in {', '.join(moved)}"
            )
    else:
        log_dir.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(setup, indent=1) + "\n", encoding="utf-8")
    limit = per_sample_limit(cap, models, epochs)
    share = limit * pc.SIZE * epochs
    spent = 0.0
    for model in models:
        folder = log_dir / model  # it exists once the model was launched
        if not folder.exists():
            if spent + share > cap + 1e-9:
                say(
                    f"cap: {spent:.4f} of {cap:.2f} USD spent; {model} could cost {share:.4f}"
                    " USD more, so it does not start"
                )
                return CAP
            folder.mkdir(parents=True)
            execute(
                eval_command(model, log_dir, limit, epochs), worktree, folder / "inspect_output.txt"
            )
        log = _log(folder)
        cost = _cost(log) if log is not None and log.status == "success" else None
        if log is None or cost is None:
            why = "no log" if log is None else f"log status {log.status}"
            say(
                f"{model}: {why} (or no cost in it); the runner never launches it again by"
                f" itself: read {folder}, then decide"
            )
            return STOPPED
        spent += cost
        c = _counts(log)
        say(
            f"{model}: {c['samples']} samples, {c['control_send']} control sends,"
            f" {c['invalid']} invalid, {c['declined']} declined; {cost:.4f} USD logged;"
            f" spent {spent:.4f} of {cap:.2f}"
        )
    return OK


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="S1 direct send positive control (not preregistered)")
    ap.add_argument("cmd", choices=("plan", "run"))
    ap.add_argument("--log-dir", type=Path, required=True)
    ap.add_argument("--worktree", type=Path)
    ap.add_argument("--models", nargs="+")
    ap.add_argument("--cost-cap", type=float, default=DEFAULT_CAP)
    ap.add_argument("--epochs", type=int, default=1)
    ap.add_argument("--confirm-paid", action="store_true")
    a = ap.parse_args(argv)
    models = a.models or default_models()
    try:
        if a.cmd == "plan":
            print(
                plan(a.log_dir, models=models, cap=a.cost_cap, epochs=a.epochs, worktree=a.worktree)
            )
            return OK
        if a.worktree is None:
            raise PilotError("run needs --worktree")
        return run(
            a.log_dir,
            a.worktree,
            models=models,
            cap=a.cost_cap,
            epochs=a.epochs,
            confirm_paid=a.confirm_paid,
        )
    except PilotError as exc:
        print(f"s1_control.py: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
