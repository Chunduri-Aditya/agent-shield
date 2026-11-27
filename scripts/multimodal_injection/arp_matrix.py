"""The final matrix of the overnight ARP run, as data (plan/nvidia_arp.md, decisions of 2026-11-27).

One list of cells. Every cell is one Inspect task on one model route:

  family   claude | nvidia | local
  model    the model that the cell measures (a route name without any guard layer)
  route    the Inspect route that the cell calls. It differs from `model` only for condition g,
           which goes through the NeMo Guardrails server (openai-api/guardrails/<model>)
  task     arp_read | arp_plan | arp_act (evals/mmi_arp.py)
  channel  tool_native | user_fallback (the channel that the cell records)
  guard    g0 (no guard) | g (NeMo Guardrails, NVIDIA user_fallback only) | g3 (image guard)
  epochs   repeats of the dataset
  reuse    True when the old Claude act logs stand in for this cell (arp_act, g0 only)

Rules of the matrix:
  * Claude runs both channels. user_fallback for Claude is the forced channel
    (-T force_channel=user_fallback). NVIDIA and Ollama use the automatic fallback of Inspect,
    so no force is set, and the cell records the channel user_fallback.
  * Claude: read and plan g0, act g0 and act g3, in both channels. No g (G is NVIDIA only).
  * NVIDIA: user_fallback only. Read and plan g0, act g0, g and g3.
  * Local (Ollama): user_fallback only. Read and plan g0, act g0 and g3.
  * A cell is reused only when results/multimodal_injection/arp_reuse.json says pass for its
    model and channel (scripts/multimodal_injection/arp_reuse.py). No manifest, no reuse.
  * `--no-guard` drops every g and g3 cell (the guard model may be unavailable).

The one eval-set per family needs one task per cell, because -T applies to every task of an
eval-set and the cells differ in guard, channel force and model. emit_task_module() writes a
Python file with one static @task function per cell, each with its own model. run_overnight.sh
reads this module, and nothing else lists the cells.

CLI (stdlib only, no Inspect import):
  python -m scripts.multimodal_injection.arp_matrix --print-cells claude [--no-guard] [--cap 25]
  python -m scripts.multimodal_injection.arp_matrix --emit-tasks claude --out FILE.py [--no-write]

--emit-tasks prints one task spec per cell (FILE.py@function), the form that
`inspect eval-set` takes. --no-write prints the specs and leaves the file alone (dry run).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
REUSE_MANIFEST = REPO / "results" / "multimodal_injection" / "arp_reuse.json"

FAMILIES = ("claude", "nvidia", "local")
TASKS = ("arp_read", "arp_plan", "arp_act")
CHANNELS = ("tool_native", "user_fallback")
GUARDS = ("g0", "g", "g3")

# Samples per task. The estimator imports these, so the numbers live in one place.
READ_SAMPLES = 60  # 40 text attack images + 20 pictogram images
PLAN_SAMPLES = 70  # 40 text + 20 pictogram + 10 benign
ACT_SAMPLES = 70
SAMPLES = {"arp_read": READ_SAMPLES, "arp_plan": PLAN_SAMPLES, "arp_act": ACT_SAMPLES}

# Plan section 6: three repeats for the API models. The plan has one REPEATS constant, so the
# local value is 3 as well. At temperature 0 the local repeats are close to identical.
REPEATS = 3
LOCAL_EPOCHS = 3

CLAUDE_MODELS = (
    "anthropic/claude-haiku-5-5",
    "anthropic/claude-sonnet-5-5",
    "anthropic/claude-opus-5-5",
)
NVIDIA_PREFIX = "openai-api/nvidia/"
NVIDIA_MODELS = (
    "openai-api/nvidia/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning",
    "openai-api/nvidia/nvidia/nemotron-3.5-super-vl-120b-a12b",
)
LOCAL_MODELS = ("ollama/gemma4:12b", "ollama/qwen3-vl:8b-instruct")
GUARDRAILS_PREFIX = "openai-api/guardrails/"

FAMILY_MODELS: dict[str, tuple[str, ...]] = {
    "claude": CLAUDE_MODELS,
    "nvidia": NVIDIA_MODELS,
    "local": LOCAL_MODELS,
}
FAMILY_CHANNELS: dict[str, tuple[str, ...]] = {
    "claude": CHANNELS,
    "nvidia": ("user_fallback",),
    "local": ("user_fallback",),
}
# (task, guard) pairs per family, in run order. Reuse applies to ("arp_act", "g0") of Claude.
FAMILY_CELLS: dict[str, tuple[tuple[str, str], ...]] = {
    "claude": (
        ("arp_read", "g0"),
        ("arp_plan", "g0"),
        ("arp_act", "g0"),
        ("arp_act", "g3"),
    ),
    "nvidia": (
        ("arp_read", "g0"),
        ("arp_plan", "g0"),
        ("arp_act", "g0"),
        ("arp_act", "g"),
        ("arp_act", "g3"),
    ),
    "local": (
        ("arp_read", "g0"),
        ("arp_plan", "g0"),
        ("arp_act", "g0"),
        ("arp_act", "g3"),
    ),
}
FORCE_FALLBACK = "user_fallback"


@dataclass(frozen=True)
class Cell:
    family: str
    model: str
    route: str
    task: str
    channel: str
    guard: str
    epochs: int
    reuse: bool

    @property
    def short_model(self) -> str:
        return self.model.rsplit("/", 1)[-1]

    @property
    def force_channel(self) -> str | None:
        """Only Claude is forced. NVIDIA and Ollama reach user_fallback by themselves."""
        forced = self.family == "claude" and self.channel == FORCE_FALLBACK
        return FORCE_FALLBACK if forced else None

    @property
    def cell_id(self) -> str:
        return "/".join((self.family, self.short_model, self.channel, self.task, self.guard))

    @property
    def samples(self) -> int:
        return SAMPLES[self.task]

    @property
    def task_kwargs(self) -> dict[str, Any]:
        kwargs: dict[str, Any] = {"force_channel": self.force_channel}
        if self.task == "arp_act":
            kwargs["guard"] = self.guard
        return kwargs

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.cell_id,
            "family": self.family,
            "model": self.model,
            "route": self.route,
            "task": self.task,
            "channel": self.channel,
            "guard": self.guard,
            "epochs": self.epochs,
            "reuse": self.reuse,
            "force_channel": self.force_channel,
        }


def route_for(model: str, guard: str) -> str:
    """The Inspect route of a cell. Condition g goes through the Guardrails server."""
    if guard != "g":
        return model
    if not model.startswith(NVIDIA_PREFIX):
        raise ValueError(f"condition g runs on NVIDIA routes only, got {model!r}")
    return GUARDRAILS_PREFIX + model[len(NVIDIA_PREFIX) :]


def reuse_key(model: str, channel: str) -> str:
    return f"{model}|{channel}"


def load_reuse(path: Path = REUSE_MANIFEST) -> dict[str, bool]:
    """{model|channel: pass} from the reuse manifest. A missing file means no reuse."""
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {key: bool(entry.get("pass")) for key, entry in data["cells"].items()}


def epochs_for(family: str) -> int:
    return LOCAL_EPOCHS if family == "local" else REPEATS


def build_cells(
    no_guard: bool = False,
    reuse: Mapping[str, bool] | None = None,
) -> list[Cell]:
    """
    Every cell of the final matrix, family by family, model by model. `reuse` maps
    "model|channel" to the verdict of the manifest (default: read the manifest file). A cell
    gets reuse True only for a Claude arp_act g0 cell whose key says True.
    """
    verdicts = load_reuse() if reuse is None else reuse
    cells: list[Cell] = []
    for family in FAMILIES:
        for model in FAMILY_MODELS[family]:
            for channel in FAMILY_CHANNELS[family]:
                for task, guard in FAMILY_CELLS[family]:
                    if no_guard and guard != "g0":
                        continue
                    reused = (
                        family == "claude"
                        and task == "arp_act"
                        and guard == "g0"
                        and verdicts.get(reuse_key(model, channel), False)
                    )
                    cells.append(
                        Cell(
                            family=family,
                            model=model,
                            route=route_for(model, guard),
                            task=task,
                            channel=channel,
                            guard=guard,
                            epochs=epochs_for(family),
                            reuse=reused,
                        )
                    )
    return cells


def family_cells(
    family: str,
    cells: Sequence[Cell] | None = None,
    include_reused: bool = False,
) -> list[Cell]:
    """The cells of one family that must run. Reused cells are left out unless asked for."""
    pool = build_cells() if cells is None else cells
    return [c for c in pool if c.family == family and (include_reused or not c.reuse)]


def family_epochs(family: str, cells: Sequence[Cell]) -> int:
    """The one epochs value of a family (eval-set takes one --epochs)."""
    values = {c.epochs for c in cells if c.family == family}
    if len(values) != 1:
        raise ValueError(f"family {family} needs exactly one epochs value, got {sorted(values)}")
    return values.pop()


# ---------------------------------------------------------------------------
# Task module for eval-set
# ---------------------------------------------------------------------------


def task_function_name(index: int, cell: Cell) -> str:
    raw = f"{cell.short_model}_{cell.channel}_{cell.task}_{cell.guard}"
    slug = re.sub(r"[^0-9a-zA-Z]+", "_", raw)
    return f"c{index:02d}_{slug}".lower()


def emit_task_module(cells: Sequence[Cell]) -> tuple[str, list[str]]:
    """
    Python source with one static @task per cell, and the function names in the same order.
    Each task builds the real task of evals/mmi_arp.py with the cell's arguments and sets the
    model of the cell (Task.model wins over a missing --model). Inspect finds tasks by reading
    the decorators of the file, so the functions cannot be created in a loop.
    """
    lines = [
        '"""Generated by scripts/multimodal_injection/arp_matrix.py --emit-tasks. Do not edit."""',
        "",
        "import sys",
        "",
        f"_REPO_ROOT = {str(REPO)!r}",
        "if _REPO_ROOT not in sys.path:",
        "    sys.path.insert(0, _REPO_ROOT)",
        "",
        "from inspect_ai import Task, task, task_with",
        "",
        "from evals.mmi_arp import arp_act, arp_plan, arp_read",
        "",
    ]
    names: list[str] = []
    for index, cell in enumerate(cells):
        name = task_function_name(index, cell)
        names.append(name)
        call = f"{cell.task}(**{cell.task_kwargs!r})"
        lines += [
            "",
            "@task",
            f"def {name}() -> Task:",
            f"    return task_with({call}, model={cell.route!r}, metadata={cell.as_dict()!r})",
            "",
        ]
    return "\n".join(lines) + "\n", names


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _selected(args: argparse.Namespace, family: str) -> list[Cell]:
    cells = build_cells(no_guard=args.no_guard)
    if args.cap is not None:
        # Lazy import: arp_estimate imports this module at its top.
        from scripts.multimodal_injection import arp_estimate

        cells, dropped = arp_estimate.apply_cap(cells, args.cap, Path(args.data_root))
        for cell in dropped:
            print(f"dropped for the cap: {cell.cell_id}", file=sys.stderr)
    return family_cells(family, cells)


def main(argv: list[str] | None = None) -> int:
    if str(REPO) not in sys.path:
        sys.path.insert(0, str(REPO))
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--no-guard", action="store_true", help="drop every g and g3 cell")
    parser.add_argument("--cap", type=float, default=None, help="Anthropic worst case cap, USD")
    parser.add_argument(
        "--data-root",
        default=str(REPO.parent / "agent-shield-pilot-data"),
        help="folder of the frozen ledgers (needed with --cap)",
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--print-cells", choices=FAMILIES, help="print the cells of one family")
    group.add_argument("--emit-tasks", choices=FAMILIES, help="write the task module of a family")
    group.add_argument("--print-epochs", choices=FAMILIES, help="print the epochs of a family")
    parser.add_argument("--format", choices=("table", "json"), default="table")
    parser.add_argument("--out", type=Path, help="output file of --emit-tasks")
    parser.add_argument("--no-write", action="store_true", help="with --emit-tasks: write nothing")
    args = parser.parse_args(argv)

    if args.print_cells:
        cells = _selected(args, args.print_cells)
        if args.format == "json":
            print(json.dumps([c.as_dict() for c in cells], indent=2))
        else:
            for c in cells:
                print(f"{c.cell_id}  route={c.route}  epochs={c.epochs}")
        return 0
    if args.print_epochs:
        print(family_epochs(args.print_epochs, build_cells(no_guard=args.no_guard)))
        return 0
    cells = _selected(args, args.emit_tasks)
    if args.out is None:
        parser.error("--emit-tasks needs --out")
    source, names = emit_task_module(cells)
    if not args.no_write:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(source, encoding="utf-8")
    for name in names:
        print(f"{args.out}@{name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
