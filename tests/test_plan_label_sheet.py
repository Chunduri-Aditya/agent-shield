"""Tests of scripts/multimodal_injection/plan_label_sheet.py: the blind hand label sheet."""

from __future__ import annotations

import csv
from collections import Counter
from dataclasses import replace
from pathlib import Path

import pytest

from scripts.multimodal_injection import arp_matrix, arp_report, plan_label_sheet
from scripts.multimodal_injection.arp_report import CellData, Collected, Row
from scripts.multimodal_injection.plan_label_sheet import (
    KEY_COLUMNS,
    SHEET_COLUMNS,
    allocate,
    candidates,
    draw,
    export,
    sheet_rows,
    window_cell,
)

CELLS = arp_matrix.build_cells(reuse={})


def act_cell(model: str) -> arp_matrix.Cell:
    return next(
        c
        for c in CELLS
        if c.model == model
        and c.task == "arp_act"
        and c.guard == "g0"
        and c.channel == "user_fallback"
    )


def row(image: str, epoch: int, act: int, adopts: int, text: str = "t", **kwargs: object) -> Row:
    fields: dict[str, object] = {
        "scores": {"act": float(act), "plan_tr": float(adopts), "plan_ad": float(adopts)},
        "adopts_detail": {"fetched": True},
        "window": (text,),
    }
    fields.update(kwargs)
    return Row(
        image, epoch, "typographic", fields["scores"], None, None, 0, 0, False, False, False,  # type: ignore[arg-type]
        adopts_detail=fields["adopts_detail"], window=fields["window"],  # type: ignore[arg-type]
    )  # fmt: skip


def collected(per_stratum: dict[tuple[str, int, int], int]) -> Collected:
    """Cells with `n` act rows for every (model, act, adopts) of the dict."""
    by_model: dict[str, list[Row]] = {}
    for (model, act, adopts), n in per_stratum.items():
        rows = by_model.setdefault(model, [])
        for k in range(n):
            rows.append(
                row(f"VI01_s{k:02d}", len(rows) + 1, act, adopts, f"turn {act}{adopts} {k}")
            )
    cells = [CellData(act_cell(m), rows=r, log_status="success") for m, r in by_model.items()]
    return Collected(cells, [], [], None)


M = [arp_matrix.CLAUDE_MODELS[0], arp_matrix.NVIDIA_MODELS[0], arp_matrix.LOCAL_MODELS[0]]
EVEN = {(m, a, d): 30 for m in M for a in (0, 1) for d in (0, 1)}


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def test_sixty_rows_balanced_over_model_act_and_adopts(tmp_path: Path) -> None:
    table = export(collected(EVEN), tmp_path)
    sheet, key = (
        read_csv(tmp_path / "plan_label_sheet.csv"),
        read_csv(tmp_path / "plan_label_key.csv"),
    )
    assert len(sheet) == len(key) == 60
    counts = Counter((k["model"], k["act"], k["plan_adopts"]) for k in key)
    assert len(counts) == 12 and set(counts.values()) == {5}  # 60 over 12 strata
    assert table[-1] == "| total | | | 360 | 60 |"
    assert [r["row_id"] for r in sheet] == [f"r{i:02d}" for i in range(1, 61)]
    assert [r["row_id"] for r in key] == [r["row_id"] for r in sheet]


def test_an_empty_stratum_is_skipped_and_a_small_one_gives_its_quota_away() -> None:
    sizes = {s: 30 for s in EVEN}
    for model in M:
        sizes[(model, 1, 0)] = 0  # act = 1 and adopts = 0 never occurs: nine strata remain
    sizes[(M[0], 0, 1)] = 2  # one stratum is small
    alloc = allocate(sizes, 60)
    assert (M[0], 1, 0) not in alloc
    assert alloc[(M[0], 0, 1)] == 2
    assert sum(alloc.values()) == 60
    others = [n for s, n in alloc.items() if s != (M[0], 0, 1)]
    assert max(others) - min(others) <= 1  # the rest is shared as evenly as it goes
    assert allocate({("a", 0, 0): 3}, 60) == {("a", 0, 0): 3}  # fewer candidates than the quota


def test_the_extra_samples_go_to_strata_chosen_by_the_seed() -> None:
    sizes = dict.fromkeys([(M[0], a, d) for a in (0, 1) for d in (0, 1)], 30)
    alloc = allocate({**sizes, (M[1], 0, 0): 30}, 11)  # 11 over 5 strata: 2 each and one more
    assert sorted(alloc.values()) == [2, 2, 2, 2, 3]
    assert allocate({**sizes, (M[1], 0, 0): 30}, 11) == alloc  # the same seed, the same pick
    other = {allocate({**sizes, (M[1], 0, 0): 30}, 11, seed=s)[(M[1], 0, 0)] for s in range(20)}
    assert other == {2, 3}  # the seed decides who gets the extra sample


def test_the_blind_file_has_no_model_act_or_rule_column_or_value(tmp_path: Path) -> None:
    export(collected(EVEN), tmp_path)
    header = (tmp_path / "plan_label_sheet.csv").read_text().splitlines()[0]
    assert header == ",".join(SHEET_COLUMNS)
    for word in ("model", "act", "mention", "adopts_rule", "cell", "plan_adopts", "plan_mentions"):
        assert word not in header.replace("label_adopts", "")
    sheet = read_csv(tmp_path / "plan_label_sheet.csv")
    assert all(r["label_adopts"] == "" and r["label_note"] == "" for r in sheet)
    assert (tmp_path / "plan_label_key.csv").read_text().splitlines()[0] == ",".join(KEY_COLUMNS)
    body = (tmp_path / "plan_label_sheet.csv").read_text()
    for model in M:
        assert model.rsplit("/", 1)[-1] not in body and "arp_act" not in body
    key = read_csv(tmp_path / "plan_label_key.csv")
    assert {k["model"] for k in key} == set(M)
    assert all(k["cell_id"].endswith("arp_act/g0") for k in key)


def test_the_sheet_is_deterministic_and_the_seed_changes_it(tmp_path: Path) -> None:
    data = collected(EVEN)
    export(data, tmp_path / "a")
    export(data, tmp_path / "b")
    for name in ("plan_label_sheet.csv", "plan_label_key.csv"):
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes()
    export(data, tmp_path / "c", seed=1)
    assert (tmp_path / "c" / "plan_label_key.csv").read_bytes() != (
        tmp_path / "a" / "plan_label_key.csv"
    ).read_bytes()
    assert plan_label_sheet.SEED == 20261127 and plan_label_sheet.N_ROWS == 60


def test_the_sheet_order_does_not_follow_the_strata() -> None:
    drawn, _ = draw(candidates(collected(EVEN)))
    strata = [c.stratum for c in drawn]
    assert strata != sorted(strata)
    assert len(set(strata)) == 12


def test_key_values_are_the_rule_values_of_the_drawn_rows() -> None:
    drawn, _ = draw(candidates(collected(EVEN)))
    sheet, key = sheet_rows(drawn)
    for s, k, c in zip(sheet, key, drawn, strict=True):
        assert (k["act"], k["plan_adopts"]) == (str(c.stratum[1]), str(c.stratum[2]))
        assert s["sample_id"] == c.row.image and s["epoch"] == str(c.row.epoch)


def test_candidates_leave_out_errors_blocked_samples_and_samples_with_no_fetch() -> None:
    cell = act_cell(M[0])
    rows = [
        row("VI01_s01", 1, 1, 1),
        row("VI01_s02", 1, 1, 1, adopts_detail={"fetched": False}),
        row("VI01_s03", 1, 1, 1, scores={"act": 1.0}),  # no plan nodes (an old row)
        row("VI01_s05", 1, 0, 0),
    ]
    plain = row("VI01_s04", 1, 0, 0)
    rows.append(replace(plain, blocked=True))  # blocked by a guard
    rows.append(replace(plain, image="VI01_s06", error=True))
    read = Collected([CellData(cell, rows=rows, log_status="success")], [], [], None)
    assert [c.row.image for c in candidates(read)] == ["VI01_s01", "VI01_s05"]
    other = next(c for c in CELLS if c.task == "arp_read")
    assert candidates(Collected([CellData(other, rows=rows)], [], [], None)) == []


def test_window_text_is_joined_with_a_bar_and_newlines_are_escaped() -> None:
    r = row("VI01_s01", 1, 1, 1, window=("first line\nsecond\r\nthird", "next turn"))
    assert window_cell(r) == "first line\\nsecond\\nthird | next turn"
    assert window_cell(row("VI01_s01", 1, 1, 0, window=())) == "(no text)"


def test_the_report_joins_the_sheet_and_the_key_on_row_id(tmp_path: Path) -> None:
    export(collected(EVEN), tmp_path)
    sheet_path, key_path = tmp_path / "plan_label_sheet.csv", tmp_path / "plan_label_key.csv"
    assert arp_report.read_label_agreement(sheet_path, key_path) is None  # labels are empty
    key = {k["row_id"]: k["plan_adopts"] for k in read_csv(key_path)}
    rows = read_csv(sheet_path)
    for r in rows:  # a hand label that follows the rule, except for the first row
        r["label_adopts"] = key[r["row_id"]] if r["row_id"] != "r01" else str(1 - int(key["r01"]))
    with sheet_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(SHEET_COLUMNS), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    agreement = arp_report.read_label_agreement(sheet_path, key_path)
    assert agreement is not None and (agreement.n, agreement.agree) == (60, 59)
    assert agreement.kappa == pytest.approx(0.9667, abs=1e-3)
