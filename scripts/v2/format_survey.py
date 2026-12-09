"""Build and check the format survey of the papers that the v2 draft cites.

  uv run python -m scripts.v2.format_survey build [--library PATH]
  uv run python -m scripts.v2.format_survey check [--library PATH]

The cited set is the bullet list under "## References" of docs/paper_v2/PAPER_V2.md. Each line
starts with "- [<id>]". An id that starts with "web-" is a web source, every other id is an
arXiv paper. The survey reads each paper from the literature library (default
docs/research/literature, not in git). In the library it opens only <id>/paper.txt and
<id>/meta.json, and only for the ids of the cited set. It lists no folder of the library.

build reads the library, the draft and results/paper_v2/FORMAT_VIEWS.jsonl, and writes
results/paper_v2/FORMAT_SURVEY.numbers.json and docs/paper_v2/FORMAT_SURVEY.md. It exits 1 and
writes nothing when a paper folder, a paper.txt or a meta.json is missing or malformed, or when
a view row is malformed. The message names the file.

check writes nothing. It recomputes "values" from the stored "papers" rows, the views file and
the draft, renders the document, and exits 1 with one line per differing key, or a line for the
document. When the library folder exists, it also extracts the paper rows again and compares
them with the stored rows. Without the library it says so in one line and checks the rest.

The numbers file is {"papers": {id: row}, "sources": {"library": [...], "repo": [...]},
"values": {key: {"text": str, "value": number or null}}}. Each entry of "values" has the shape
that scripts/multimodal_injection/paper_numbers.py reads, so a document can hold a marker for it.

Every text feature of a paper is a pattern match on its extracted text, where a form feed ends a
page and small capitals come out broken ("R ELATED W ORK"). The rules are the small functions
below, one per feature. The view rows are model output with closed fields (VOCABULARY). A row
with a missing or an extra key, a value outside its list, an id outside the cited papers, a
coder other than A or B, a page that is not a positive whole number, or a second row for the
same (id, coder, kind) stops the build with the line number. No row is repaired.
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import asdict, dataclass, fields
from itertools import pairwise
from pathlib import Path
from typing import Any

# The build owns the label of a caption paragraph. CAPTION below is the caption of a paper.
from scripts.v2.paper_v2_tex import CAPTION as CAPTION_PARAGRAPH

REPO = Path(__file__).resolve().parents[2]
DRAFT = "docs/paper_v2/PAPER_V2.md"
VIEWS = "results/paper_v2/FORMAT_VIEWS.jsonl"
NUMBERS = "results/paper_v2/FORMAT_SURVEY.numbers.json"
DOC = "docs/paper_v2/FORMAT_SURVEY.md"
LIBRARY = "docs/research/literature"
META = "meta.json"
TEXT = "paper.txt"

ARXIV_ID = re.compile(r"\d{4}\.\d{4,5}")

Code = int | bool | str
Entry = dict[str, Any]  # {"text": str, "value": int | float | None}


class SurveyError(Exception):
    """A missing or malformed input. The message names the file."""


# ---- data shapes ----------------------------------------------------------------------------


@dataclass(frozen=True)
class Meta:
    title: str
    authors: list[str]
    abstract: str
    published: str


@dataclass(frozen=True)
class Paper:
    """One row per paper. The first six fields come from meta.json, the rest from paper.txt."""

    title: str
    year: int
    first_author: str
    n_authors: int
    title_words: int
    abstract_words: int
    pages: int
    words: int
    references_page: int | None
    body_pages: int | None
    citation_numeric: int
    citation_author_year: int
    citation_style: str
    heading_numbering: str
    sections: list[str]
    tables: int
    figures: int
    reference_list: str
    references: int | None


PAPER_FIELDS = tuple(f.name for f in fields(Paper))


@dataclass(frozen=True)
class View:
    """One coded page. `codes` holds every key of the row other than id, coder, kind and page."""

    id: str
    coder: str
    kind: str
    page: int
    codes: dict[str, Code]


# ---- vocabularies ---------------------------------------------------------------------------

BOOL: tuple[Code, ...] = (True, False)
CONFIDENCE: tuple[Code, ...] = ("high", "low")
FREE = None  # a free text field
# For each kind of view row: each field and its closed list of values, or FREE.
VOCABULARY: dict[str, dict[str, tuple[Code, ...] | None]] = {
    "first": {
        "columns": (1, 2),
        "template_family": (
            "neurips",
            "iclr",
            "icml",
            "acl",
            "ieee",
            "acm",
            "usenix",
            "article",
            "other",
        ),
        "family_basis": ("mark", "layout"),
        "venue_mark": FREE,
        "abstract_form": ("heading", "run_in", "none"),
        "keywords": BOOL,
        "emails": BOOL,
        "section_numbering": ("arabic", "roman", "none", "not_visible"),
        "citation_marks": ("numeric", "author_year", "superscript", "not_visible"),
        "link_on_page": BOOL,
        "figure_on_page": BOOL,
        "confidence": CONFIDENCE,
        "note": FREE,
    },
    "table": {
        "caption_position": ("above", "below", "no_caption", "no_table"),
        "rule_style": ("booktabs", "grid", "other"),
        "vertical_rules": BOOL,
        "table_font": ("smaller", "same"),
        "label_form": ("Table N:", "Table N.", "TABLE N", "other"),
        "confidence": CONFIDENCE,
        "note": FREE,
    },
}
FAMILIES = VOCABULARY["first"]["template_family"] or ()
COLUMNS = (1, 2)  # the column counts of the cross table, in the order of its two columns
ROW_KEYS = ("id", "coder", "kind", "page")
CODERS = ("A", "B")
NOT_AGREED = ("confidence",)  # closed, but about the coder and not the page

CITATION_STYLES = ("numeric", "author_year", "unclear")
NUMBERINGS = ("arabic", "roman", "none", "unknown")
REFERENCE_LISTS = ("numbered", "unnumbered", "unknown")
MEDIANS = (
    "pages",
    "body_pages",
    "words",
    "title_words",
    "abstract_words",
    "n_authors",
    "tables",
    "figures",
    "references",
)

# ---- text rules on paper.txt ----------------------------------------------------------------

LINE = re.compile(r"[^\n\f]+")
SMALL_CAPS = re.compile(r"\b([A-Z]) (?=[A-Z]{2,}\b)")  # "R ELATED W ORK" -> "RELATED WORK"
HEADING = re.compile(
    r"(?P<prefix>\d+(?:\.\d+)*\.?|[IVXLC]+\.|[A-Z]\.)?\s*"
    r"(?P<title>[A-Z][A-Za-z&,:'\u2019 -]*?)\s*\.?"
)
MAX_HEADING_WORDS = 6
LONE_NUMBER = re.compile(r"\d+\.?|[IVXLC]+\.?")
ROMAN = re.compile(r"[IVXLC]+\.?")
REFERENCE_TITLES = ("references", "bibliography")
INTRODUCTION = re.compile(r"\bintroduction\b")
SECTION_KINDS: dict[str, re.Pattern[str]] = {
    "related_work": re.compile(r"\brelated works?\b|\bprior work\b"),
    "threat_model": re.compile(r"\bthreat models?\b"),
    "discussion": re.compile(r"\bdiscussions?\b"),
    "limitations": re.compile(r"\blimitations?\b"),
    "ethics": re.compile(
        r"\bethics\b|\bethical considerations?\b|\bbroader impacts?\b|\bimpact statement\b"
        r"|\bresponsible disclosure\b"
    ),
    "reproducibility": re.compile(
        r"\breproducibility\b|\bcode availability\b|\bdata availability\b|\bartifacts?\b"
    ),
    "conclusion": re.compile(r"\bconclusions?\b|\bconcluding remarks\b"),
    "acknowledgments": re.compile(r"\backnowledge?ments?\b"),
    "appendix": re.compile(r"\bappendix\b|\bappendices\b"),
}
# The kinds whose heading carries the numbering when the text has no Introduction heading.
BODY_KINDS = ("related_work", "threat_model", "discussion", "limitations", "conclusion")

NUMERIC_MARK = re.compile(r"\[\d{1,3}(?:\s*[,\u2013\u2014-]\s*\d{1,3})*\]")
MONTH = r"(?:January|February|March|April|May|June|July|August|September|October|November|December)"
NAME = rf"(?!{MONTH}\b)[A-Z][^\W\d_]+(?:[-'\u2019][^\W\d_]+)*"
AUTHOR = rf"{NAME}(?:\s+et\s+al\.?|\s+(?:and|&)\s+{NAME})?"
YEAR = r"(?:19|20)\d{2}[a-z]?"
# Some author and year styles put the year or the whole mark in square brackets.
NARRATIVE_MARK = re.compile(rf"\b{AUTHOR}\s+(?:\({YEAR}\)|\[{YEAR}\])")
GROUP = re.compile(r"\(([^()]{1,400})\)|\[([^\[\]]{1,400})\]")
GROUP_ITEM = re.compile(rf"\b{AUTHOR},?\s+{YEAR}\b")

CAPTION = re.compile(
    r"^\s*(?:(?P<table>Table|TABLE)\s+|(?P<figure>Figure\s+|FIGURE\s+|Fig\.\s*|FIG\.\s*))"
    r"(?P<n>\d+|[IVXLC]+)\s*(?:[:.|]|$)",
    re.M,
)
ROMAN_VALUES = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}
BRACKET_ENTRY = re.compile(r"\[(\d{1,4})\]")
DOT_ENTRY = re.compile(r"(\d{1,3})\.\s")
MIN_BRACKET_ENTRIES = 3


def count_pages(text: str) -> int:
    """Pages that hold text. A form feed ends a page."""
    return sum(1 for page in text.split("\f") if page.strip())


def count_words(text: str) -> int:
    return len(text.split())


def heading(line: str) -> tuple[str, str] | None:
    """(number prefix, lowercase title) when the line is a short heading line, else None.
    Broken small capitals are joined first."""
    found = HEADING.fullmatch(SMALL_CAPS.sub(r"\1", line.strip()))
    if found is None or len(found["title"].split()) > MAX_HEADING_WORDS:
        return None
    return found["prefix"] or "", " ".join(found["title"].lower().split())


def _lines(text: str) -> Iterator[tuple[int, re.Match[str]]]:
    """(page number, match) for each line of text."""
    page, last = 1, 0
    for match in LINE.finditer(text):
        page += text.count("\f", last, match.start())
        last = match.start()
        yield page, match


def _headings(text: str) -> Iterator[tuple[str, str, str]]:
    """(prefix, title, the line before it on the same page) for each heading line."""
    previous, previous_page = "", 0
    for page, match in _lines(text):
        line = match[0].strip()
        if not line:
            continue
        found = heading(line)
        if found is not None:
            yield found[0], found[1], previous if previous_page == page else ""
        previous, previous_page = line, page


def references_heading(text: str) -> tuple[int, int, int] | None:
    """(page, start, end) of the first heading line References or Bibliography, else None."""
    for page, match in _lines(text):
        found = heading(match[0])
        if found is not None and found[1] in REFERENCE_TITLES:
            return page, match.start(), match.end()
    return None


def count_numeric_marks(text: str) -> int:
    """Bracket numbers such as [12], [3, 7] or [4-6]. One group counts once."""
    return len(NUMERIC_MARK.findall(text))


def count_author_year_marks(text: str) -> int:
    """Marks such as Smith et al. (2023) or Smith [2023], and each parenthesis or square bracket
    that holds a mark such as (Smith et al., 2023), (Smith and Lee, 2022) or [Smith, 2023]. One
    parenthesis or bracket counts once."""
    narrative = len(NARRATIVE_MARK.findall(text))
    grouped = sum(1 for g in GROUP.finditer(text) if GROUP_ITEM.search(g[1] or g[2]))
    return narrative + grouped


def citation_style(numeric: int, author_year: int) -> str:
    if numeric >= 5 and numeric >= 3 * author_year:
        return "numeric"
    if author_year >= 5 and author_year >= 3 * numeric:
        return "author_year"
    return "unclear"


def _numbering(prefix: str) -> str:
    if not prefix:
        return "none"
    if prefix[0].isdigit():
        return "arabic"
    return "roman" if ROMAN.fullmatch(prefix) else "unknown"


def heading_numbering(text: str) -> str:
    """The numbering of the Introduction heading, or of the first heading of a body kind when
    there is none. A number alone on the line before the heading counts as its number."""
    found = [(p, prev) for p, title, prev in _headings(text) if INTRODUCTION.search(title)]
    if not found:
        found = [
            (p, prev)
            for p, title, prev in _headings(text)
            if any(SECTION_KINDS[kind].search(title) for kind in BODY_KINDS)
        ]
    if not found:
        return "unknown"
    prefix, previous = found[0]
    if not prefix and LONE_NUMBER.fullmatch(previous):
        prefix = previous
    return _numbering(prefix)


def sections(text: str) -> list[str]:
    """The section kinds that have a heading line, in the order of SECTION_KINDS."""
    titles = [title for _, title, _ in _headings(text)]
    return [kind for kind, rule in SECTION_KINDS.items() if any(rule.search(t) for t in titles)]


def _caption_number(raw: str) -> int:
    if raw.isdigit():
        return int(raw)
    values = [ROMAN_VALUES[c] for c in raw]
    return sum(-v if v < nxt else v for v, nxt in zip(values, [*values[1:], 0], strict=True))


def highest_captions(text: str) -> tuple[int, int]:
    """(tables, figures): the highest N of a caption line that starts with Table N, Figure N or
    Fig. N, followed by a colon, a period, a bar or the line end. 0 when there is none."""
    tables, figures = 0, 0
    for match in CAPTION.finditer(text):
        number = _caption_number(match["n"])
        if match["table"]:
            tables = max(tables, number)
        else:
            figures = max(figures, number)
    return tables, figures


def reference_list(after: str | None) -> tuple[str, int | None]:
    """("numbered", highest entry number) when the text after the references heading opens with
    an entry [N] or 1., or holds at least three lines that open with [N]. ("unnumbered", None)
    when it does not. ("unknown", None) when there is no references heading."""
    if after is None:
        return "unknown", None
    lines = [line.strip() for line in LINE.findall(after) if line.strip()]
    first = lines[0] if lines else ""
    bracket = [int(m[1]) for line in lines if (m := BRACKET_ENTRY.match(line))]
    if bracket and (len(bracket) >= MIN_BRACKET_ENTRIES or BRACKET_ENTRY.match(first)):
        return "numbered", max(bracket)
    opening = DOT_ENTRY.match(first)
    if opening and int(opening[1]) == 1:
        return "numbered", max(int(m[1]) for line in lines if (m := DOT_ENTRY.match(line)))
    return "unnumbered", None


def paper_row(meta: Meta, text: str) -> Paper:
    found = references_heading(text)
    body = text if found is None else text[: found[1]]
    after = None if found is None else text[found[2] :]
    references_page = None if found is None else found[0]
    numeric, author_year = count_numeric_marks(body), count_author_year_marks(body)
    tables, figures = highest_captions(text)
    kind, entries = reference_list(after)
    return Paper(
        title=meta.title,
        year=int(meta.published[:4]),
        first_author=meta.authors[0],
        n_authors=len(meta.authors),
        title_words=count_words(meta.title),
        abstract_words=count_words(meta.abstract),
        pages=count_pages(text),
        words=count_words(text),
        references_page=references_page,
        body_pages=references_page,
        citation_numeric=numeric,
        citation_author_year=author_year,
        citation_style=citation_style(numeric, author_year),
        heading_numbering=heading_numbering(text),
        sections=sections(text),
        tables=tables,
        figures=figures,
        reference_list=kind,
        references=entries,
    )


# ---- the draft ------------------------------------------------------------------------------

MARKER = re.compile(r"<!--(?:n:[^>]*|/n|q:[^>]*|/q)-->")
QUOTE_MARKER = re.compile(r"<!--q:")
TABLE_RULE = re.compile(r"^\|(?:\s*:?-{3,}:?\s*\|)+\s*$", re.M)
IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_ID = r"(?:\d{4}\.\d{4,5}|web-[A-Za-z0-9-]+)"
CITED_ID = re.compile(rf"\[{_ID}(?:, {_ID})*\]")  # one mark per bracket, with one or more ids
REFERENCE_ITEM = re.compile(r"^- \[([^\]]+)\]", re.M)
NUMBERED_SECTION = re.compile(r"^## \d+\.\s", re.M)
APPENDIX = re.compile(r"^## Appendix\b", re.M)
REFERENCES_HEADING = re.compile(r"^## References\s*$", re.M)
REFERENCE_LINE = re.compile(r"^- \[[^\]]+\].*$", re.M)
QUOTE = re.compile(r"<!--q:[^>]*-->(.*?)<!--/q-->", re.S)
LONG_QUOTE_WORDS = 40
DRAFT_FEATURES = (
    "title_words",
    "abstract_words",
    "abstract_characters",
    "words",
    "tables",
    "figures",
    "references",
    "web_sources",
    "citation_marks",
    "quote_markers",
    "numbered_sections",
    "appendices",
    "widest_table_columns",
    "reference_entries_et_al",
    "caption_paragraphs",
    "quotes_40_words",
    "abstract_citations",
)


def _split_references(text: str) -> tuple[str, str]:
    """(text before "## References", the reference list). The list ends at the next ## heading."""
    found = REFERENCES_HEADING.search(text)
    if found is None:
        raise SurveyError(f"{DRAFT}: no '## References' heading")
    rest = text[found.end() :]
    end = re.search(r"^## ", rest, re.M)
    return text[: found.start()], rest if end is None else rest[: end.start()]


def cited_ids(text: str) -> tuple[list[str], list[str]]:
    """(arXiv ids, web ids) of the reference list, in list order."""
    papers: list[str] = []
    web: list[str] = []
    for item in REFERENCE_ITEM.findall(_split_references(text)[1]):
        if item.startswith("web-"):
            web.append(item)
        elif ARXIV_ID.fullmatch(item):
            papers.append(item)
        else:
            raise SurveyError(f"{DRAFT}: reference id {item!r} is neither an arXiv id nor web-")
    return papers, web


def _caption_paragraphs(text: str) -> int:
    """Paragraphs that open with "Table N. " and stand directly before a pipe table."""
    blocks = [block.strip() for block in re.split(r"\n\s*\n", text) if block.strip()]
    return sum(
        1
        for block, after in pairwise(blocks)
        if CAPTION_PARAGRAPH.match(block) and after.startswith("|")
    )


def draft_features(text: str) -> dict[str, int]:
    """The draft measured with its number and quote markers removed and their values kept.
    The quote markers and the words of each quote are counted on the raw text."""
    clean = MARKER.sub("", text)
    before, references = _split_references(clean)
    title = next((ln[2:] for ln in clean.splitlines() if ln.startswith("# ")), "")
    found = re.search(r"^## Abstract\s*$(.*?)(?=^#)", clean, re.M | re.S)
    abstract = found[1] if found else ""
    items = REFERENCE_ITEM.findall(references)
    rules = TABLE_RULE.findall(clean)
    quotes = [count_words(MARKER.sub("", quote)) for quote in QUOTE.findall(text)]
    return {
        "title_words": count_words(title),
        "abstract_words": count_words(abstract),
        "abstract_characters": len(abstract.strip()),
        "words": count_words(clean),
        "tables": len(rules),
        "figures": len(IMAGE.findall(clean)),
        "references": len(items),
        "web_sources": sum(1 for item in items if item.startswith("web-")),
        "citation_marks": len(CITED_ID.findall(before)),
        "quote_markers": len(QUOTE_MARKER.findall(text)),
        "numbered_sections": len(NUMBERED_SECTION.findall(clean)),
        "appendices": len(APPENDIX.findall(clean)),
        "widest_table_columns": max((rule.count("|") - 1 for rule in rules), default=0),
        "reference_entries_et_al": sum(
            1 for line in REFERENCE_LINE.findall(references) if "et al." in line
        ),
        "caption_paragraphs": _caption_paragraphs(clean),
        "quotes_40_words": sum(1 for words in quotes if words >= LONG_QUOTE_WORDS),
        "abstract_citations": len(CITED_ID.findall(abstract)),
    }


# ---- boundaries: library, views, stored rows ------------------------------------------------


def parse_meta(raw: str, name: str, paper_id: str) -> Meta:
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise SurveyError(f"{name}: not valid JSON: {exc}") from exc
    if not isinstance(data, dict) or data.get("id") != paper_id:
        raise SurveyError(f"{name}: expected an object with id {paper_id!r}")
    title, authors = data.get("title"), data.get("authors")
    abstract, published = data.get("abstract"), data.get("published")
    if not (isinstance(title, str) and title.strip()):
        raise SurveyError(f"{name}: title is not a text")
    if not (isinstance(authors, list) and authors and all(isinstance(a, str) for a in authors)):
        raise SurveyError(f"{name}: authors is not a list of names")
    if not isinstance(abstract, str):
        raise SurveyError(f"{name}: abstract is not a text")
    if not (isinstance(published, str) and re.match(r"\d{4}-\d{2}-\d{2}", published)):
        raise SurveyError(f"{name}: published is not a date")
    return Meta(title=title, authors=authors, abstract=abstract, published=published)


def _read_library_file(path: Path) -> str:
    if not path.is_file():
        raise SurveyError(f"{path}: missing")
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise SurveyError(f"{path}: not UTF-8 text") from exc


def extract_papers(library: Path, ids: Sequence[str]) -> dict[str, Paper]:
    """One row per cited paper. Opens only <id>/meta.json and <id>/paper.txt."""
    if not library.is_dir():
        raise SurveyError(f"{library}: literature library folder not found")
    out: dict[str, Paper] = {}
    for paper_id in ids:
        folder = library / paper_id
        if not folder.is_dir():
            raise SurveyError(f"{folder}: paper folder missing")
        meta = parse_meta(_read_library_file(folder / META), str(folder / META), paper_id)
        text = _read_library_file(folder / TEXT)
        if not text.strip():
            raise SurveyError(f"{folder / TEXT}: holds no text")
        out[paper_id] = paper_row(meta, text)
    return out


def _is_code(value: object, allowed: tuple[Code, ...]) -> bool:
    # type first, so that True never passes for 1 and 1 never passes for True
    return any(type(value) is type(a) and value == a for a in allowed)


def parse_views(text: str, cited: Sequence[str], name: str = VIEWS) -> list[View]:
    """The view rows of a JSONL text. Raises SurveyError with the line number on any bad row."""
    views: list[View] = []
    seen: set[tuple[str, str, str]] = set()
    for number, line in enumerate(text.splitlines(), 1):
        where = f"{name}:{number}"
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise SurveyError(f"{where}: not a JSON object: {exc}") from exc
        if not isinstance(row, dict):
            raise SurveyError(f"{where}: not a JSON object")
        kind = row.get("kind")
        if kind not in VOCABULARY:
            raise SurveyError(f"{where}: kind {kind!r} is not one of {sorted(VOCABULARY)}")
        vocabulary = VOCABULARY[kind]
        want = {*ROW_KEYS, *vocabulary}
        if set(row) != want:
            missing, extra = sorted(want - set(row)), sorted(set(row) - want)
            raise SurveyError(f"{where}: missing keys {missing}, extra keys {extra}")
        if row["id"] not in cited:
            raise SurveyError(f"{where}: id {row['id']!r} is not a cited paper")
        if row["coder"] not in CODERS:
            raise SurveyError(f"{where}: coder {row['coder']!r} is not A or B")
        page = row["page"]
        if type(page) is not int or page < 1:
            raise SurveyError(f"{where}: page {page!r} is not a positive whole number")
        for key, allowed in vocabulary.items():
            value = row[key]
            if allowed is FREE:
                if not isinstance(value, str):
                    raise SurveyError(f"{where}: {key} is not a text")
            elif not _is_code(value, allowed):
                raise SurveyError(f"{where}: {key} {value!r} is not one of {list(allowed)}")
        slot = (row["id"], row["coder"], kind)
        if slot in seen:
            raise SurveyError(f"{where}: a second row for id, coder and kind {list(slot)}")
        seen.add(slot)
        codes = {key: row[key] for key in vocabulary}
        views.append(View(id=row["id"], coder=row["coder"], kind=kind, page=page, codes=codes))
    return views


def parse_paper(raw: object, where: str) -> Paper:
    if not isinstance(raw, dict) or set(raw) != set(PAPER_FIELDS):
        raise SurveyError(f"{where}: expected an object with the keys {list(PAPER_FIELDS)}")
    return Paper(**raw)


# ---- values ---------------------------------------------------------------------------------


def _entry(value: int | float | None) -> Entry:
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return {"text": "none" if value is None else str(value), "value": value}


def segment(code: Code) -> str:
    """The part of a key that names a value: true, false, 1, run_in, Table_N_colon."""
    if isinstance(code, bool):
        return "true" if code else "false"
    text = str(code)
    return text.replace(" ", "_").replace(":", "_colon").replace(".", "_period")


def _closed(kind: str) -> dict[str, tuple[Code, ...]]:
    return {key: allowed for key, allowed in VOCABULARY[kind].items() if allowed is not FREE}


def _counts(prefix: str, rows: Sequence[Mapping[str, Code]], kind: str) -> dict[str, Entry]:
    out = {f"{prefix}.rows": _entry(len(rows))}
    for key, allowed in _closed(kind).items():
        for code in allowed:
            n = sum(1 for row in rows if _is_code(row[key], (code,)))
            out[f"{prefix}.{key}.{segment(code)}"] = _entry(n)
    return out


def agreement(views: Sequence[View]) -> dict[str, Entry]:
    """For each closed field of kind first: pairs coded by both coders, and pairs that agree."""
    by_coder = {
        coder: {v.id: v.codes for v in views if v.kind == "first" and v.coder == coder}
        for coder in CODERS
    }
    a, b = by_coder["A"], by_coder["B"]
    both = sorted(set(a) & set(b))
    out = {"survey.agreement.pairs": _entry(len(both))}
    for key in _closed("first"):
        if key in NOT_AGREED:
            continue
        same = sum(1 for pid in both if _is_code(a[pid][key], (b[pid][key],)))
        out[f"survey.agreement.{key}.pairs"] = _entry(len(both))
        out[f"survey.agreement.{key}.agree"] = _entry(same)
    return out


def survey_values(
    papers: Mapping[str, Paper], views: Sequence[View], draft: Mapping[str, int]
) -> dict[str, Entry]:
    rows = list(papers.values())
    values = {
        "survey.papers": _entry(len(rows)),
        "survey.web_sources": _entry(draft["web_sources"]),
    }
    for name, allowed in (
        ("citation_style", CITATION_STYLES),
        ("heading_numbering", NUMBERINGS),
        ("reference_list", REFERENCE_LISTS),
    ):
        for value in allowed:
            n = sum(1 for row in rows if getattr(row, name) == value)
            values[f"survey.{name}.{value}"] = _entry(n)
    for kind in SECTION_KINDS:
        values[f"survey.section.{kind}"] = _entry(sum(1 for row in rows if kind in row.sections))
    for name in MEDIANS:
        have = [v for row in rows if (v := getattr(row, name)) is not None]
        values[f"survey.min.{name}"] = _entry(min(have) if have else None)
        values[f"survey.median.{name}"] = _entry(statistics.median(have) if have else None)
        values[f"survey.max.{name}"] = _entry(max(have) if have else None)
        values[f"survey.median.{name}.n"] = _entry(len(have))
    first = [v.codes for v in views if v.kind == "first" and v.coder == "A"]
    values.update(_counts("survey.first", first, "first"))
    for family in FAMILIES:
        for columns in COLUMNS:
            n = sum(1 for c in first if c["template_family"] == family and c["columns"] == columns)
            values[f"survey.first.family_columns.{family}.{columns}"] = _entry(n)
    values.update(_counts("survey.table", [v.codes for v in views if v.kind == "table"], "table"))
    values.update(agreement(views))
    values.update({f"draft.{name}": _entry(n) for name, n in draft.items()})
    return values


def sources(ids: Sequence[str]) -> dict[str, list[str]]:
    """The paths the build reads. Library paths are relative to the library folder."""
    library = [f"{pid}/{name}" for pid in sorted(ids) for name in (META, TEXT)]
    return {"library": library, "repo": [DRAFT, VIEWS]}


def numbers_object(
    papers: Mapping[str, Paper], views: Sequence[View], draft_text: str
) -> dict[str, Any]:
    return {
        "papers": {pid: asdict(papers[pid]) for pid in sorted(papers)},
        "sources": sources(list(papers)),
        "values": survey_values(papers, views, draft_features(draft_text)),
    }


def dump(numbers: Mapping[str, Any]) -> str:
    return json.dumps(numbers, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


# ---- the document ---------------------------------------------------------------------------


def _table(header: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join(":---" for _ in header) + "|"]
    lines += ["| " + " | ".join(row) + " |" for row in rows]
    return "\n".join(lines)


def _shown(code: Code) -> str:
    return f"`{segment(code) if isinstance(code, bool) else code}`"


def render(numbers: Mapping[str, Any], views: Sequence[View]) -> str:
    values: Mapping[str, Entry] = numbers["values"]

    def text(key: str) -> str:
        return str(values[key]["text"])

    counts: list[list[str]] = []
    for name, allowed in (
        ("citation_style", CITATION_STYLES),
        ("heading_numbering", NUMBERINGS),
        ("reference_list", REFERENCE_LISTS),
    ):
        counts += [[f"`{name}`", f"`{v}`", text(f"survey.{name}.{v}")] for v in allowed]
    counts += [["`section`", f"`{kind}`", text(f"survey.section.{kind}")] for kind in SECTION_KINDS]
    medians = [
        [
            f"`{name}`",
            *(text(f"survey.{part}.{name}") for part in ("min", "median", "max")),
            text(f"survey.median.{name}.n"),
        ]
        for name in MEDIANS
    ]
    family_columns = [
        [f"`{family}`", *(text(f"survey.first.family_columns.{family}.{n}") for n in COLUMNS)]
        for family in FAMILIES
    ]

    def coded(prefix: str, kind: str) -> list[list[str]]:
        return [
            [f"`{key}`", _shown(code), text(f"{prefix}.{key}.{segment(code)}")]
            for key, allowed in _closed(kind).items()
            for code in allowed
        ]

    agreed = [
        [f"`{key}`", text(f"survey.agreement.{key}.pairs"), text(f"survey.agreement.{key}.agree")]
        for key in _closed("first")
        if key not in NOT_AGREED
    ]
    draft = [[f"`{name}`", text(f"draft.{name}")] for name in DRAFT_FEATURES]
    coder_a = {v.id: v.codes for v in views if v.kind == "first" and v.coder == "A"}
    per_paper = []
    for pid, row in numbers["papers"].items():
        a = coder_a.get(pid, {})
        cells = [row[k] for k in ("year", "pages", "body_pages", "abstract_words")]
        cells += [row["citation_style"], row["heading_numbering"], row["tables"], row["figures"]]
        cells += [a.get("template_family"), a.get("columns")]
        per_paper.append([pid, *("" if c is None else str(c) for c in cells)])

    return TEMPLATE.format(
        papers=text("survey.papers"),
        web_sources=text("survey.web_sources"),
        first_rows=text("survey.first.rows"),
        table_rows=text("survey.table.rows"),
        overlap=text("survey.agreement.pairs"),
        counts=_table(("Feature", "Value", "Papers"), counts),
        medians=_table(("Feature", "Min", "Median", "Max", "Papers with a value"), medians),
        first=_table(("Field", "Value", "Papers"), coded("survey.first", "first")),
        family_columns=_table(("Family", "One column", "Two columns"), family_columns),
        table=_table(("Field", "Value", "Papers"), coded("survey.table", "table")),
        agreement=_table(("Field", "Pairs", "Same value"), agreed),
        draft=_table(("Feature", "Value"), draft),
        per_paper=_table(PER_PAPER_HEADER, per_paper),
    )


PER_PAPER_HEADER = (
    "Id",
    "Year",
    "Pages",
    "Body pages",
    "Abstract words",
    "Citation style",
    "Heading numbering",
    "Tables",
    "Figures",
    "Template family of coder A",
    "Columns of coder A",
)

TEMPLATE = """\
# Format survey of the papers that the v2 draft cites

This file is generated by `scripts/v2/format_survey.py` from \
`results/paper_v2/FORMAT_SURVEY.numbers.json` and `results/paper_v2/FORMAT_VIEWS.jsonl`. \
Do not edit it by hand. `uv run python -m scripts.v2.format_survey check` compares it with a \
fresh build.

## What was read

- The set is the {papers} arXiv papers in the reference list of `docs/paper_v2/PAPER_V2.md`. \
The {web_sources} web sources of that list are not papers, and the survey leaves them out.
- The text features come from the extracted text of each paper and from its metadata \
(`paper.txt` and `meta.json` in the local literature library, which is not in this repository). \
Each text feature is a pattern match on that text. No person checked each row.
- The page views come from a language model that looked at page images. One pass coded page 1 \
of {first_rows} papers. A second pass coded the first page with a table caption for \
{table_rows} papers, and it coded page 1 of {overlap} papers again. A fixed seed drew those \
papers. Each field has a closed list of values. The author did not check each row.

## Limits

- The set is the papers that one draft cites. It is not a sample of a field, and a count here \
says nothing about papers outside the set.
- A pattern can miss a heading or a citation mark that the text extraction broke. The value \
"unclear" or "unknown" counts the papers where the pattern does not decide.
- The page views are model output. The agreement table shows how often two passes gave the same \
value for the same page. It does not show that the value is right.
- A template family with the basis "layout" is a judgment from the look of the page, because \
the page names no venue.
- The survey describes form only. It does not rate any paper.
- A numeric mark can be a range of values and no citation. A paper whose text holds such \
brackets beside author and year marks can count as "unclear".
- `references` is the highest entry number of a numbered list. The text extraction can drop an \
entry or change the order, so the value is not always the number of entries.
- `tables` and `figures` are the highest caption number. A paper that starts its numbers again \
in an appendix gets a count that is too low.
- The count for `appendix` is too low. Many appendices open with a heading such as \
"A Additional results", which does not hold the word.

## How each feature is measured

Text features of a paper. The text is `paper.txt`, where a form feed ends a page.

- `pages` counts the pages that hold text. `words` counts the words of the whole text, split at \
white space. Both include the reference list and the appendices.
- `body_pages` is the number of the page on which the reference list starts.
- `title_words`, `abstract_words`, `n_authors` and the year come from the arXiv metadata in \
`meta.json`, not from the page text.
- `citation_style` looks at the text before the reference list, or at the whole text when it \
finds no reference list. A numeric mark is a square bracket that holds only numbers of 1 to 3 \
digits, such as `[12]`, `[3, 7]` or `[4-6]`. A year in brackets, such as `[2024]`, is no \
numeric mark. An author and year mark is a name with a year, such as `Smith et al. (2023)` or \
`(Smith and Lee, 2022)`. The style is `numeric` when the text holds at least 5 numeric marks \
and at least 3 times as many numeric marks as author and year marks. `author_year` is the \
mirror of that rule. Every other paper is `unclear`.
- `heading_numbering` is the kind of number before the heading "Introduction". When the text \
has no such heading, the rule reads the earliest heading of a related work, threat model, \
discussion, limitations or conclusion section. A number that stands alone on the line before \
the heading, on the same page, counts.
- `section` counts a paper for a kind when a heading line holds the name of the kind, such as \
"Related Work", "Limitations" or "Ethics Statement". A heading line has an optional number, \
then at most 6 words that start with a capital letter and hold only letters and the marks \
`&`, `,`, `:`, `'` and `-`. `SECTION_KINDS` in the script holds the patterns.
- `tables` and `figures` are the highest number N of a line that starts with "Table N" or \
"Figure N" and goes on with a colon, a period, a bar or the line end. "Fig. N" and Roman numbers \
count too. The appendices count.
- `reference_list` is `numbered` when the text after the heading "References" or \
"Bibliography" opens with an entry `[N]` or `1.`, or when at least 3 of its lines open with \
`[N]`. `references` is then the highest entry number. An unnumbered list gives no value.

Page views. Kind `first` is page 1 of a paper. Kind `table` is one page with a table caption. \
`VOCABULARY` in the script holds each field and its closed list of values.

- `template_family` names the look of the page: a venue style such as `neurips` or `acl`, \
`article` for a plain LaTeX article, or `other`.
- `family_basis` is `mark` when a line or a logo on the page names the venue, and `layout` when \
the coder judged from the layout.
- `abstract_form` is `heading` for a heading "Abstract" on its own line, and `run_in` when the \
word starts the paragraph.
- `section_numbering` and `citation_marks` describe the earliest section heading and the \
citations in the text of page 1.
- `rule_style` is `booktabs` for horizontal lines only (at the top, under the header and at the \
bottom), `grid` for lines around the cells, and `other` for the rest.
- `table_font` is `smaller` when the table text is visibly smaller than the body text of the \
page.

The draft. `words` counts the Markdown source with the markers removed. The bars and the rule \
lines of its tables count as words, so this value does not compare with the `words` of a paper. \
`abstract_characters` counts the characters of the abstract with the markers removed. \
`citation_marks` counts the brackets with one or more ids before the reference list. \
`caption_paragraphs` counts \
the paragraphs that start with a label such as "Table 6.4a." and stand directly before a table. \
`quotes_40_words` counts the marked quotes of 40 words or more. `reference_entries_et_al` counts \
the reference entries that hold "et al.".

## Text features: counts over the {papers} papers

{counts}

## Text features: median and range

{medians}

## First pages

{first}

## Template family by columns

{family_columns}

## Table pages

{table}

## Agreement of the two passes on page 1

{agreement}

## The draft, measured the same way

{draft}

## One row per paper

{per_paper}
"""


# ---- commands -------------------------------------------------------------------------------


def _read_repo_file(root: Path, rel: str) -> str:
    path = root / rel
    if not path.is_file():
        raise SurveyError(f"{rel}: missing")
    return path.read_text(encoding="utf-8")


def build(root: Path, library: Path) -> int:
    """Write the numbers file and the document. Nothing is written on any error."""
    try:
        draft_text = _read_repo_file(root, DRAFT)
        ids, _ = cited_ids(draft_text)
        views = parse_views(_read_repo_file(root, VIEWS), ids)
        numbers = numbers_object(extract_papers(library, ids), views, draft_text)
        document = render(numbers, views)
    except SurveyError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    for rel, text in ((NUMBERS, dump(numbers)), (DOC, document)):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {NUMBERS} and {DOC}: {len(ids)} papers, {len(views)} view rows")
    return 0


def _differences(name: str, have: Mapping[str, Any], want: Mapping[str, Any]) -> list[str]:
    out = []
    for key in sorted(set(have) | set(want)):
        if key not in have:
            out.append(f"{name}.{key}: missing from {NUMBERS}, a fresh build has {want[key]!r}")
        elif key not in want:
            out.append(f"{name}.{key}: in {NUMBERS}, a fresh build has no such key")
        elif have[key] != want[key]:
            out.append(f"{name}.{key}: {NUMBERS} has {have[key]!r}, a fresh build {want[key]!r}")
    return out


def check(root: Path, library: Path) -> int:
    """Compare the numbers file and the document with a fresh build. Writes nothing."""
    try:
        stored = json.loads(_read_repo_file(root, NUMBERS))
        if not isinstance(stored, dict) or set(stored) != {"papers", "sources", "values"}:
            raise SurveyError(f"{NUMBERS}: expected the keys papers, sources and values")
        if not isinstance(stored["papers"], dict):
            raise SurveyError(f"{NUMBERS}: papers is not an object")
        papers = {
            pid: parse_paper(raw, f"{NUMBERS}: papers.{pid}")
            for pid, raw in stored["papers"].items()
        }
        draft_text = _read_repo_file(root, DRAFT)
        ids, _ = cited_ids(draft_text)
        views = parse_views(_read_repo_file(root, VIEWS), ids)
        problems: list[str] = []
        if sorted(ids) != sorted(papers):
            problems.append(f"papers: {NUMBERS} holds {sorted(papers)}, the draft cites {ids}")
        if library.is_dir():
            fresh = extract_papers(library, ids)
            for pid in ids:
                old = asdict(papers[pid]) if pid in papers else {}
                problems += _differences(f"papers.{pid}", old, asdict(fresh[pid]))
        else:
            print(f"library not found at {library}: paper rows not extracted again")
        numbers = numbers_object(papers, views, draft_text)
        problems += _differences("values", stored["values"], numbers["values"])
        problems += _differences("sources", stored["sources"], numbers["sources"])
        if _read_repo_file(root, DOC) != render(numbers, views):
            problems.append(f"{DOC}: differs from a fresh render")
    except (SurveyError, json.JSONDecodeError, TypeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if problems:
        print("\n".join(problems))
        print(f"{len(problems)} differences from a fresh build")
        return 1
    print(f"OK: {NUMBERS} and {DOC} match a fresh build")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="scripts.v2.format_survey", description=__doc__)
    parser.add_argument("command", choices=("build", "check"))
    parser.add_argument(
        "--library", type=Path, default=REPO / LIBRARY, help=f"default {LIBRARY} in the repo"
    )
    args = parser.parse_args(argv)
    run = build if args.command == "build" else check
    return run(REPO, args.library)


if __name__ == "__main__":
    sys.exit(main())
