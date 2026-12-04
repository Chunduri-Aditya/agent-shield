"""Tests for scripts/v2/tr_map.py: the blind check sample and Cohen's kappa per part."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from scripts.v2.tr_map import (
    COLUMNS,
    MEASURES,
    PARTS,
    SHEET,
    SIZE,
    WORKED_EXAMPLE,
    draw,
    kappa,
    load_codes,
    main,
    status,
)

CODES = Path(__file__).resolve().parents[1] / "docs/paper_v2/tr_map/sealed/codes_v2.jsonl"


def test_the_committed_sheet_holds_the_drawn_sample_with_no_code() -> None:
    codes = load_codes(CODES)
    drawn = draw(codes)
    assert len(codes) == 49 and len(drawn) == SIZE == len(set(drawn))
    assert WORKED_EXAMPLE in codes and WORKED_EXAMPLE not in drawn
    assert drawn == sorted(drawn)
    with SHEET.open(newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        rows = list(reader)
    assert reader.fieldnames == COLUMNS
    assert [row["id"] for row in rows] == drawn
    assert all(row[f"{p}_{f}"] == "" for row in rows for p in PARTS
               for f in ("code", "quote", "line", "note"))
    measures = json.loads(MEASURES.read_text(encoding="utf-8"))
    assert sorted(measures) == drawn
    assert all(row["measure"] == measures[row["id"]] for row in rows)


def test_kappa_on_hand_computed_cases() -> None:
    # 20 papers: Claude 5 yes and 15 no; the second coder agrees on 4 yes and 13 no.
    # observed 17/20 = 0.85, expected (5*6 + 15*14)/400 = 0.6, kappa 0.25/0.4 = 0.625.
    a = ["yes"] * 5 + ["no"] * 15
    b = ["yes"] * 4 + ["no"] + ["yes"] * 2 + ["no"] * 13
    observed, expected, value = kappa(a, b)
    assert (round(observed, 3), round(expected, 3), round(value or 0, 3)) == (0.85, 0.6, 0.625)
    assert kappa(["yes", "no"] * 10, ["yes"] * 10 + ["no"] * 10)[2] == 0.0
    assert kappa(a, a)[2] == 1.0
    assert kappa(["no"] * 20, ["no"] * 20) == (1.0, 1.0, None)


def test_status_follows_the_gate() -> None:
    assert [status(0.8), status(0.799), status(None)] == ["pass", "below", "undefined"]


def _world(tmp_path: Path) -> tuple[Path, Path, list[str]]:
    ids = [WORKED_EXAMPLE] + [f"2601.{n:05d}" for n in range(30)]
    codes = tmp_path / "codes.jsonl"
    codes.write_text("".join(json.dumps({
        "id": pid, "measure": "m", "parts": {p: {"code": "yes" if n % 3 else "no"} for p in PARTS},
    }) + "\n" for n, pid in enumerate(ids)), encoding="utf-8")
    drawn = draw(ids)
    sheet = tmp_path / "sheet.csv"
    _write_sheet(sheet, drawn, load_codes(codes))
    return codes, sheet, drawn


def _write_sheet(sheet: Path, ids: list[str], codes: dict[str, dict]) -> None:
    with sheet.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS)
        writer.writeheader()
        for pid in ids:
            row = dict.fromkeys(COLUMNS, "")
            row["id"] = pid
            parts = codes.get(pid, {"parts": {p: {"code": "no"} for p in PARTS}})["parts"]
            row.update({f"{p}_code": parts[p]["code"] for p in PARTS})
            writer.writerow(row)


def test_kappa_command_reports_every_part(tmp_path: Path,
                                          capsys: pytest.CaptureFixture[str]) -> None:
    codes, sheet, _ = _world(tmp_path)
    out = tmp_path / "KAPPA.md"
    assert main(["kappa", "--codes", str(codes), "--sheet", str(sheet), "--out", str(out)]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert [line.split(" | ")[0] for line in lines[2:7]] == [f"| {p}" for p in PARTS]
    assert lines[-1].startswith("KAPPA SUMMARY: ")
    assert out.read_text(encoding="utf-8").splitlines() == lines


@pytest.mark.parametrize("defect", ["bad code", "swapped id"])
def test_kappa_command_refuses_a_bad_sheet(tmp_path: Path, capsys: pytest.CaptureFixture[str],
                                           defect: str) -> None:
    codes, sheet, drawn = _world(tmp_path)
    loaded = load_codes(codes)
    if defect == "bad code":
        loaded[drawn[0]] = {"parts": {p: {"code": "maybe"} for p in PARTS}}
        _write_sheet(sheet, drawn, loaded)
        expected = f"FAIL {drawn[0]} P1: code 'maybe'"
    else:
        outside = next(i for i in loaded if i not in drawn and i != WORKED_EXAMPLE)
        _write_sheet(sheet, [outside, *drawn[1:]], loaded)
        expected = "FAIL the sheet ids differ from the drawn sample"
    assert main(["kappa", "--codes", str(codes), "--sheet", str(sheet)]) == 1
    assert any(line.startswith(expected) for line in capsys.readouterr().out.splitlines())


def test_sample_refuses_to_overwrite_a_coded_sheet(tmp_path: Path) -> None:
    codes, sheet, _ = _world(tmp_path)
    library = tmp_path / "library"
    library.mkdir()
    assert main(["sample", "--codes", str(codes), "--sheet", str(sheet),
                 "--library", str(library)]) == 1
