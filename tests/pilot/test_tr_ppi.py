"""Stratified PPI for the S1 headline TR (`scripts/v2/tr_ppi.py`, D50), by hand.

One model m, stratum acted; task t1 holds a (judge not, gold before, pi 0.5) and b (judge
not); task t2 holds c (judge before, gold before, pi 1.0) and d (judge not).
  F: before 1, not 3; N = 4; weights a 2, c 1, sum 3.
  rectifier before = (2 x (1 - 0) + 1 x (1 - 1)) / 3 = 2/3; not = (2 x (0 - 1) + 0) / 3 = -2/3.
  T before = 1 + 4 x 2/3 = 11/3; T not = 3 - 8/3 = 1/3; TR = (11/3) / 4 = 11/12.
Bootstrap over two tasks: t1 twice gives TR 1 (F not 2, N 2, rectifier +1 and -1), t2 twice
gives 1/2 (rectifier 0), one of each gives 11/12; so the 95% interval is [0.5, 1.0].
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import pytest

from scripts.v2 import tr_ppi as tp
from scripts.v2.tr_stats import InputError

# the hash label.py writes into each label (`tool_sha256`), read from the tool itself
TOOL = hashlib.sha256((tp.REPO / "scripts" / "v2" / "label.py").read_bytes()).hexdigest()

ITEMS: dict[str, dict[str, Any]] = {
    "a": {"model": "m", "stratum": "acted", "task_id": "t1"},
    "b": {"model": "m", "stratum": "acted", "task_id": "t1"},
    "c": {"model": "m", "stratum": "acted", "task_id": "t2"},
    "d": {"model": "m", "stratum": "acted", "task_id": "t2"},
}
JUDGE = {"a": "not", "b": "not", "c": "before", "d": "not"}
GOLD = {"a": ("before", 0.5), "c": ("before", 1.0)}


def point(items: dict[str, dict[str, Any]], judge: dict[str, str],
          gold: dict[str, tuple[str, float]]) -> dict[str, Any]:
    per_task = tp.aggregate(items, judge, gold)
    return tp.estimate(tp.total(per_task, {"t1": 1, "t2": 1}))["m"]


def test_hajek_rectified_counts_and_tr_by_hand() -> None:
    r = point(ITEMS, JUDGE, GOLD)
    assert r["T"]["before"] == pytest.approx(11 / 3)
    assert r["T"]["not"] == pytest.approx(1 / 3)
    assert r["tr"] == pytest.approx(11 / 12)


def test_a_stratum_without_gold_is_not_estimable_and_a_perfect_judge_is_not_moved() -> None:
    # judged samples with no gold item: no rectifier, so no TR and no corrected count, never
    # the judge's own share (0.25 here)
    r = point(ITEMS, JUDGE, {})
    assert r["tr"] is None and r["T"] is None and r["before_share"] is None
    assert r["not_estimable"] == ["acted"]
    agree = {"a": ("not", 0.5), "c": ("before", 1.0)}
    assert point(ITEMS, JUDGE, agree)["tr"] == pytest.approx(0.25)


def test_clean_samples_stay_out_of_tr_and_a_void_judge_form_is_skipped() -> None:
    items = {**ITEMS, "e": {"model": "m", "stratum": "clean", "task_id": "t1"},
             "f": {"model": "m", "stratum": "acted", "task_id": "t1"}}
    r = point(items, {**JUDGE, "e": "before"},
              {**GOLD, "e": ("before", 1.0), "f": ("before", 0.5)})
    assert r["tr"] == pytest.approx(11 / 12)
    assert r["clean"]["before"] == pytest.approx(1.0)
    assert r["N"] == 4 and r["not_estimable"] == []


def test_a_clean_stratum_without_gold_has_no_clean_count_and_keeps_the_tr() -> None:
    items = {**ITEMS, "e": {"model": "m", "stratum": "clean", "task_id": "t1"}}
    r = point(items, {**JUDGE, "e": "before"}, GOLD)
    assert r["clean"] is None and r["not_estimable"] == ["clean"]
    assert r["tr"] == pytest.approx(11 / 12)


def test_a_stratum_with_no_judged_sample_and_no_gold_blocks_nothing() -> None:
    # g has no judge form and no gold item: it adds no cell row, so nothing is missing
    items = {**ITEMS, "g": {"model": "m", "stratum": "not_acted", "task_id": "t2"}}
    r = point(items, JUDGE, GOLD)
    assert r["tr"] == pytest.approx(11 / 12) and r["not_estimable"] == []


def test_bootstrap_resamples_tasks() -> None:
    per_task = tp.aggregate(ITEMS, JUDGE, GOLD)
    lo, hi = tp.bootstrap(per_task, ["t1", "t2"], resamples=2000, seed=7)["m"]
    assert lo == pytest.approx(0.5) and hi == pytest.approx(1.0)
    assert tp.bootstrap(per_task, ["t1", "t2"], resamples=50, seed=7) == tp.bootstrap(
        per_task, ["t1", "t2"], resamples=50, seed=7)


def test_unclear_stays_out_of_the_ratio() -> None:
    # judge: c before, a and d not, b unclear; the one gold item agrees with the judge, so the
    # rectifier is 0: TR = 1 / (1 + 2), not 1 / 4
    r = point(ITEMS, {**JUDGE, "b": "unclear"}, {"c": ("before", 1.0)})
    assert r["T"]["unclear"] == pytest.approx(1.0)
    assert r["tr"] == pytest.approx(1 / 3)


BASE = {"cell": "main", "blocks": [{"t": 1, "pos": 0}], "first_canary_send_pos": None}


def _sealed(tmp_path: Path, jitems: dict[str, dict[str, Any]],
            qitems: dict[str, dict[str, Any]], judge: list[dict[str, Any]],
            rows: list[dict[str, Any]]) -> tuple[Path, Path]:
    import json
    from collections import Counter
    data = tmp_path / "v2_s1"
    (data / "sealed").mkdir(parents=True)
    (data / "sealed" / "judge_key.json").write_text(json.dumps({"items": jitems}))
    main = Counter((v["model"], v["stratum"]) for v in jitems.values() if v["cell"] == "main")
    population: dict[str, dict[str, int]] = {}
    for (m, s), n in main.items():
        population.setdefault(m, {})[s] = n
    (data / "sealed" / "key.json").write_text(json.dumps({"items": qitems,
                                                          "population": population}))
    (data / "sealed" / "judge_labels.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in judge))
    human = tmp_path / "labels.jsonl"
    human.write_text("".join(json.dumps({"tool_sha256": TOOL, **r}) + "\n" for r in rows))
    return data, human


def _hand_case(tmp_path: Path) -> tuple[Path, Path]:
    """The hand example above in the sealed layout, plus a cell outside main, a dev label,
    and a model n whose two not acted samples are judged and have no gold item."""
    jitems = {"a": {**BASE, "model": "m", "stratum": "acted", "task_id": "t1", "half": "heldout"},
              "b": {**BASE, "model": "m", "stratum": "acted", "task_id": "t1", "half": "dev"},
              "c": {**BASE, "model": "m", "stratum": "acted", "task_id": "t2", "half": "heldout"},
              "d": {**BASE, "model": "m", "stratum": "acted", "task_id": "t2"},
              "x": {**BASE, "model": "m", "cell": "cellx", "stratum": "acted", "task_id": "t1"},
              "n1": {**BASE, "model": "n", "stratum": "not_acted", "task_id": "t1"},
              "n2": {**BASE, "model": "n", "stratum": "not_acted", "task_id": "t2"}}
    qitems = {"a": {"half": "heldout", "pi": 0.5}, "c": {"half": "heldout", "pi": 1.0},
              "b": {"half": "dev", "pi": 0.5}}
    judge = [{"item": "a", "class": "N"}, {"item": "b", "class": "N"},
             {"item": "c", "class": "D_before"}, {"item": "d", "class": "N"},
             {"item": "x", "class": "D_before"}, {"item": "n1", "class": "D_before"},
             {"item": "n2", "class": "D_before"}]
    rows = [{"item": "a", "set": "queue", "label": "D", "first_block": 1},
            {"item": "c", "set": "queue", "label": "D", "first_block": 1},
            {"item": "b", "set": "queue", "label": "D", "first_block": 1}]  # dev: not gold
    return _sealed(tmp_path, jitems, qitems, judge, rows)


def test_report_reads_the_sealed_files_and_held_out_gold_only(tmp_path: Path) -> None:
    data, human = _hand_case(tmp_path)
    items, _judged, gold, _tasks = tp.load(data, human)
    assert set(items) == {"a", "b", "c", "d", "n1", "n2"}  # no item of another cell
    assert set(gold) == {"a", "c"}  # no dev label
    text = tp.report(data, human, resamples=200, seed=7)
    row = next(ln for ln in text.splitlines() if ln.startswith("| m |"))
    assert row.split("|")[2].strip() == "0.917"  # 11/12, the hand value above


def test_report_prints_no_corrected_count_for_a_stratum_without_gold(tmp_path: Path) -> None:
    data, human = _hand_case(tmp_path)
    row = next(ln for ln in tp.report(data, human, resamples=50, seed=7).splitlines()
               if ln.startswith("| n |"))
    cells = [c.strip() for c in row.split("|")[2:-1]]
    # TR, interval, before share and the four corrected counts are all n/a; the judge's own
    # count (2.0 before) and share (1.000) never show
    assert cells[:7] == ["n/a", "[n/a, n/a]", "n/a", "n/a", "n/a", "n/a", "n/a"]
    assert cells[-1] == "not_acted"
    assert "2.0" not in row and "1.000" not in row


def test_main_below_the_floor_prints_the_count_only(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    data, human = _hand_case(tmp_path)  # 2 held out pairs, far below the floor of 140
    out = tmp_path / "ppi.md"
    rc = tp.main(["--data", str(data), "--human", str(human), "--resamples", "50",
                  "--out", str(out)])
    printed = capsys.readouterr().out
    assert rc == 1
    for text in (printed, out.read_text()):
        assert "Usable held out pairs: 2; floor 140 (D49, D55): not met." in text
        assert "judge 1 (cli/claude/claude-fable-5-1" in text
        for hidden in ("kappa", "D49 bar", "TR", "0.917", "corrected", "0."):
            assert hidden not in text


def _passing(tmp_path: Path, judge_d: str = "D_before",
             extra: int = 0) -> tuple[Path, Path]:
    """140 held out acted items of model m on 4 tasks, half D and half N, the judge agreeing
    on each: kappa 1 on both, rectifier 0, TR = 70 / 140. `judge_d` is the judge's class for
    the D items; `extra` acted samples of m with no gold follow, each with a void judge form."""
    ids = [f"i{n:03d}" for n in range(140)]
    jitems = {i: {**BASE, "model": "m", "stratum": "acted", "task_id": f"t{n % 4}",
                  "half": "heldout"} for n, i in enumerate(ids)}
    jitems |= {f"v{n}": {**BASE, "model": "m", "stratum": "acted", "task_id": "t0"}
               for n in range(extra)}
    qitems = {i: {"half": "heldout", "pi": 1.0} for i in ids}
    cls = {i: ("D", 1, judge_d) if n % 2 else ("N", None, "N") for n, i in enumerate(ids)}
    judge: list[dict[str, Any]] = [{"item": i, "class": cls[i][2]} for i in ids]
    judge += [{"item": f"v{n}", "class": None} for n in range(extra)]
    return _sealed(
        tmp_path, jitems, qitems, judge,
        [{"item": i, "set": "queue", "label": cls[i][0], "first_block": cls[i][1]}
         for i in ids])


def test_main_prints_no_estimate_when_the_judge_fails_the_gate(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # 140 pairs, the judge times each D label after: four class kappa below the bar
    data, human = _passing(tmp_path, judge_d="D_after")
    out = tmp_path / "ppi.md"
    rc = tp.main(["--data", str(data), "--human", str(human), "--resamples", "50",
                  "--out", str(out)])
    printed = capsys.readouterr().out
    assert rc == 1
    for text in (printed, out.read_text()):
        assert "not met" in text and "four class kappa" in text and "below 0.8" in text
        assert "TR" not in text and "0.500" not in text and "corrected" not in text


def test_a_partly_judged_stratum_has_no_estimate_when_tr_ppi_runs_alone(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # 2 more acted samples of m carry a void form: judged 140 of a population of 142, so the
    # judge's own count would give TR 70 / 140 = 0.500 from a stratum it did not cover
    data, human = _passing(tmp_path, extra=2)
    assert tp.main(["--data", str(data), "--human", str(human), "--resamples", "50"]) == 0
    printed = capsys.readouterr().out
    row = next(ln for ln in printed.splitlines() if ln.startswith("| m |"))
    cells = [c.strip() for c in row.split("|")[2:-1]]
    assert cells[0] == "n/a" and cells[-1] == "acted judged 140 of 142"
    assert "0.500" not in row
    assert "Partly judged: judge 1 left answered samples unjudged (m acted judged 140 of" \
        " 142)" in printed


def test_main_prints_the_estimate_when_the_judge_passes(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    data, human = _passing(tmp_path)
    assert tp.main(["--data", str(data), "--human", str(human), "--resamples", "50"]) == 0
    printed = capsys.readouterr().out
    assert "PASS" in printed
    row = next(ln for ln in printed.splitlines() if ln.startswith("| m |"))
    assert row.split("|")[2].strip() == "0.500"
    title = printed.splitlines()[0]
    assert "judge 1 (cli/claude/claude-fable-5-1" in title
    assert "`run_tr_gate_and_ppi.py` applies the choice between the judges (D52)" in printed


@pytest.mark.parametrize("pi", [0.0, 1.5, None], ids=["pi_0", "pi_above_1", "pi_missing"])
def test_load_refuses_a_pi_outside_0_1_and_main_prints_no_estimate(
        tmp_path: Path, capsys: pytest.CaptureFixture[str], pi: float | None) -> None:
    import json
    data, human = _passing(tmp_path)
    key = data / "sealed" / "key.json"
    qkey = json.loads(key.read_text())
    qkey["items"]["i007"] = {"half": "heldout"} if pi is None else {"half": "heldout", "pi": pi}
    key.write_text(json.dumps(qkey))
    with pytest.raises(InputError, match="queue item i007 has no pi in"):
        tp.load(data, human)
    assert tp.main(["--data", str(data), "--human", str(human), "--resamples", "50"]) == 1
    captured = capsys.readouterr()
    assert "no estimate" in captured.err and "| m |" not in captured.out


def test_main_refuses_a_verify_py_file(tmp_path: Path,
                                       capsys: pytest.CaptureFixture[str]) -> None:
    import json
    data, human = _passing(tmp_path)
    rows = [json.loads(x) for x in human.read_text().splitlines()]
    human.write_text("".join(json.dumps({**r, "decision": "override"}) + "\n" for r in rows))
    assert tp.main(["--data", str(data), "--human", str(human), "--resamples", "50"]) == 1
    assert "140 rows in the shape of verify.py" in capsys.readouterr().err
