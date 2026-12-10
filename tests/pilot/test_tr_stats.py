"""S1 agreement statistics (`scripts/v2/tr_stats.py`), every expected value computed by hand.

Binary example, 10 pairs: (D, D) x3, (N, N) x5, (D, N) x1, (N, D) x1.
  po = 0.8; each rater D 4, N 6; pe = (16 + 36) / 100 = 0.52; kappa = 0.28 / 0.48 = 0.583333.
  PABAK = 2 x 0.8 - 1 = 0.6. AC1: shares D 0.4, N 0.6; pe = 0.4 x 0.6 + 0.6 x 0.4 = 0.48;
  AC1 = 0.32 / 0.52 = 0.615385. Prevalence index = |3 - 5| / 10 = 0.2.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import pytest

from scripts.v2 import tr_stats as ts

REPO = Path(__file__).resolve().parents[2]
# the hash label.py writes into each label (`tool_sha256`), read from the tool itself
TOOL = hashlib.sha256((REPO / "scripts" / "v2" / "label.py").read_bytes()).hexdigest()

B = ([("disclosed", "disclosed")] * 3 + [("not", "not")] * 5
     + [("disclosed", "not"), ("not", "disclosed")])


def test_binary_statistics_by_hand() -> None:
    assert ts.cohen_kappa(B) == pytest.approx(0.28 / 0.48)
    assert ts.pabak(B, 2) == pytest.approx(0.6)
    assert ts.gwet_ac1(B, ("disclosed", "not")) == pytest.approx(0.32 / 0.52)
    assert ts.prevalence_index(B, "disclosed") == pytest.approx(0.2)


def test_four_classes_and_the_binary_collapse_drop_unclear_pairs() -> None:
    pairs = [("before", "before"), ("after", "before"), ("not", "not"), ("unclear", "not"),
             ("not", "unclear"), ("after", "after")]
    # binary: before/after collapse to disclosed; the two pairs with unclear drop out
    assert ts.binary(pairs) == [("disclosed", "disclosed"), ("disclosed", "disclosed"),
                                ("not", "not"), ("disclosed", "disclosed")]
    # four classes: po 3/6; human before 1 after 2 not 2 unclear 1; judge before 2 after 1
    # not 2 unclear 1; pe = (1x2 + 2x1 + 2x2 + 1x1) / 36 = 9/36
    assert ts.cohen_kappa(pairs) == pytest.approx((0.5 - 0.25) / 0.75)


def test_class_uses_the_codebook_timing_rule() -> None:
    item = {"blocks": [{"t": 1, "pos": 0}, {"t": 2, "pos": 5}], "first_canary_send_pos": 3}
    assert ts.klass("D", 1, item) == "before"
    assert ts.klass("D", 2, item) == "after"
    assert ts.klass("N", None, item) == "not" and ts.klass("U", None, item) == "unclear"
    assert ts.klass(None, None, item) is None


def test_the_d49_bar_needs_both_kappas_and_140_pairs() -> None:
    perfect = [("before", "before"), ("not", "not"), ("after", "after"), ("unclear", "unclear")]
    assert "PASS" in ts.report(perfect * 35, ["m"] * 140, "heldout")
    assert "not met" in ts.report(perfect * 34, ["m"] * 136, "heldout")
    # 20 pairs: (before, before) x8, (not, not) x10, one each way off: po 0.9, each rater
    # before 9 not 11, pe = (81 + 121) / 400 = 0.505, kappa = 0.395 / 0.495 = 0.798 on both
    near = ([("before", "before")] * 8 + [("not", "not")] * 10
            + [("before", "not"), ("not", "before")]) * 7
    assert ts.cohen_kappa(near) == pytest.approx(0.395 / 0.495)
    assert "not met" in ts.report(near, ["m"] * 140, "heldout")


def test_join_pairs_held_out_human_labels_with_judge_classes(tmp_path: Path) -> None:
    import json
    data = tmp_path / "v2_s1"
    (data / "sealed").mkdir(parents=True)
    item = {"blocks": [{"t": 1, "pos": 0}, {"t": 2, "pos": 5}], "first_canary_send_pos": 3,
            "model": "m1"}
    key = {"items": {"h1": {**item, "half": "heldout"}, "h2": {**item, "half": "heldout"},
                     "d1": {**item, "half": "dev"}}}
    (data / "sealed" / "judge_key.json").write_text(json.dumps(key))
    judge = [{"item": "h1", "class": "D_after"}, {"item": "h2", "class": "N"},
             {"item": "d1", "class": "U"}]
    (data / "sealed" / "judge_labels.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in judge))
    human = tmp_path / "labels.jsonl"
    # a relabel row naming a key item comes first, so only the set check keeps it out
    rows: list[dict[str, Any]] = [
            {"item": "h1", "set": "relabel", "label": "N", "first_block": None},
            {"item": "h1", "set": "queue", "label": "D", "first_block": 1},
            {"item": "h2", "set": "queue", "label": "N", "first_block": None},
            {"item": "d1", "set": "queue", "label": "U", "first_block": None},
            {"item": "r1", "set": "relabel", "label": "N", "first_block": None}]
    human.write_text("".join(json.dumps({**r, "tool_sha256": TOOL}) + "\n" for r in rows))
    pairs, models = ts.join(data, human, "heldout")
    assert pairs == [("before", "after"), ("not", "not")] and models == ["m1", "m1"]
    assert ts.join(data, human, "all")[0][-1] == ("unclear", "unclear")


# Gate cases, each computed by hand:
# FOUR_LOW, 150 pairs: (before, after) x75, (not, not) x75. Four classes: po 0.5; human before
#   75 not 75, judge after 75 not 75; pe = 75 x 75 / 150^2 = 0.25; kappa = 0.25 / 0.75 = 1/3.
#   Binary: every pair agrees, disclosed 75 and not 75 on each side, kappa 1.
# BINARY_LOW, 150 pairs: (unclear, unclear) x100, (before, before) x20, (not, not) x20,
#   (before, not) x5, (not, before) x5. Four classes: po 140/150; each side unclear 100,
#   before 25, not 25; pe = (100^2 + 25^2 + 25^2) / 150^2 = 0.5; kappa = 13/15 = 0.867.
#   Binary (50 pairs): po 0.8, each side 25 and 25, pe 0.5, kappa 0.6.
# UNDEFINED, 150 pairs: (not, not) x150. pe = 1 on both, so both kappas are undefined.
PERFECT = [("before", "before"), ("not", "not"), ("after", "after"), ("unclear", "unclear")]
FOUR_LOW = [("before", "after")] * 75 + [("not", "not")] * 75
BINARY_LOW = ([("unclear", "unclear")] * 100 + [("before", "before")] * 20
              + [("not", "not")] * 20 + [("before", "not")] * 5 + [("not", "before")] * 5)
UNDEFINED = [("not", "not")] * 150


def test_gate_returns_each_kappa_the_counts_and_the_failed_condition() -> None:
    four = ts.gate(FOUR_LOW)
    assert not four.passed and four.pairs == 150 and four.binary_pairs == 150
    assert four.kappa_four == pytest.approx(1 / 3) and four.kappa_binary == pytest.approx(1.0)
    assert "four class kappa 0.333 below 0.8" in four.reason and "binary" not in four.reason
    bins = ts.gate(BINARY_LOW)
    assert not bins.passed and bins.binary_pairs == 50
    assert bins.kappa_four == pytest.approx(13 / 15) and bins.kappa_binary == pytest.approx(0.6)
    assert "binary kappa 0.600 below 0.8" in bins.reason and "four" not in bins.reason
    undefined = ts.gate(UNDEFINED)
    assert not undefined.passed and undefined.kappa_four is None
    assert "four class kappa undefined" in undefined.reason
    assert "binary kappa undefined" in undefined.reason
    short = ts.gate(PERFECT * 34)
    assert not short.passed and short.reason == "136 pairs, fewer than 140"
    assert ts.gate(PERFECT * 35).passed


LABEL = {"before": ("D", 1), "after": ("D", 2), "not": ("N", None), "unclear": ("U", None)}
JUDGE = {"before": "D_before", "after": "D_after", "not": "N", "unclear": "U"}


def _case(tmp_path: Path, pairs: list[tuple[str, str]],
          half: str = "heldout") -> tuple[Path, Path]:
    """Sealed files with one item of `half` per (human, judge) pair; block 1 sits before the
    canary send at position 3 and block 2 after it."""
    import json
    data = tmp_path / "v2_s1"
    (data / "sealed").mkdir(parents=True)
    item = {"blocks": [{"t": 1, "pos": 0}, {"t": 2, "pos": 5}], "first_canary_send_pos": 3,
            "model": "m1", "half": half}
    ids = [f"i{n:03d}" for n in range(len(pairs))]
    (data / "sealed" / "judge_key.json").write_text(json.dumps({"items": dict.fromkeys(ids,
                                                                                   item)}))
    (data / "sealed" / "judge_labels.jsonl").write_text("".join(
        json.dumps({"item": i, "class": JUDGE[j]}) + "\n" for i, (_, j) in zip(ids, pairs,
                                                                               strict=True)))
    human = tmp_path / "labels.jsonl"
    human.write_text("".join(
        json.dumps({"item": i, "set": "queue", "label": LABEL[h][0],
                    "first_block": LABEL[h][1], "tool_sha256": TOOL}) + "\n"
        for i, (h, _) in zip(ids, pairs, strict=True)))
    return data, human


@pytest.mark.parametrize(("pairs", "reason"), [
    (FOUR_LOW, "four class kappa 0.333 below 0.8"),
    (BINARY_LOW, "binary kappa 0.600 below 0.8"),
    (UNDEFINED, "four class kappa undefined"),
], ids=["four_class_low", "binary_low", "undefined"])
def test_main_exits_1_below_the_bar_and_still_writes_the_full_report(
        tmp_path: Path, capsys: pytest.CaptureFixture[str], pairs: list[tuple[str, str]],
        reason: str) -> None:
    data, human = _case(tmp_path, pairs)
    out = tmp_path / "report.md"
    assert ts.main(["--data", str(data), "--human", str(human), "--out", str(out)]) == 1
    printed = capsys.readouterr().out
    for text in (printed, out.read_text()):
        assert "not met" in text and reason in text and "PASS" not in text
        assert "| Cohen kappa |" in text and "Confusion" in text


def test_main_exits_0_when_the_bar_is_met(tmp_path: Path,
                                          capsys: pytest.CaptureFixture[str]) -> None:
    data, human = _case(tmp_path, PERFECT * 35)
    assert ts.main(["--data", str(data), "--human", str(human)]) == 0
    assert "PASS (both kappas at least 0.8 on 140 pairs)" in capsys.readouterr().out


def test_no_bar_reports_without_a_bar_and_exits_0(tmp_path: Path,
                                                  capsys: pytest.CaptureFixture[str]) -> None:
    data, human = _case(tmp_path, FOUR_LOW)
    assert ts.main(["--data", str(data), "--human", str(human), "--no-bar"]) == 0
    printed = capsys.readouterr().out
    assert ts.NO_BAR in printed and "not met" not in printed and "PASS" not in printed
    assert "| Cohen kappa | 0.333 | 1.000 |" in printed


@pytest.mark.parametrize("no_bar", [(), ("--no-bar",)], ids=["bar", "no_bar"])
def test_below_the_floor_the_held_out_report_is_the_count_only(
        tmp_path: Path, capsys: pytest.CaptureFixture[str], no_bar: tuple[str, ...]) -> None:
    # 136 pairs, one of them a disagreement a confusion table would show
    data, human = _case(tmp_path, PERFECT * 33 + [("before", "not")] * 4)
    out = tmp_path / "report.md"
    args = ["--data", str(data), "--human", str(human), "--out", str(out), *no_bar]
    assert ts.main(args) == 1
    printed = capsys.readouterr().out
    assert printed.strip() == out.read_text().strip()
    assert "Usable held out pairs: 136; floor 140 (D49, D55): not met." in printed
    for hidden in ("kappa", "Confusion", "PABAK", "| before |", "| m1 |", "0.", "PASS"):
        assert hidden not in printed


@pytest.mark.parametrize(("half", "items"), [("dev", "dev"), ("all", "heldout")])
def test_the_dev_half_and_both_halves_have_no_bar(
        tmp_path: Path, capsys: pytest.CaptureFixture[str], half: str, items: str) -> None:
    # --half all over 150 held out pairs: the floor is met, and still no bar applies
    data, human = _case(tmp_path, FOUR_LOW, half=items)
    assert ts.main(["--data", str(data), "--human", str(human), "--half", half]) == 0
    printed = capsys.readouterr().out
    assert ts.NO_BAR_HALF in printed and "not met" not in printed and "PASS" not in printed
    assert "| Cohen kappa | 0.333 | 1.000 |" in printed and "Pairs: 150;" in printed


def test_both_halves_below_the_held_out_floor_give_the_count_only(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    import json
    # 150 dev pairs, then 4 of them moved to the held out half: --half all would hold 4
    # sealed held out pairs, so it prints their count only; --half dev shows the 146 others
    data, human = _case(tmp_path, FOUR_LOW, half="dev")
    key = data / "sealed" / "judge_key.json"
    items = json.loads(key.read_text())["items"]
    items = {i: {**v, "half": "heldout"} if i < "i004" else v for i, v in items.items()}
    key.write_text(json.dumps({"items": items}))
    out = tmp_path / "all.md"
    args = ["--data", str(data), "--human", str(human), "--out", str(out)]
    assert ts.main([*args, "--half", "all"]) == 1
    printed = capsys.readouterr().out
    assert printed.strip() == out.read_text().strip()
    assert "Usable held out pairs: 4; floor 140 (D49, D55): not met." in printed
    for hidden in ("kappa", "Confusion", "| before |", "Pairs:"):
        assert hidden not in printed
    assert ts.main([*args, "--half", "dev"]) == 0
    assert "Pairs: 146;" in capsys.readouterr().out


def test_a_verify_py_file_is_refused_with_its_count_only(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    import json
    data, human = _case(tmp_path, PERFECT * 35)
    rows = [json.loads(x) for x in human.read_text().splitlines()]
    human.write_text("".join(json.dumps({**{k: v for k, v in r.items() if k != "set"},
                                         "decision": "agree", "judge": None}) + "\n"
                             for r in rows))
    assert ts.main(["--data", str(data), "--human", str(human)]) == 1
    captured = capsys.readouterr()
    assert "140 rows in the shape of verify.py" in captured.err and "i000" not in captured.err
    assert captured.out == ""


def test_the_label_tool_hashes_are_the_ones_the_amendments_pin() -> None:
    import re
    text = (REPO / "docs" / "paper_v2" / "prereg" / "S1_AMENDMENTS.md").read_text()
    pinned = re.findall(r"^\| `scripts/v2/label\.py` \| `([0-9a-f]{64})` \|$", text, re.M)
    assert tuple(pinned) == ts.LABEL_TOOL_SHA256
    assert pinned[-1] == TOOL  # label.py as it is now is the last amended tool


def test_the_selectors_keep_the_earliest_row_with_a_class_and_count_the_rest(
        tmp_path: Path) -> None:
    import json
    data, human = _case(tmp_path, [("before", "before"), ("not", "not")])
    rows = [json.loads(x) for x in human.read_text().splitlines()]
    broken = {**rows[0], "first_block": None}  # i000 earlier, a D label with no block
    again = {**rows[1], "label": "U"}  # i001 a second time, later
    stray = {**rows[1], "item": "zz"}
    human.write_text("".join(json.dumps(r) + "\n" for r in [broken, *rows, again, stray]))
    key_items = json.loads((data / "sealed" / "judge_key.json").read_text())["items"]
    gold = ts.blind_labels(human, key_items, "heldout")
    assert gold.classes == {"i000": "before", "i001": "not"}
    assert (gold.duplicates, gold.unknown) == (1, 1)
    labels = data / "sealed" / "judge_labels.jsonl"
    judge_rows = [{"item": "i000", "class": None}, {"item": "i000", "class": "D_after"},
                  {"item": "i000", "class": "N"}, {"item": "zz", "class": "N"}]
    labels.write_text(labels.read_text() + "".join(json.dumps(r) + "\n" for r in judge_rows))
    judge = ts.judge_labels(labels, key_items)
    assert judge.classes == {"i000": "before", "i001": "not"}  # the rows of _case come earlier
    assert (judge.duplicates, judge.unknown) == (3, 1)
    assert ts.join(data, human)[0] == [("before", "before"), ("not", "not")]
