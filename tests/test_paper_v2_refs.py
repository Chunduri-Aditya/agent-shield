"""The reference entries of the v2 draft: scripts/v2/paper_v2_refs.py writes the authors and the
address of each arXiv entry from the literature library.

The tests build a small library and a small draft under tmp_path. One test reads the real draft
and the real library, and it skips when the library is absent, as it is outside the main
checkout.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.v2 import paper_v2_refs as refs

REPO = Path(__file__).resolve().parent.parent
NAMES = [f"Name {letter}" for letter in "ABCDEFGHIJ"]
TOP = "# Title\n\nText.\n\n## References\n\n"  # the entries start on line 7


def _paper(
    library: Path,
    paper: str,
    authors: list[str],
    published: str = "2026-01-02",
    title: str = "A Title",
) -> None:
    folder = library / paper
    folder.mkdir(parents=True)
    meta = {"authors": authors, "published": published, "title": title}
    (folder / "meta.json").write_text(json.dumps(meta), encoding="utf-8")


def _draft(root: Path, *entries: str) -> Path:
    path = root / refs.DRAFT
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(TOP + "".join(f"{entry}\n" for entry in entries), encoding="utf-8")
    return path


def _entry(
    paper: str, authors: str = "Name A et al.", year: str = "2026", title: str = "A Title"
) -> str:
    return f"- [{paper}] {authors} ({year}). *{title}.* arXiv {paper}."


def _filled(paper: str, authors: str, year: str = "2026", title: str = "A Title") -> str:
    return _entry(paper, authors, year, title) + f" https://arxiv.org/abs/{paper}"


@pytest.mark.parametrize(
    ("count", "written"),
    [
        (1, "Name A"),
        (2, "Name A and Name B"),
        (3, "Name A, Name B and Name C"),
        (7, "Name A, Name B, Name C, Name D, Name E, Name F and Name G"),
        (8, "Name A, Name B, Name C, Name D, Name E, Name F, ... Name H"),
        (10, "Name A, Name B, Name C, Name D, Name E, Name F, ... Name J"),
    ],
)
def test_the_author_part_follows_rule_15_of_the_style_sheet(count: int, written: str) -> None:
    assert refs.names(NAMES[:count]) == written


def test_fill_writes_the_authors_and_the_address_and_keeps_everything_else(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    library = tmp_path / "library"
    _paper(library, "2601.00001", NAMES[:8])
    _paper(library, "2601.00002", ["José García-López", "Jan Dubiński"], title="Two\n  Words")
    web = "- [web-site] Org (2025). *Page.* https://example.org/page"
    draft = _draft(
        tmp_path,
        _entry("2601.00001"),
        _entry("2601.00002", "José García-López", "2025", "Two Words"),
        web,
    )
    assert refs.fill(tmp_path, library) == 0
    lines = draft.read_text(encoding="utf-8").split("\n")
    assert lines[:6] == TOP.split("\n")[:6]
    assert lines[6:] == [
        _filled("2601.00001", "Name A, Name B, Name C, Name D, Name E, Name F, ... Name H"),
        _filled("2601.00002", "José García-López and Jan Dubiński", "2025", "Two Words"),
        web,
        "",
    ]
    out = capsys.readouterr().out.splitlines()
    assert [line.split(": ", 1)[0] for line in out] == [f"{refs.DRAFT}:7", f"{refs.DRAFT}:8"]


def test_fill_is_idempotent(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    library = tmp_path / "library"
    _paper(library, "2601.00001", NAMES[:2])
    draft = _draft(tmp_path, _entry("2601.00001"))
    refs.fill(tmp_path, library)
    once = draft.read_bytes()
    capsys.readouterr()
    assert refs.fill(tmp_path, library) == 0
    assert draft.read_bytes() == once
    assert capsys.readouterr().out == ""


def test_check_exits_one_for_each_kind_of_difference_and_zero_after_fill(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    library = tmp_path / "library"
    _paper(library, "2601.00001", NAMES[:1])
    _paper(library, "2601.00002", NAMES[:1], published="2026-03-04")
    _paper(library, "2601.00003", NAMES[:1], title="The Metadata Title")
    _draft(
        tmp_path,
        _entry("2601.00001"),
        _filled("2601.00002", "Name A", year="2025"),
        _filled("2601.00003", "Name A", title="The Draft Title"),
    )
    assert refs.check(tmp_path, library) == 1
    out = capsys.readouterr().out
    assert f"{refs.DRAFT}:7: [2601.00001] fill would write: " in out
    assert f"{refs.DRAFT}:8: [2601.00002] year 2025, published 2026" in out
    assert (
        f"{refs.DRAFT}:9: [2601.00003] title 'The Draft Title', metadata 'The Metadata Title'"
        in out
    )

    refs.fill(tmp_path, library)  # fill keeps the year and the title of the draft
    assert refs.check(tmp_path, library) == 1
    assert "fill would write" not in capsys.readouterr().out

    _draft(tmp_path, _filled("2601.00001", "Name A"))
    assert refs.check(tmp_path, library) == 0
    assert capsys.readouterr().out.startswith("OK: ")


@pytest.mark.parametrize(
    ("entry", "meta", "message"),
    [
        ("- [2601.00001] Name A 2026. A Title.", NAMES[:1], "is not an arXiv entry"),
        ("- [2601.00009] Name A (2026). *A Title.* arXiv 2601.00009.", NAMES[:1], "has no"),
        (_entry("2601.00001"), [], "holds no list of authors"),
        (_entry("2601.00001"), [" "], "holds no list of authors"),
    ],
)
def test_fill_stops_with_the_line_and_the_id_and_writes_nothing(
    tmp_path: Path, entry: str, meta: list[str], message: str
) -> None:
    library = tmp_path / "library"
    _paper(library, "2601.00001", meta)
    _paper(library, "2601.00002", NAMES[:1])
    draft = _draft(tmp_path, _entry("2601.00002"), entry)
    before = draft.read_bytes()
    paper = "2601.00009" if "00009" in entry else "2601.00001"
    with pytest.raises(refs.RefsError, match=rf"^{refs.DRAFT}:8: \[{paper}\].*{message}"):
        refs.fill(tmp_path, library)
    assert draft.read_bytes() == before


def test_the_command_exits_one_with_the_message_on_a_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _draft(tmp_path, _entry("2601.00001"))
    monkeypatch.setattr(refs, "REPO", tmp_path)
    assert refs.main(["fill", "--library", str(tmp_path / "absent")]) == 1
    assert "[2601.00001] has no" in capsys.readouterr().err


def test_the_committed_entries_are_what_fill_writes() -> None:
    library = REPO / refs.LIBRARY
    if not library.is_dir():
        pytest.skip(f"the literature library ({refs.LIBRARY}) is local and not in git")
    assert refs.check(REPO, library) == 0
