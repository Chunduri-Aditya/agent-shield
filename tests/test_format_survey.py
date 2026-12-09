"""The format survey: scripts/v2/format_survey.py and the two files it writes.

The rule tests feed made up text to each pattern, with one input it must accept and one it must
not match. The build tests run the script on a made up library and repository in tmp_path. The
last tests compare the committed files with a fresh build. No test opens a file of the real
library itself: only the script does, through `check`.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from scripts.multimodal_injection import paper_numbers
from scripts.v2 import format_survey as fs

STYLE_SHEET = "docs/paper_v2/STYLE_SHEET.md"

# ---- text rules -----------------------------------------------------------------------------


def test_pages_are_the_form_feed_pages_that_hold_text() -> None:
    assert fs.count_pages("page one\fpage two\f\f  \n") == 2
    assert fs.count_pages("") == 0
    assert fs.count_words("a b\nc\fd") == 4


def test_numeric_marks_count_bracket_numbers_only() -> None:
    text = "We follow [12] and [3, 7] and [4-6]."
    assert fs.count_numeric_marks(text) == 3
    assert fs.count_author_year_marks(text) == 0


def test_author_year_marks_count_each_parenthesis_or_narrative_mark() -> None:
    text = "As (Smith et al., 2023) show, Smith et al. (2023) and (Smith and Lee, 2022) agree."
    assert fs.count_author_year_marks(text) == 3
    assert fs.count_numeric_marks(text) == 0
    assert fs.count_author_year_marks("[Smith et al., 2023; Lee, 2022] and Wu [2021]") == 2


def test_dates_sections_and_letters_are_not_citation_marks() -> None:
    text = "In (May 2024) we ran [a] tests (see Section 2) on (GPT, 4 runs)."
    assert fs.count_author_year_marks(text) == 0
    assert fs.count_numeric_marks(text) == 0


@pytest.mark.parametrize(
    ("numeric", "author_year", "style"),
    [(5, 1, "numeric"), (5, 2, "unclear"), (4, 0, "unclear"), (1, 5, "author_year")],
)
def test_citation_style_needs_five_marks_and_three_times_the_other(
    numeric: int, author_year: int, style: str
) -> None:
    assert fs.citation_style(numeric, author_year) == style


@pytest.mark.parametrize(
    ("text", "numbering"),
    [
        ("1 Introduction\nText", "arabic"),
        ("1. Introduction\nText", "arabic"),
        ("1\n\nIntroduction\n\nText", "arabic"),
        ("1\n\nI NTRODUCTION\n\nText", "arabic"),
        ("I. INTRODUCTION\nText", "roman"),
        ("I. I NTRODUCTION\nText", "roman"),
        ("Introduction\nText", "none"),
        ("12\fIntroduction\nText", "none"),  # a number on the page before is a page number
        ("Abstract\n2 Related Work\nText", "arabic"),  # no Introduction heading
        ("Introduction of the method is described here at some length.", "unknown"),
        ("Nothing here", "unknown"),
    ],
)
def test_heading_numbering(text: str, numbering: str) -> None:
    assert fs.heading_numbering(text) == numbering


def test_sections_come_from_short_heading_lines_also_in_broken_small_capitals() -> None:
    text = (
        "R ELATED W ORK\n"
        "6 Limitations\n"
        "Ethics Statement\n"
        "Code Availability\n"
        "the conclusion of this long study is that many things are fine\n"
        "We discuss the threat model of prior attacks in depth here\n"
    )
    assert fs.sections(text) == ["related_work", "limitations", "ethics", "reproducibility"]


def test_captions_count_the_highest_number_and_skip_a_sentence() -> None:
    text = (
        "Table 1: Results\nTable 4 shows the results.\nTABLE II\nFig. 3. A plot\nFigure 5 shows\n"
    )
    assert fs.highest_captions(text) == (2, 3)
    assert fs.highest_captions("Table 7 shows the results.\nSee Figure 2.") == (0, 0)


def test_the_references_heading_gives_its_page_also_in_broken_small_capitals() -> None:
    found = fs.references_heading("body\fmore body\nR EFERENCES\n[1] A.")
    assert found is not None and found[0] == 2
    assert fs.references_heading("We list the references of each claim below.") is None


@pytest.mark.parametrize(
    ("after", "result"),
    [
        ("\n[1] A. Smith.\n[2] B. Lee.\n", ("numbered", 2)),
        ("\n[16] P. Late.\n[1] A. Smith.\n[2] B. Lee.\n", ("numbered", 16)),
        ("\n1. A. Smith.\n2. B. Lee.\n", ("numbered", 2)),
        ("\nSmith, J. 2020. Title.\nLee, B. 2021. Other.\n", ("unnumbered", None)),
        # an author and year list with a numbered list in an appendix after it
        ("\nSmith, J. 2020. Title.\nA Appendix\n1. step\n2. step\n", ("unnumbered", None)),
        (None, ("unknown", None)),
    ],
)
def test_reference_list(after: str | None, result: tuple[str, int | None]) -> None:
    assert fs.reference_list(after) == result


# ---- the draft ------------------------------------------------------------------------------

DRAFT = """\
# A title with <!--n:k-->3<!--/n--> words

## Abstract

We cite [2401.00001] and [web-site] here.

## 1. Introduction

Body cites [2401.00001] and [2401.00002]. <!--q:repo:a.md:1-->"quoted words"<!--/q-->

Table 1. A caption.

| a | b | c |
|---|---|---|
| 1 | 2 | 3 |

Table 2. Not before a table.

![fig](x.png)

## Appendix A. Extra

Text.

## References

- [2401.00001] Ann Smith et al. (2024). *One.*
- [2401.00002] Bo Lee (2024). *Two.*
- [web-site] Org (2025). *Page.*
"""


def test_draft_features_count_with_the_markers_removed() -> None:
    assert fs.draft_features(DRAFT) == {
        "title_words": 5,
        "abstract_words": 6,
        "abstract_characters": len("We cite [2401.00001] and [web-site] here."),
        "words": 76,
        "tables": 1,
        "figures": 1,
        "references": 3,
        "web_sources": 1,
        "citation_marks": 4,
        "quote_markers": 1,
        "numbered_sections": 1,
        "appendices": 1,
        "widest_table_columns": 3,
        "reference_entries_et_al": 1,
        "caption_paragraphs": 1,
        "quotes_40_words": 0,
        "abstract_citations": 2,
    }
    assert fs.cited_ids(DRAFT) == (["2401.00001", "2401.00002"], ["web-site"])
    # The build owns the caption label, and an appendix letter is a label.
    appendix = DRAFT.replace(
        "Table 2. Not before a table.", "Table B.1. Before.\n\n| a |\n|---|\n| 1 |"
    )
    assert fs.draft_features(appendix)["caption_paragraphs"] == 2
    # A bracket with two ids is one mark, and an interval in brackets is none.
    two = fs.draft_features(DRAFT.replace("Text.", "See [2401.00001, web-site] in [0.1, 0.2]."))
    assert (two["citation_marks"], two["abstract_citations"]) == (5, 2)
    # An entry in the form that scripts/v2/paper_v2_refs.py writes ends with its address.
    filled = DRAFT.replace(
        "- [2401.00001] Ann Smith et al. (2024). *One.*",
        "- [2401.00001] Ann Smith, Bo Lee, Cy Ng, Di Wu, Ed Ho, Fa Li, ... Zu Xu (2024). *One.* "
        "arXiv 2401.00001. https://arxiv.org/abs/2401.00001",
    )
    assert filled != DRAFT
    features = fs.draft_features(filled)
    assert (features["references"], features["reference_entries_et_al"]) == (3, 0)
    assert fs.cited_ids(filled) == fs.cited_ids(DRAFT)


def test_a_quote_of_40_words_counts_and_one_of_39_does_not() -> None:
    def quote(n: int) -> str:
        return "<!--q:repo:a.md:1-->" + " ".join(["w"] * n) + "<!--/q-->"

    text = DRAFT.replace("Text.", f"{quote(40)} {quote(39)} {quote(41)}")
    features = fs.draft_features(text)
    assert features["quote_markers"] == 4
    assert features["quotes_40_words"] == 2


def test_a_reference_id_that_is_neither_arxiv_nor_web_stops_the_build() -> None:
    with pytest.raises(fs.SurveyError):
        fs.cited_ids(DRAFT.replace("[2401.00002]", "[../_map]"))


# ---- view rows ------------------------------------------------------------------------------

CITED = ["2401.00001", "2401.00002"]
FIRST: dict[str, Any] = {
    "id": "2401.00001",
    "coder": "A",
    "kind": "first",
    "page": 1,
    "columns": 2,
    "template_family": "neurips",
    "family_basis": "mark",
    "venue_mark": "39th Conference on Neural Information Processing Systems",
    "abstract_form": "heading",
    "keywords": False,
    "emails": True,
    "section_numbering": "arabic",
    "citation_marks": "numeric",
    "link_on_page": True,
    "figure_on_page": False,
    "confidence": "high",
    "note": "",
}
TABLE: dict[str, Any] = {
    "id": "2401.00001",
    "coder": "B",
    "kind": "table",
    "page": 4,
    "caption_position": "above",
    "rule_style": "booktabs",
    "vertical_rules": False,
    "table_font": "smaller",
    "label_form": "Table N:",
    "confidence": "low",
    "note": "two tables on the page",
}


def _jsonl(*rows: dict[str, Any]) -> str:
    return "".join(json.dumps(row) + "\n" for row in rows)


def _with(row: dict[str, Any], **change: Any) -> dict[str, Any]:
    return {**row, **change}


def _without(row: dict[str, Any], key: str) -> dict[str, Any]:
    return {k: v for k, v in row.items() if k != key}


def test_one_good_row_of_each_kind_is_accepted() -> None:
    views = fs.parse_views(_jsonl(FIRST, TABLE), CITED)
    assert [(v.id, v.coder, v.kind, v.page) for v in views] == [
        ("2401.00001", "A", "first", 1),
        ("2401.00001", "B", "table", 4),
    ]
    assert views[1].codes["label_form"] == "Table N:"
    third = _with(TABLE, id="2401.00002", coder="A")
    assert len(fs.parse_views(_jsonl(FIRST, TABLE, OTHER, third), CITED)) == 4


# The bad row stands on line 3. Its slot (id, coder, kind) is free, so only its defect stops it.
OTHER = {**FIRST, "id": "2401.00002"}
BAD_LINES: dict[str, Callable[[], str]] = {
    "missing key": lambda: json.dumps(_without(OTHER, "emails")),
    "extra key": lambda: json.dumps(_with(OTHER, extra=1)),
    "value outside its list": lambda: json.dumps(_with(OTHER, template_family="springer")),
    "true for the number 1": lambda: json.dumps(_with(OTHER, columns=True)),
    "1 for true": lambda: json.dumps(_with(OTHER, keywords=1)),
    "label form outside its list": lambda: json.dumps(
        _with(TABLE, id="2401.00002", label_form="Tab. N")
    ),
    "unknown kind": lambda: json.dumps(_with(OTHER, kind="last")),
    "id outside the cited papers": lambda: json.dumps(_with(OTHER, id="2401.99999")),
    "web id": lambda: json.dumps(_with(OTHER, id="web-site")),
    "coder C": lambda: json.dumps(_with(OTHER, coder="C")),
    "page 0": lambda: json.dumps(_with(OTHER, page=0)),
    "page as text": lambda: json.dumps(_with(OTHER, page="1")),
    "page 1.5": lambda: json.dumps(_with(OTHER, page=1.5)),
    "free text not a text": lambda: json.dumps(_with(OTHER, note=None)),
    "second row for id, coder and kind": lambda: json.dumps(_with(TABLE, page=5)),
    "not JSON": lambda: "{id: 1}",
    "blank line": lambda: "",
}


@pytest.mark.parametrize("case", sorted(BAD_LINES))
def test_a_bad_row_raises_with_its_line_number(case: str) -> None:
    text = _jsonl(FIRST, TABLE) + BAD_LINES[case]() + "\n"
    with pytest.raises(fs.SurveyError) as caught:
        fs.parse_views(text, CITED)
    assert str(caught.value).startswith(f"{fs.VIEWS}:3:")


def test_agreement_counts_the_papers_both_coders_coded() -> None:
    rows = [
        FIRST,
        _with(FIRST, coder="B", template_family="acl"),
        _with(FIRST, id="2401.00002", columns=1),
        _with(FIRST, id="2401.00002", coder="B", columns=2, confidence="low"),
        _with(FIRST, id="2401.00003", coder="B"),  # B only: no pair
    ]
    views = fs.parse_views(_jsonl(*rows), [*CITED, "2401.00003"])
    values = fs.agreement(views)
    assert values["survey.agreement.pairs"]["value"] == 2
    assert values["survey.agreement.columns.pairs"]["value"] == 2
    assert values["survey.agreement.columns.agree"]["value"] == 1
    assert values["survey.agreement.template_family.agree"]["value"] == 1
    assert values["survey.agreement.emails.agree"]["value"] == 2
    assert "survey.agreement.confidence.agree" not in values


# ---- build and check on a made up library ---------------------------------------------------

PAPER_A = (
    "A Title\nAnn Smith\nAbstract text\n"
    "I. I NTRODUCTION\nWe build on [1] and [2, 3] and [4-5] and [6] and [7].\n"
    "TABLE I\nS UMMARY\n"
    "\fII. R ELATED W ORK\nFig. 2. A plot.\n"
    "R EFERENCES\n[1] A. Smith, One, 2020.\n[2] B. Lee, Two, 2021.\n[3] C. Wu, Three, 2022.\n"
)
PAPER_B = (
    "1\n\nIntroduction\n\nAs (Smith et al., 2023) and Lee and Kim (2022) and (Wu, 2021)\n"
    "and (Chen et al., 2020) and (Park and Ho, 2019) show.\nTable 1: Results\n"
    "\f6 Limitations\nReferences\nSmith, J. 2023. Title.\nLee, B. 2022. Other.\n"
    "\fA Appendix\n1. step one\n2. step two\n3. step three\n"
)


def _meta(pid: str, title: str, authors: list[str]) -> str:
    return json.dumps(
        {
            "id": pid,
            "title": title,
            "authors": authors,
            "abstract": "A short abstract of six words.",
            "published": "2024-01-02",
            "category": "cs.CR",
        }
    )


def _site(tmp_path: Path, views: str = "") -> tuple[Path, Path]:
    root, library = tmp_path / "repo", tmp_path / "library"
    (root / "docs/paper_v2").mkdir(parents=True)
    (root / "results/paper_v2").mkdir(parents=True)
    (root / fs.DRAFT).write_text(DRAFT, encoding="utf-8")
    (root / fs.VIEWS).write_text(views, encoding="utf-8")
    for pid, text, authors in (
        ("2401.00001", PAPER_A, ["Ann Smith", "Bo Lee"]),
        ("2401.00002", PAPER_B, ["Cy Wu"]),
    ):
        (library / pid).mkdir(parents=True)
        (library / pid / "paper.txt").write_text(text, encoding="utf-8")
        (library / pid / "meta.json").write_text(_meta(pid, "A Paper", authors), "utf-8")
    return root, library


def _numbers(root: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((root / fs.NUMBERS).read_text(encoding="utf-8"))
    return data


def _value(root: Path, key: str) -> Any:
    return _numbers(root)["values"][key]["value"]


def test_build_writes_both_files_and_check_passes_with_and_without_the_library(
    tmp_path: Path,
) -> None:
    root, library = _site(tmp_path)
    assert fs.build(root, library) == 0
    assert fs.check(root, library) == 0
    assert fs.check(root, tmp_path / "absent") == 0
    numbers = _numbers(root)
    assert numbers["sources"] == {
        "library": [
            "2401.00001/meta.json",
            "2401.00001/paper.txt",
            "2401.00002/meta.json",
            "2401.00002/paper.txt",
        ],
        "repo": [fs.DRAFT, fs.VIEWS],
    }
    a, b = numbers["papers"]["2401.00001"], numbers["papers"]["2401.00002"]
    assert (a["pages"], a["references_page"], a["body_pages"]) == (2, 2, 2)
    assert (a["citation_numeric"], a["citation_style"]) == (5, "numeric")
    assert (a["heading_numbering"], a["reference_list"], a["references"]) == (
        "roman",
        "numbered",
        3,
    )
    assert (a["tables"], a["figures"], a["sections"]) == (1, 2, ["related_work"])
    assert (a["year"], a["first_author"], a["n_authors"], a["abstract_words"]) == (
        2024,
        "Ann Smith",
        2,
        6,
    )
    assert (b["pages"], b["references_page"], b["citation_author_year"]) == (3, 2, 5)
    assert (b["citation_style"], b["heading_numbering"]) == ("author_year", "arabic")
    assert (b["reference_list"], b["references"]) == ("unnumbered", None)
    assert b["sections"] == ["limitations", "appendix"]
    values = numbers["values"]
    assert values["survey.papers"] == {"text": "2", "value": 2}
    assert values["survey.median.pages"] == {"text": "2.5", "value": 2.5}
    assert values["survey.median.references"] == {"text": "3", "value": 3}
    assert values["survey.median.references.n"] == {"text": "1", "value": 1}
    assert values["survey.min.pages"] == {"text": "2", "value": 2}
    assert values["survey.max.pages"] == {"text": "3", "value": 3}
    assert (
        values["survey.min.references"]
        == values["survey.max.references"]
        == {
            "text": "3",
            "value": 3,
        }
    )
    assert values["draft.abstract_citations"] == {"text": "2", "value": 2}
    assert values["draft.abstract_characters"] == {"text": "41", "value": 41}
    assert values["survey.first.rows"] == {"text": "0", "value": 0}
    assert values["survey.first.family_columns.neurips.2"] == {"text": "0", "value": 0}
    document = (root / fs.DOC).read_text(encoding="utf-8")
    assert "The set is the 2 arXiv papers" in document
    assert "| `pages` | 2 | 2.5 | 3 | 2 |" in document
    assert "| 2401.00002 | 2024 | 3 | 2 | 6 | author_year | arabic | 1 | 0 |  |  |" in document
    assert ";" not in document and str(tmp_path) not in document


def test_view_rows_reach_the_values_and_the_document(tmp_path: Path) -> None:
    views = _jsonl(FIRST, _with(FIRST, coder="B"), TABLE)
    root, library = _site(tmp_path, views)
    assert fs.build(root, library) == 0
    assert fs.check(root, library) == 0
    assert _value(root, "survey.first.rows") == 1
    assert _value(root, "survey.first.template_family.neurips") == 1
    assert _value(root, "survey.first.columns.2") == 1
    assert _value(root, "survey.table.rows") == 1
    assert _value(root, "survey.table.label_form.Table_N_colon") == 1
    assert _value(root, "survey.agreement.pairs") == 1
    assert _value(root, "survey.agreement.columns.agree") == 1
    assert _value(root, "survey.first.family_columns.neurips.2") == 1
    assert _value(root, "survey.first.family_columns.neurips.1") == 0
    document = (root / fs.DOC).read_text(encoding="utf-8")
    assert "| 2401.00001 | 2024 | 2 | 2 | 6 | numeric | roman | 1 | 2 | neurips | 2 |" in document
    assert "| `neurips` | 0 | 1 |" in document


def test_min_median_and_max_say_none_when_no_paper_has_a_value() -> None:
    values = fs.survey_values({}, [], fs.draft_features(DRAFT))
    for part in ("min", "median", "max"):
        assert values[f"survey.{part}.references"] == {"text": "none", "value": None}
    assert values["survey.median.references.n"] == {"text": "0", "value": 0}


def _rewrite_numbers(root: Path, change: Callable[[dict[str, Any]], None]) -> None:
    numbers = _numbers(root)
    change(numbers)
    (root / fs.NUMBERS).write_text(fs.dump(numbers), encoding="utf-8")


def test_check_fails_after_one_value_is_changed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root, library = _site(tmp_path)
    assert fs.build(root, library) == 0

    def change(numbers: dict[str, Any]) -> None:
        numbers["values"]["survey.section.limitations"] = {"text": "2", "value": 2}

    _rewrite_numbers(root, change)
    capsys.readouterr()
    assert fs.check(root, tmp_path / "absent") == 1
    assert "values.survey.section.limitations" in capsys.readouterr().out


@pytest.mark.parametrize("with_library", [True, False])
def test_check_fails_after_one_paper_row_is_changed(tmp_path: Path, with_library: bool) -> None:
    root, library = _site(tmp_path)
    assert fs.build(root, library) == 0

    def change(numbers: dict[str, Any]) -> None:
        numbers["papers"]["2401.00002"]["pages"] = 4

    _rewrite_numbers(root, change)
    assert fs.check(root, library if with_library else tmp_path / "absent") == 1


def test_check_fails_on_a_changed_title_only_with_the_library(tmp_path: Path) -> None:
    root, library = _site(tmp_path)
    assert fs.build(root, library) == 0

    def change(numbers: dict[str, Any]) -> None:
        numbers["papers"]["2401.00001"]["title"] = "Another Paper"

    _rewrite_numbers(root, change)
    assert fs.check(root, library) == 1
    assert fs.check(root, tmp_path / "absent") == 0  # the title reaches no value


def test_check_fails_after_one_character_of_the_document_is_changed(tmp_path: Path) -> None:
    root, library = _site(tmp_path)
    assert fs.build(root, library) == 0
    path = root / fs.DOC
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("Limits", "Limitz", 1), encoding="utf-8")
    assert fs.check(root, library) == 1


@pytest.mark.parametrize(
    ("damage", "named"),
    [
        (lambda lib: (lib / "2401.00002" / "paper.txt").unlink(), "2401.00002/paper.txt"),
        (lambda lib: (lib / "2401.00002" / "meta.json").write_text("{", "utf-8"), "meta.json"),
        (
            lambda lib: (lib / "2401.00002" / "meta.json").write_text(
                _meta("2401.00009", "A Paper", ["Cy Wu"]), "utf-8"
            ),
            "meta.json",
        ),
        (lambda lib: (lib / "2401.00002" / "paper.txt").write_bytes(b"\xff\xfe"), "paper.txt"),
    ],
)
def test_build_writes_nothing_when_a_library_file_is_missing_or_malformed(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    damage: Callable[[Path], object],
    named: str,
) -> None:
    root, library = _site(tmp_path)
    damage(library)
    assert fs.build(root, library) == 1
    assert named in capsys.readouterr().err
    assert not (root / fs.NUMBERS).exists() and not (root / fs.DOC).exists()


def test_build_writes_nothing_when_the_library_is_absent(tmp_path: Path) -> None:
    root, _ = _site(tmp_path)
    assert fs.build(root, tmp_path / "absent") == 1
    assert not (root / fs.NUMBERS).exists()


# ---- the committed files --------------------------------------------------------------------


def test_the_committed_files_match_a_fresh_build_without_the_library(tmp_path: Path) -> None:
    assert fs.check(fs.REPO, tmp_path / "absent") == 0


@pytest.mark.skipif(
    not (fs.REPO / fs.LIBRARY).is_dir(),
    reason=f"the literature library ({fs.LIBRARY}) is local and not in git",
)
def test_the_committed_paper_rows_match_the_library() -> None:
    assert fs.check(fs.REPO, fs.REPO / fs.LIBRARY) == 0


@pytest.mark.skipif(
    not (fs.REPO / STYLE_SHEET).is_file(), reason=f"{STYLE_SHEET} is not in this checkout"
)
def test_the_markers_of_the_style_sheet_match_the_numbers_file() -> None:
    text = (fs.REPO / STYLE_SHEET).read_text(encoding="utf-8")
    assert paper_numbers.count_markers(text) > 0
    values = paper_numbers.load_values(fs.REPO / fs.NUMBERS)
    problems = paper_numbers.differences(text, values, STYLE_SHEET)
    assert not problems, "\n".join(problems)
