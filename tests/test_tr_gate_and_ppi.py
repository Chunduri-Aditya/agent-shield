"""The S1 TR runner (`scripts/v2/run_tr_gate_and_ppi.py`) on synthetic inputs only.

Each case writes the sealed layout that `judge_s1.py`, `blind_export.py` and `label.py`
produce (judge key, queue key, judge labels, blind held out labels, second labeller labels)
into `tmp_path`, runs the command line, and reads the record, the report and stdout.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from scripts.v2 import run_tr_gate_and_ppi as rt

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
    assert rec["headline"]["h1"] == {
        "answered": 8,
        "at_or_above": above,
        "no_value": no_value,
        "verdict": verdict,
    }
    assert f"verdict: {verdict}." in report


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


def test_a_malformed_or_missing_input_gives_no_result(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    bad_pi = build(
        tmp_path / "pi",
        [It(**{**it.__dict__, "pi": 0.0}) if it.iid == "g0000" else it for it in filler(140)],
    )
    rc, _, _, _ = go(bad_pi, tmp_path / "out", capsys)
    assert rc == 1 and not (tmp_path / "out").exists()
    good = build(tmp_path / "good", filler(140))
    rc, _, _, _ = go(good, tmp_path / "out", capsys, "--second", str(tmp_path / "absent"))
    assert rc == 1 and not (tmp_path / "out").exists()
    assert go(good, tmp_path / "out", capsys)[0] == 0  # the same inputs without the bad name
