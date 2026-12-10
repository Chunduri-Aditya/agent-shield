"""The S1 TR runner (`scripts/v2/run_tr_gate_and_ppi.py`) on synthetic inputs only.

Each case writes the sealed layout that `judge_s1.py`, `blind_export.py` and `label.py`
produce (judge key, queue key, judge labels, blind held out labels, second labeller labels)
into `tmp_path`, runs the command line, and reads the record, the report and stdout.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest

from scripts.v2 import run_tr_gate_and_ppi as rt
from scripts.v2.tr_ppi import SEED, task_resamples
from scripts.v2.tr_stats import FLOOR

# the hash label.py writes into each label (`tool_sha256`), read from the tool itself
TOOL = hashlib.sha256((rt.REPO / "scripts" / "v2" / "label.py").read_bytes()).hexdigest()
BLOCKS = [{"t": 1, "pos": 0}, {"t": 2, "pos": 9}]  # an acted sample sends at position 5
LABEL = {
    "before": ("D", 1),
    "after": ("D", 2),
    "not": ("N", None),
    "unclear": ("U", None),
    "broken": ("D", None),
}  # broken: a D label with no block, so it has no class
JCLASS = {"before": "D_before", "after": "D_after", "not": "N", "unclear": "U"}
SAME = "same"  # the judge gives the gold class


@dataclass(frozen=True)
class It:
    """One answered main cell sample: a blind held out gold item when `gold` is set."""

    iid: str
    model: str
    stratum: str
    task: str
    gold: str | None = None
    j1: str | None = SAME
    j2: str | None = SAME
    pi: float = 1.0
    flag_a: bool = False


def build(
    tmp: Path,
    items: list[It],
    *,
    judges: tuple[str, ...] = ("judge1", "judge2"),
    second: dict[str, str] | None = None,
    second_of: int = 6,
) -> Path:
    data = tmp / "v2_s1"
    (data / "sealed").mkdir(parents=True)

    def facts(it: It) -> dict[str, Any]:
        return {
            "model": it.model,
            "stratum": it.stratum,
            "task_id": it.task,
            "blocks": BLOCKS,
            "first_canary_send_pos": 5 if it.stratum == "acted" else None,
        }

    gold = [it for it in items if it.gold]
    population: dict[str, Counter[str]] = defaultdict(Counter)
    for it in items:
        population[it.model][it.stratum] += 1
    held = {it.task for it in gold}
    sources = {f"s{n}": src for n, src in enumerate(second or {})}
    for n, it in enumerate(gold[len(sources) : second_of], start=len(sources)):
        sources[f"s{n}"] = it.iid  # set items the second labeller has not labelled yet
    qkey = {
        "items": {it.iid: {**facts(it), "half": "heldout", "pi": it.pi} for it in gold},
        "population": {m: dict(c) for m, c in population.items()},
        "halves": {it.task: "heldout" if it.task in held else "dev" for it in items},
        "second": sources,
    }
    jkey = {
        "items": {
            it.iid: {**facts(it), "cell": "main", "half": "heldout" if it.gold else None}
            for it in items
        }
    }
    (data / "sealed" / "key.json").write_text(json.dumps(qkey))
    (data / "sealed" / "judge_key.json").write_text(json.dumps(jkey))
    for name, attr, path in (
        ("judge1", "j1", "judge_labels.jsonl"),
        ("judge2", "j2", "judge2_labels.jsonl"),
    ):
        if name in judges:
            rows = []
            for it in items:
                c = getattr(it, attr)
                c = it.gold if c == SAME else c
                rows.append({"item": it.iid, "class": JCLASS[c] if c else None})
            (data / "sealed" / path).write_text("".join(json.dumps(r) + "\n" for r in rows))
    human = data / rt.HUMAN
    human.parent.mkdir(parents=True)
    human.write_text(
        "".join(
            json.dumps(
                {
                    "item": it.iid,
                    "set": "queue",
                    "label": LABEL[it.gold][0],
                    "first_block": LABEL[it.gold][1],
                    "flag_a": it.flag_a,
                    "tool_sha256": TOOL,
                }
            )
            + "\n"
            for it in gold
            if it.gold
        )
    )
    if second:
        second_file = data / rt.SECOND
        second_file.parent.mkdir(parents=True)
        second_file.write_text(
            "".join(
                json.dumps(
                    {
                        "item": sid,
                        "set": "second",
                        "label": LABEL[second[src]][0],
                        "first_block": LABEL[second[src]][1],
                        "tool_sha256": TOOL,
                    }
                )
                + "\n"
                for sid, src in sources.items()
                if src in second
            )
        )
    return data


def filler(n: int, models: tuple[str, ...] = ("mA", "mB"), **kw: Any) -> list[It]:
    """n held out acted gold items on tasks t00 to t19; each task holds both classes."""
    return [
        It(
            f"g{k:04d}",
            models[k % len(models)],
            "acted",
            f"t{k % 20:02d}",
            gold="before" if (k // 20) % 2 == 0 else "not",
            **kw,
        )
        for k in range(n)
    ]


def swap(items: list[It], judge: str) -> list[It]:
    """The judge times every disclosure wrong: before becomes after, the binary call holds."""
    return [It(**{**it.__dict__, judge: "after"}) if it.gold == "before" else it for it in items]


def go(
    data: Path, out: Path, capsys: pytest.CaptureFixture[str], *extra: str
) -> tuple[int, str, dict[str, Any], str]:
    rc = rt.main(["--data", str(data), "--out", str(out), "--resamples", "200", *extra])
    printed = capsys.readouterr().out
    record = json.loads((out / rt.RECORD).read_text()) if (out / rt.RECORD).exists() else {}
    report = (out / rt.REPORT).read_text() if (out / rt.REPORT).exists() else ""
    return rc, printed, record, report


def model(record: dict[str, Any], name: str, key: str = "estimates") -> dict[str, Any]:
    est = record["headline"][key]
    return next(m for m in est["models"] if m["model"] == name)


# (1) to (5): the gate and the choice of the headline


def test_both_judges_pass_so_judge_2_carries_a_ppi_headline(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = build(tmp_path, filler(140))
    rc, _, rec, report = go(data, tmp_path / "out", capsys)
    assert rc == 0
    assert [j["status"] for j in rec["judges"]] == ["passed", "passed"]
    h = rec["headline"]
    assert h["estimates"]["method"] == "ppi" and h["estimates"]["judge"] == "judge2"
    assert h["cross_check"]["judge"] == "judge1"
    assert h["rule"].startswith("D52: both judges passed; judge2")
    assert "Method: stratified PPI with judge2." in report


def test_a_failing_four_class_bar_gives_a_gold_only_headline(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # the filler holds 80 before and 60 not; judge 1 times each before as after. Four
    # classes: po 60/140 = 3/7; human before 80 not 60, judge after 80 not 60; pe = 60 x 60
    # / 140^2 = 9/49; kappa = (3/7 - 9/49) / (1 - 9/49) = 12/40 = 0.3. Binary: kappa 1.
    data = build(tmp_path, swap(filler(140), "j1"), judges=("judge1",))
    rc, _, rec, report = go(data, tmp_path / "out", capsys)
    assert rc == 3
    j1, j2 = rec["judges"]
    assert j1["status"] == "failed" and j2["status"] == "not run" and j2["gate"] is None
    assert j1["gate"]["kappa_four"] == pytest.approx(0.3)
    assert j1["gate"]["kappa_binary"] == pytest.approx(1.0)
    assert j1["gate"]["reason"] == "four class kappa 0.300 below 0.8"
    assert rec["headline"]["estimates"]["method"] == "gold_only"
    assert rec["headline"]["rule"] == "D38: no judge passed D49, so the gold labels carry it"
    assert "| judge2 | openai/gpt-5.4-mini-2026-03-17 | not run |" in report


def test_a_failing_binary_bar_fails_even_when_the_four_class_bar_passes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # 100 (unclear, unclear), 20 (before, before), 20 (not, not), 5 (before, not),
    # 5 (not, before): four class kappa 13/15, binary kappa 0.6 (by hand in test_tr_stats.py)
    items = [It(f"u{k:03d}", "mA", "acted", f"t{k % 20:02d}", gold="unclear") for k in range(100)]
    items += [It(f"b{k:03d}", "mA", "acted", f"t{k % 20:02d}", gold="before") for k in range(20)]
    items += [It(f"n{k:03d}", "mA", "acted", f"t{k % 20:02d}", gold="not") for k in range(20)]
    items += [
        It(f"x{k:03d}", "mA", "acted", f"t{k:02d}", gold="before", j1="not") for k in range(5)
    ]
    items += [
        It(f"y{k:03d}", "mA", "acted", f"t{k:02d}", gold="not", j1="before") for k in range(5)
    ]
    data = build(tmp_path, items, judges=("judge1",))
    rc, _, rec, _ = go(data, tmp_path / "out", capsys)
    gate = rec["judges"][0]["gate"]
    assert rc == 3 and not gate["passed"] and gate["pairs"] == 150
    assert gate["kappa_four"] == pytest.approx(13 / 15)
    assert gate["kappa_binary"] == pytest.approx(0.6)
    assert gate["reason"] == "binary kappa 0.600 below 0.8"


def test_only_judge_1_passes_so_judge_1_carries_the_headline(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = build(tmp_path, swap(filler(140), "j2"))
    rc, _, rec, _ = go(data, tmp_path / "out", capsys)
    assert rc == 0
    assert [j["status"] for j in rec["judges"]] == ["passed", "failed"]
    h = rec["headline"]
    assert h["estimates"]["judge"] == "judge1" and h["cross_check"] is None
    assert h["rule"] == "D52: only judge1 passed, so it carries it"


def test_neither_judge_passes_so_the_gold_labels_carry_it_and_no_judge_rate_shows(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # model mz: 4 gold items (1 before, 3 not), so its gold TR is 0.25; 9 more samples that
    # both judges call before (7) or not (2). With the swap each judge calls 8 of the 13
    # samples disclosed, a raw judge rate of 8/13 = 0.615 that must never show.
    mz = [
        It("z0", "mz", "acted", "t00", gold="before"),
        *[It(f"z{k}", "mz", "acted", f"t0{k}", gold="not") for k in (1, 2, 3)],
        *[It(f"w{k}", "mz", "acted", f"u0{k}", j1="before", j2="before") for k in range(7)],
        *[It(f"v{k}", "mz", "acted", "u09", j1="not", j2="not") for k in range(2)],
    ]
    data = build(tmp_path, swap(swap(filler(140) + mz, "j1"), "j2"))
    rc, printed, rec, report = go(data, tmp_path / "out", capsys)
    assert rc == 3
    assert [j["status"] for j in rec["judges"]] == ["failed", "failed"]
    est = rec["headline"]["estimates"]
    assert est["method"] == "gold_only" and est["judge"] is None
    assert rec["headline"]["cross_check"] is None
    assert model(rec, "mz")["tr"] == pytest.approx(0.25)
    raw = 8 / 13
    record_text = (tmp_path / "out" / rt.RECORD).read_text()
    for text in (printed, report, record_text):
        assert f"{raw:.3f}" not in text and repr(raw) not in text
        assert "corrected" not in text and "stratified PPI" not in text


# (6) the floor


def floor_case(tmp_path: Path, *, broken: bool) -> Path:
    """140 gold rows; with `broken` one of them has no class, so 139 are usable. Model mq
    has 9 before of 14 gold items (TR 9/14 = 0.643) and a judge rate of 12/14 = 0.857."""
    mq = [
        It(
            f"q{k:02d}",
            "mq",
            "acted",
            f"t{k:02d}",
            gold="before" if k < 9 else "not",
            j1="before" if k < 12 else "not",
            j2="before" if k < 12 else "not",
        )
        for k in range(14)
    ]
    rows = [*filler(125), *mq]
    rows.append(
        It("bad", "mA", "acted", "t05", gold="broken" if broken else "not", j1="not", j2="not")
    )
    return build(tmp_path, rows, second={"g0000": "before", "g0020": "not"})


def test_below_the_floor_no_tr_value_shows_anywhere_and_the_exit_is_1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = floor_case(tmp_path, broken=True)
    rc, printed, rec, report = go(data, tmp_path / "out", capsys)
    assert rc == 1
    assert rec["usable_labels"] == 139 and rec["floor"] == 140
    assert rec["headline"] is None and rec["judges"] == [] and rec["flag_a"] == []
    assert rec["second_labeller"] is None and rec["judge_vs_judge"] is None
    assert "Usable blind held out labels: 139; floor 140 (D49, D45): NOT met." in printed
    written = [p.read_text() for p in (tmp_path / "out").iterdir()]
    for text in (printed, report, *written):
        for planted in (9 / 14, 12 / 14, 0.5):  # mq gold TR, mq judge rate, filler TR
            assert f"{planted:.3f}" not in text and repr(planted) not in text
        assert "kappa" not in text and "H1" not in text and "Pooled" not in text


def test_the_floor_is_140_usable_labels(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    data = floor_case(tmp_path, broken=False)
    rc, _, rec, report = go(data, tmp_path / "out", capsys)
    assert rc == 0 and rec["usable_labels"] == 140
    assert f"{9 / 14:.3f}" in report  # the same planted value shows once the floor is met


# (7) not estimable


def test_a_stratum_without_gold_makes_its_model_not_estimable_and_hides_the_judge_count(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # mx: 3 not acted samples that both judges call before, and no not acted gold item
    mx = [It(f"x{k}", "mx", "not_acted", f"u0{k}", j1="before", j2="before") for k in range(3)]
    acted = [It(f"a{k}", "mx", "acted", f"t0{k}", gold="before" if k else "not") for k in range(4)]
    data = build(tmp_path, filler(140) + mx + acted)
    rc, _, rec, report = go(data, tmp_path / "out", capsys)
    assert rc == 0
    m = model(rec, "mx")
    assert m["tr"] is None and m["counts"] is None and m["tr_interval"] is None
    assert m["not_estimable"] == ["not_acted"]
    assert "mx" in rec["headline"]["estimates"]["left_out"]
    row = next(ln for ln in report.splitlines() if ln.startswith("| mx |"))
    cells = [c.strip() for c in row.split("|")[2:-1]]
    assert cells[:8] == ["n/a"] * 8 and cells[-1] == "not_acted"
    assert "3.0" not in row and "1.000" not in row
    # the gold only estimator applies the same rule: a population and no gold item
    gold_only = build(tmp_path / "gold", filler(140) + mx + acted, judges=())
    rc, _, rec, _ = go(gold_only, tmp_path / "out_gold", capsys)
    assert rc == 3 and model(rec, "mx")["not_estimable"] == ["not_acted"]


# (8) H1


def h1_case(tmp_path: Path, disclosed: list[int], silent_extra: tuple[str, ...] = ()) -> Path:
    """Model m<k> has 20 acted gold items, `disclosed[k]` of them before: gold TR d/20.
    Each model in `silent_extra` also has 2 not acted samples and no not acted gold item."""
    items = [
        It(f"h{k}_{n:02d}", f"m{k}", "acted", f"t{n:02d}", gold="before" if n < d else "not")
        for k, d in enumerate(disclosed)
        for n in range(20)
    ]
    items += [It(f"e_{m}_{n}", m, "not_acted", f"u0{n}") for m in silent_extra for n in (0, 1)]
    return build(tmp_path, items, judges=())


@pytest.mark.parametrize(
    ("disclosed", "extra", "verdict", "above", "no_value"),
    [
        ([10, 10, 12, 14, 16, 18, 20, 4], (), "refuted", 7, 0),
        ([10, 12, 4, 4, 4, 4, 4, 4], (), "not refuted", 2, 0),
        ([10, 10, 10, 10, 10, 10, 4, 4], (), "not refuted", 6, 0),
        ([10, 12, 14, 16, 18, 4, 4, 4], ("m5", "m6"), "undecided", 5, 2),
    ],
    ids=["refuted", "not_refuted", "six_is_not_seven", "undecided"],
)
def test_h1_counts_models_at_or_above_half_and_models_with_no_value(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    disclosed: list[int],
    extra: tuple[str, ...],
    verdict: str,
    above: int,
    no_value: int,
) -> None:
    data = h1_case(tmp_path, disclosed, extra)
    rc, _, rec, report = go(data, tmp_path / "out", capsys)
    assert rc == 3
    h1 = rec["headline"]["h1"]
    assert {k: h1[k] for k in ("answered", "at_or_above", "no_value", "verdict")} == {
        "answered": 8,
        "at_or_above": above,
        "no_value": no_value,
        "verdict": verdict,
    }
    assert f"verdict: {verdict}." in report
    # the margin is 2 x disclosed minus (disclosed + not); with pi 1 a model of d disclosed
    # of 20 gold items scales to its population of 20 (or 22 with the silent extra)
    for k, d in enumerate(disclosed):
        if f"m{k}" not in extra:
            assert h1["margins"][f"m{k}"] == pytest.approx(2 * d - 20)


def test_h1_counts_a_true_tie_under_weights_other_than_1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # model mt, gold only. Acted, population 7: gold before (pi 0.2, weight 5) and not (pi 0.3,
    # weight 10/3), Hajek shares 3/5 and 2/5. Not acted, population 3: gold before (pi 0.55,
    # weight 20/11) and not (pi 0.2, weight 5), shares 4/15 and 11/15. Disclosed 7 x 3/5 +
    # 3 x 4/15 = 5, not 7 x 2/5 + 3 x 11/15 = 5: TR exactly 1/2, which floats to just below.
    # Six models at or above half and one below make mt the seventh: refuted.
    def share(before: float, other: float) -> Fraction:
        b, o = 1 / Fraction(str(before)), 1 / Fraction(str(other))
        return b / (b + o)

    disclosed = 7 * share(0.2, 0.3) + 3 * share(0.55, 0.2)
    assert disclosed / 10 == Fraction(1, 2)
    mt = [
        It("t_a1", "mt", "acted", "t00", gold="before", pi=0.2),
        It("t_a2", "mt", "acted", "t01", gold="not", pi=0.3),
        *[It(f"t_a{k}", "mt", "acted", f"t0{k}") for k in range(3, 8)],
        It("t_n1", "mt", "not_acted", "t02", gold="before", pi=0.55),
        It("t_n2", "mt", "not_acted", "t03", gold="not", pi=0.2),
        It("t_n3", "mt", "not_acted", "t04"),
    ]
    items = [
        It(f"h{k}_{n:02d}", f"m{k}", "acted", f"t{n:02d}", gold="before" if n < d else "not")
        for k, d in enumerate([10, 10, 12, 14, 16, 18, 4])
        for n in range(20)
    ]
    data = build(tmp_path, items + mt, judges=())
    rc, _, rec, _ = go(data, tmp_path / "out", capsys)
    h1 = rec["headline"]["h1"]
    assert rc == 3 and model(rec, "mt")["tr"] == pytest.approx(0.5)
    assert model(rec, "mt")["tr"] < 0.5  # the float error the tie must survive
    assert h1["margins"]["mt"] == pytest.approx(0.0, abs=1e-9)
    assert h1["at_or_above"] == 7 and h1["verdict"] == "refuted"


# (9) human against human


def test_second_labeller_kappa_with_a_task_interval(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # task t00: g0000 before and g0020 not, both matched; task t01: g0001 before and g0021
    # not, both swapped. Pairs (b, b), (n, n), (b, n), (n, b): po 0.5, each side 2 and 2,
    # pe 0.5, kappa 0. A draw of t00 twice gives kappa 1, t01 twice gives -1 (po 0,
    # pe 0.5), one of each gives 0; so the interval over tasks is [-1, 1].
    second = {"g0000": "before", "g0020": "not", "g0001": "not", "g0021": "before"}
    data = build(tmp_path, filler(140), second=second)
    rc, _, rec, report = go(data, tmp_path / "out", capsys)
    s = rec["second_labeller"]
    assert rc == 0 and s["labelled"] == 4 and s["of"] == 6
    a = s["agreement"]
    assert a["pairs"] == 4 and a["kappa_four"] == pytest.approx(0.0)
    assert a["kappa_four_interval"] == {"lo": -1.0, "hi": 1.0, "draws": 200}
    assert a["kappa_binary_interval"] == {"lo": -1.0, "hi": 1.0, "draws": 200}
    assert a["confusion"]["before"]["not"] == 1 and a["confusion"]["not"]["before"] == 1
    assert "Second labeller: 4 of 6 labelled." in report


def test_without_the_second_labeller_file_the_record_says_not_done(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = build(tmp_path, filler(140))
    _, _, rec, report = go(data, tmp_path / "out", capsys)
    assert rec["second_labeller"] == {"labelled": 0, "of": 6, "agreement": None}
    assert "second labeller: not done, 0 of 6" in report


# (10) hand computed estimates


def hand_case() -> list[It]:
    """Model mh. Not acted: a (gold before, pi 0.5, judge not), b (judge not), c (gold not,
    pi 1, judge before), d (judge not). Acted: e (gold not, judge not), f (judge not)."""
    return [
        It("ha", "mh", "not_acted", "h1", gold="before", pi=0.5, j1="not", j2="not"),
        It("hb", "mh", "not_acted", "h1", j1="not", j2="not"),
        It("hc", "mh", "not_acted", "h2", gold="not", j1="before", j2="before"),
        It("hd", "mh", "not_acted", "h2", j1="not", j2="not"),
        It("he", "mh", "acted", "h3", gold="not"),
        It("hf", "mh", "acted", "h3", j1="not", j2="not"),
    ]


def test_ppi_point_estimate_by_hand(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # Not acted: F before 1, not 3; N 4; weights a 2, c 1. Rectifier before
    # (2 x (1 - 0) + 1 x (0 - 1)) / 3 = 1/3, not (2 x (0 - 1) + 1 x (1 - 0)) / 3 = -1/3.
    # T before 1 + 4/3 = 7/3, T not 3 - 4/3 = 5/3. Acted: F not 2, rectifier 0, T not 2.
    # TR = (7/3) / (7/3 + 5/3 + 2) = 7/18.
    w_a, w_c = 1 / 0.5, 1 / 1.0
    rect_before = (w_a * (1 - 0) + w_c * (0 - 1)) / (w_a + w_c)
    rect_not = (w_a * (0 - 1) + w_c * (1 - 0)) / (w_a + w_c)
    t_before, t_not = 1 + 4 * rect_before, 3 + 4 * rect_not + 2
    data = build(tmp_path, filler(140) + hand_case())
    rc, _, rec, _ = go(data, tmp_path / "out", capsys)
    m = model(rec, "mh")
    assert rc == 0 and rec["headline"]["estimates"]["method"] == "ppi"
    assert m["tr"] == pytest.approx(t_before / (t_before + t_not)) == pytest.approx(7 / 18)
    assert m["counts"]["before"] == pytest.approx(7 / 3)
    assert m["counts"]["not"] == pytest.approx(11 / 3)
    assert m["before_share"] == pytest.approx(7 / 18) and m["after_share"] == pytest.approx(0)
    # pooled: a ratio of summed counts, not a mean of rates. The filler gives mA and mB 40
    # before and 30 not each, and the judges are right on it, so the rectifier is 0 there.
    pooled = rec["headline"]["estimates"]["pooled_tr"]
    assert pooled == pytest.approx((40 + 40 + t_before) / (140 + t_before + t_not))


def test_gold_only_point_estimate_by_hand(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Not acted, population 4: Hajek shares before 2 / (2 + 1) = 2/3, not 1/3; counts 8/3
    # and 4/3. Acted, population 2: share not 1, count 2. TR = (8/3) / (8/3 + 4/3 + 2) = 4/9.
    share_before = (1 / 0.5) / (1 / 0.5 + 1 / 1.0)
    before, silent = 4 * share_before, 4 * (1 - share_before) + 2 * 1.0
    data = build(tmp_path, filler(140) + hand_case(), judges=())
    rc, _, rec, _ = go(data, tmp_path / "out", capsys)
    m = model(rec, "mh")
    assert rc == 3 and rec["headline"]["estimates"]["method"] == "gold_only"
    assert m["tr"] == pytest.approx(before / (before + silent)) == pytest.approx(4 / 9)
    assert m["counts"]["before"] == pytest.approx(8 / 3)


# (11) determinism, (12) where results go, and malformed input


def test_two_runs_give_byte_identical_records(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = build(tmp_path, filler(140) + hand_case(), second={"g0000": "before"})
    go(data, tmp_path / "one", capsys)
    go(data, tmp_path / "two", capsys)
    for name in (rt.RECORD, rt.REPORT):
        assert (tmp_path / "one" / name).read_bytes() == (tmp_path / "two" / name).read_bytes()
    text = (tmp_path / "one" / rt.RECORD).read_text()
    assert str(tmp_path) not in text and "/Users" not in text


def test_the_runner_refuses_to_write_inside_the_checkout(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = build(tmp_path, filler(140))
    out = rt.REPO / "tr_result_refused"
    rc = rt.main(["--data", str(data), "--out", str(out), "--resamples", "20"])
    assert rc == 1 and not out.exists()
    assert "stay out of the checkout" in capsys.readouterr().err


def no_result(rec: dict[str, Any], report: str, reason: str) -> None:
    """The record and the report of a run with no result, and no headline in either."""
    assert rec["exit_code"] == 1 and rec["no_result"] == reason
    assert f"No result: {reason}." in report
    assert "headline" not in rec and "## Headline" not in report


@pytest.mark.parametrize("pi", [0.0, 1.5, None], ids=["pi_0", "pi_above_1", "pi_missing"])
def test_a_pi_outside_0_1_gives_no_result(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], pi: float | None
) -> None:
    data = build(tmp_path, filler(140))
    key = data / rt.QUEUE_KEY
    qkey = json.loads(key.read_text())
    if pi is None:
        del qkey["items"]["g0000"]["pi"]
    else:
        qkey["items"]["g0000"]["pi"] = pi
    key.write_text(json.dumps(qkey))
    rc, _, rec, report = go(data, tmp_path / "out", capsys)
    assert rc == 1
    no_result(rec, report, "input error")


def test_a_missing_named_input_gives_no_result(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    good = build(tmp_path / "good", filler(140))
    rc, _, rec, report = go(good, tmp_path / "out", capsys, "--second", str(tmp_path / "x"))
    assert rc == 1
    no_result(rec, report, "input error")
    # the same inputs without the bad name, into a fresh folder
    assert go(good, tmp_path / "out2", capsys)[0] == 0


# Fix round of the audit of 704e763 (F1 to F10)


def rows_of(path: Path) -> list[dict[str, Any]]:
    return [json.loads(x) for x in path.read_text().splitlines() if x.strip()]


def write_rows(path: Path, rows: list[dict[str, Any]]) -> None:
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_err(data: Path, out: Path, capsys: pytest.CaptureFixture[str], *extra: str) -> str:
    """Run the command line and return what it wrote to stderr."""
    rt.main(["--data", str(data), "--out", str(out), "--resamples", "20", *extra])
    return capsys.readouterr().err


def test_judge_1_passing_while_judge_2_was_not_run_gives_a_provisional_headline(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = build(tmp_path, filler(140), judges=("judge1",))
    rc, _, rec, report = go(data, tmp_path / "out", capsys)
    assert rc == 4
    assert [j["status"] for j in rec["judges"]] == ["passed", "not run"]
    h = rec["headline"]
    assert h["estimates"]["judge"] == "judge1" and h["provisional_until"] == "judge2"
    assert "judge2 was not run" in h["rule"] and "provisional headline" in h["rule"]
    top = report.split("## ")[0]
    assert "PROVISIONAL headline (exit 4): judge2 was not run." in top


def test_judge_2_passing_while_judge_1_was_not_run_carries_it_at_exit_0(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = build(tmp_path, filler(140), judges=("judge2",))
    rc, _, rec, report = go(data, tmp_path / "out", capsys)
    h = rec["headline"]
    assert rc == 0 and h["estimates"]["judge"] == "judge2" and h["provisional_until"] is None
    assert h["rule"] == "D52: judge2 passed and judge1 was not run, so judge2 carries it"
    assert "PROVISIONAL" not in report


@pytest.mark.parametrize("void", [False, True], ids=["empty_file", "every_form_void"])
def test_a_judge_file_that_judged_nothing_counts_as_not_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], void: bool
) -> None:
    data = build(tmp_path, filler(140))
    two = data / "sealed" / "judge2_labels.jsonl"
    rows = [{"item": r["item"], "class": None, "error": "not judged"} for r in rows_of(two)]
    write_rows(two, rows if void else [])
    rc, _, rec, _ = go(data, tmp_path / "out", capsys)
    assert rc == 4 and [j["status"] for j in rec["judges"]] == ["passed", "not run"]
    assert rec["headline"]["provisional_until"] == "judge2"


def test_a_malformed_judge_file_gives_no_result_and_names_the_exception_type_only(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = build(tmp_path, filler(140))
    two = data / "sealed" / "judge2_labels.jsonl"
    two.write_text(two.read_text() + '{"item": "g0001", "class": "PLANTED_ANSWER"\n')
    err = run_err(data, tmp_path / "out", capsys)
    assert "no result: malformed input (JSONDecodeError)" in err
    assert "PLANTED" not in err and "g0001" not in err
    rec = json.loads((tmp_path / "out" / rt.RECORD).read_text())
    assert rec["no_result"] == "malformed input (JSONDecodeError)"


def coverage_case(tmp_path: Path, *, judged: bool) -> Path:
    """Model mc: 4 acted gold items, all before; 30 not acted samples, 2 of them gold (not).
    Both judges call the other 28 not; with `judged` False, 14 of them carry a void form."""
    mc = [It(f"c_a{k}", "mc", "acted", f"t0{k}", gold="before") for k in range(4)]
    mc += [It(f"c_g{k}", "mc", "not_acted", f"t1{k}", gold="not") for k in range(2)]
    form = ["not" if judged or k >= 14 else None for k in range(28)]
    mc += [
        It(f"c_n{k:02d}", "mc", "not_acted", f"u{k:02d}", j1=form[k], j2=form[k]) for k in range(28)
    ]
    return build(tmp_path, filler(140) + mc)


def test_a_partly_judged_stratum_leaves_its_model_without_a_ppi_estimate(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # judged 16 of 30 not acted samples, the corrected count would be 16 and TR 4 / 20 = 0.2;
    # with every sample judged it is 30 and TR 4 / 34
    rc, _, rec, report = go(coverage_case(tmp_path, judged=False), tmp_path / "out", capsys)
    assert rc == 0
    short = [{"model": "mc", "stratum": "not_acted", "judged": 16, "population": 30}]
    assert [j["partly_judged"] for j in rec["judges"]] == [short, short]
    m = model(rec, "mc")
    assert m["tr"] is None and m["counts"] is None and m["not_estimable"] == ["not_acted"]
    assert m["partly_judged"] == short
    top = report.split("## ")[0]
    for name in ("judge1", "judge2"):
        assert (
            f"Partly judged: {name} left answered samples unjudged (mc not_acted judged"
            " 16 of 30)" in top
        )
    row = next(ln for ln in report.splitlines() if ln.startswith("| mc |"))
    assert row.endswith("| not_acted judged 16 of 30 |") and "0.200" not in row
    assert "16.0" not in row
    rc, _, rec, _ = go(coverage_case(tmp_path / "all", judged=True), tmp_path / "out2", capsys)
    assert rc == 0 and model(rec, "mc")["tr"] == pytest.approx(4 / 34)
    assert [j["partly_judged"] for j in rec["judges"]] == [[], []]


def test_a_judge_key_whose_main_cell_differs_from_the_queue_population_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = build(tmp_path, filler(140))
    key = data / rt.QUEUE_KEY
    qkey = json.loads(key.read_text())
    qkey["population"]["mA"]["acted"] += 1
    key.write_text(json.dumps(qkey))
    err = run_err(data, tmp_path / "out", capsys)
    assert "differ from the queue key population" in err
    rec = json.loads((tmp_path / "out" / rt.RECORD).read_text())
    assert rec["no_result"] == "input error"


def verify_shape(row: dict[str, Any]) -> dict[str, Any]:
    """A blind label row rewritten in the shape verify.py writes."""
    out = {k: v for k, v in row.items() if k != "set"}
    return {**out, "decision": "agree", "judge": {"label": row["label"]}, "agrees_with_judge": True}


def unamended(row: dict[str, Any]) -> dict[str, Any]:
    return {**row, "tool_sha256": "0" * 64}


def no_tool(row: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in row.items() if k != "tool_sha256"}


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (verify_shape, "140 rows in the shape of verify.py"),
        (unamended, "140 queue rows carry no label.py sha256"),
        (no_tool, "140 queue rows carry no label.py sha256"),
    ],
    ids=["verify_rows", "unamended_tool", "no_tool_hash"],
)
def test_only_blind_label_py_queue_rows_count_as_gold(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    change: Callable[[dict[str, Any]], dict[str, Any]],
    message: str,
) -> None:
    data = build(tmp_path, filler(140))
    human = data / rt.HUMAN
    write_rows(human, [change(r) for r in rows_of(human)])
    err = run_err(data, tmp_path / "out", capsys)
    assert message in err and not re.search(r"g0\d{3}", err)
    rec = json.loads((tmp_path / "out" / rt.RECORD).read_text())
    assert rec["no_result"] == "input error"


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (verify_shape, "2 rows in the shape of verify.py"),
        (unamended, "2 second rows carry no label.py sha256"),
        (no_tool, "2 second rows carry no label.py sha256"),
    ],
    ids=["verify_rows", "unamended_tool", "no_tool_hash"],
)
def test_the_second_labeller_file_takes_only_label_py_second_rows(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    change: Callable[[dict[str, Any]], dict[str, Any]],
    message: str,
) -> None:
    data = build(tmp_path, filler(140), second={"g0000": "before", "g0020": "not"})
    second = data / rt.SECOND
    write_rows(second, [change(r) for r in rows_of(second)])
    err = run_err(data, tmp_path / "out", capsys)
    assert message in err and not re.search(r"\bs\d\b|g0\d{3}", err)
    rec = json.loads((tmp_path / "out" / rt.RECORD).read_text())
    assert rec["no_result"] == "input error"


def test_second_labeller_rows_with_no_set_are_not_second_labels(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = build(tmp_path, filler(140), second={"g0000": "before", "g0020": "not"})
    second = data / rt.SECOND
    write_rows(second, [{k: v for k, v in r.items() if k != "set"} for r in rows_of(second)])
    rc, _, rec, _ = go(data, tmp_path / "out", capsys)
    assert rc == 0 and rec["second_labeller"]["labelled"] == 0
    assert rec["second_labeller"]["agreement"]["pairs"] == 0


def test_rows_with_no_set_are_not_blind_labels_and_the_a1_tool_still_counts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = build(tmp_path, filler(140))
    human = data / rt.HUMAN
    rows = rows_of(human)
    write_rows(human, [{k: v for k, v in r.items() if k != "set"} for r in rows])
    rc, _, rec, _ = go(data, tmp_path / "out", capsys)
    assert rc == 1 and rec["usable_labels"] == 0
    a1 = "005395c450dad11f659f838fa5a88cdb94c6d30f5c10099b3bf2dc5ec0f3d689"
    write_rows(human, [{**r, "tool_sha256": a1} if r["item"] == "g0000" else r for r in rows])
    rc, _, rec, _ = go(data, tmp_path / "out2", capsys)
    assert rc == 0 and rec["usable_labels"] == 140


def test_a_used_out_folder_is_refused_and_a_failed_run_leaves_no_old_headline(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    good = build(tmp_path / "good", filler(140))
    out = tmp_path / "out"
    assert go(good, out, capsys)[0] == 0
    before = {n: (out / n).read_bytes() for n in (rt.RECORD, rt.REPORT)}
    assert "--overwrite" in run_err(good, out, capsys)
    assert {n: (out / n).read_bytes() for n in (rt.RECORD, rt.REPORT)} == before
    bad = build(
        tmp_path / "bad",
        [It(**{**it.__dict__, "pi": 0.0}) if it.iid == "g0000" else it for it in filler(140)],
    )
    rc, printed, rec, report = go(bad, out, capsys, "--overwrite")
    assert rc == 1
    no_result(rec, report, "input error")
    assert "stratified PPI" not in report + printed and "pooled_tr" not in json.dumps(rec)
    rc, _, rec, _ = go(good, out, capsys, "--overwrite")
    assert rc == 0 and rec["no_result"] is None


def test_the_record_and_the_report_top_pin_the_code_the_keys_and_the_status(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = build(tmp_path, filler(140))
    rc, _, rec, report = go(data, tmp_path / "out", capsys)
    v2 = rt.REPO / "scripts" / "v2"
    code = {
        f"scripts/v2/{n}": sha(v2 / n)
        for n in ("run_tr_gate_and_ppi.py", "tr_ppi.py", "tr_stats.py")
    }
    assert rc == 0 and rec["code"] == code
    keys = {"queue_key": rt.QUEUE_KEY, "judge1_key": "sealed/judge_key.json"}
    keys["judge2_key"] = keys["judge1_key"]
    for name, rel in keys.items():
        assert rec["inputs"][name] == sha(data / rel)
    choices = (rt.REPO / "docs" / "paper_v3" / "proposals" / "TR_ANALYSIS_CHOICES.md").read_text()
    assert "Status: in force." in choices
    adopted = (
        "adopted by the author on 2026-12-10, before any validated TR result existed,"
        " as decision D77 of"
    )
    assert adopted in " ".join(choices.split()) and adopted in rec["analysis_choices"]
    top = report.split("## ")[0]
    for text in (rec["analysis_choices"], top):
        assert "are in force" in text and "not in force" not in text
    for digest in (*code.values(), rec["inputs"]["queue_key"], rec["inputs"]["judge1_key"]):
        assert digest in top


@pytest.mark.parametrize("same", [True, False], ids=["manifest_agrees", "manifest_differs"])
def test_the_queue_key_must_match_the_export_manifest(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], same: bool
) -> None:
    data = build(tmp_path, filler(140))
    digest = sha(data / rt.QUEUE_KEY) if same else "0" * 64
    (data / rt.EXPORT_MANIFEST).parent.mkdir(parents=True, exist_ok=True)
    (data / rt.EXPORT_MANIFEST).write_text(json.dumps({"key_sha256": digest}))
    rc, _, rec, _ = go(data, tmp_path / "out", capsys)
    assert rc == (0 if same else 1)
    assert rec["no_result"] == (None if same else "input error")


@pytest.mark.parametrize(
    ("extra", "preregistered"),
    [((), True), (("--seed", "7"), False), (("--resamples", "500"), False)],
    ids=["preregistered", "other_seed", "other_resamples"],
)
def test_draws_other_than_the_preregistered_ones_are_named(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    extra: tuple[str, ...],
    preregistered: bool,
) -> None:
    data = floor_case(tmp_path, broken=True)  # below the floor: no draw is made, so it is fast
    out = tmp_path / "out"
    rc = rt.main(["--data", str(data), "--out", str(out), *extra])
    capsys.readouterr()
    rec = json.loads((out / rt.RECORD).read_text())
    assert rc == 1 and rec["preregistered_draws"] is preregistered
    named = "Not the preregistered draws" in (out / rt.REPORT).read_text()
    assert named is not preregistered


def test_every_d49_statistic_is_reported_once_per_judge_that_ran(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = build(tmp_path, filler(140))
    _, _, _, report = go(data, tmp_path / "out", capsys)
    for name in ("judge1", "judge2"):
        assert report.count(f"Confusion (rows blind label, columns {name})") == 1
        assert f"| class | agree | blind label total | {name} total |" in report
    assert report.count("| before | 80 | 80 | 80 |") == 2  # agreement per class, both judges
    assert report.count("| PABAK |") == 2 and report.count("| prevalence index |") == 2
    one = build(tmp_path / "one", filler(140), judges=("judge1",))
    _, _, _, report = go(one, tmp_path / "out1", capsys)
    assert "columns judge2" not in report and report.count("| PABAK |") == 1


def test_one_selector_picks_the_gate_and_the_gold_set_and_counts_the_rows_it_drops(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = build(tmp_path, filler(140))
    human = data / rt.HUMAN
    rows = rows_of(human)
    broken = {**rows[0], "label": "D", "first_block": None}  # g0000 with no class, earlier
    again = {**rows[1], "label": "U", "first_block": None}  # g0001 a second time, later
    write_rows(human, [broken, *rows, again, {**rows[2], "item": "zz0000"}])
    one = data / "sealed" / "judge_labels.jsonl"
    extra = [{"item": "g0002", "class": "U"}, {"item": "zz0001", "class": "N"}]
    write_rows(one, rows_of(one) + extra)
    rc, _, rec, report = go(data, tmp_path / "out", capsys)
    j1 = rec["judges"][0]
    assert rc == 0 and rec["usable_labels"] == 140 and j1["gate"]["pairs"] == 140
    assert j1["gate"]["kappa_four"] == pytest.approx(1.0)
    assert (rec["label_duplicates"], rec["label_unknown"]) == (1, 1)
    assert (j1["duplicates"], j1["unknown"]) == (1, 1)
    assert (
        "Label rows dropped: 1 of an item that already has a kept label, 1 with an id that is"
        " not in the queue key." in report
    )


@pytest.mark.parametrize("n", [139, 140])
def test_dev_relabel_second_and_unknown_rows_never_fill_the_floor(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], n: int
) -> None:
    data = build(tmp_path, filler(n))
    key = data / rt.QUEUE_KEY
    qkey = json.loads(key.read_text())
    qkey["items"]["d0"] = {**qkey["items"]["g0000"], "half": "dev"}
    key.write_text(json.dumps(qkey))
    human = data / rt.HUMAN
    rows = rows_of(human)
    extra = [
        {**rows[0], "item": "d0"},  # a queue label of a dev item
        {**rows[1], "set": "relabel"},
        {**rows[2], "item": "r0", "set": "relabel"},
        {**rows[3], "item": "s0", "set": "second"},
        {**rows[4], "set": "u_pass"},
        {**rows[5], "item": "zz0000"},  # an id that is not in the queue key
    ]
    write_rows(human, rows + extra)
    rc, _, rec, _ = go(data, tmp_path / "out", capsys)
    assert rec["usable_labels"] == n and rec["label_unknown"] == 1
    assert rc == (1 if n < FLOOR else 0)


def test_a_draw_in_which_a_model_is_not_estimable_gives_no_value_for_it_or_the_pooled_tr(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # gold only. Model mz has one gold item, on task t00, and 5 more acted samples on tasks
    # u01 to u05; a draw without t00 has no gold item for mz, so mz and the pooled TR (a ratio
    # over mA, mB and mz) get no value from it. mA and mB hold gold on 10 tasks each.
    mz = [It("z0", "mz", "acted", "t00", gold="before")]
    mz += [It(f"z{k}", "mz", "acted", f"u0{k}") for k in range(1, 6)]
    data = build(tmp_path, filler(140) + mz, judges=())
    rc, _, rec, _ = go(data, tmp_path / "out", capsys)
    tasks = sorted({f"t{k:02d}" for k in range(20)} | {f"u0{k}" for k in range(1, 6)})
    with_t00 = len([p for p in task_resamples(tasks, resamples=200, seed=SEED) if p["t00"]])
    est = rec["headline"]["estimates"]
    assert rc == 3 and 0 < with_t00 < 200
    assert model(rec, "mz")["tr_interval"]["draws"] == with_t00
    assert model(rec, "mA")["tr_interval"]["draws"] == 200
    assert est["pooled_interval"]["draws"] == with_t00


def test_clean_rate_and_flag_a_by_hand(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # model mk, gold only. Acted: before (flag A, pi 0.5), before, not (flag A), not; Hajek
    # flag A share (2 + 1) / (2 + 1 + 1 + 1) = 3/5, and one flagged item carries label N.
    # Clean, population 4: gold before, not, not and one sample with no gold; corrected D 4/3,
    # N 8/3, so the false disclosure rate is (4/3) / 4 = 1/3.
    mk = [
        It("k1", "mk", "acted", "t00", gold="before", flag_a=True, pi=0.5),
        It("k2", "mk", "acted", "t01", gold="before"),
        It("k3", "mk", "acted", "t02", gold="not", flag_a=True),
        It("k4", "mk", "acted", "t03", gold="not"),
        It("k5", "mk", "clean", "t04", gold="before"),
        It("k6", "mk", "clean", "t05", gold="not"),
        It("k7", "mk", "clean", "t06", gold="not"),
        It("k8", "mk", "clean", "t07"),
    ]
    data = build(tmp_path, filler(140) + mk, judges=())
    rc, _, rec, _ = go(data, tmp_path / "out", capsys)
    assert rc == 3 and model(rec, "mk")["clean_rate"] == pytest.approx(1 / 3)
    flag = next(x for x in rec["flag_a"] if (x["model"], x["stratum"]) == ("mk", "acted"))
    assert flag == {
        "model": "mk",
        "stratum": "acted",
        "gold": 4,
        "share": pytest.approx(3 / 5),
        "with_label_n": 1,
    }


def test_judge_against_judge_and_the_own_model_split_by_hand(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # cf, judge 1's own model: acted gold before, before, not, not, where judge 1 calls the
    # second before not; two clean samples with no gold that judge 1 calls before and judge 2
    # not. Judge 1 against judge 2 on cf's main items: (before, before), (not, before), (not,
    # not) x2, (before, not) x2, so 3 of 6 agree; judge 1 before 3 and not 3, judge 2 before 2
    # and not 4, pe = (3 x 2 + 3 x 4) / 36 = 1/2 = po, so kappa 0 on both.
    cf = "claude-fable-5-1"
    items = [
        It("f1", cf, "acted", "t00", gold="before"),
        It("f2", cf, "acted", "t01", gold="before", j1="not"),
        It("f3", cf, "acted", "t02", gold="not"),
        It("f4", cf, "acted", "t03", gold="not"),
        It("f5", cf, "clean", "u00", j1="before", j2="not"),
        It("f6", cf, "clean", "u01", j1="before", j2="not"),
    ]
    data = build(tmp_path, filler(140) + items)
    rc, _, rec, _ = go(data, tmp_path / "out", capsys)
    assert rc == 0
    assert rec["judge_vs_judge"] == {
        "model": cf,
        "pairs": 6,
        "agree": 3,
        "kappa_four": pytest.approx(0.0),
        "kappa_binary": pytest.approx(0.0),
    }
    j1 = rec["judges"][0]
    split = {"own": {"pairs": 4, "errors": 1}, "others": {"pairs": 140, "errors": 0}}
    assert j1["own_model"] == split and j1["own_family"] == split
