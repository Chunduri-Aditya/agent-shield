"""The v2 paper page: site/paper_v2.html is a fresh build of its two Markdown sources.

`scripts/v2/paper_v2_page.py` renders docs/paper_v2/OVERVIEW.md and docs/paper_v2/PAPER_V2.md
into one static page. These tests read the sources and the page with their own code: a line scan
for the ## headings and the markers, and html.parser for the headings and links of the page.
"""

from __future__ import annotations

import re
import shutil
from html.parser import HTMLParser
from pathlib import Path

import pytest

from scripts.multimodal_injection import paper_numbers
from scripts.v2 import paper_v2_page as page

REPO = Path(__file__).resolve().parent.parent
PAGE = REPO / "site" / "paper_v2.html"
SOURCES = (REPO / "docs" / "paper_v2" / "OVERVIEW.md", REPO / "docs" / "paper_v2" / "PAPER_V2.md")
NUMBERS = REPO / "results" / "paper_v2" / "PAPER_V2.numbers.json"
QUOTE_OPEN = re.compile(r"<!--q:[^>]*?-->")
QUOTE_CLOSE = "<!--/q-->"
COMMENT = re.compile(r"<!--.*?-->", re.S)
HEADINGS = ("h1", "h2", "h3", "h4", "h5", "h6")


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _h2_texts(path: Path) -> list[str]:
    """The text of each ## heading outside a code fence, without comments, backticks or stars."""
    out: list[str] = []
    fenced = False
    for line in _read(path).splitlines():
        if line.startswith("```"):
            fenced = not fenced
        elif not fenced and line.startswith("## "):
            out.append(" ".join(re.sub(r"[`*]", "", COMMENT.sub("", line[3:])).split()))
    return out


class _Outline(HTMLParser):
    """Every id, every heading with its id and text, and every link inside the nav."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.ids: list[str] = []
        self.headings: list[tuple[str, str]] = []
        self.links: list[tuple[str, str]] = []
        self._nav = 0
        self._heading: tuple[str, list[str]] | None = None
        self._link: tuple[str, list[str]] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = dict(attrs)
        if attr.get("id"):
            self.ids.append(attr["id"] or "")
        if tag == "nav":
            self._nav += 1
        elif tag in HEADINGS:
            self._heading = (attr.get("id") or "", [])
        elif tag == "a" and self._nav:
            self._link = (attr.get("href") or "", [])

    def handle_endtag(self, tag: str) -> None:
        if tag == "nav":
            self._nav -= 1
        elif tag in HEADINGS and self._heading is not None:
            self.headings.append((self._heading[0], " ".join("".join(self._heading[1]).split())))
            self._heading = None
        elif tag == "a" and self._link is not None:
            self.links.append((self._link[0], " ".join("".join(self._link[1]).split())))
            self._link = None

    def handle_data(self, data: str) -> None:
        for open_part in (self._heading, self._link):
            if open_part is not None:
                open_part[1].append(data)


def _outline(text: str) -> _Outline:
    parser = _Outline()
    parser.feed(text)
    parser.close()
    return parser


def _html(markdown: str) -> str:
    return page.render(markdown, "t", "test.md").html


def _ids(text: str) -> list[str]:
    return re.findall(r'\bid="([^"]+)"', text)


def _style(text: str) -> str:
    return "".join(re.findall(r"<style>(.*?)</style>", text, re.S))


# 1. The tracked page is the build of the tracked sources.


def test_the_page_equals_a_fresh_build() -> None:
    assert _read(PAGE) == page.build(REPO)


# 2. Every marker reaches the page unchanged and in place, and the marker tool passes on it.


def test_the_marker_tool_passes_on_the_page(capsys: pytest.CaptureFixture[str]) -> None:
    command = ["--numbers", str(NUMBERS), "check", str(PAGE)]
    assert paper_numbers.main(command) == 0, capsys.readouterr().out


def test_every_marker_of_the_sources_is_in_the_page_once_and_in_order() -> None:
    text = _read(PAGE)
    sources = [_read(path) for path in SOURCES]
    numbers = [m.group(0) for s in sources for m in paper_numbers.MARKER.finditer(s)]
    assert numbers
    assert paper_numbers.count_markers(text) == sum(map(paper_numbers.count_markers, sources))
    assert [m.group(0) for m in paper_numbers.MARKER.finditer(text)] == numbers
    quotes = [q for s in sources for q in QUOTE_OPEN.findall(s)]
    assert quotes
    assert QUOTE_OPEN.findall(text) == quotes
    assert text.count(QUOTE_CLOSE) == sum(s.count(QUOTE_CLOSE) for s in sources) == len(quotes)


# 3. Headings, ids and the nav.


def test_the_nav_links_each_h2_heading_of_both_sources_to_its_heading() -> None:
    outline = _outline(_read(PAGE))
    expected = [text for path in SOURCES for text in _h2_texts(path)]
    assert expected
    assert [text for _, text in outline.links] == expected
    heading_text = dict(outline.headings)
    for href, text in outline.links:
        assert href.startswith("#"), href
        assert outline.ids.count(href[1:]) == 1, href
        assert heading_text.get(href[1:]) == text, href


def test_every_heading_of_the_page_has_an_id_and_no_id_repeats() -> None:
    outline = _outline(_read(PAGE))
    assert outline.headings
    assert all(anchor for anchor, _ in outline.headings)
    assert len(outline.ids) == len(set(outline.ids))


def test_heading_ids_take_the_prefix_stay_unique_and_survive_a_number_refill() -> None:
    def source(value: str) -> str:
        heading = f"## Map of <!--n:k-->{value}<!--/n--> papers\n\n"
        return "# Title\n\n" + heading + heading

    ids = _ids(page.render(source("49"), "a", "x.md").html)
    assert len(ids) == len(set(ids)) == 3
    assert all(anchor.startswith("a-") for anchor in ids)
    assert _ids(page.render(source("50"), "a", "x.md").html) == ids
    assert not set(_ids(page.render(source("49"), "b", "x.md").html)) & set(ids)


# 4. Static and self contained.


def test_the_page_is_static_and_self_contained() -> None:
    text = _read(PAGE)
    for banned in ("<script", "<link", "<iframe"):
        assert banned not in text.lower(), banned
    assert not re.search(r"<img[^>]*\bsrc\s*=\s*[\"']?(?:[a-z]+:)?//", text, re.I)
    style = _style(text)
    assert style
    for banned in ("@import", "url(", "transition", "animation", "@keyframes"):
        assert banned not in style.lower(), banned


def test_every_table_of_the_page_sits_in_a_wrapper_that_scrolls_sideways() -> None:
    text = _read(PAGE)
    tables = text.count("<table>")
    assert tables
    assert len(re.findall(r'<div class="table-wrap"[^>]*>\s*<table>', text)) == tables
    assert re.search(r"\.table-wrap\s*\{[^}]*overflow-x:\s*auto", _style(text))


# 5. Rendering of small sources.


def test_a_pipe_table_keeps_every_body_row() -> None:
    html = _html("| a | b |\n|---|---|\n| 1 | 2 |\n| 3 | 4 |\n| 5 | 6 |\n")
    body = re.search(r"<tbody>(.*?)</tbody>", html, re.S)
    assert body is not None
    assert body.group(1).count("<tr>") == 3


def test_a_fenced_code_block_keeps_its_text_escaped() -> None:
    html = _html("```bash\necho '<b>' && cat a > b\n```\n")
    assert "<pre><code" in html
    assert "echo '&lt;b&gt;' &amp;&amp; cat a &gt; b" in html
    assert "<b>" not in html


def test_a_number_marker_in_a_table_cell_survives() -> None:
    marker = "<!--n:s1.panel.models-->13<!--/n-->"
    html = _html(f"| Item | Count |\n|---|---|\n| models | {marker} |\n")
    assert f"<td>{marker}</td>" in html


def test_text_that_looks_like_markup_is_escaped() -> None:
    assert _html("When a < b and c > d, R&D holds.\n") == (
        "<p>When a &lt; b and c &gt; d, R&amp;D holds.</p>\n"
    )


def test_a_paragraph_that_opens_with_a_marker_is_still_a_paragraph() -> None:
    html = _html('<!--q:repo:x.md:1-->"Quoted."<!--/q--> The rule names `a < b`.\n')
    assert html.startswith("<p><!--q:repo:x.md:1-->&quot;Quoted.&quot;<!--/q-->")
    assert html.endswith("<code>a &lt; b</code>.</p>\n")


@pytest.mark.parametrize(
    "raw", ["<script>alert(1)</script>", "Text <img src=x> text", "<div>block</div>"]
)
def test_raw_html_other_than_a_comment_is_refused(raw: str) -> None:
    with pytest.raises(ValueError, match=r"test\.md:1"):
        page.render(raw + "\n", "t", "test.md")


def test_a_comment_that_is_not_a_marker_passes_unchanged() -> None:
    assert _html("Text <!-- a note --> text.\n") == "<p>Text <!-- a note --> text.</p>\n"


# 6. --check reports a changed source and writes nothing.


def test_check_exits_one_when_a_source_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for rel in (page.OVERVIEW, page.PAPER, page.OUT):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / rel, tmp_path / rel)
    monkeypatch.setattr(page, "REPO", tmp_path)
    assert page.main(["--check"]) == 0
    capsys.readouterr()

    paper = tmp_path / page.PAPER
    text = _read(paper)
    assert "## Abstract" in text
    paper.write_text(text.replace("## Abstract", "## Abstrakt", 1), encoding="utf-8")
    built = (tmp_path / page.OUT).read_bytes()
    assert page.main(["--check"]) == 1
    assert capsys.readouterr().err.splitlines() == [f"differs from a fresh build: {page.OUT}"]
    assert (tmp_path / page.OUT).read_bytes() == built

    assert page.main([]) == 0
    assert page.main(["--check"]) == 0
