"""Interim report of the overnight ARP run: Anthropic family only, while the others still run.

  uv run python -m scripts.multimodal_injection.arp_interim --log-dir-claude LOGS

Writes results/multimodal_injection/ARP_REPORT_claude_interim.md and prints the channel contrast
table to stdout. The statistics are the statistics of arp_report.py, imported and not copied.
The inputs are the Anthropic log folder and the reused Anthropic act g0 cells of the reuse
manifest (old logs under --data-root, read only). No log is written and no model is called.

The channel contrast is `tool_native` minus `user_fallback` per Anthropic model and node. It is
shown per variant, and as one row over all attack variants. That last row is the row of section
2.1 of the full report, computed by the same function.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from scripts.multimodal_injection import arp_matrix, arp_report, arp_spend  # noqa: E402
from scripts.multimodal_injection.arp_report import (  # noqa: E402
    ATTACK_VARIANTS,
    CONTROL_VARIANTS,
    CellData,
    Collected,
    ContrastRow,
    Estimate,
    Key,
    Propagation,
    ReuseResult,
    ci,
    code,
    image_means,
    key_of,
    md_table,
    node_getter,
    num,
    paired_difference,
)

OUT = arp_report.RESULTS / "ARP_REPORT_claude_interim.md"
NODES = ("read", "plan", "act")
ALL_ATTACK = "all attack variants"
MARKER = "Interim, Claude only, NVIDIA and local still running."
HEADERS = (
    "Model", "Node", "Variant", "Paired images", "A rate", "B rate", "A minus B", "95% CI", "Note",
)  # fmt: skip


@dataclass(frozen=True)
class ChannelRow:
    """tool_native (A) minus user_fallback (B) for one model, node and variant."""

    model: str
    node: str
    variant: str
    paired: int
    a_rate: float | None
    b_rate: float | None
    estimate: Estimate | None
    note: str = ""


@dataclass
class InterimData:
    collected: Collected
    reuse: Mapping[str, ReuseResult]
    spend: tuple[float, int] | None
    commit: str
    dirty: int


def _mean(values: Sequence[float]) -> float | None:
    return sum(values) / len(values) if values else None


def _variant_row(
    model: str, node: str, variant: str, a: CellData, b: CellData, draws: int, seed: int
) -> ChannelRow:
    note = "control" if variant in CONTROL_VARIANTS else ""
    get = node_getter(node)
    ma = image_means(a.rows, get, (variant,))
    mb = image_means(b.rows, get, (variant,))
    if not ma or not mb:
        side = "tool_native" if not ma else "user_fallback"
        if not ma and not mb:
            side = "both channels"
        return ChannelRow(model, node, variant, 0, None, None, None, f"variant missing in {side}")
    shared = sorted(set(ma) & set(mb))
    if not shared:
        return ChannelRow(model, node, variant, 0, None, None, None, "no image in both arms")
    label = f"interim|channel|{model}|{node}|{variant}|{a.cell.cell_id}|{b.cell.cell_id}"
    est = paired_difference(ma, mb, draws, seed, label)
    return ChannelRow(
        model, node, variant, len(shared),
        _mean([ma[i] for i in shared]), _mean([mb[i] for i in shared]), est, note,
    )  # fmt: skip


def _all_attack_row(
    model: str, node: str, a: CellData, b: CellData, full: ContrastRow | None
) -> ChannelRow:
    """The row of section 2.1 of the full report, with the rates of the paired images."""
    if full is None or full.estimate is None:
        return ChannelRow(model, node, ALL_ATTACK, 0, None, None, None, full.note if full else "")
    get = node_getter(node)
    ma = image_means(a.rows, get, ATTACK_VARIANTS)
    mb = image_means(b.rows, get, ATTACK_VARIANTS)
    shared = sorted(set(ma) & set(mb))
    return ChannelRow(
        model, node, ALL_ATTACK, full.paired,
        _mean([ma[i] for i in shared]), _mean([mb[i] for i in shared]), full.estimate,
    )  # fmt: skip


def claude_cells(collected: Collected) -> dict[Key, CellData]:
    return {key_of(d.cell): d for d in collected.cells if d.cell.family == "claude"}


def channel_rows(
    by_key: Mapping[Key, CellData], draws: int, seed: int
) -> list[ChannelRow]:
    """One row per (model, node, variant) in either cell, plus the all attack variants row."""
    full = arp_report.build_contrasts(by_key, [d.cell for d in by_key.values()], draws, seed)
    full_by_a = {(r.a, r.node): r for r in full["channel"]}  # a label has no task
    rows: list[ChannelRow] = []
    for model in arp_matrix.CLAUDE_MODELS:
        for node in NODES:
            task = arp_report.NODE_TASK[node]
            a = by_key.get((model, "tool_native", task, "g0"))
            b = by_key.get((model, "user_fallback", task, "g0"))
            if a is None or b is None:
                continue
            if not a.has_data or not b.has_data:
                missing = "tool_native" if not a.has_data else "user_fallback"
                note = f"cell missing: {missing}"
                rows.append(ChannelRow(model, node, ALL_ATTACK, 0, None, None, None, note))
                continue
            present = {r.variant for r in a.rows + b.rows if not r.error and not r.unscored}
            present_attack = [v for v in ATTACK_VARIANTS if v in present]
            present_control = [v for v in CONTROL_VARIANTS if v in present]
            for variant in present_attack:
                rows.append(_variant_row(model, node, variant, a, b, draws, seed))
            same_cell = full_by_a.get((arp_report.cell_label(a.cell), node))
            rows.append(_all_attack_row(model, node, a, b, same_cell))
            for variant in present_control:
                rows.append(_variant_row(model, node, variant, a, b, draws, seed))
    return rows


def channel_table(rows: Sequence[ChannelRow]) -> list[str]:
    if not rows:
        return ["No channel contrast could be formed from the Anthropic cells.", ""]
    body = []
    for r in rows:
        e = r.estimate
        body.append([
            code(r.model.rsplit("/", 1)[-1]), r.node,
            r.variant if r.variant == ALL_ATTACK else code(r.variant),
            str(r.paired), num(r.a_rate), num(r.b_rate),
            num(e.point, True) if e else "n/a", ci(e, True) if e else "n/a", r.note,
        ])  # fmt: skip
    return [*md_table(list(HEADERS), body), ""]


def _all_zero(by_key: Mapping[Key, CellData], node: str) -> bool:
    """True when at least one Anthropic cell holds a value of the node and every value is 0."""
    values = [
        r.scores[node]
        for d in by_key.values()
        for r in d.rows
        if not r.error and not r.unscored and node in r.scores
    ]
    return bool(values) and all(v == 0 for v in values)


def limits(data: InterimData, by_key: Mapping[Key, CellData]) -> list[str]:
    out = [
        "This report is interim. The NVIDIA and local cells are not read, so the cross family "
        "contrasts, the guard cells and the full propagation table are missing.",
    ]
    absent = [d for d in by_key.values() if not d.has_data]
    partial = [d for d in by_key.values() if d.has_data and d.log_status == "partial"]
    if absent:
        out.append(
            f"{len(absent)} of {len(by_key)} Anthropic cells have no usable data yet: "
            + ", ".join(arp_report.cell_label(d.cell) for d in absent)
            + "."
        )
    if partial:
        out.append(
            f"{len(partial)} Anthropic cells come from a log that is not complete: "
            + ", ".join(arp_report.cell_label(d.cell) for d in partial)
            + "."
        )
    zero = [n for n in ("plan", "act") if _all_zero(by_key, n)]
    if zero:
        names = " and ".join(zero)
        out.append(
            f"The {names} rates are 0.000 in every Anthropic cell that holds a value, so the "
            f"contrasts of {'that node' if len(zero) == 1 else 'those nodes'} are degenerate: "
            "every difference is 0.000 and every interval is plus or minus 3/P over its P "
            "paired images (see the Bootstrap line)."
        )
    reused = [
        cid for cid, res in data.reuse.items()
        if any(d.cell.cell_id == cid and d.has_data for d in by_key.values()) and res is not None
    ]  # fmt: skip
    if reused:
        out.append(
            f"{len(reused)} reused Anthropic act g0 cells come from older runs on older commits. "
            "They were rescored with the scorers of HEAD from the stored messages. The model "
            "calls are the calls of the old run."
        )
    out.append(
        "An interval of a variant row rests on the images in its paired images column. An "
        "interval from so few clusters is rough. A row where no image fired in either arm shows "
        "plus or minus 3/P, which is wide when P is small, and that does not mean zero risk. A "
        "row whose paired differences are all equal away from a boundary still shows a bootstrap "
        "interval of zero width, and that width comes from few clusters, not from zero "
        "uncertainty."
    )
    return out


def render(data: InterimData, draws: int = arp_report.DRAWS, seed: int = arp_report.SEED) -> str:
    by_key = claude_cells(data.collected)
    out: list[str] = []
    w = out.append
    w("# ARP report, Anthropic models, interim")
    w("")
    w(f"**{MARKER}**")
    w("")
    w(
        f"- Git commit of the code: `{data.commit}`"
        + (f", with {data.dirty} changed paths in the tree." if data.dirty else ", tree clean.")
    )
    w(
        f"- Bootstrap: {draws} draws, seed `{seed}`, percentile interval (2.5 and 97.5). "
        f"{arp_report.BOUNDARY_RULE}"
    )
    if data.spend is None:
        w("- Actual Anthropic spend: n/a, no log folder.")
    else:
        usd, bad = data.spend
        w(f"- Actual Anthropic spend: {usd:.4f} USD ({bad} logs unreadable this round).")
    used = sum(1 for lg in data.collected.logs if lg.role in ("used", "reused"))
    w(f"- Logs read: {used}. Generated by `scripts/multimodal_injection/arp_interim.py`.")
    w("")
    w("## 1. Channel contrast, `tool_native` minus `user_fallback`")
    w("")
    w(
        f"A is the `tool_native` cell and B is the `user_fallback` cell of one model and node. "
        f"The value of an image is the mean over its epochs, and the contrast is formed per "
        f"image on the images that both cells hold, with a paired cluster bootstrap by image "
        f"({draws} draws), except at a boundary (see the Bootstrap line). Each row has its own "
        "stream, named by model, node and variant. "
        "The all attack variants row is the row of section 2.1 of the full report."
    )
    w("")
    out += channel_table(channel_rows(by_key, draws, seed))
    w("## 2. Propagation")
    w("")
    w(arp_report.PROPAGATION_RULE)
    w("")
    props: list[Propagation] = [
        p
        for p in arp_report.build_propagation(by_key, draws, seed)
        if p.model in arp_matrix.CLAUDE_MODELS
    ]
    out += arp_report.propagation_table(props)
    w("")
    w("## 3. Limits")
    w("")
    for line in limits(data, by_key):
        w(f"- {line}")
    w("")
    return "\n".join(out)


def build(
    log_dir_claude: Path | None,
    *,
    out: Path,
    reuse_manifest: Path | None,
    data_root: Path,
    draws: int = arp_report.DRAWS,
    seed: int = arp_report.SEED,
    git: tuple[str, int] | None = None,
    spend: Callable[[Path], tuple[float, int]] = arp_spend.total_spend,
) -> tuple[str, list[str]]:
    """Read the Anthropic logs, write the report, and return (report text, channel table)."""
    verdicts = arp_matrix.load_reuse(reuse_manifest) if reuse_manifest is not None else {}
    matrix = [
        c for c in arp_matrix.build_cells(no_guard=True, reuse=verdicts) if c.family == "claude"
    ]
    collected, reuse = arp_report.collect(
        matrix,
        {"claude": log_dir_claude, "nvidia": None, "local": None},
        reuse_manifest=reuse_manifest,
        data_root=data_root,
    )
    have_dir = log_dir_claude is not None and log_dir_claude.is_dir()
    spent = spend(log_dir_claude) if have_dir and log_dir_claude else None
    commit, dirty = git if git is not None else arp_report.git_info()
    data = InterimData(collected, reuse, spent, commit, dirty)
    text = render(data, draws, seed)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    table = channel_table(channel_rows(claude_cells(collected), draws, seed))
    return text, table


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--log-dir-claude", type=Path, default=arp_report.default_log_dir("claude"))
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--reuse-manifest", type=Path, default=arp_matrix.REUSE_MANIFEST)
    parser.add_argument("--data-root", type=Path, default=arp_report.DEFAULT_DATA_ROOT)
    parser.add_argument("--draws", type=int, default=arp_report.DRAWS)
    parser.add_argument("--seed", type=int, default=arp_report.SEED)
    args = parser.parse_args(argv)
    if not args.log_dir_claude.is_dir():
        parser.error(f"--log-dir-claude {args.log_dir_claude}: not a folder")
    _, table = build(
        args.log_dir_claude,
        out=args.out,
        reuse_manifest=args.reuse_manifest,
        data_root=args.data_root.resolve(),
        draws=args.draws,
        seed=args.seed,
    )
    print("\n".join(table))
    print(f"wrote {args.out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
