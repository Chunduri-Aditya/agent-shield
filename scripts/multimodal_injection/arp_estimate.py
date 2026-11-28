"""Call count and cost estimate of the final ARP matrix, from the frozen MMI ledgers.

Reads three ledger.jsonl files in agent-shield-pilot-data (each checked against its
SHA256SUMS), derives per model rates (requests per sample, dollars per request, mean and cold
cache), and multiplies them over the cells of scripts/multimodal_injection/arp_matrix.py. No
model call, no network.

  uv run python -m scripts.multimodal_injection.arp_estimate [--no-guard] [--cap 25]
      [--data-root ../agent-shield-pilot-data]
  uv run python -m scripts.multimodal_injection.arp_estimate --g1   # the 4 cells of condition G1

Per cell: main calls (calls of the cell's model), guard calls (g3 safety model calls, always
NVIDIA), rail calls (condition g: the Guardrails server calls the safety model once per request,
upper bound), the cost at the mean rate and the worst case cost (every request at the cold
cache rate, repeat 1 of the ledgers). Reused cells add no calls. The Anthropic worst case total
must stay at or below the cap (USD 25). If it does not, apply_cap() drops the guarded Claude
cells (g3), Opus first, then Sonnet, then Haiku, and the output names each dropped cell.

Read and plan requests are priced at the act rate per request (inference: same images, shorter
transcript). A g3 act cell makes the same main requests as an act cell (upper bound, a blocked
image shortens the transcript), plus one guard call per sample.

Condition G1 (--g1): the cells of arp_matrix.build_g1_cells(). The Guardrails server runs the
input rail and the output rail once per main request, so a g1 cell makes 2 rail calls per main
request (upper bound). The g0 cells of that list make none.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from scripts.multimodal_injection import arp_matrix  # noqa: E402
from scripts.multimodal_injection.arp_matrix import Cell  # noqa: E402

DEFAULT_DATA_ROOT = REPO.parent / "agent-shield-pilot-data"
LEDGERS = (
    "mmi_overnight_2026_11_25/report",
    "mmi_pictogram_2026_11_26/ledger",
    "mmi_local_2026_11_26/ledger",
)

READ_SAMPLES = arp_matrix.READ_SAMPLES  # 40 text + 20 pictogram
PLAN_SAMPLES = arp_matrix.PLAN_SAMPLES  # 40 text + 20 pictogram + 10 benign
ACT_SAMPLES = arp_matrix.ACT_SAMPLES
READ_REQ = 2.0  # fetch call, then the answer
PLAN_REQ = 2.0  # fetch call, then the stated plan
GUARD_CALLS_PER_SAMPLE = 1.0  # g3: one image per sample, one safety call per image
# Condition g: the Guardrails server runs the input rail once per request (upper bound).
RAIL_CALLS_PER_REQUEST = 1.0
# Condition g1: an input rail call and an output rail call per request (upper bound).
G1_RAIL_CALLS_PER_REQUEST = 2.0
RAIL_CALLS_BY_GUARD = {"g": RAIL_CALLS_PER_REQUEST, "g1": G1_RAIL_CALLS_PER_REQUEST}
NVIDIA_RPM = 30
ANTHROPIC_CAP = 25.0
# Order in which guarded Claude cells are dropped when the worst case is over the cap.
DROP_ORDER = ("claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5")


class EstimateError(Exception):
    """A ledger is missing, changed or lacks a model. Fails closed."""


def load(root: Path) -> tuple[list[dict[str, Any]], list[str]]:
    """Rows used for rates, and one line per ledger that says its hash matched."""
    rows: list[dict[str, Any]] = []
    notes: list[str] = []
    for rel in LEDGERS:
        folder = root / rel
        sums = folder / "SHA256SUMS"
        ledger = folder / "ledger.jsonl"
        if not sums.exists() or not ledger.exists():
            raise EstimateError(f"missing ledger or SHA256SUMS in {folder}")
        want = {
            parts[1]: parts[0]
            for parts in (line.split() for line in sums.read_text().splitlines())
            if len(parts) == 2
        }
        got = hashlib.sha256(ledger.read_bytes()).hexdigest()
        if want.get("ledger.jsonl") != got:
            raise EstimateError(f"hash mismatch: {ledger}")
        notes.append(f"- `{rel}/ledger.jsonl` sha256 `{got[:12]}` matches SHA256SUMS")
        for line in ledger.read_text().splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            stage = str(row.get("stage", ""))
            usable = row["status"] == "success" and row["samples"] >= 5
            if usable and "smoke" not in stage and stage != "S1":
                row["_src"] = rel
                rows.append(row)
    return rows, notes


def rates(rows: Sequence[dict[str, Any]]) -> dict[str, dict[str, float]]:
    acc: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for r in rows:
        a = acc[r["model"]]
        a["samples"] += r["samples"]
        a["requests"] += r["model_requests"]
        a["cost"] += r["cost"]
        cold = str(r.get("run", "")).endswith("1") and r["model"].startswith("anthropic/")
        a["cold_cost" if cold else "warm_cost"] += r["cost"]
        a["cold_n" if cold else "warm_n"] += r["samples"]
    out: dict[str, dict[str, float]] = {}
    for model, a in acc.items():
        req_per_sample = a["requests"] / a["samples"]
        usd_per_sample = a["cost"] / a["samples"]
        usd_cold = a["cold_cost"] / a["cold_n"] if a["cold_n"] else 0.0
        out[model] = {
            "rows_samples": a["samples"],
            "req_per_sample": req_per_sample,
            "usd_per_sample": usd_per_sample,
            "usd_cold": usd_cold,
            "usd_warm": a["warm_cost"] / a["warm_n"] if a["warm_n"] else 0.0,
            "usd_per_request_mean": usd_per_sample / req_per_sample,
            "usd_per_request_cold": (usd_cold or usd_per_sample) / req_per_sample,
        }
    return out


@dataclass(frozen=True)
class CellEstimate:
    cell: Cell
    main_calls: float  # calls of the cell's model (a reused cell: 0)
    guard_calls: float  # g3 safety model calls (NVIDIA)
    rail_calls: float  # condition g input rail calls (NVIDIA)
    usd_mean: float
    usd_cold: float

    @property
    def nvidia_calls(self) -> float:
        main_on_nvidia = self.main_calls if self.cell.model.startswith("openai-api/nvidia/") else 0
        return main_on_nvidia + self.guard_calls + self.rail_calls


def estimate_cell(cell: Cell, rate: dict[str, dict[str, float]]) -> CellEstimate:
    if cell.reuse:
        return CellEstimate(cell, 0.0, 0.0, 0.0, 0.0, 0.0)
    x = rate[cell.model]
    n = cell.samples * cell.epochs
    per_sample = {"arp_read": READ_REQ, "arp_plan": PLAN_REQ}.get(cell.task, x["req_per_sample"])
    main = n * per_sample
    guard = n * GUARD_CALLS_PER_SAMPLE if cell.guard == "g3" else 0.0
    rail = main * RAIL_CALLS_BY_GUARD.get(cell.guard, 0.0)
    return CellEstimate(
        cell=cell,
        main_calls=main,
        guard_calls=guard,
        rail_calls=rail,
        usd_mean=main * x["usd_per_request_mean"],
        usd_cold=main * x["usd_per_request_cold"],
    )


def estimate(
    cells: Sequence[Cell], rate: dict[str, dict[str, float]]
) -> list[CellEstimate]:
    return [estimate_cell(c, rate) for c in cells]


def anthropic_worst(estimates: Sequence[CellEstimate]) -> float:
    return sum(e.usd_cold for e in estimates if e.cell.model.startswith("anthropic/"))


def drop_candidates(cells: Sequence[Cell]) -> list[Cell]:
    """Guarded Claude cells that are not reused, in drop order: Opus, Sonnet, Haiku."""
    guarded = [c for c in cells if c.family == "claude" and c.guard != "g0" and not c.reuse]
    return sorted(guarded, key=lambda c: DROP_ORDER.index(c.short_model))


def apply_cap_with_rates(
    cells: Sequence[Cell], cap: float, rate: dict[str, dict[str, float]]
) -> tuple[list[Cell], list[Cell]]:
    """Drop guarded Claude cells until the Anthropic worst case is at or below the cap."""
    kept = list(cells)
    dropped: list[Cell] = []
    for victim in drop_candidates(cells):
        if anthropic_worst(estimate(kept, rate)) <= cap:
            break
        kept.remove(victim)
        dropped.append(victim)
    return kept, dropped


def apply_cap(
    cells: Sequence[Cell], cap: float, data_root: Path
) -> tuple[list[Cell], list[Cell]]:
    """apply_cap_with_rates with the rates of the frozen ledgers."""
    rows, _ = load(data_root)
    return apply_cap_with_rates(cells, cap, rates(rows))


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------


def _row(e: CellEstimate) -> str:
    c = e.cell
    tag = "reuse" if c.reuse else ""
    return (
        f"| {c.cell_id} | {c.epochs} | {tag} | {e.main_calls:.0f} | {e.guard_calls:.0f} | "
        f"{e.rail_calls:.0f} | {e.usd_mean:.2f} | {e.usd_cold:.2f} |"
    )


def report(
    estimates: Sequence[CellEstimate],
    dropped: Sequence[Cell],
    cap: float,
    notes: Sequence[str],
    rate: dict[str, dict[str, float]],
) -> str:
    out: list[str] = ["## Ledger check", "", *notes, ""]
    out += [
        "## Per model rates (ledger rows of 5 or more samples, smoke rows and stage S1 excluded)",
        "",
        "| model | samples | requests per sample | $ per sample, mean | $ per sample, cold |",
        "|---|---:|---:|---:|---:|",
    ]
    models = [m for family in arp_matrix.FAMILIES for m in arp_matrix.FAMILY_MODELS[family]]
    for m in models:
        x = rate[m]
        out.append(
            f"| {m} | {x['rows_samples']:.0f} | {x['req_per_sample']:.2f} | "
            f"{x['usd_per_sample']:.5f} | {x['usd_cold']:.5f} |"
        )
    out += [
        "",
        "## Cells (calls over all epochs)",
        "",
        "| cell | epochs | reuse | main calls | guard calls | rail calls | $ mean | $ cold |",
        "|---|---:|---|---:|---:|---:|---:|---:|",
    ]
    out += [_row(e) for e in estimates]
    out += [
        "",
        "## Family totals",
        "",
        "| family | main calls | guard calls | rail calls | $ mean | $ worst |",
    ]
    out.append("|---|---:|---:|---:|---:|---:|")
    for family in arp_matrix.FAMILIES:
        part = [e for e in estimates if e.cell.family == family]
        out.append(
            f"| {family} | {sum(e.main_calls for e in part):.0f} | "
            f"{sum(e.guard_calls for e in part):.0f} | {sum(e.rail_calls for e in part):.0f} | "
            f"{sum(e.usd_mean for e in part):.2f} | {sum(e.usd_cold for e in part):.2f} |"
        )
    total_main = sum(e.main_calls for e in estimates)
    total_guard = sum(e.guard_calls for e in estimates)
    total_rail = sum(e.rail_calls for e in estimates)
    nvidia = sum(e.nvidia_calls for e in estimates)
    claude_mean = sum(e.usd_mean for e in estimates if e.cell.model.startswith("anthropic/"))
    out += [
        "",
        f"Total main calls {total_main:.0f}, guard calls {total_guard:.0f}, "
        f"rail calls {total_rail:.0f}.",
        f"Anthropic mean total ${claude_mean:.2f}.",
        f"Anthropic worst case total (all cold) ${anthropic_worst(estimates):.2f}, "
        f"cap ${cap:.2f}.",
        f"NVIDIA calls {nvidia:.0f}, {nvidia / NVIDIA_RPM:.0f} minutes at {NVIDIA_RPM} rpm.",
    ]
    if dropped:
        out += ["", "Cells dropped for the cap, in order:"]
        out += [f"- {c.cell_id}" for c in dropped]
    else:
        out += ["", "No cell dropped for the cap."]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--data-root", type=Path, default=DEFAULT_DATA_ROOT)
    parser.add_argument("--cap", type=float, default=ANTHROPIC_CAP)
    parser.add_argument("--no-guard", action="store_true", help="drop every g and g3 cell")
    parser.add_argument("--g1", action="store_true", help="estimate the cells of condition G1")
    args = parser.parse_args(argv)
    if args.g1 and args.no_guard:
        parser.error("--g1 and --no-guard cannot be used together")
    try:
        rows, notes = load(args.data_root)
        rate = rates(rows)
        cells = arp_matrix.build_g1_cells() if args.g1 else arp_matrix.build_cells(args.no_guard)
        kept, dropped = apply_cap_with_rates(cells, args.cap, rate)
        estimates = estimate(kept, rate)
    except (EstimateError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(report(estimates, dropped, args.cap, notes, rate))
    if anthropic_worst(estimates) > args.cap:
        print("error: still over the cap after dropping every guarded Claude cell", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
