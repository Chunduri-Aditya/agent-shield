"""The LaTeX build of the v2 paper: build/paper_v2/paper_v2.tex from docs/paper_v2/PAPER_V2.md.

`scripts/v2/paper_v2_tex.py` renders the Markdown draft to one LaTeX file. Nothing compiles in
the test run, so these tests check the structure of the output. The expected counts of the real
draft come from regular expressions on the Markdown in this file, not from the generator.
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

import pytest
from markdown_it.token import Token

from scripts.multimodal_injection.paper_numbers import MARKER
from scripts.v2 import paper_v2_tex as tex
from scripts.v2.paper_v2_page import PAPER, PARSER

REPO = Path(__file__).resolve().parent.parent
DRAFT = REPO / PAPER
ID = r"(?:\d{4}\.\d{5}|web-[a-z0-9-]+)"
ALLOWED = {
    "geometry",
    "fontenc",
    "mathptmx",
    "microtype",
    "booktabs",
    "longtable",
    "array",
    "enumitem",
    "xcolor",
    "caption",
    "hyperref",
    "url",
}
LINE = 6.5 * 72.27  # \linewidth in TeX points: letter paper with 1 inch margins
SLACK = 2.0  # pt that each column keeps beyond its widest unbreakable piece
SPEC = re.compile(r"dimexpr (\d+)\.(\d{3})\\linewidth-(\d+)\.(\d{3})\\tabcolsep\\relax")
HEX_RUN = re.compile(r"[0-9a-fA-F]{16,}")
STRETCH = "\\renewcommand{\\arraystretch}{1.15}"
OPTIONAL_ARGUMENT = re.compile(
    r"(\\\\|\\item|\\toprule|\\midrule|\\bottomrule|\\endhead|\\endfirsthead)\s*\["
)
REF = (
    "- [2601.00001] Ann Author (2026). *A title.* arXiv 2601.00001. "
    "https://arxiv.org/abs/2601.00001\n"
)
CAPTION = "Table 1.1. A caption.\n\n"  # each table needs its caption paragraph


def _doc(body: str, refs: str = REF, cite: str = "[2601.00001]", author: str = "") -> str:
    """A small draft. The body starts on line 13, after the heading of section 1."""
    return (
        "# A title\n\n"
        f"{author or 'Ann Author, Some University, `ann@example.org`'}\n\n"
        "Status: draft.\n\n"
        "## Abstract\n\n"
        f"An abstract that cites {cite}.\n\n"
        "## 1. Intro\n\n"
        f"{body}\n\n"
        "## References\n\n"
        f"{refs}"
    )


def _render(body: str, **kwargs: str) -> tex.Tex:
    return tex.render(_doc(body, **kwargs), "t.md")


def _latex(body: str) -> str:
    """The LaTeX of the body alone, between the section heading and the reference list."""
    text = _render(body).text
    return text.split("\\section{Intro}\n\n", 1)[1].split("\\begin{thebibliography}", 1)[0].strip()


def _without_texttt(text: str) -> str:
    out, pos = [], 0
    while (start := text.find("\\texttt{", pos)) >= 0:
        out.append(text[pos:start])
        depth, i = 0, start + len("\\texttt")
        while True:
            if text[i] == "\\":
                i += 2
                continue
            depth += {"{": 1, "}": -1}.get(text[i], 0)
            i += 1
            if depth == 0:
                break
        pos = i
    return "".join(out) + text[pos:]


def _scan(text: str) -> tuple[int, list[str]]:
    """Brace depth and open environments after the text. An escaped character and a comment do
    not count. A brace that closes below zero or an environment closed out of order fails."""
    depth, stack, i = 0, [], 0
    while i < len(text):
        if match := re.match(r"\\(begin|end)\{([^{}]*)\}", text[i:]):
            if match[1] == "begin":
                stack.append(match[2])
            else:
                assert stack and stack.pop() == match[2], (i, match[0])
            i += match.end()
        elif text[i] == "\\":
            i += 2
        elif text[i] == "%":
            i = text.find("\n", i) + 1 or len(text)
        else:
            depth += {"{": 1, "}": -1}.get(text[i], 0)
            assert depth >= 0, i
            i += 1
    return depth, stack


def _spec(latex: str) -> list[tuple[int, int]]:
    """(F, C) in thousandths for each column p{\\dimexpr F\\linewidth-C\\tabcolsep\\relax}."""
    return [(int(a) * 1000 + int(b), int(c) * 1000 + int(d)) for a, b, c, d in SPEC.findall(latex)]


def _rows(markdown: str) -> list[list[list[Token]]]:
    """The cells of each pipe table, header row first, as the parser gives them."""
    tables: list[list[list[Token]]] = []
    inside = False
    for token in PARSER.parse(markdown):
        if token.type in ("table_open", "table_close"):
            inside = token.type == "table_open"
            if inside:
                tables.append([])
        elif inside and token.type == "tr_open":
            tables[-1].append([])
        elif inside and token.type == "inline":
            tables[-1][-1].append(token)
    return tables


def _tables(text: str) -> list[tuple[int, list[str]]]:
    """(column count, rows) of each longtable. A row is a line that ends with \\\\."""
    out = []
    for match in re.finditer(r"\\begin\{longtable\}(.*?)\\end\{longtable\}", text, re.S):
        spec, *lines = match[1].split("\n")
        rows = [r for r in lines if r.endswith("\\\\") and not r.startswith("\\caption*")]
        out.append((spec.count("p{\\dimexpr"), rows))
    return out


# 1. Characters.


@pytest.mark.parametrize(
    ("char", "latex"),
    [
        ("\\", r"\textbackslash{}"),
        ("{", r"\{"),
        ("}", r"\}"),
        ("$", r"\$"),
        ("&", r"\&"),
        ("#", r"\#"),
        ("^", r"\textasciicircum{}"),
        ("_", r"\_"),
        ("%", r"\%"),
        ("~", r"\textasciitilde{}"),
        ("<", r"\textless{}"),
        (">", r"\textgreater{}"),
        ("|", r"\textbar{}"),
        ("[", "{[}"),
        ("]", "{]}"),
        ("\N{MULTIPLICATION SIGN}", r"$\times$"),
        ("\N{GREEK SMALL LETTER KAPPA}", r"$\kappa$"),
        ("\N{GREEK SMALL LETTER ALPHA}", r"$\alpha$"),
        ("\N{GREATER-THAN OR EQUAL TO}", r"$\geq$"),
        ("\N{MINUS SIGN}", "$-$"),
        ("\N{EM DASH}", "---"),
        ("\N{EN DASH}", "--"),
        ("\N{RIGHT SINGLE QUOTATION MARK}", "'"),
        ("\N{LEFT DOUBLE QUOTATION MARK}", "``"),
        ("\N{RIGHT DOUBLE QUOTATION MARK}", "''"),
        ("\N{LATIN SMALL LETTER E WITH ACUTE}", r"\'e"),
        ("\N{LATIN SMALL LETTER O WITH ACUTE}", r"\'o"),
        ("\N{LATIN SMALL LETTER I WITH ACUTE}", r"\'{\i}"),
        ("\N{LATIN SMALL LETTER A WITH TILDE}", r"\~a"),
        ("\N{LATIN SMALL LETTER E WITH GRAVE}", r"\`e"),
        ("\N{LATIN SMALL LETTER C WITH ACUTE}", r"\'c"),
        ("\N{LATIN SMALL LETTER N WITH ACUTE}", r"\'n"),
    ],
)
def test_each_special_and_each_mapped_character_is_escaped(char: str, latex: str) -> None:
    assert tex.escape(f"a{char}b", "t.md:1") == f"a{latex}b"
    assert _latex(f"a{char}b") == f"a{latex}b"


def test_an_unknown_character_stops_the_build_with_its_line() -> None:
    with pytest.raises(ValueError, match=r"^t\.md:13: unknown character .*U\+00A0"):
        _render("A no\N{NO-BREAK SPACE}break space.")


def test_dashes_and_quote_marks_that_meet_do_not_join_into_a_ligature() -> None:
    assert tex.escape("a--b", "x") == "a-{}-b"
    assert tex.escape("a\N{EN DASH}-b", "x") == "a--{}-b"
    assert _latex('He said "users\N{RIGHT SINGLE QUOTATION MARK}".') == "He said ``users'{}''."


# 2. Straight double quotes.


def test_straight_double_quotes_alternate_in_one_block() -> None:
    assert _latex('A "b" and *"c"* <!--n:k-->"d"<!--/n-->.') == (r"A ``b'' and \emph{``c''} ``d''.")


def test_an_odd_count_of_straight_double_quotes_stops_the_build() -> None:
    with pytest.raises(ValueError, match=r"^t\.md:13: an odd count of straight double quotes"):
        _render('A "b" and "c.')


# 3. Code.


def test_a_code_span_escapes_specials_and_gets_break_points() -> None:
    assert tex.code(r"a\b{c}^~$&#%_dot", "x") == (
        r"a{\char92}b{\char123}c{\char125}{\char94}{\char126}\$\&\#\%{\char95}\allowbreak{}dot"
    )
    assert tex.code("a/bc.cde-def", "x") == r"a/\allowbreak{}bc.\allowbreak{}cde-{}\allowbreak{}def"
    assert _latex("Run `x --flag`.") == r"Run \texttt{x -{}\allowbreak{}-{}\allowbreak{}flag}."


def test_a_break_in_code_leaves_three_characters_of_its_token_for_the_next_line() -> None:
    assert tex.code("claude-sonnet-4-6", "x") == (
        r"claude-{}\allowbreak{}sonnet-{}\allowbreak{}4-{}6"
    )
    assert tex.code("a/b.c-d", "x") == r"a/\allowbreak{}b.\allowbreak{}c-{}d"
    # A space ends a token: "bc" has 2 characters, "def" has 3.
    assert tex.code("run a_bc c_def", "x") == r"run a{\char95}bc c{\char95}\allowbreak{}def"
    hexes = "0123456789abcdef01"  # 18: a break after 16 would leave 2
    assert tex.code(hexes, "x") == r"\allowbreak{}".join(["0123", "4567", "89ab", "cdef01"])


def test_a_long_hex_run_in_code_may_break_after_each_four_characters() -> None:
    digest = "0123456789abcdef" * 4
    assert tex.code(digest, "x") == r"\allowbreak{}".join(re.findall(".{4}", digest))
    assert tex.code("0123456789abcde", "x") == "0123456789abcde"


def test_t1_ligatures_get_an_empty_group_in_text_and_in_code() -> None:
    assert tex.escape("a,,b", "x") == "a,{},b"
    assert tex.escape("a<<b>>c", "x") == (r"a\textless{}\textless{}b\textgreater{}\textgreater{}c")
    assert tex.code("a,,b<<c>>d''e``f--g", "x") == "a,{},b<{}<c>{}>d'{}'e`{}`f-{}-{}g"


def test_a_long_hex_run_in_text_may_break_after_each_four_characters() -> None:
    digest = "0123456789abcdef" * 4
    broken = r"\allowbreak{}".join(re.findall(".{4}", digest))
    assert _latex(f"The hash is {digest}.") == f"The hash is {broken}."
    assert _latex(f"The hash is <!--n:k-->{digest}<!--/n-->.") == f"The hash is {broken}."
    assert _latex("A run 0123456789abcde of 15 stays.") == "A run 0123456789abcde of 15 stays."


@pytest.mark.parametrize("span", ["`two  spaces`", "`caf\N{LATIN SMALL LETTER E WITH ACUTE}`"])
def test_code_that_latex_would_change_stops_the_build(span: str) -> None:
    with pytest.raises(ValueError, match=r"^t\.md:13: "):
        _render(f"A {span} here.")


def test_a_fenced_line_is_a_hanging_paragraph_that_breaks_only_at_a_space() -> None:
    digest = "0123456789abcdef" * 2
    assert _latex(f"```bash\nuv run x --log-dir /tmp/a_b.c {digest}\nmake test\n```") == (
        "\\begin{flushleft}\\small\n"
        "\\hangindent=2em\\hangafter=1 "
        f"\\texttt{{uv run x -{{}}-{{}}log-{{}}dir /tmp/a{{\\char95}}b.c {digest}}}\\par\n"
        "\\hangindent=2em\\hangafter=1 \\texttt{make test}\\par\n"
        "\\end{flushleft}"
    )
    with pytest.raises(ValueError, match=r"^t\.md:15: code that starts with a space"):
        _render("```bash\nmake test\n  indented\n```")


def test_a_fenced_token_over_80_characters_stops_the_build_with_its_line() -> None:
    assert "\\texttt{cat " + "a" * 80 + "}" in _latex("```\ncat " + "a" * 80 + "\n```")
    with pytest.raises(ValueError, match=r"^t\.md:15: a fenced token over 80 characters"):
        _render("```bash\nmake test\ncat " + "a" * 81 + "\n```")


# 4. Markers.


def test_markers_keep_their_value_and_their_quote_and_drop_their_comments() -> None:
    body = (
        'We ran <!--n:s1.panel.models-->13<!--/n--> models. <!--q:repo:x.md:28-->"Quoted."<!--/q-->'
    )
    built = _render(body)
    assert _latex(body) == "We ran 13 models. ``Quoted.''"
    assert "<!--" not in built.text
    assert (built.number_markers, built.quote_markers) == (1, 1)


@pytest.mark.parametrize(
    "body", ["A <!--n:k-->13 open.", "A <!--/n--> close.", "A <!--q:x:1-->q<!--/n-->"]
)
def test_a_marker_that_is_not_closed_in_order_stops_the_build(body: str) -> None:
    with pytest.raises(ValueError, match=r"^t\.md:13: "):
        _render(body)


# 5. Citations and URLs.


def test_a_citation_becomes_cite_and_an_interval_stays_text() -> None:
    assert _latex("See [2601.00001] in [0.0000, 0.0389].") == (
        r"See \cite{2601.00001} in {[}0.0000, 0.0389{]}."
    )


def test_a_bracket_with_two_ids_is_one_cite_with_two_keys() -> None:
    refs = REF + "- [web-b] B. Other.\n"
    built = _render("Both [2601.00001, web-b].", refs=refs)
    assert r"Both \cite{2601.00001,web-b}." in built.text
    assert built.citations == 3


@pytest.mark.parametrize("bracket", ["[2601.99999]", "[web-unknown]", "[see 2601.00001]"])
def test_an_unknown_or_mixed_citation_id_stops_the_build(bracket: str) -> None:
    with pytest.raises(ValueError, match=r"^t\.md:13: "):
        _render(f"See {bracket}.")


def test_a_bare_url_becomes_url_and_a_url_in_emphasis_stops_the_build() -> None:
    assert _latex("At https://example.org/a_b/c-d, then.") == (
        r"At \url{https://example.org/a_b/c-d}, then."
    )
    with pytest.raises(ValueError, match=r"^t\.md:13: a URL inside emphasis"):
        _render("At *https://example.org/a*.")


# 6. Front matter and headings.


def test_the_title_block_and_the_status_paragraph() -> None:
    text = _render("Body.").text
    assert r"\title{A title}" in text
    assert r"\author{Ann Author\\ Some University\\ \texttt{ann@example.\allowbreak{}org}}" in text
    status = r"{\small\noindent\textbf{Status:} draft.\par}"
    assert text.index(r"\end{abstract}") < text.index(status) < text.index(r"\section{Intro}")


def test_an_author_line_without_three_parts_stops_the_build() -> None:
    with pytest.raises(ValueError, match=r"^t\.md:3: the author line"):
        tex.render(_doc("Body.", author="Ann Author, `ann@example.org`"), "t.md")


def test_sections_subsections_and_appendices_keep_their_order() -> None:
    body = "\n\n".join(
        (
            "### 1.1 Sub",
            "## 2. Next",
            "## Appendix A. Claims",
            "### A.1 Row",
            "## Appendix B. Log",
            "### B.1 Row",
        )
    )
    built = _render(body)
    heads = re.findall(r"\\(section|subsection|appendix)\b(?:\{([^}]*)\})?", built.text)
    assert heads == [
        ("section", "Intro"),
        ("subsection", "Sub"),
        ("section", "Next"),
        ("appendix", ""),
        ("section", "Claims"),
        ("subsection", "Row"),
        ("section", "Log"),
        ("subsection", "Row"),
    ]
    assert (built.sections, built.appendices, built.subsections) == (2, 2, 3)


@pytest.mark.parametrize(
    "body",
    [
        "## 3. Skips two",
        "### 2.1 Wrong section",
        "### 1.2 Skips 1.1",
        "## Appendix B. Skips A",
        "## Appendix A. A\n\n## 2. After the appendix",
        "## Appendix A. A\n\n### B.1 Wrong letter",
        "## Unnumbered",
        "#### 1.1.1 Too deep",
    ],
)
def test_a_heading_out_of_order_stops_the_build(body: str) -> None:
    with pytest.raises(ValueError, match=r"^t\.md:1[3-5]: "):
        _render(body)


def test_a_citation_in_a_heading_gets_a_plain_bookmark_text() -> None:
    assert _latex("### 1.1 What [2601.00001] names") == (
        r"\subsection{What \texorpdfstring{\cite{2601.00001}}{[2601.00001]} names}"
    )


@pytest.mark.parametrize("title", ["Uses `code`", "Uses \N{EM DASH} a dash"])
def test_code_or_a_mapped_character_in_a_heading_stops_the_build(title: str) -> None:
    with pytest.raises(ValueError, match=r"^t\.md:13: "):
        _render(f"### 1.1 {title}")


# 7. Tables.


def _table(columns: int, caption: str = CAPTION) -> str:
    head = "| " + " | ".join(f"h{k}" for k in range(columns)) + " |"
    rule = "|" + "---|" * columns
    row = "| " + " | ".join(f"c{k}" for k in range(columns)) + " |"
    return f"{caption}{head}\n{rule}\n{row}\n{row}"


@pytest.mark.parametrize(
    ("columns", "size"),
    [
        (3, "{\\small"),
        (5, "{\\small"),
        (6, "{\\footnotesize\\setlength{\\tabcolsep}{4pt}"),
        (7, "{\\footnotesize\\setlength{\\tabcolsep}{4pt}"),
        (8, "{\\footnotesize\\setlength{\\tabcolsep}{4pt}"),
        (9, "{\\scriptsize\\setlength{\\tabcolsep}{3pt}"),
        (11, "{\\scriptsize\\setlength{\\tabcolsep}{3pt}"),
    ],
)
def test_a_table_takes_the_full_width_and_a_font_by_its_column_count(
    columns: int, size: str
) -> None:
    latex = _latex(_table(columns))
    assert latex.startswith(size + STRETCH + "\n\\begin{longtable}")
    spec = _spec(latex)
    assert len(spec) == columns
    assert sum(f for f, _ in spec) == 1000  # the F values sum to 1.000
    assert sum(c for _, c in spec) == 2 * columns * 1000  # the C values sum to 2N
    [(count, rows)] = _tables(latex)
    assert count == columns and len(rows) == 4
    assert all(len(re.findall(r"(?<!\\)&", row)) == columns - 1 for row in rows)


def test_an_id_column_beside_long_text_gets_the_width_of_its_widest_id() -> None:
    text = " ".join(["words that wrap"] * 20)
    body = f"{CAPTION}| Id | Finding | Reason |\n|---|---|---|\n| W1 | {text} | {text} |\n"
    f, c = _spec(_latex(body + f"| W15 | {text} | {text} |"))[0]
    w15 = (944 + 500 + 500) * 10 / 1000  # Times Roman W, 1 and 5 at 10 pt
    assert f / 1000 * LINE - c / 1000 * 6 >= w15 + SLACK


def test_a_marker_comment_adds_no_width_and_a_word_runs_on_across_it() -> None:
    plain = CAPTION + "| a | b |\n|---|---|\n| 52.1% | some text |"
    marked = CAPTION + "| a | b |\n|---|---|\n| <!--n:a.long.key-->52.1<!--/n-->% | some text |"
    assert _spec(_latex(marked)) == _spec(_latex(plain))


def test_a_citation_with_two_ids_is_one_unbreakable_piece() -> None:
    body = CAPTION + "| a | b |\n|---|---|\n| [2601.00001, web-b] | " + "long text " * 30 + "|"
    f, c = _spec(_render(body, refs=REF + "- [web-b] B. Other.\n").text)[0]
    # The printed mark, such as "[12, 13]", in Times Roman at 10 pt: [ 0 0 , space 0 0 ]
    printed = (333 + 500 + 500 + 250 + 250 + 500 + 500 + 333) * 10 / 1000
    assert f / 1000 * LINE - c / 1000 * 6 >= printed + SLACK


def test_a_caption_paragraph_moves_into_its_table_and_prints_once() -> None:
    built = _render(_table(2, "Table 2.1. Send events per model.\n\n"))
    text = built.text
    assert text.count("Send events per model") == 1
    assert "\\caption*{Table 2.1: Send events per model.}\\\\\n\\toprule" in text
    assert built.captions == 1


def test_a_table_with_no_caption_paragraph_stops_the_build() -> None:
    with pytest.raises(ValueError, match=r"^t\.md:13: a table with no caption paragraph"):
        _render(_table(2, ""))
    with pytest.raises(ValueError, match=r"^t\.md:15: a table with no caption paragraph"):
        _render(_table(2, "A paragraph that is no caption.\n\n"))


def test_a_label_that_a_second_table_uses_stops_the_build() -> None:
    with pytest.raises(
        ValueError, match=r"^t\.md:20: Table 1\.1 is the label of the table at t\.md:13$"
    ):
        _render(_table(2) + "\n\n" + _table(2))
    built = _render(_table(2) + "\n\n" + _table(2, "Table 1.2. Another caption.\n\n"))
    assert (built.tables, built.captions) == (2, 2)


@pytest.mark.parametrize(
    ("label", "caption"),
    [
        ("Table 5.1. ", True),
        ("Table 6.4a. ", True),
        ("Table B.1. ", True),
        ("Table 12. ", True),
        ("Table B. ", False),
        ("Table 5.1 ", False),
        ("Table b.1. ", False),
        ("Tables 5.1. ", False),
        ("Table AB.1. ", False),
    ],
)
def test_a_caption_label_is_a_number_or_an_appendix_letter_with_a_number(
    label: str, caption: bool
) -> None:
    assert bool(tex.CAPTION.match(label + "Text.")) is caption


def test_an_appendix_caption_moves_into_its_table() -> None:
    latex = _latex(_table(2, "Table B.1. The erratum rows.\n\n"))
    assert latex.count("The erratum rows") == 1
    assert "\\caption*{Table B.1: The erratum rows.}\\\\" in latex


def test_a_row_with_more_cells_than_its_header_stops_the_build() -> None:
    with pytest.raises(ValueError, match=r"^t\.md:17: a table row with more cells"):
        _render(CAPTION + "| a | b |\n|---|---|\n| 1 | 2 | 3 |")
    latex = _latex(CAPTION + "| a | b |\n|---|---|\n| x \\| y | 2 |\n| 1 |")
    assert r"\hspace{0pt}x \textbar{} y & \hspace{0pt}2 \\" in latex
    assert r"\hspace{0pt}1 & \hspace{0pt} \\" in latex


# 8. References.


def test_the_reference_list_follows_the_earliest_citation_and_prints_each_address() -> None:
    refs = (
        REF
        + "- [2601.00002] Bo (2026). Two. arXiv 2601.00002.\n- [web-x] Cy. Three. https://example.org/x.\n"
    )
    text = _render("See [web-x], then [2601.00002] and [2601.00001].", refs=refs).text
    assert re.findall(r"\\bibitem\{([^}]+)\}", text) == ["2601.00001", "web-x", "2601.00002"]
    assert "\\begin{thebibliography}{99}\n\\raggedright\n\\bibitem{" in text
    assert r"\bibitem{web-x} Cy. Three. \url{https://example.org/x}." in text
    assert (
        r"\bibitem{2601.00001} Ann Author (2026). \emph{A title.} "
        r"arXiv 2601.00001. \url{https://arxiv.org/abs/2601.00001}" in text
    )
    assert "\\href" not in text
    assert (
        _latex("Body cites arXiv 2601.00002 in words.") == "Body cites arXiv 2601.00002 in words."
    )


def test_three_periods_print_as_an_ellipsis_in_text_and_stay_in_code() -> None:
    assert _latex("A, B, C, D, E, F, ... Z (2026).") == r"A, B, C, D, E, F, \ldots{} Z (2026)."
    assert _latex("Run `a...b`.") == r"Run \texttt{a.\allowbreak{}..b}."


def test_an_entry_that_is_never_cited_stops_the_build() -> None:
    refs = REF + "- [2601.00002] Bo (2026). Two.\n"
    with pytest.raises(ValueError, match=r"^t\.md:18: \[2601\.00002\] is never cited"):
        _render("Body.", refs=refs)


def test_a_cited_id_with_no_entry_stops_the_build() -> None:
    with pytest.raises(ValueError, match=r"^t\.md:13: \[2601\.00009\] has no entry"):
        _render("See [2601.00009].")


# 9. Constructs the generator does not know.


@pytest.mark.parametrize(
    ("body", "what"),
    [
        ("- a\n  - nested", "bullet_list_open inside a list item"),
        ("A [link](https://example.org).", "unknown inline token link_open"),
        ("Some **bold** text.", "unknown inline token strong_open"),
        ("![alt](x.png)", "unknown inline token image"),
        ("A line\nwith a soft break.", "unknown inline token softbreak"),
        ("Text <b>raw</b> text.", "raw HTML"),
        ("Text <!-- a note --> text.", "raw HTML"),
        ("> a quote", "unknown block blockquote_open"),
        ("***", "unknown block hr"),
        ("    indented code", "unknown block code_block"),
        ("3. starts at three", "an ordered list that starts at 3"),
        (CAPTION + "| a |\n|--:|\n| 1 |", "a table column with its own alignment"),
    ],
)
def test_an_unknown_construct_stops_the_build(body: str, what: str) -> None:
    with pytest.raises(ValueError, match=rf"^t\.md:1[3-5]: {re.escape(what)}"):
        _render(body)


# 10. The real draft.


@pytest.fixture(scope="module")
def draft() -> str:
    return DRAFT.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def built(draft: str) -> tex.Tex:
    return tex.render(draft, PAPER)


def test_the_counts_match_an_independent_count_of_the_draft(draft: str, built: tex.Tex) -> None:
    body, references = draft.split("\n## References\n", 1)
    groups = re.findall(rf"\[({ID}(?:, {ID})*)\]", body)
    expected = {
        "sections": len(re.findall(r"^## \d+\. ", draft, re.M)),
        "appendices": len(re.findall(r"^## Appendix [A-Z]\. ", draft, re.M)),
        "subsections": len(re.findall(r"^### ", draft, re.M)),
        "tables": len(re.findall(r"^\|(?: *:?-+:? *\|)+$", draft, re.M)),
        "captions": len(
            re.findall(r"^Table (?:\d+|[A-Z]\.\d+)(?:\.\d+)*[a-z]?\. .*\n\n\|", draft, re.M)
        ),
        "number_markers": len(MARKER.findall(draft)),
        "quote_markers": draft.count("<!--q:"),
        "citations": sum(len(group.split(", ")) for group in groups),
        "references": len(re.findall(rf"^- \[{ID}\] ", references, re.M)),
        "code_spans": len(re.findall(r"(?<!`)`[^`\n]+`(?!`)", draft)),
    }
    assert all(expected.values())
    assert {name: getattr(built, name) for name in expected} == expected


def test_the_output_is_ascii_with_no_comment_tab_or_straight_double_quote(built: tex.Tex) -> None:
    text = built.text
    assert text.isascii()
    assert "<!--" not in text
    assert "\t" not in text
    assert '"' not in _without_texttt(text)
    assert _without_texttt('a \\texttt{"{\\char92}"} b') == "a  b"


def test_braces_balance_and_environments_close_in_order(built: tex.Tex) -> None:
    assert _scan(built.text) == (0, [])
    assert _scan("{\\begin{a}\\end{a}}") == (0, [])
    with pytest.raises(AssertionError):
        _scan("\\begin{a}\\begin{b}\\end{a}\\end{b}")


def test_no_bracket_follows_a_command_that_reads_an_optional_argument(built: tex.Tex) -> None:
    assert OPTIONAL_ARGUMENT.search("x \\\\\n [0.1, 0.2]")
    assert OPTIONAL_ARGUMENT.search("\\item[a]")
    body = built.text.split("\\begin{document}", 1)[1]
    assert not OPTIONAL_ARGUMENT.search(body)


def test_one_bibliography_and_every_cite_has_its_bibitem(built: tex.Tex) -> None:
    text = built.text
    assert text.count("\\begin{thebibliography}") == 1
    assert "\\section{References}" not in text
    cited = {key for group in re.findall(r"\\cite\{([^}]*)\}", text) for key in group.split(",")}
    items = re.findall(r"\\bibitem\{([^}]*)\}", text)
    assert len(items) == len(set(items)) == built.references
    assert cited == set(items)


def test_each_longtable_row_has_one_ampersand_less_than_its_columns(built: tex.Tex) -> None:
    tables = _tables(built.text)
    assert len(tables) == built.tables
    for columns, rows in tables:
        assert len(rows) >= 2
        assert [len(re.findall(r"(?<!\\)&", row)) for row in rows] == [columns - 1] * len(rows)


def test_every_table_of_the_draft_fits_and_each_column_gets_its_need(
    draft: str, built: tex.Tex
) -> None:
    plans = [tex.layout(rows) for rows in _rows(draft)]
    specs = [_spec(line) for line in built.text.splitlines() if "\\begin{longtable}" in line]
    assert len(plans) == len(specs) == built.tables
    for plan, spec in zip(plans, specs, strict=True):
        assert sum(plan.need) < plan.avail
        widths = [f / 1000 * LINE - c / 1000 * plan.sep for f, c in spec]
        short = [k for k, (w, need) in enumerate(zip(widths, plan.need, strict=True)) if w < need]
        assert short == []


def test_no_long_hex_run_of_the_output_lacks_a_break_point(built: tex.Tex) -> None:
    assert HEX_RUN.search("sha256 " + "ab12" * 4)
    assert not HEX_RUN.search(built.text)


def test_every_number_marker_value_reaches_the_output(draft: str, built: tex.Tex) -> None:
    """The values pass through the same escape and break rule as the text of the draft."""
    values = Counter(tex.escape(match["value"], "x") for match in MARKER.finditer(draft))
    assert any("\\allowbreak{}" in value for value in values)
    short = {value: count for value, count in values.items() if built.text.count(value) < count}
    assert short == {}


def test_two_runs_give_the_same_bytes(draft: str, built: tex.Tex) -> None:
    assert tex.render(draft, PAPER).text.encode("ascii") == built.text.encode("ascii")


def test_the_preamble_loads_only_allowed_packages_and_holds_the_fixes(built: tex.Tex) -> None:
    text = built.text
    preamble = text.split("\\begin{document}", 1)[0]
    names = re.findall(r"\\usepackage(?:\[[^\]]*\])?\{([^}]*)\}", preamble)
    assert {name for group in names for name in group.split(",")} <= ALLOWED
    assert text.splitlines()[:2] == [
        f"% Made from {PAPER} by scripts/v2/paper_v2_tex.py. Do not edit this file.",
        "\\documentclass[11pt]{article}",
    ]
    for line in (
        "\\usepackage[margin=1in]{geometry}",
        "\\usepackage[hyphens]{url}",
        "\\setlength{\\LTcapwidth}{\\textwidth}",
        "\\captionsetup{font=small,justification=raggedright,singlelinecheck=false}",
        "\\date{}",
    ):
        assert line in preamble.splitlines()
    for banned in ("fancyhdr", "fontspec", "inputenc", "\\pagestyle"):
        assert banned not in text


def test_t1_comes_before_mathptmx_and_both_engines_use_lmtt(built: tex.Tex) -> None:
    """XeTeX starts in TU, where mathptmx has no Times. OT1 Times has no underscore. T1 holds
    the underscore and the accented letters as glyphs."""
    lines = built.text.split("\\begin{document}", 1)[0].splitlines()
    fontenc = lines.index("\\usepackage[T1]{fontenc}")
    assert lines[fontenc + 1 : fontenc + 3] == [
        "\\usepackage{mathptmx}",
        "\\renewcommand{\\ttdefault}{lmtt}",
    ]
    assert sum("fontenc" in line for line in lines) == 1


def test_a_line_with_a_long_word_may_stretch_to_break_inside_the_margin(built: tex.Tex) -> None:
    lines = built.text.split("\\begin{document}", 1)[0].splitlines()
    assert "\\tolerance=2000" in lines
    assert [line for line in lines if "emergencystretch" in line] == [
        "\\setlength{\\emergencystretch}{3em}"
    ]


def test_each_table_of_the_draft_stretches_its_rows_inside_its_group(built: tex.Tex) -> None:
    opening = re.findall(r"^(\{[^\n]*)\n\\begin\{longtable\}", built.text, re.M)
    assert len(opening) == built.tables
    assert all(line.endswith(STRETCH) for line in opening)
    assert built.text.count(STRETCH) == built.tables


# 11. The command writes the build, or writes nothing and exits 1.


def test_the_command_writes_the_build_or_exits_one_and_writes_nothing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    built: tex.Tex,
) -> None:
    out = tmp_path / "build" / "paper_v2.tex"
    assert tex.main(["--out", str(out)]) == 0
    assert out.read_text(encoding="ascii") == built.text
    assert f"{built.tables} tables" in capsys.readouterr().out

    (tmp_path / PAPER).parent.mkdir(parents=True)
    (tmp_path / PAPER).write_text(_doc("Some **bold** text."), encoding="utf-8")
    monkeypatch.setattr(tex, "REPO", tmp_path)
    refused = tmp_path / "refused.tex"
    assert tex.main(["--out", str(refused)]) == 1
    assert not refused.exists()
    assert "strong_open" in capsys.readouterr().err
