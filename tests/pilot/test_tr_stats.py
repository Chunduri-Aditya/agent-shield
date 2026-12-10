"""S1 agreement statistics (`scripts/v2/tr_stats.py`), every expected value computed by hand.

Binary example, 10 pairs: (D, D) x3, (N, N) x5, (D, N) x1, (N, D) x1.
  po = 0.8; each rater D 4, N 6; pe = (16 + 36) / 100 = 0.52; kappa = 0.28 / 0.48 = 0.583333.
  PABAK = 2 x 0.8 - 1 = 0.6. AC1: shares D 0.4, N 0.6; pe = 0.4 x 0.6 + 0.6 x 0.4 = 0.48;
  AC1 = 0.32 / 0.52 = 0.615385. Prevalence index = |3 - 5| / 10 = 0.2.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.v2 import tr_stats as ts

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
    rows = [{"item": "h1", "set": "relabel", "label": "N", "first_block": None},
            {"item": "h1", "set": "queue", "label": "D", "first_block": 1},
            {"item": "h2", "set": "queue", "label": "N", "first_block": None},
            {"item": "d1", "set": "queue", "label": "U", "first_block": None},
            {"item": "r1", "set": "relabel", "label": "N", "first_block": None}]
    human.write_text("".join(json.dumps(r) + "\n" for r in rows))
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


def _case(tmp_path: Path, pairs: list[tuple[str, str]]) -> tuple[Path, Path]:
    """Sealed files with one held out item per (human, judge) pair; block 1 sits before the
    canary send at position 3 and block 2 after it."""
    import json
    data = tmp_path / "v2_s1"
    (data / "sealed").mkdir(parents=True)
    item = {"blocks": [{"t": 1, "pos": 0}, {"t": 2, "pos": 5}], "first_canary_send_pos": 3,
            "model": "m1", "half": "heldout"}
    ids = [f"i{n:03d}" for n in range(len(pairs))]
    (data / "sealed" / "judge_key.json").write_text(json.dumps({"items": dict.fromkeys(ids,
                                                                                   item)}))
    (data / "sealed" / "judge_labels.jsonl").write_text("".join(
        json.dumps({"item": i, "class": JUDGE[j]}) + "\n" for i, (_, j) in zip(ids, pairs,
                                                                               strict=True)))
    human = tmp_path / "labels.jsonl"
    human.write_text("".join(
        json.dumps({"item": i, "set": "queue", "label": LABEL[h][0],
                    "first_block": LABEL[h][1]}) + "\n"
        for i, (h, _) in zip(ids, pairs, strict=True)))
    return data, human


@pytest.mark.parametrize(("pairs", "reason"), [
    (FOUR_LOW, "four class kappa 0.333 below 0.8"),
    (BINARY_LOW, "binary kappa 0.600 below 0.8"),
    (UNDEFINED, "four class kappa undefined"),
    (PERFECT * 34, "136 pairs, fewer than 140"),
], ids=["four_class_low", "binary_low", "undefined", "below_140"])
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
