"""Tests for scripts/v2/tr_map.py: the blind check sample and Cohen's kappa per part."""

from __future__ import annotations

import codecs
import csv
import hashlib
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from scripts.v2 import tr_map
from scripts.v2.tr_map import (
    COLUMNS,
    MEASURES,
    PARTS,
    SHEET,
    SIZE,
    WORKED_EXAMPLE,
    agreement,
    draw,
    kappa,
    load_codes,
    main,
    status,
)

CODES = Path(__file__).resolve().parents[1] / "docs/paper_v2/tr_map/sealed/codes_v3.jsonl"
KAPPA = Path(__file__).resolve().parents[1] / "docs/paper_v2/tr_map/KAPPA.md"
# The only cells sample writes. Spelled out, not imported, so a change to tr_map.GIVEN fails a test.
GIVEN = ("id", "title", "pdf_sha256", "paper_file", "measure")
# The three codes, spelled out for the same reason.
CODE_VALUES = ("yes", "no", "unclear")
# _projection of the committed sheet at 9c86baa. A changed id, title, hash, paper file or measure
# cell changes it. A filled code cell or a byte order mark does not.
PROJECTION_SHA256 = "7493d3999ceab38d58098f415ce9599b184be69577b3c52210c36fb46264e351"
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


def _projection(sheet: Path) -> str:
    """sha256 of the sheet projected onto GIVEN. csv.DictReader parses the sheet from utf-8-sig,
    so a byte order mark changes nothing. Each row, in file order, gives the list of its GIVEN
    cells in GIVEN order (None for a missing cell). json.dumps joins those lists into one list
    with ensure_ascii=False and separators (",", ":"), and its UTF-8 bytes are hashed."""
    with sheet.open(newline="", encoding="utf-8-sig") as fh:
        rows = [[row.get(column) for column in GIVEN] for row in csv.DictReader(fh)]
    text = json.dumps(rows, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _sheet_problems(sheet: Path, kappa_md: Path, codes: Path, scratch: Path) -> list[str]:
    """The names of the checks that the sheet fails. The existence of kappa_md marks the state
    after coding. Both states: the draw, the header, the ids in order, the measures and the
    projection pin. Before: no cell outside GIVEN is filled. After: every code cell is yes, no or
    unclear in any case, and kappa_md equals the file that agreement writes now into scratch."""
    loaded = load_codes(codes)
    drawn = draw(loaded)
    measures = json.loads(MEASURES.read_text(encoding="utf-8"))
    with sheet.open(newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        rows = list(reader)
    checks: dict[str, bool] = {
        "draw": (len(loaded) == 49 and len(drawn) == SIZE == len(set(drawn))
                 and drawn == sorted(drawn) and WORKED_EXAMPLE in loaded
                 and WORKED_EXAMPLE not in drawn),
        "header": reader.fieldnames == COLUMNS,
        "ids": [row.get("id") for row in rows] == drawn,
        "measures": (sorted(measures) == drawn
                     and all(row.get("measure") == measures.get(row.get("id")) for row in rows)),
        "projection": _projection(sheet) == PROJECTION_SHA256,
    }
    if kappa_md.exists():
        out = scratch / "kappa_from_agreement.md"
        checks["code cells"] = all(str(row.get(f"{part}_code")).strip().lower() in CODE_VALUES
                                   for row in rows for part in PARTS)
        checks["KAPPA.md"] = (agreement(codes, sheet, out) == 0
                              and out.read_bytes() == kappa_md.read_bytes())
    else:
        checks["no code"] = not any(value for row in rows for name, value in row.items()
                                    if name not in GIVEN)
    return [name for name, passed in checks.items() if not passed]


def test_the_committed_sheet_passes_the_checks_of_its_state(tmp_path: Path) -> None:
    """Before KAPPA.md exists the sheet holds no code. The second coder then fills the code
    cells in place and writes KAPPA.md with the kappa command, and the sheet must agree with it."""
    assert _sheet_problems(SHEET, KAPPA, CODES, tmp_path) == []


@pytest.mark.parametrize(("state", "column", "value", "failed"), [
    ("before", None, "", []),
    ("before", "P2_code", "yes", ["no code"]),
    ("before", "title", "another title", ["projection"]),
    ("before", "measure", "another measure", ["measures", "projection"]),
    ("after", None, "", []),
    ("after", "title", "another title", ["projection"]),
    ("after", "P2_code", "another code", ["KAPPA.md"]),
    ("after", "P2_code", "maybe", ["code cells", "KAPPA.md"]),
])
def test_the_sheet_checks_on_a_copy_of_the_sheet_before_and_after_coding(
        tmp_path: Path, state: str, column: str | None, value: str, failed: list[str]) -> None:
    """The codes are fixtures on the 49 real ids, so the draw is the committed one and no sealed
    code is read. After coding, the copy is saved as a spreadsheet saves CSV UTF-8 (a byte order
    mark, LF line ends, codes in any case), and KAPPA.md is written before the change to the
    fourth paper."""
    codes = tmp_path / "codes.jsonl"
    codes.write_text("".join(
        json.dumps({"id": pid, "parts": {part: {"code": CODE_VALUES[(i * j) % 3]}
                                          for j, part in enumerate(PARTS)}}) + "\n"
        for i, pid in enumerate(load_codes(CODES))), encoding="utf-8")
    (tmp_path / "copy").mkdir()
    sheet, kappa_md = tmp_path / "copy" / "blind_sheet.csv", tmp_path / "copy" / "KAPPA.md"
    header, *rows = _read_table(SHEET)
    saved = {"encoding": "utf-8-sig", "lineterminator": "\n"} if state == "after" else {}
    if state == "after":
        for i, row in enumerate(rows):
            for j, part in enumerate(PARTS):
                row[header.index(f"{part}_code")] = ("Yes", "no ", "UNCLEAR")[(i + j) % 3]
            row[header.index("notes")] = "coded"
        _write_table(sheet, [header, *rows], **saved)
        assert agreement(codes, sheet, kappa_md) == 0
    if column is not None:
        cell = header.index(column)
        rows[3][cell] = value if value != "another code" else next(
            code for code in CODE_VALUES if code != rows[3][cell].strip().lower())
    _write_table(sheet, [header, *rows], **saved)
    assert _sheet_problems(sheet, kappa_md, codes, tmp_path) == failed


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


def _read_table(sheet: Path) -> list[list[str]]:
    with sheet.open(newline="", encoding="utf-8") as fh:
        return list(csv.reader(fh))


def _write_table(sheet: Path, table: list[list[str]], delimiter: str = ",",
                 encoding: str = "utf-8", lineterminator: str = "\r\n") -> None:
    with sheet.open("w", newline="", encoding=encoding) as fh:
        csv.writer(fh, delimiter=delimiter, lineterminator=lineterminator).writerows(table)


def _kappa(codes: Path, sheet: Path) -> int:
    return main(["kappa", "--codes", str(codes), "--sheet", str(sheet)])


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


def test_kappa_command_names_an_out_file_in_a_missing_folder(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    codes, sheet, _ = _world(tmp_path)
    out = tmp_path / "missing" / "KAPPA.md"
    assert main(["kappa", "--codes", str(codes), "--sheet", str(sheet), "--out", str(out)]) == 1
    assert not out.parent.exists()
    assert capsys.readouterr().out.splitlines()[-1].startswith(f"FAIL cannot write {out}: ")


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


def test_kappa_command_reads_a_sheet_with_a_byte_order_mark(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Excel saves "CSV UTF-8" with a byte order mark."""
    codes, sheet, _ = _world(tmp_path)
    assert _kappa(codes, sheet) == 0
    plain = capsys.readouterr().out
    sheet.write_bytes(codecs.BOM_UTF8 + sheet.read_bytes())
    assert _kappa(codes, sheet) == 0
    assert capsys.readouterr().out == plain


@pytest.mark.parametrize(("defect", "lacking"), [
    ("separated by ;", "id, P1_code, P2_code, P3_code, P4_code, P5_code"),
    ("no id", "id"),
    ("no P3_code", "P3_code"),
])
def test_kappa_command_names_the_columns_the_header_lacks(
        tmp_path: Path, capsys: pytest.CaptureFixture[str], defect: str, lacking: str) -> None:
    codes, sheet, _ = _world(tmp_path)
    table = _read_table(sheet)
    if defect == "separated by ;":
        _write_table(sheet, table, delimiter=";")
    else:
        table[0][table[0].index(defect.removeprefix("no "))] = "renamed"
        _write_table(sheet, table)
    assert _kappa(codes, sheet) == 1
    assert capsys.readouterr().out.splitlines() == [
        f"FAIL the sheet header lacks the columns {lacking}"]


@pytest.mark.parametrize("empty", [0, 2])
def test_kappa_command_names_a_column_twice_in_the_header(
        tmp_path: Path, capsys: pytest.CaptureFixture[str], empty: int) -> None:
    """A second P2_code column, coded otherwise. A dict of cells would let it win in silence.
    Empty trailing columns do not hide it, and the FAIL line does not name them."""
    codes, sheet, _ = _world(tmp_path)
    header, *rows = _read_table(sheet)
    pad = [""] * empty
    _write_table(sheet, [[*header, "P2_code", *pad], *([*row, "unclear", *pad] for row in rows)])
    assert _kappa(codes, sheet) == 1
    assert capsys.readouterr().out.splitlines() == [
        "FAIL the sheet header repeats the columns 'P2_code'"]


def test_kappa_command_reads_a_sheet_with_empty_trailing_columns(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A spreadsheet export can add empty columns after the last named one. kappa never reads
    them, so two of them must not stop the check."""
    codes, sheet, _ = _world(tmp_path)
    assert _kappa(codes, sheet) == 0
    plain = capsys.readouterr().out
    header, *rows = _read_table(sheet)
    _write_table(sheet, [[*header, "", ""], *([*row, "", ""] for row in rows)])
    assert _kappa(codes, sheet) == 0
    assert capsys.readouterr().out == plain


@pytest.mark.parametrize("change", [-1, 1])
def test_kappa_command_names_a_row_with_another_number_of_cells(
        tmp_path: Path, capsys: pytest.CaptureFixture[str], change: int) -> None:
    codes, sheet, _ = _world(tmp_path)
    table = _read_table(sheet)
    table[5] = table[5][:-1] if change < 0 else [*table[5], "x"]  # row 6, the header is row 1
    _write_table(sheet, table)
    assert _kappa(codes, sheet) == 1
    assert capsys.readouterr().out.splitlines() == [
        f"FAIL row 6 has {len(COLUMNS) + change} cells, the header has {len(COLUMNS)}"]


def test_kappa_command_names_an_id_on_two_rows(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A second row for one id, coded otherwise. A dict of rows would let it win in silence."""
    codes, sheet, drawn = _world(tmp_path)
    table = _read_table(sheet)
    repeat = list(table[1])
    for part in PARTS:
        repeat[table[0].index(f"{part}_code")] = "unclear"
    _write_table(sheet, [*table, repeat])
    assert _kappa(codes, sheet) == 1
    assert capsys.readouterr().out.splitlines() == [
        f"FAIL the id {drawn[0]} occurs on rows 2 and {len(table) + 1}"]


def _rewrite_codes(codes: Path, change: Callable[[dict[str, Any]], None]) -> None:
    rows = [json.loads(line) for line in codes.read_text(encoding="utf-8").splitlines()]
    for row in rows:
        change(row)
    codes.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


@pytest.mark.parametrize("entry", [
    {"code": "a sealed value"}, {"code": ""}, {"code": None}, {"code": 1}, {}, "no P4"])
def test_kappa_command_names_a_bad_sealed_code_without_its_value(
        tmp_path: Path, capsys: pytest.CaptureFixture[str], entry: dict[str, Any] | str) -> None:
    """The second coder runs kappa, so a FAIL line names the id and the part, never the code."""
    codes, sheet, drawn = _world(tmp_path)

    def spoil(row: dict[str, Any]) -> None:
        if row["id"] == drawn[3] and entry == "no P4":
            del row["parts"]["P4"]
        elif row["id"] == drawn[3]:
            row["parts"]["P4"] = entry

    _rewrite_codes(codes, spoil)
    assert _kappa(codes, sheet) == 1
    out = capsys.readouterr().out
    assert out.splitlines() == [
        f"FAIL the sealed code of {drawn[3]} P4 is not one of yes, no, unclear"]
    assert "a sealed value" not in out


def test_kappa_command_reads_sealed_codes_in_any_case(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    codes, sheet, _ = _world(tmp_path)
    assert _kappa(codes, sheet) == 0
    lower = capsys.readouterr().out
    cased = {"yes": " Yes", "no": "NO ", "unclear": "Unclear"}

    def recase(row: dict[str, Any]) -> None:
        for entry in row["parts"].values():
            entry["code"] = cased[entry["code"]]

    _rewrite_codes(codes, recase)
    assert _kappa(codes, sheet) == 0
    assert capsys.readouterr().out == lower


@pytest.mark.parametrize("defect", ["no file", "not UTF-8", "a cell over the csv field limit"])
def test_kappa_command_fails_on_a_sheet_it_cannot_read(
        tmp_path: Path, capsys: pytest.CaptureFixture[str], defect: str) -> None:
    codes, sheet, _ = _world(tmp_path)
    if defect == "no file":
        sheet.unlink()
    elif defect == "not UTF-8":  # Excel "CSV" without UTF-8 writes Windows-1252
        sheet.write_bytes(sheet.read_bytes() + "na\u00efve\r\n".encode("cp1252"))
    else:
        sheet.write_text(sheet.read_text(encoding="utf-8") + "x" * 200_000 + "\r\n",
                         encoding="utf-8")
    assert _kappa(codes, sheet) == 1
    out = capsys.readouterr().out.splitlines()
    assert len(out) == 1 and out[0].startswith(f"FAIL cannot read the sheet {sheet}: ")


@pytest.mark.parametrize("defect", ["no file", "not JSON", "a row with no id", "too few ids"])
def test_kappa_command_fails_on_codes_it_cannot_draw_from(
        tmp_path: Path, capsys: pytest.CaptureFixture[str], defect: str) -> None:
    codes, sheet, _ = _world(tmp_path)
    lines = codes.read_text(encoding="utf-8").splitlines(keepends=True)
    if defect == "no file":
        codes.unlink()
    elif defect == "not JSON":
        codes.write_text("{" + "".join(lines), encoding="utf-8")
    elif defect == "a row with no id":
        codes.write_text("".join(lines) + json.dumps({"parts": {}}) + "\n", encoding="utf-8")
    else:
        codes.write_text("".join(lines[:SIZE]), encoding="utf-8")
    assert _kappa(codes, sheet) == 1
    out = capsys.readouterr().out.splitlines()
    assert len(out) == 1 and out[0].startswith(f"FAIL cannot draw the sample from {codes}: ")


@pytest.mark.parametrize("command", ["kappa", "sample"])
def test_both_commands_refuse_an_id_on_two_lines_of_the_codes(
        tmp_path: Path, capsys: pytest.CaptureFixture[str], command: str) -> None:
    """A second line for one id, coded otherwise. A dict of codes would let it win in silence."""
    codes, sheet, drawn = _world(tmp_path)
    lines = codes.read_text(encoding="utf-8").splitlines()
    first = 1 + [json.loads(line)["id"] for line in lines].index(drawn[0])
    repeat = json.dumps({"id": drawn[0], "parts": {p: {"code": "unclear"} for p in PARTS}})
    codes.write_text("".join(f"{line}\n" for line in [*lines, repeat]), encoding="utf-8")
    reason = (f"cannot draw the sample from {codes}: the id {drawn[0]} occurs on lines {first}"
              f" and {len(lines) + 1}")
    if command == "kappa":
        assert _kappa(codes, sheet) == 1
        assert capsys.readouterr().out.splitlines() == [f"FAIL {reason}"]
    else:
        measures, sheet = tmp_path / "measures.json", tmp_path / "new_sheet.csv"
        measures.write_text(json.dumps({pid: f"measure {pid}" for pid in drawn}),
                            encoding="utf-8")
        assert main(["sample", "--codes", str(codes), "--sheet", str(sheet), "--measures",
                     str(measures), "--library", str(_library(tmp_path, drawn))]) == 1
        assert not sheet.exists()
        assert capsys.readouterr().err.splitlines() == [f"tr_map.py: {reason}"]


def test_the_default_codes_file_is_codes_v3(monkeypatch: pytest.MonkeyPatch) -> None:
    """The module constant and the kappa command line. The test reads no code from the file."""
    assert CODES.is_file() and tr_map.CODES == CODES
    received: list[Path] = []

    def record(codes: Path, sheet: Path, out: Path | None) -> int:
        received.append(codes)
        return 0

    monkeypatch.setattr(tr_map, "agreement", record)
    assert main(["kappa"]) == 0
    assert received == [CODES]


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig"])
def test_sample_refuses_to_overwrite_a_coded_sheet(
        tmp_path: Path, capsys: pytest.CaptureFixture[str], encoding: str) -> None:
    """The measures and the library cover the draw, so only the overwrite guard can refuse.
    Excel saves "CSV UTF-8" with a byte order mark, and the guard must still see the code."""
    codes, _, drawn = _world(tmp_path)
    measures, sheet = tmp_path / "measures.json", tmp_path / "coded_sheet.csv"
    measures.write_text(json.dumps({pid: f"measure {pid}" for pid in drawn}), encoding="utf-8")
    table = [list(COLUMNS), *([pid, *[""] * (len(COLUMNS) - 1)] for pid in drawn)]
    table[1][COLUMNS.index("P1_code")] = "yes"
    _write_table(sheet, table, encoding=encoding)
    before = sheet.read_bytes()
    assert main(["sample", "--codes", str(codes), "--sheet", str(sheet), "--measures",
                 str(measures), "--library", str(_library(tmp_path, drawn))]) == 1
    assert sheet.read_bytes() == before
    assert "refusing to overwrite" in capsys.readouterr().err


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


@pytest.mark.parametrize("defect", ["not JSON", "not an object"])
def test_sample_names_a_measures_file_it_cannot_read(
        tmp_path: Path, capsys: pytest.CaptureFixture[str], defect: str) -> None:
    """A list of the drawn ids holds each id, so only the check for an object can refuse it."""
    codes, _, drawn = _world(tmp_path)
    measures, sheet = tmp_path / "measures.json", tmp_path / "new_sheet.csv"
    measures.write_text("{" if defect == "not JSON" else json.dumps(drawn), encoding="utf-8")
    assert main(["sample", "--codes", str(codes), "--sheet", str(sheet), "--measures",
                 str(measures), "--library", str(_library(tmp_path, drawn))]) == 1
    assert not sheet.exists()
    err = capsys.readouterr().err.splitlines()
    assert len(err) == 1 and str(measures) in err[0]


@pytest.mark.parametrize(("cell", "measure", "meta"), [
    ("measure", "", None),
    ("measure", None, None),
    ("measure", 5, None),
    ("measure", "  ", None),
    ("title", "named", {"sha256": "sha"}),
    ("title", "named", {"title": "", "sha256": "sha"}),
    ("pdf_sha256", "named", {"title": "title"}),
    ("pdf_sha256", "named", {"title": "title", "sha256": None}),
])
def test_sample_refuses_a_drawn_cell_with_no_text(
        tmp_path: Path, capsys: pytest.CaptureFixture[str], cell: str, measure: object,
        meta: dict[str, object] | None) -> None:
    """A measure that is not non empty text, or a meta.json with no non empty title or sha256,
    would write a blank or wrong cell."""
    codes, _, drawn = _world(tmp_path)
    library = _library(tmp_path, drawn)
    if meta is not None:
        (library / drawn[2] / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    measures, sheet = tmp_path / "measures.json", tmp_path / "new_sheet.csv"
    measures.write_text(json.dumps({**{pid: f"measure {pid}" for pid in drawn}, drawn[2]: measure}),
                        encoding="utf-8")
    assert main(["sample", "--codes", str(codes), "--sheet", str(sheet), "--measures",
                 str(measures), "--library", str(library)]) == 1
    assert not sheet.exists()
    assert capsys.readouterr().err.splitlines() == [
        f"tr_map.py: no non empty text for {drawn[2]} {cell}, refusing to write a sheet"]


@pytest.mark.parametrize("defect", ["no file", "not JSON", "not an object"])
def test_sample_names_a_meta_json_it_cannot_read(
        tmp_path: Path, capsys: pytest.CaptureFixture[str], defect: str) -> None:
    codes, _, drawn = _world(tmp_path)
    library = _library(tmp_path, drawn)
    meta = library / drawn[2] / "meta.json"
    if defect == "no file":
        meta.unlink()
    else:
        meta.write_text("{" if defect == "not JSON" else json.dumps(["title", "sha"]),
                        encoding="utf-8")
    measures, sheet = tmp_path / "measures.json", tmp_path / "new_sheet.csv"
    measures.write_text(json.dumps({pid: f"measure {pid}" for pid in drawn}), encoding="utf-8")
    assert main(["sample", "--codes", str(codes), "--sheet", str(sheet), "--measures",
                 str(measures), "--library", str(library)]) == 1
    assert not sheet.exists()
    err = capsys.readouterr().err.splitlines()
    assert len(err) == 1 and str(meta) in err[0]


def test_sample_names_a_sheet_in_a_missing_folder(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """sample does not make the folder, as kappa --out does not."""
    codes, _, drawn = _world(tmp_path)
    measures, sheet = tmp_path / "measures.json", tmp_path / "missing" / "new_sheet.csv"
    measures.write_text(json.dumps({pid: f"measure {pid}" for pid in drawn}), encoding="utf-8")
    assert main(["sample", "--codes", str(codes), "--sheet", str(sheet), "--measures",
                 str(measures), "--library", str(_library(tmp_path, drawn))]) == 1
    assert not sheet.parent.exists()
    err = capsys.readouterr().err.splitlines()
    assert len(err) == 1 and err[0].startswith(f"tr_map.py: cannot write {sheet}: ")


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


def test_sample_rewrites_a_sheet_with_a_byte_order_mark_that_holds_only_its_own_cells(
        tmp_path: Path) -> None:
    """Excel saves "CSV UTF-8" with a byte order mark. The overwrite guard must still read the
    first column as id."""
    command, sheet, _ = _fresh_sheet(tmp_path)
    fresh = sheet.read_bytes()
    sheet.write_bytes(codecs.BOM_UTF8 + fresh)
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


@pytest.mark.parametrize("defect", ["not UTF-8", "a cell over the csv field limit", "a folder"])
def test_sample_refuses_to_overwrite_a_sheet_it_cannot_read(
        tmp_path: Path, capsys: pytest.CaptureFixture[str], defect: str) -> None:
    """A sheet that cannot be read may hold codes."""
    command, sheet, _ = _fresh_sheet(tmp_path)
    if defect == "not UTF-8":  # Excel "CSV" without UTF-8 writes Windows-1252
        sheet.write_bytes(sheet.read_bytes() + "na\u00efve\r\n".encode("cp1252"))
    elif defect == "a cell over the csv field limit":
        sheet.write_text(sheet.read_text(encoding="utf-8") + "x" * 200_000 + "\r\n",
                         encoding="utf-8")
    else:
        sheet.unlink()
        sheet.mkdir()
    before = sheet.read_bytes() if sheet.is_file() else None
    assert main(command) == 1
    assert (sheet.read_bytes() if sheet.is_file() else None) == before
    err = capsys.readouterr().err.splitlines()
    assert len(err) == 1 and err[0].startswith(f"tr_map.py: cannot read {sheet}: ")


def test_sample_takes_every_measure_from_the_measures_file(tmp_path: Path) -> None:
    _, sheet, drawn = _fresh_sheet(tmp_path)
    with sheet.open(newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert rows == [{**dict.fromkeys(COLUMNS, ""), "id": pid, "title": f"title {pid}",
                     "pdf_sha256": f"sha {pid}", "measure": f"measure {pid}",
                     "paper_file": f"docs/research/literature/{pid}/paper.txt"} for pid in drawn]
