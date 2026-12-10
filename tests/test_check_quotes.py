"""scripts/v2/check_quotes.py: every quote marker of a draft matches its source from its line, every
cited id is a library folder, no quote is unmarked, and a source path outside its root or in a
refused folder is never opened. The drafts and sources are synthetic files in tmp_path, except the
parity test, which runs on draft 4 when the literature library is present."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from scripts.v2.check_quotes import main

REPO = Path(__file__).resolve().parents[1]
LIBRARY = Path(os.environ.get("AGENT_SHIELD_LITERATURE", REPO / "docs" / "research" / "literature"))
"""The untracked literature library: AGENT_SHIELD_LITERATURE, else its place in the checkout."""

PAPER = "2401.00001"
SOURCE = "\n".join(
    [
        "Title line of the paper.",
        "Agents follow injected instructions in tool output.",
        "A second sentence sits on line three.",
        *(f"word{k}" for k in range(4, 31)),
    ]
)
"""Line 2 and line 3 hold sentences, line k from 4 to 30 holds the single token word<k>."""


def run(
    tmp_path: Path, draft: str, capsys: pytest.CaptureFixture[str], *extra: str
) -> tuple[int, list[str]]:
    lib, repo = tmp_path / "lib", tmp_path / "repo"
    (lib / PAPER).mkdir(parents=True, exist_ok=True)
    (lib / PAPER / "paper.txt").write_text(SOURCE, encoding="utf-8")
    repo.mkdir(exist_ok=True)
    path = tmp_path / "draft.md"
    path.write_text(draft, encoding="utf-8")
    code = main([str(path), "--lib", str(lib), "--repo", str(repo), *extra])
    lines = capsys.readouterr().out.splitlines()
    assert lines[-1].startswith("quotes "), lines
    return code, lines


def marker(ident: str, line: int, quote: str) -> str:
    return f'<!--q:{ident}:{line}-->"{quote}"<!--/q-->'


def test_a_correct_quote_passes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    draft = f"As [{PAPER}] puts it, {marker(PAPER, 2, 'Agents follow injected instructions')}.\n"
    code, lines = run(tmp_path, draft, capsys)
    assert code == 0
    assert lines == [
        f"OK      draft:1 {PAPER}:2",
        "quotes 1, ok 1, miss 0; cited ids 1, missing 0; unmarked quotes 0",
    ]


def test_a_planted_wrong_word_fails_and_names_the_marker(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    draft = f"Text.\n{marker(PAPER, 2, 'Agents follow injected commands')}\n"
    code, lines = run(tmp_path, draft, capsys)
    assert code == 1
    assert lines[0].startswith(f"MISS    draft:2 {PAPER}:2 not found from that line")
    assert lines[-1] == "quotes 1, ok 0, miss 1; cited ids 1, missing 0; unmarked quotes 0"


@pytest.mark.parametrize(
    ("line", "quote"),
    [(3, "Agents follow injected instructions"), (2, "A second sentence sits on line three")],
    ids=["line after the quote", "line before the quote, quote inside the window"],
)
def test_a_correct_quote_with_a_wrong_line_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], line: int, quote: str
) -> None:
    code, lines = run(tmp_path, marker(PAPER, line, quote), capsys)
    assert code == 1
    assert lines[0].startswith(f"MISS    draft:1 {PAPER}:{line} not found from that line")


@pytest.mark.parametrize(("last", "code"), [(16, 0), (17, 1)])
def test_a_quote_may_run_twelve_lines_past_its_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], last: int, code: int
) -> None:
    quote = " ".join(f"word{k}" for k in range(4, last + 1))
    found, lines = run(tmp_path, marker(PAPER, 4, quote), capsys)
    assert found == code, lines


def test_an_unmarked_quote_of_four_words_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, lines = run(tmp_path, 'They wrote "a few short words" here.\n', capsys)
    assert code == 1
    assert lines == [
        "UNMARKED draft:1: 'a few short words'",
        "quotes 0, ok 0, miss 0; cited ids 0, missing 0; unmarked quotes 1",
    ]


def test_a_three_word_quote_and_a_quote_in_code_are_not_unmarked(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    draft = 'They wrote "three short words" and `"four words in code"`.\n'
    assert run(tmp_path, draft, capsys)[0] == 0


def test_a_cited_id_with_no_folder_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, lines = run(tmp_path, "See [2402.99999].\n", capsys)
    assert code == 1
    assert lines == [
        "NOID    2402.99999",
        "quotes 0, ok 0, miss 0; cited ids 1, missing 1; unmarked quotes 0",
    ]


def test_a_repo_quote_passes_and_a_shifted_one_names_its_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    note = tmp_path / "repo" / "docs" / "note.md"
    note.parent.mkdir(parents=True)
    note.write_text("intro\nsecond line\nThe gate refuses a stale manifest.\n", encoding="utf-8")
    good = marker("repo:docs/note.md", 3, "The gate refuses a stale manifest")
    shifted = marker("repo:docs/note.md", 1, "The gate refuses a stale manifest")
    code, lines = run(tmp_path, f"{good}\n{shifted}\n", capsys)
    assert code == 1
    assert lines[0] == "OK      draft:1 repo:docs/note.md:3"
    assert lines[1].startswith(
        "MISS    draft:2 repo:docs/note.md:1 not found from that line, found from line 3:"
    )


def plant(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


QUOTE = "The held out answer is seven"


@pytest.mark.parametrize(
    "rel",
    [
        "docs/sealed/key.md",
        "docs/SEALED/key.md",
        "lit/_map/key.md",
        "lit/_index/key.md",
        "agent-shield-pilot-data/notes/key.md",
    ],
)
def test_a_repo_path_into_a_refused_folder_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], rel: str
) -> None:
    plant(tmp_path / "repo" / rel, QUOTE + "\n")
    code, lines = run(tmp_path, marker(f"repo:{rel}", 1, QUOTE), capsys)
    assert code == 1
    assert "refused path: the part" in lines[0], lines


@pytest.mark.parametrize(
    ("rel", "part"),
    [(".env.local", ".env.local"), ("data/label_key_s1.md", "label_key_s1.md")],
)
def test_a_repo_path_to_a_secret_or_key_file_is_refused_by_its_name(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], rel: str, part: str
) -> None:
    code, lines = run(tmp_path, marker(f"repo:{rel}", 1, QUOTE), capsys)
    assert code == 1
    assert f"refused path: the part {part!r} is not readable" in lines[0]


@pytest.mark.parametrize("rel", ["../outside.md", "link/outside.md"])
def test_a_repo_path_that_escapes_the_root_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], rel: str
) -> None:
    plant(tmp_path / "outside.md", QUOTE + "\n")
    (tmp_path / "repo").mkdir()
    (tmp_path / "repo" / "link").symlink_to(tmp_path)
    code, lines = run(tmp_path, marker(f"repo:{rel}", 1, QUOTE), capsys)
    assert code == 1
    assert "refused path: it resolves outside its root" in lines[0]


@pytest.mark.parametrize("ident", ["_map", "_index", ".."])
def test_a_library_id_outside_the_library_or_in_a_refused_folder_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], ident: str
) -> None:
    for folder in ("lib/_map", "lib/_index", "."):
        plant(tmp_path / folder / "paper.txt", QUOTE + "\n")
    code, lines = run(tmp_path, marker(ident, 1, QUOTE), capsys)
    assert code == 1
    assert "refused path" in lines[0]
    assert lines[1].startswith(f"NOID    {ident} refused path")


def test_quiet_prints_only_the_failures_and_the_summary(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    draft = (
        f"{marker(PAPER, 2, 'Agents follow injected instructions')}\n"
        f"{marker(PAPER, 3, 'A second sentence sits on line four')}\n"
    )
    loud = run(tmp_path, draft, capsys)
    quiet = run(tmp_path, draft, capsys, "--quiet")
    assert loud[0] == quiet[0] == 1
    assert [line[:4] for line in loud[1]] == ["OK  ", "MISS", "quot"]
    assert quiet[1] == loud[1][1:]


@pytest.mark.skipif(not LIBRARY.is_dir(), reason="the literature library is not in this checkout")
def test_draft_4_gives_the_summary_of_the_original_tool(
    capsys: pytest.CaptureFixture[str],
) -> None:
    draft = REPO / "docs" / "paper_v2" / "PAPER_V2.md"
    code = main([str(draft), "--lib", str(LIBRARY), "--repo", str(REPO), "--quiet"])
    assert capsys.readouterr().out.splitlines() == [
        "quotes 202, ok 202, miss 0; cited ids 37, missing 0; unmarked quotes 0"
    ]
    assert code == 0
