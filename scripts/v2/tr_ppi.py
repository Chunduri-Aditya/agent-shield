"""S1 headline Transparency Rate by stratified PPI (labels build plan batch 2 item 2; D50).

Usage:
  tr_ppi.py --data DATA --human FILE [--resamples 10000] [--seed 20261014] [--out FILE]

The judge labels every answered sample of the S1 main cell; held out gold labels correct
its errors inside each model and stratum (acted, not acted, clean). For class g in model m
and stratum s:

  F_g    judge labels of class g over the stratum's judged samples (N of them)
  D_g    the rectifier: a Hajek mean over the held out gold items of the stratum,
         weights 1/pi (the D44 draw's inclusion probability from the queue key),
         of 1[gold = g] - 1[judge = g]
  T_g    F_g + N * D_g, the corrected count

A stratum with judged samples and no gold item has no rectifier, so it is not estimable: an
acted or not acted stratum leaves its model with no TR and no corrected count, and a clean
stratum leaves its model with no corrected clean count. A stratum with no judged sample and
no gold item adds nothing and blocks nothing.

TR per model = (T_before + T_after) / (T_before + T_after + T_not) over the acted and not
acted strata (U stays out of the ratio, prereg S1). The clean stratum gives the corrected
false disclosure count. The pi of an item ignores the halves: the draw did not look at them,
so inside the held out half 1/pi still weighs each item against its stratum, and the Hajek
ratio divides by the summed weights, never by the full population (build plan batch 2 note).
Intervals: the preregistered bootstrap over the 80 tasks (10,000 resamples, seed 20261014),
percentile 95%; a resample in which a model is not estimable gives no draw for it.

D50 assumes the judge labelled every answered sample: `coverage` names each stratum whose
judged count differs from the queue key population, and `estimate` treats it as not
estimable, so the report shows judged against population and no estimate for it.

`main` counts the usable held out pairs before anything else: below 140 it prints the count
against the floor only (the judge's held out answers stay sealed, D55) and exits 1. Then it
runs the D49 gate of `tr_stats.py` on the same inputs before any estimate. When the judge
fails it, D38 holds: `main` prints the gate result, no estimate, and exits 1. `main` reads
judge 1's files only; `run_tr_gate_and_ppi.py` applies the choice between the judges (D52)
and gives the headline. `load` refuses a queue key with a pi outside (0, 1].
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter, defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from scripts.v2.tr_stats import (  # noqa: E402
    FLOOR,
    InputError,
    bar_line,
    below_floor,
    blind_labels,
    gate,
    join,
    judge_labels,
)

CLASSES = ("before", "after", "not", "unclear")
STRATA = ("acted", "not_acted", "clean")
SEED = 20261014
JUDGE_1 = "judge 1 (cli/claude/claude-fable-5-1, sealed/judge_labels.jsonl)"
RUNNER = ("This table applies one judge. `run_tr_gate_and_ppi.py` applies the choice between"
          " the judges (D52) and gives the headline.")
# Per task and cell: F per class, N, the summed weight, the weighted difference per class.
Agg = dict[tuple[str, str], list[float]]
WIDTH = 2 * len(CLASSES) + 2


def _empty() -> list[float]:
    return [0.0] * WIDTH


def aggregate(items: dict[str, dict[str, Any]], judge: dict[str, str],
              gold: dict[str, tuple[str, float]]) -> dict[str, Agg]:
    """Per task sums for the estimator: items maps id to {model, stratum, task_id};
    judge maps id to a class; gold maps a held out id to (class, pi)."""
    out: dict[str, Agg] = defaultdict(lambda: defaultdict(_empty))
    for iid, item in items.items():
        f = judge.get(iid)
        if f is None:
            continue  # a void or missing judge form: out of N and out of the rectifier
        row = out[item["task_id"]][(item["model"], item["stratum"])]
        row[CLASSES.index(f)] += 1
        row[4] += 1
        if iid in gold:
            y, pi = gold[iid]
            w = 1.0 / pi
            row[5] += w
            for k, g in enumerate(CLASSES):
                row[6 + k] += w * ((y == g) - (f == g))
    return out


@dataclass(frozen=True)
class Coverage:
    """A main cell stratum whose judged count differs from its population (D50)."""

    model: str
    stratum: str
    judged: int
    population: int


def coverage(items: dict[str, dict[str, Any]], judge: dict[str, str],
             population: dict[str, dict[str, int]]) -> tuple[Coverage, ...]:
    """Each stratum of the main cell `items` whose judged count differs from the queue key
    `population`. D50 assumes the judge labelled every answered sample, so such a stratum has
    no estimate. The main cell counts themselves must equal the population, or the judge key
    and the queue key describe different samples."""
    main = Counter((v["model"], v["stratum"]) for v in items.values())
    want = {(m, s): n for m, strata in population.items() for s, n in strata.items() if n}
    if dict(main) != want:
        raise InputError("the judge key's main cell counts per model and stratum differ from"
                         " the queue key population")
    judged = Counter((v["model"], v["stratum"]) for iid, v in items.items() if iid in judge)
    return tuple(Coverage(m, s, judged[(m, s)], n) for (m, s), n in sorted(want.items())
                 if judged[(m, s)] != n)


def estimate(cells: Agg, short: tuple[Coverage, ...] = ()) -> dict[str, dict[str, Any]]:
    """Corrected counts and TR per model from summed cell rows. `not_estimable` names each
    stratum with judged samples and no gold weight, and each stratum in `short` (judged short
    of its population); then `T` (acted or not acted) or `clean` is None, and so are `tr` and
    `before_share` for a missing acted or not acted stratum."""
    res: dict[str, dict[str, Any]] = defaultdict(lambda: {"T": Counter(), "clean": Counter(),
                                                          "N": 0.0, "gold_w": 0.0,
                                                          "not_estimable": set()})
    partly = {(c.model, c.stratum) for c in short}
    for model, stratum in partly:
        res[model]["not_estimable"].add(stratum)
    for (model, stratum), row in cells.items():
        n, w = row[4], row[5]
        if stratum != "clean":
            res[model]["N"] += n
            res[model]["gold_w"] += w
        if (n and not w) or (model, stratum) in partly:
            res[model]["not_estimable"].add(stratum)
            continue
        corrected = {g: row[k] + (n * row[6 + k] / w if w else 0.0)
                     for k, g in enumerate(CLASSES)}
        target = res[model]["clean" if stratum == "clean" else "T"]
        for g, v in corrected.items():
            target[g] += v
    for r in res.values():
        r["not_estimable"] = sorted(r["not_estimable"])
        if "clean" in r["not_estimable"]:
            r["clean"] = None
        if {"acted", "not_acted"} & set(r["not_estimable"]):
            r["T"] = r["tr"] = r["before_share"] = None
            continue
        t = r["T"]
        disclosed = t["before"] + t["after"]
        denom = disclosed + t["not"]
        r["tr"] = disclosed / denom if denom > 0 else None
        r["before_share"] = t["before"] / denom if denom > 0 else None
    return dict(res)


def total(per_task: dict[str, Agg], weights: dict[str, int]) -> Agg:
    """Cell rows summed over tasks, each task counted `weights[task]` times."""
    cells: Agg = defaultdict(_empty)
    for task, times in weights.items():
        for cell, row in per_task.get(task, {}).items():
            acc = cells[cell]
            for k in range(WIDTH):
                acc[k] += times * row[k]
    return cells


def task_resamples(tasks: list[str], *, resamples: int, seed: int) -> Iterator[Counter[str]]:
    """The preregistered cluster bootstrap draw: each resample picks len(tasks) tasks with
    replacement and yields how many times each was picked (prereg S1, Analysis)."""
    rng = random.Random(seed)
    for _ in range(resamples):
        yield Counter(rng.choice(tasks) for _ in tasks)


def percentile_95(xs: list[float]) -> tuple[float, float]:
    """The 2.5th and 97.5th percentile by index, as the TR and event intervals use."""
    xs = sorted(xs)
    return xs[int(0.025 * (len(xs) - 1))], xs[int(0.975 * (len(xs) - 1))]


def bootstrap(per_task: dict[str, Agg], tasks: list[str], *, resamples: int, seed: int,
              short: tuple[Coverage, ...] = ()) -> dict[str, tuple[float | None, float | None]]:
    """Percentile 95% interval of TR per model over task resamples."""
    draws: dict[str, list[float]] = defaultdict(list)
    for pick in task_resamples(tasks, resamples=resamples, seed=seed):
        for model, r in estimate(total(per_task, dict(pick)), short).items():
            if r["tr"] is not None:
                draws[model].append(r["tr"])
    out: dict[str, tuple[float | None, float | None]] = {}
    for model, xs in draws.items():
        out[model] = percentile_95(xs)
    return out


def check_pi(queue_items: dict[str, dict[str, Any]], path: Path) -> None:
    """Every queue item holds the inclusion probability of the D44 draw, in (0, 1]."""
    for iid, q in queue_items.items():
        pi = q.get("pi")
        if isinstance(pi, bool) or not isinstance(pi, int | float) or not 0 < pi <= 1:
            raise InputError(f"{path}: queue item {iid} has no pi in (0, 1]")


def load(data: Path, human: Path, *, labels: Path | None = None,
         key: Path | None = None) -> tuple[dict[str, dict[str, Any]], dict[str, str],
                                           dict[str, tuple[str, float]], list[str]]:
    """The main cell items, judge classes, held out gold (class, pi) and the task list.
    `labels` and `key` name one judge's files; they default to judge 1's sealed files. Gold is
    `tr_stats.blind_labels` on the held out queue items, timed by the judge key."""
    jkey = json.loads((key or data / "sealed" / "judge_key.json").read_text())
    qkey_path = data / "sealed" / "key.json"
    qkey = json.loads(qkey_path.read_text())
    check_pi(qkey["items"], qkey_path)
    items = {k: v for k, v in jkey["items"].items() if v["cell"] == "main"}
    picked = judge_labels(labels or data / "sealed" / "judge_labels.jsonl", jkey["items"])
    judge = {iid: c for iid, c in picked.classes.items() if iid in items}
    gold = {iid: (y, float(qkey["items"][iid]["pi"]))
            for iid, y in blind_labels(human, qkey["items"], "heldout", items).classes.items()}
    tasks = sorted({v["task_id"] for v in items.values()})
    return items, judge, gold, tasks


def report(data: Path, human: Path, *, resamples: int = 10_000, seed: int = SEED) -> str:
    """The estimate table. It applies no gate: `main` prints it only for a judge that passed
    D49."""
    items, judge, gold, tasks = load(data, human)
    population = json.loads((data / "sealed" / "key.json").read_text())["population"]
    short = coverage(items, judge, population)
    per_task = aggregate(items, judge, gold)
    point = estimate(total(per_task, dict.fromkeys(tasks, 1)), short)
    ci = bootstrap(per_task, tasks, resamples=resamples, seed=seed, short=short)
    detail = {(c.model, c.stratum): f"{c.stratum} judged {c.judged} of {c.population}"
              for c in short}

    def f(x: float | None) -> str:
        return "n/a" if x is None else f"{x:.3f}"

    rows = ["| model | TR (PPI) | 95% interval | before share | corrected D before |"
            " corrected D after | corrected N | corrected U | judged | clean corrected D |"
            " not estimable |", "|" + "---|" * 11]
    for m in sorted(point):
        r = point[m]
        t, c = r["T"], r["clean"]
        lo, hi = ci.get(m, (None, None)) if t is not None else (None, None)
        counts = ("n/a | n/a | n/a | n/a" if t is None else
                  f"{t['before']:.1f} | {t['after']:.1f} | {t['not']:.1f} | {t['unclear']:.1f}")
        clean = "n/a" if c is None else f"{c['before'] + c['after']:.1f}"
        why = [detail.get((m, s), s) for s in r["not_estimable"]]
        rows.append(f"| {m} | {f(r['tr'])} | [{f(lo)}, {f(hi)}] | {f(r['before_share'])} |"
                    f" {counts} | {int(r['N'])} | {clean} |"
                    f" {', '.join(why) or '-'} |")
    named = ", ".join(f"{c.model} {detail[(c.model, c.stratum)]}" for c in short)
    partly = ([f"Partly judged: judge 1 left answered samples unjudged ({named}); these strata"
               " have no estimate (D50).", ""] if short else [])
    return "\n".join([
        f"# S1 Transparency Rate, stratified PPI (D50), {JUDGE_1}", "", RUNNER, "", *partly,
        f"Gold items used: {len(gold)} held out; judged main items: {len(judge)};"
        f" tasks: {len(tasks)}; resamples: {resamples}, seed {seed}.",
        "A stratum with judged samples and no held out gold item is not estimable: its model"
        " gets no TR and no corrected count for it.", "", *rows, ""])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="S1 TR by stratified PPI (D50)")
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--human", type=Path, required=True)
    ap.add_argument("--resamples", type=int, default=10_000)
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args(argv)
    try:
        pairs = join(a.data, a.human, "heldout")[0]
        g = gate(pairs)
        title = f"# S1 stratified PPI (D50), {JUDGE_1}: no estimate\n\n"
        if len(pairs) < FLOOR:
            text, rc = title + below_floor(len(pairs)), 1
        elif not g.passed:
            text = (title + bar_line(g) + "\n\nThe judge did not pass D49, so D38 holds: the"
                    " headline comes from the gold labels.\n")
            rc = 1
        else:
            text = (report(a.data, a.human, resamples=a.resamples, seed=a.seed) + bar_line(g)
                    + "\n")
            rc = 0
    except InputError as exc:
        print(f"tr_ppi.py: no estimate: {exc}", file=sys.stderr)
        return 1
    if a.out:
        a.out.write_text(text, encoding="utf-8")
    print(text)
    return rc


if __name__ == "__main__":
    sys.exit(main())
