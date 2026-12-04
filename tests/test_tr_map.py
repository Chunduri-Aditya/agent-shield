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

CODES = Path(__file__).resolve().parents[1] / "docs/paper_v2/tr_map/sealed/codes_v3.jsonl"
# The only cells sample writes. Spelled out, not imported, so a change to tr_map.GIVEN fails a test.
GIVEN = ("id", "title", "pdf_sha256", "paper_file", "measure")
# Hand computed cases, one per part: Claude's codes, then the second coder's, by position in the
# drawn sample of _world. Both sides change from part to part, so the kappa command test fails
# when the command reads P1 for every part.
CASES: dict[str, tuple[list[str], list[str]]] = {
    # Agreement on 10 yes and 10 no: observed 1, expected (10*10 + 10*10)/400 = 0.5, kappa 1.
    "P1": (["yes"] * 10 + ["no"] * 10, ["yes"] * 10 + ["no"] * 10),
    # Claude 5 yes and 15 no, the second coder 6 yes and 14 no, agreeing on 4 yes and 13 no:
    # observed 17/20 = 0.85, expected (5*6 + 15*14)/400 = 0.6, kappa 0.25/0.4 = 0.625.
    "P2": (["yes"] * 5 + ["no"] * 15, ["yes"] * 4 + ["no"] + ["yes"] * 2 + ["no"] * 13),
    # Agreements 6 yes, 8 no and 1 unclear of 20, marginals 7, 11, 2 and 8, 10, 2:
    # observed 15/20 = 0.75, expected (7*8 + 11*10 + 2*2)/400 = 170/400 = 0.425,
    # kappa (0.75 - 0.425)/(1 - 0.425) = 0.325/0.575 = 0.5652.
    "P3": (["yes"] * 7 + ["no"] * 11 + ["unclear"] * 2,
           ["yes"] * 6 + ["no"] + ["yes"] * 2 + ["no"] * 8 + ["unclear", "no", "unclear"]),
    # One code on both sides: observed 1, expected 400/400 = 1, kappa undefined.
    "P4": (["no"] * 20, ["no"] * 20),
    # Agreement on 2 yes, 16 no and 2 unclear: expected (2*2 + 16*16 + 2*2)/400 = 0.66, kappa 1.
    "P5": (["yes"] * 2 + ["no"] * 16 + ["unclear"] * 2,
           ["yes"] * 2 + ["no"] * 16 + ["unclear"] * 2),
}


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
    assert [(row["id"], k) for row in rows for k, v in row.items() if k not in GIVEN and v] == []
    measures = json.loads(MEASURES.read_text(encoding="utf-8"))
    assert sorted(measures) == drawn
    assert all(row["measure"] == measures[row["id"]] for row in rows)


def test_kappa_on_hand_computed_cases() -> None:
    a, b = CASES["P2"]
    observed, expected, value = kappa(a, b)
    assert (round(observed, 3), round(expected, 3), round(value or 0, 3)) == (0.85, 0.6, 0.625)
    observed, expected, value = kappa(*CASES["P3"])
    assert (round(observed, 4), round(expected, 4), round(value or 0, 4)) == (0.75, 0.425, 0.5652)
    assert kappa(["yes", "no"] * 10, ["yes"] * 10 + ["no"] * 10)[2] == 0.0
    assert kappa(a, a)[2] == 1.0
    assert kappa(["no"] * 20, ["no"] * 20) == (1.0, 1.0, None)


def test_status_follows_the_gate() -> None:
    assert [status(0.8), status(0.799), status(None)] == ["pass", "below", "undefined"]


def _world(tmp_path: Path) -> tuple[Path, Path, list[str]]:
    ids = [WORKED_EXAMPLE] + [f"2601.{n:05d}" for n in range(30)]
    drawn = draw(ids)
    codes = tmp_path / "codes.jsonl"
    codes.write_text("".join(json.dumps({"id": pid, "measure": "m", "parts": {
        p: {"code": CASES[p][0][drawn.index(pid)] if pid in drawn else "no"} for p in PARTS},
    }) + "\n" for pid in ids), encoding="utf-8")
    sheet = tmp_path / "sheet.csv"
    _write_sheet(sheet, drawn, {pid: {"parts": {p: {"code": CASES[p][1][i]} for p in PARTS}}
                                for i, pid in enumerate(drawn)})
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
    assert lines[2:] == [  # the arithmetic of CASES, rounded to 3 places
        "| P1 | 20 | 1.000 | 0.500 | 1.000 | pass | 10/10/0 | 10/10/0 |",
        "| P2 | 20 | 0.850 | 0.600 | 0.625 | below | 5/15/0 | 6/14/0 |",
        "| P3 | 20 | 0.750 | 0.425 | 0.565 | below | 7/11/2 | 8/10/2 |",
        "| P4 | 20 | 1.000 | 1.000 | undefined | undefined | 0/20/0 | 0/20/0 |",
        "| P5 | 20 | 1.000 | 0.660 | 1.000 | pass | 2/16/2 | 2/16/2 |",
        "KAPPA SUMMARY: 2 pass, 2 below, 1 undefined",
    ]
    assert out.read_text(encoding="utf-8").splitlines() == lines


def test_kappa_command_reads_codes_in_any_case(tmp_path: Path,
                                               capsys: pytest.CaptureFixture[str]) -> None:
    codes, sheet, drawn = _world(tmp_path)
    command = ["kappa", "--codes", str(codes), "--sheet", str(sheet)]
    assert main(command) == 0
    lower = capsys.readouterr().out
    cased = {"yes": "YES", "no": "No", "unclear": "unClear"}
    with sheet.open(newline="", encoding="utf-8") as fh:
        coded = {row["id"]: {"parts": {p: {"code": cased[row[f"{p}_code"]]} for p in PARTS}}
                 for row in csv.DictReader(fh)}
    _write_sheet(sheet, drawn, coded)
    assert main(command) == 0
    assert capsys.readouterr().out == lower


@pytest.mark.parametrize("defect", ["bad code", "bad P5 code", "swapped id"])
def test_kappa_command_refuses_a_bad_sheet(tmp_path: Path, capsys: pytest.CaptureFixture[str],
                                           defect: str) -> None:
    codes, sheet, drawn = _world(tmp_path)
    loaded = load_codes(codes)
    if defect == "bad code":
        loaded[drawn[0]] = {"parts": {p: {"code": "maybe"} for p in PARTS}}
        _write_sheet(sheet, drawn, loaded)
        expected = f"FAIL {drawn[0]} P1: code 'maybe'"
    elif defect == "bad P5 code":
        loaded[drawn[0]]["parts"]["P5"] = {"code": "maybe"}
        _write_sheet(sheet, drawn, loaded)
        expected = f"FAIL {drawn[0]} P5: code 'maybe'"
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


def _library(tmp_path: Path, ids: list[str]) -> Path:
    library = tmp_path / "library"
    for pid in ids:
        (library / pid).mkdir(parents=True)
        (library / pid / "meta.json").write_text(
            json.dumps({"title": f"title {pid}", "sha256": f"sha {pid}"}), encoding="utf-8")
    return library


@pytest.mark.parametrize("defect", ["no file", "one id missing"])
def test_sample_refuses_without_a_measure_for_every_drawn_id(
        tmp_path: Path, capsys: pytest.CaptureFixture[str], defect: str) -> None:
    codes, _, drawn = _world(tmp_path)
    measures, sheet = tmp_path / "measures.json", tmp_path / "new_sheet.csv"
    if defect == "one id missing":
        measures.write_text(json.dumps(dict.fromkeys(drawn[1:], "named")), encoding="utf-8")
    assert main(["sample", "--codes", str(codes), "--sheet", str(sheet), "--measures",
                 str(measures), "--library", str(_library(tmp_path, drawn))]) == 1
    assert not sheet.exists()
    err = capsys.readouterr().err.splitlines()
    assert len(err) == 1 and (str(measures) if defect == "no file" else drawn[0]) in err[0]


def _fresh_sheet(tmp_path: Path) -> tuple[list[str], Path, list[str]]:
    """Run sample on _world with a measure for every drawn id. Return the command, the sheet it
    wrote and the drawn ids."""
    codes, _, drawn = _world(tmp_path)
    measures, sheet = tmp_path / "measures.json", tmp_path / "new_sheet.csv"
    measures.write_text(json.dumps({pid: f"measure {pid}" for pid in drawn}), encoding="utf-8")
    command = ["sample", "--codes", str(codes), "--sheet", str(sheet), "--measures",
               str(measures), "--library", str(_library(tmp_path, drawn))]
    assert main(command) == 0
    return command, sheet, drawn


def test_sample_rewrites_a_sheet_that_holds_only_its_own_cells(tmp_path: Path) -> None:
    command, sheet, _ = _fresh_sheet(tmp_path)
    fresh = sheet.read_bytes()
    edited = fresh.replace(b"title 2601.", b"old title 2601.")
    assert edited != fresh
    sheet.write_bytes(edited)
    assert main(command) == 0
    assert sheet.read_bytes() == fresh


@pytest.mark.parametrize("column", [c for c in COLUMNS if c not in GIVEN] + ["past the header"])
def test_sample_refuses_to_overwrite_a_sheet_with_any_other_cell_filled(
        tmp_path: Path, capsys: pytest.CaptureFixture[str], column: str) -> None:
    command, sheet, _ = _fresh_sheet(tmp_path)
    with sheet.open(newline="", encoding="utf-8") as fh:
        header, *rows = csv.reader(fh)
    if column == "past the header":
        rows[-1].append("x")
    else:
        rows[-1][header.index(column)] = "x"
    with sheet.open("w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerows([header, *rows])
    before = sheet.read_bytes()
    assert main(command) == 1
    assert sheet.read_bytes() == before
    assert str(sheet) in capsys.readouterr().err


def test_sample_takes_every_measure_from_the_measures_file(tmp_path: Path) -> None:
    _, sheet, drawn = _fresh_sheet(tmp_path)
    with sheet.open(newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert rows == [{**dict.fromkeys(COLUMNS, ""), "id": pid, "title": f"title {pid}",
                     "pdf_sha256": f"sha {pid}", "measure": f"measure {pid}",
                     "paper_file": f"docs/research/literature/{pid}/paper.txt"} for pid in drawn]
