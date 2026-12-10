"""Write one LaTeX file made from a Markdown draft: build/paper_v2/paper_v2.tex from
docs/paper_v2/PAPER_V2.md by default.

  python -m scripts.v2.paper_v2_tex [--source PATH] [--out PATH] [--anonymous]

The Markdown draft stays the source of record. `render` parses it with the `PARSER` of
scripts/v2/paper_v2_page.py and writes each construct that the draft uses: the title block,
numbered sections and appendices, paragraphs, flat lists, pipe tables as `longtable`, fenced
code, code spans, emphasis, citations and the reference list. A number marker keeps its value
and a quote marker keeps its quote. Their comments drop out. The front of a draft is the title,
the author line, an optional paragraph that starts with "Status: ", ## Abstract with one
paragraph, and the next heading. With no Status paragraph the build prints no Status line.

The default output follows from the file name of the source: build/<stem>/<stem>.tex, with
<stem> the name in lower case without .md, so docs/paper_v3/PAPER_V3.md builds
build/paper_v3/paper_v3.tex. A relative --source starts at the repository root.

The generator refuses what it does not know. An unknown block or inline token, a character
outside the character table, an unknown citation id, a section number out of order, a table row
with more cells than its header, and raw HTML other than a marker each stop the build with the
file and the line. The output is plain ASCII and uses only packages of TeX Live, so arXiv
(pdfLaTeX) and tectonic (XeTeX) can both build it.

Code. A code span may break after each / _ . - and inside a long hex run, but never inside or
right after the hyphens that open a token, so a flag such as --data prints whole.

Tables. In a table a cell that holds an interval or a bound, such as 0.0000 to 0.0708,
[0.0000, 0.2188] or at most 0.0375, is one unit: each of its spaces is a no break space. A model
id in a code span, such as claude-opus-4-5-20251101, keeps no break point. The layout model
measures a unit as one piece, so its column gets at least the natural width of the unit. A
table whose columns need more than the line moves down one font tier, and a table that does
not fit at the smallest tier stops the build with its caption and the overflow in points. Draft
4 is frozen and its tex is pinned by sha256 in tests/test_paper_v3_tex.py. Three of its tables
hold a model id wider than its column under the model, so the unit rule would change its build.
FROZEN names that one source. It keeps the rules it was built with: the table rule, and the
break points after the hyphens of a flag in code.

--anonymous builds a copy for blind review into build/<stem>/<stem>_anon.tex. The rows of
ANONYMOUS change the Markdown before the build: the author line becomes "Anonymous authors,
Affiliation withheld for review" with no email, a DOI or URL of the preprint or the repository
of the authors becomes "withheld for review", and the given name of the author inside a quote
becomes "the author". A change inside a quote is set in square brackets, because the quote is
no longer verbatim. The rendered tex is then scanned for each row of BANNED, case blind, also
with the break points of the build removed. One hit and the command writes no file and exits 1
with the tex line of each hit. The scan fails closed: a banned string that no row of ANONYMOUS
replaces stops the build.

The limit of --anonymous: it hides names in the built file only. The paper cites the earlier
preprint of its authors and the erratum of that preprint as their own work ("our earlier
preprint"), the history of the repository is public, and the records carry file paths and
commit ids, so a reviewer who searches can identify the authors. Strict double blind review
needs the self citations rewritten in the third person and an anonymized copy of the artifact.
No venue template is applied yet. docs/paper_v3/ANONYMITY.md holds the same note.

The command prints one line with the counts. On an error it prints the message, writes nothing
and exits 1.
"""

from __future__ import annotations

import argparse
import math
import re
import sys
from collections import Counter
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from string import Template
from typing import Literal, NamedTuple

from markdown_it.token import Token

from scripts.v2.paper_v2_page import PAPER, PARSER

REPO = Path(__file__).resolve().parents[2]
OUT = "build/{stem}/{stem}{suffix}.tex"  # stem: the file name of the source, lower case, no .md
ANON = "_anon"  # the suffix of an anonymous build, so it never writes over the normal one

# Where an inline block sits. A heading is a moving argument: a citation needs a plain text
# form for the PDF bookmark, and a code span, a URL or a character outside ASCII is refused.
# A caption is an argument too, so a URL is refused there. A cell is a body cell of a table
# under the unit rule, where a model id keeps no break point.
Where = Literal["body", "heading", "caption", "cell"]


class Tex(NamedTuple):
    text: str
    sections: int  # numbered sections, without the appendices
    appendices: int
    subsections: int
    tables: int
    captions: int
    number_markers: int
    quote_markers: int
    citations: int  # cited ids in the text: a bracket with two ids counts two
    references: int
    code_spans: int


COUNTS = Tex._fields[1:]

# Text: each LaTeX special, each bracket, and each character outside ASCII that the draft uses.
# A bare "[" after \\ or \item would open an optional argument, so a bracket is always braced.
# Any other character outside printable ASCII stops the build.
TEXT = {
    "\\": r"\textbackslash{}",
    "{": r"\{",
    "}": r"\}",
    "$": r"\$",
    "&": r"\&",
    "#": r"\#",
    "^": r"\textasciicircum{}",
    "_": r"\_",
    "%": r"\%",
    "~": r"\textasciitilde{}",
    "<": r"\textless{}",
    ">": r"\textgreater{}",
    "|": r"\textbar{}",
    "[": "{[}",
    "]": "{]}",
    "\N{MULTIPLICATION SIGN}": r"$\times$",
    "\N{GREEK SMALL LETTER KAPPA}": r"$\kappa$",
    "\N{GREEK SMALL LETTER ALPHA}": r"$\alpha$",
    "\N{GREATER-THAN OR EQUAL TO}": r"$\geq$",
    "\N{MINUS SIGN}": "$-$",
    "\N{EM DASH}": "---",
    "\N{EN DASH}": "--",
    "\N{RIGHT SINGLE QUOTATION MARK}": "'",
    "\N{LEFT DOUBLE QUOTATION MARK}": "``",
    "\N{RIGHT DOUBLE QUOTATION MARK}": "''",
    "\N{LATIN SMALL LETTER E WITH ACUTE}": r"\'e",
    "\N{LATIN SMALL LETTER O WITH ACUTE}": r"\'o",
    "\N{LATIN SMALL LETTER I WITH ACUTE}": r"\'{\i}",
    "\N{LATIN SMALL LETTER A WITH TILDE}": r"\~a",
    # Author names of the reference list. T1 holds each as one glyph (t1enc.def).
    "\N{LATIN SMALL LETTER E WITH GRAVE}": r"\`e",
    "\N{LATIN SMALL LETTER C WITH ACUTE}": r"\'c",
    "\N{LATIN SMALL LETTER N WITH ACUTE}": r"\'n",
}

# Code: the T1 typewriter font holds \ { } ^ ~ _ at their ASCII codes (t1enc.def), so a special
# that has no plain escape is set by its code. A hyphen gets an empty group, so two never join
# into a dash.
CODE = {
    "\\": r"{\char92}",
    "{": r"{\char123}",
    "}": r"{\char125}",
    "^": r"{\char94}",
    "~": r"{\char126}",
    "_": r"{\char95}",
    "$": r"\$",
    "&": r"\&",
    "#": r"\#",
    "%": r"\%",
    "-": "-{}",
}
BREAK_AFTER = frozenset("/_.-")
BREAK = r"\allowbreak{}"
HEX_RUN = re.compile(r"[0-9a-fA-F]{16,}")
HEX_STEP = 4
MIN_TAIL = 3  # a break leaves at least this many characters of its token on the next line

# Two pieces that meet in one of these pairs would form a TeX ligature (a dash, a curly quote,
# an inverted mark, a guillemet or a low quote) that the source does not hold, so an empty
# group goes between them. The pairs of two printable ASCII characters in the ligature program
# of the T1 font ec-lmr10.tfm, besides ff, fi and fl. latex.ltx guards the same characters in
# verbatim typewriter text (\verbatim@nolig@list: ` < > , ' -).
LIGATURES = frozenset({"--", "''", "``", "!`", "?`", ",,", "<<", ">>"})
QUOTES = ("``", "''")

NUMBER_OPEN = re.compile(r"<!--n:[^>|]+?(?:\|[A-Za-z]+)*-->")
QUOTE_OPEN = re.compile(r"<!--q:[^>]+-->")
CLOSE = {"n": "<!--/n-->", "q": "<!--/q-->"}

ID = re.compile(r"\d{4}\.\d{5}|web-[a-z0-9-]+")
LOOKS_LIKE_ID = re.compile(r"\b\d{4}\.\d{5}\b|\bweb-")
LABEL = re.compile(rf"\[({ID.pattern})\] ")
# A bare address, a bracket, or three periods (the ellipsis of an author list of eight or more
# names), which print as \ldots: spaced periods, as the APA handout spaces them.
SPAN = re.compile(r"(?P<url>https?://\S+)|\[(?P<ids>[^\[\]]*)\]|(?P<dots>\.\.\.)")
URL = re.compile(r"https?://[A-Za-z0-9._~/:?=+-]+")

SECTION = re.compile(r"(\d+)\. (.+)")
APPENDIX = re.compile(r"Appendix ([A-Z])\. (.+)")
SUBSECTION = re.compile(r"(\d+|[A-Z])\.(\d+) (.+)")
# A caption paragraph opens with its label: "Table 5.1. ", "Table 6.4a. " or, in an appendix,
# "Table B.1. ". scripts/v2/format_survey.py counts caption paragraphs with this pattern too.
CAPTION = re.compile(r"Table (?:\d+|[A-Z]\.\d+)(?:\.\d+)*[a-z]?\. ")

# Table columns. Nothing compiles here, so a model sets the widths: each column gets the width
# of its widest unbreakable piece, and the rest of the line goes where a cell wants to stay on
# one line. Widths of Times Roman from its AFM file, in thousandths of the font size.
LINE = 469.755  # \linewidth in pt: letter paper with 1 inch margins leaves 6.5 in
DEFAULT_SEP = 6  # \tabcolsep of the article class, in pt
# (most columns, size command, font size in pt, \tabcolsep in pt)
TIERS = ((5, r"\small", 10, 6), (8, r"\footnotesize", 9, 4), (sys.maxsize, r"\scriptsize", 8, 3))
LOWER: tuple[int, ...] = (444, 500, 444, 500, 444, 333, 500, 500, 278, 278, 500, 278, 778)
LOWER += (500, 500, 500, 500, 333, 389, 278, 500, 500, 722, 500, 500, 444)  # n to z
UPPER: tuple[int, ...] = (722, 667, 667, 722, 611, 556, 722, 722, 333, 389, 722, 611, 889)
UPPER += (722, 722, 556, 722, 667, 556, 611, 722, 722, 944, 722, 722, 611)  # N to Z
OTHER = {" ": 250, "\N{NO-BREAK SPACE}": 250, ".": 250, ",": 250, ":": 278, ";": 278}
OTHER |= {"-": 333, "(": 333, ")": 333, "[": 333, "]": 333, "/": 278, "%": 833, "'": 333}
DIGIT, ANY, MONO = 500, 600, 525  # MONO: every character of the typewriter font
BOLD = 1.08  # the bold header row against roman text
SLACK = 2.0  # pt that a column keeps beyond its widest piece
WISH = 20  # a cell wants at most this many times the font size to stay on one line
CITE_MARK = re.compile(rf"\[(?:{ID.pattern})(?:, (?:{ID.pattern}))*\]")
STRETCH = r"\renewcommand{\arraystretch}{1.15}"  # rows with two line cells get some air

# The unit rule of a table. A number may carry a minus sign or a plus. An interval is "a to b"
# or "[a, b]", and a bound is "at most a" or "at least a". A model id is a lower case name of
# letters, digits, dots and hyphens with at least one digit and an optional tag after a colon.
NUMBER = r"[\N{MINUS SIGN}+]?\d[\d,]*(?:\.\d+)?"
INTERVAL = re.compile(
    rf"(?<![\w.]){NUMBER} to {NUMBER}(?![\w.])|\[{NUMBER}, {NUMBER}\]|\bat (?:most|least) {NUMBER}"
)
MODEL_ID = re.compile(r"(?=\S*\d)[a-z][a-z0-9]*(?:[-.][a-z0-9]+)*(?::[a-z0-9.]+)?")
# The frozen draft 4 keeps the rules it was built with, for its tables and for a flag in code:
# Tables 5.1, 6.4a and 6.4b hold a model id wider than its column under the model, and its tex
# is pinned by sha256.
FROZEN = frozenset({PAPER})

# At \small a fenced line holds about 89 typewriter characters, and a wrapped line hangs by
# 2em, so a longer token could not fit and stops the build.
FENCE_TOKEN = 80

# The draft opens with these blocks, three tokens apart: the title, the author line, an
# optional Status paragraph, the Abstract heading, its one paragraph, and the next heading.
FRONT = (
    ("heading_open", "h1"),
    ("paragraph_open", "p"),
    ("heading_open", "h2"),
    ("paragraph_open", "p"),
    ("heading_open", "h2"),
)
STATUS = "Status: "
ITEM_PARTS = frozenset({"list_item_open", "list_item_close", "paragraph_open", "paragraph_close"})

# --anonymous. Each row of ANONYMOUS replaces its pattern in the Markdown before the build, in
# the order of the table. Inside a quote marker the words are set in square brackets. A row
# with quotes_only leaves the text outside the quotes as it is. Each row of BANNED is then
# searched in the tex, case blind.
ANON_AUTHOR = ("Anonymous authors", "Affiliation withheld for review")
WITHHELD = "withheld for review"
URL_PART = r"[^\s`<>()\[\]\"]"
URL_TAIL = rf"(?:{URL_PART}*[^\s`<>()\[\]\".,;:])?"  # a URL does not end in a full stop
QUOTE_SPAN = re.compile(r"<!--q:[^>]+-->.*?<!--/q-->")


class Swap(NamedTuple):
    what: str
    pattern: re.Pattern[str]
    words: str
    quotes_only: bool


class Ban(NamedTuple):
    what: str
    pattern: re.Pattern[str]


ANONYMOUS = (
    Swap(
        "the author line",
        re.compile(r"\A(# [^\n]*\n\n)[^\n]*"),
        r"\g<1>" + ", ".join(ANON_AUTHOR),
        False,
    ),
    Swap(
        "the DOI or the address of the Zenodo record of the preprint",
        re.compile(
            rf"(?:https?://(?:dx\.)?doi\.org/)?10\.5281/zenodo\.20789431"
            rf"|https?://zenodo\.org/records?/20789431{URL_TAIL}",
            re.I,
        ),
        WITHHELD,
        False,
    ),
    Swap(
        "a URL that holds the owner name of the repository",
        re.compile(rf"https?://{URL_PART}*?chunduri{URL_TAIL}", re.I),
        WITHHELD,
        False,
    ),
    Swap(
        "the owner and name of the repository",
        re.compile(rf"(?:github\.com/)?chunduri-aditya/agent-shield{URL_TAIL}", re.I),
        WITHHELD,
        False,
    ),
    Swap(
        "the given name of the author in a quote",
        re.compile(r"\baditya(?: chunduri)?\b", re.I),
        "the author",
        True,
    ),
)
BANNED = (
    Ban("the given name of the author", re.compile(r"aditya", re.I)),
    Ban("the family name of the author", re.compile(r"chunduri", re.I)),
    Ban("the email user name of the author", re.compile(r"aditya2210", re.I)),
    Ban("the affiliation", re.compile(r"university\s+of\s+southern\s+california", re.I)),
    # A whole word: as a part of a word the letters stand in "obfuscation" and "minuscule".
    Ban("the short name of the affiliation", re.compile(r"\busc\b", re.I)),
    Ban("the Zenodo record of the preprint", re.compile(r"(?:10\.5281/zenodo\.)?20789431", re.I)),
    Ban("the owner and name of the repository", re.compile(r"chunduri-aditya/agent-shield", re.I)),
    Ban("a URL that holds the owner name", re.compile(r"https?://\S*chunduri-aditya", re.I)),
)
# The tex with the break points of the build removed, so a banned string that a break point
# splits is still found. Applied in this order.
PLAIN = ((r"\allowbreak{}", ""), (r"{\char95}", "_"), (r"\_", "_"), ("{}", ""), ("~", " "))


@dataclass
class _Context:
    """The running state of one render: counts, section numbers and the citation order."""

    name: str
    lines: list[str]
    keys: frozenset[str] = frozenset()
    cited: dict[str, None] = field(default_factory=dict)  # ids in the order the text cites them
    counts: Counter[str] = field(default_factory=Counter)
    subsection: int = 0
    labels: dict[str, str] = field(default_factory=dict)  # caption label to the line that holds it
    anonymous: bool = False
    units: bool = False  # the unit rule of the tables and whole flags in code, off for FROZEN


def _line(ctx: _Context, token: Token) -> str:
    return f"{ctx.name}:{token.map[0] + 1 if token.map else 0}"


def _join(pieces: Sequence[str]) -> str:
    out = ""
    for piece in pieces:
        if out and piece and out[-1] + piece[0] in LIGATURES:
            out += "{}"
        out += piece
    return out


def _tail(text: str, pos: int) -> int:
    """Characters of the token at pos from pos on: a token is a run with no space."""
    return len(text[pos:].split(" ", 1)[0])


def _in_flag(text: str, pos: int) -> bool:
    """The token at pos holds only hyphens before pos, as inside or after the -- of --data."""
    return set(text[:pos].rsplit(" ", 1)[-1]) == {"-"}


def _breaks(text: str, in_code: bool, flags: bool = False) -> set[int]:
    """Positions before which a line may break: inside a run of 16 or more hex characters after
    each HEX_STEP of them, and in code after each / _ . -. A break that would leave fewer than
    MIN_TAIL characters of its token for the next line is dropped, and with `flags` a break
    inside or right after the hyphens that open a token. Text, code and the column widths use
    these positions."""
    found = {
        run.start() + step
        for run in HEX_RUN.finditer(text)
        for step in range(HEX_STEP, len(run.group()), HEX_STEP)
    }
    if in_code:
        found |= {pos + 1 for pos, char in enumerate(text) if char in BREAK_AFTER}
    if flags:
        found = {pos for pos in found if not _in_flag(text, pos)}
    return {pos for pos in found if _tail(text, pos) >= MIN_TAIL}


def escape(text: str, where: str) -> str:
    """Plain text as LaTeX text, with a break point in a long hex run. A straight double quote
    passes through: `inline` turns it into an opening or a closing quote, because that depends
    on the whole inline block."""
    breaks = _breaks(text, in_code=False)
    pieces: list[str] = []
    for pos, char in enumerate(text):
        if pos in breaks:
            pieces.append(BREAK)
        if char in TEXT:
            pieces.append(TEXT[char])
        elif " " <= char <= "~":
            pieces.append(char)
        else:
            raise ValueError(f"{where}: unknown character {char!r} (U+{ord(char):04X})")
    return _join(pieces)


def code(text: str, where: str, breaks: bool = True, flags: bool = False) -> str:
    """One code span or one fenced line as the argument of \\texttt. With `breaks`, a line may
    break at the positions of `_breaks`, which keep each flag whole with `flags`. Without it, as
    in a fenced line, a line breaks only at a space. Characters that would form a ligature get
    an empty group between them."""
    if text.startswith(" ") or "  " in text:
        raise ValueError(
            f"{where}: code that starts with a space or holds two spaces in a row: {text!r}"
        )
    positions = _breaks(text, in_code=True, flags=flags) if breaks else set()
    pieces: list[str] = []
    for pos, char in enumerate(text):
        if not " " <= char <= "~":
            raise ValueError(f"{where}: character {char!r} outside printable ASCII in code")
        if pos in positions:
            pieces.append(BREAK)
        pieces.append(CODE.get(char, char))
    return _join(pieces)


def _bracket(content: str, ctx: _Context, where: Where, line: str) -> str:
    ids = content.split(", ")
    if all(ID.fullmatch(part) for part in ids):
        for part in ids:
            if part not in ctx.keys:
                raise ValueError(f"{line}: [{part}] has no entry in the reference list")
            ctx.cited.setdefault(part, None)
        ctx.counts["citations"] += len(ids)
        cite = rf"\cite{{{','.join(ids)}}}"
        return rf"\texorpdfstring{{{cite}}}{{[{content}]}}" if where == "heading" else cite
    if LOOKS_LIKE_ID.search(content):
        raise ValueError(f"{line}: a bracket that mixes a citation id with other text: [{content}]")
    return "{[}" + escape(content, line) + "{]}"


def _text(text: str, ctx: _Context, where: Where, in_em: bool, line: str) -> list[str]:
    """One run of text with no straight double quote: URLs, brackets, ellipses, the rest."""
    pieces: list[str] = []
    pos = 0
    for match in SPAN.finditer(text):
        pieces.append(escape(text[pos : match.start()], line))
        pos = match.end()
        if match["url"]:
            url = match["url"].rstrip(".,")
            pos = match.start() + len(url)
            if in_em or where in ("heading", "caption"):
                raise ValueError(f"{line}: a URL inside emphasis, a heading or a caption: {url}")
            if not URL.fullmatch(url):
                raise ValueError(f"{line}: a URL with a character that \\url may not take: {url}")
            pieces.append(rf"\url{{{url}}}")
        elif match["dots"]:
            pieces.append(r"\ldots{}")
        else:
            pieces.append(_bracket(match["ids"], ctx, where, line))
    pieces.append(escape(text[pos:], line))
    return pieces


def _marker(comment: str, open_markers: list[str], ctx: _Context, line: str) -> None:
    if NUMBER_OPEN.fullmatch(comment):
        open_markers.append("n")
        ctx.counts["number_markers"] += 1
    elif QUOTE_OPEN.fullmatch(comment):
        open_markers.append("q")
        ctx.counts["quote_markers"] += 1
    elif open_markers and comment == CLOSE[open_markers[-1]]:
        open_markers.pop()
    else:
        raise ValueError(
            f"{line}: raw HTML other than a number or quote marker, or a marker closed out of "
            f"order: {comment!r}"
        )


def inline(token: Token, ctx: _Context, where: Where = "body") -> str:
    """The LaTeX of one inline block. Straight double quotes alternate between an opening and
    a closing quote. The marker comments drop out and their contents stay."""
    line = _line(ctx, token)
    pieces: list[str] = []
    quotes = 0
    em = 0
    open_markers: list[str] = []
    for child in token.children or []:
        if child.type == "text":
            if where == "heading" and not child.content.isascii():
                raise ValueError(f"{line}: a character outside ASCII in a heading")
            for k, part in enumerate(child.content.split('"')):
                if k:
                    pieces.append(QUOTES[quotes % 2])
                    quotes += 1
                pieces.extend(_text(part, ctx, where, em > 0, line))
        elif child.type == "code_inline":
            if where == "heading":
                raise ValueError(f"{line}: a code span in a heading: {child.content!r}")
            whole = where == "cell" and _model_id(child.content)
            latex = code(child.content, line, breaks=not whole, flags=ctx.units)
            pieces.append(rf"\texttt{{{latex}}}")
            ctx.counts["code_spans"] += 1
        elif child.type == "em_open":
            em += 1
            pieces.append(r"\emph{")
        elif child.type == "em_close":
            em -= 1
            pieces.append("}")
        elif child.type == "html_inline":
            _marker(child.content, open_markers, ctx, line)
        else:
            raise ValueError(f"{line}: unknown inline token {child.type} {child.markup!r}")
    if quotes % 2:
        raise ValueError(f"{line}: an odd count of straight double quotes ({quotes})")
    if open_markers:
        raise ValueError(f"{line}: a marker that is not closed")
    return _join(pieces)


def _heading(tokens: list[Token], i: int, ctx: _Context) -> tuple[str, int]:
    tag, line = tokens[i].tag, _line(ctx, tokens[i])
    title = inline(tokens[i + 1], ctx, "heading")
    appendices = ctx.counts["appendices"]
    if tag == "h2" and (match := APPENDIX.fullmatch(title)):
        letter = chr(ord("A") + appendices)
        if match[1] != letter:
            raise ValueError(f"{line}: Appendix {match[1]} where Appendix {letter} comes next")
        ctx.counts["appendices"] += 1
        ctx.subsection = 0
        start = "\\appendix\n" if letter == "A" else ""
        return f"{start}\\section{{{match[2]}}}\n\n", i + 3
    if tag == "h2" and (match := SECTION.fullmatch(title)):
        number = ctx.counts["sections"] + 1
        if appendices or int(match[1]) != number:
            raise ValueError(f"{line}: section {match[1]} where section {number} comes next")
        ctx.counts["sections"] += 1
        ctx.subsection = 0
        return f"\\section{{{match[2]}}}\n\n", i + 3
    if tag == "h3" and (match := SUBSECTION.fullmatch(title)):
        owner = chr(ord("A") + appendices - 1) if appendices else str(ctx.counts["sections"])
        label = f"{owner}.{ctx.subsection + 1}"
        if f"{match[1]}.{match[2]}" != label:
            raise ValueError(f"{line}: subsection {match[1]}.{match[2]} where {label} comes next")
        ctx.subsection += 1
        ctx.counts["subsections"] += 1
        return f"\\subsection{{{match[3]}}}\n\n", i + 3
    raise ValueError(f"{line}: unknown heading {tag} {tokens[i + 1].content!r}")


def _paragraph(tokens: list[Token], i: int, ctx: _Context) -> tuple[str, int]:
    source = tokens[i + 1]
    match = CAPTION.match(source.content)
    if match and i + 3 < len(tokens) and tokens[i + 3].type == "table_open":
        label, line = match[0][:-2], _line(ctx, source)
        if label in ctx.labels:
            raise ValueError(f"{line}: {label} is the label of the table at {ctx.labels[label]}")
        ctx.labels[label] = line
        text = inline(source, ctx, "caption")
        ctx.counts["captions"] += 1
        title = re.sub(r"<!--[^>]*-->", "", source.content)
        return table(tokens, i + 3, ctx, f"{label}:{text[len(label) + 1 :]}", title)
    return inline(source, ctx) + "\n\n", i + 3


def _list(tokens: list[Token], i: int, ctx: _Context) -> tuple[str, int]:
    opening = tokens[i]
    line = _line(ctx, opening)
    if opening.attrGet("start") is not None:
        raise ValueError(f"{line}: an ordered list that starts at {opening.attrGet('start')}")
    env = "itemize" if opening.type == "bullet_list_open" else "enumerate"
    close = opening.type.replace("_open", "_close")
    items: list[list[str]] = []
    j = i + 1
    while tokens[j].type != close:
        token = tokens[j]
        if token.type == "list_item_open":
            items.append([])
        elif token.type == "inline":
            items[-1].append(inline(token, ctx))
        elif token.type not in ITEM_PARTS:
            raise ValueError(f"{_line(ctx, token)}: {token.type} inside a list item")
        j += 1
    body = "\n".join("\\item " + "\n\n".join(paragraphs) for paragraphs in items)
    return f"\\begin{{{env}}}\n{body}\n\\end{{{env}}}\n\n", j + 1


def _squash(row: str) -> str:
    return "".join(row.replace("\\|", "|").split()).strip("|")


class Layout(NamedTuple):
    size: str  # the LaTeX that opens the group of the table: the font size and \tabcolsep
    sep: int  # \tabcolsep in pt
    avail: float  # pt left for the text of all columns after the padding of each column
    need: list[float]  # pt per column: its widest unbreakable piece plus the slack
    parts: list[int]  # F per column in thousandths, summing to 1000


def _units(char: str) -> int:
    if "a" <= char <= "z":
        return LOWER[ord(char) - ord("a")]
    if "A" <= char <= "Z":
        return UPPER[ord(char) - ord("A")]
    if "0" <= char <= "9":
        return DIGIT
    return OTHER.get(char, ANY)


def _cite_mark(match: re.Match[str]) -> str:
    return "[" + ",\N{NO-BREAK SPACE}".join("00" for _ in match[0].split(", ")) + "]"


def _model_id(text: str) -> bool:
    return MODEL_ID.fullmatch(text) is not None


def _interval_cell(cell: Token) -> bool:
    """A cell of text and markers only whose text holds an interval or a bound."""
    kids = cell.children or []
    if any(kid.type not in ("text", "html_inline") for kid in kids):
        return False
    return INTERVAL.search("".join(kid.content for kid in kids if kid.type == "text")) is not None


def _glyphs(
    cell: Token, units: bool = False, flags: bool = False
) -> Iterator[tuple[str, bool, bool]]:
    """(character, typewriter, a line may break after it) for the text and code of one cell.
    A marker comment adds nothing, and a word runs on across it. A citation stands for its
    printed form, which \\cite does not break. In text TeX itself may break after a hyphen.
    With the unit rule each space of an interval cell is a no break space, and a model id has
    no break point. With `flags` a flag in code stays whole, as `code` sets it."""
    tie = units and _interval_cell(cell)
    for child in cell.children or []:
        if child.type == "text":
            text = CITE_MARK.sub(_cite_mark, child.content)
            breaks = _breaks(text, in_code=False)
            for pos, char in enumerate(text):
                if tie and char == " ":
                    yield "\N{NO-BREAK SPACE}", False, False
                else:
                    yield char, False, char == "-" or pos + 1 in breaks
        elif child.type == "code_inline":
            whole = units and _model_id(child.content)
            breaks = set() if whole else _breaks(child.content, in_code=True, flags=flags)
            for pos, char in enumerate(child.content):
                yield char, True, pos + 1 in breaks


def _measure(
    cell: Token, font: int, bold: bool, units: bool = False, flags: bool = False
) -> tuple[float, float]:
    """(width of the widest unbreakable piece, width of the whole cell on one line) in pt."""
    widest = line = piece = 0.0
    for char, mono, breaks in _glyphs(cell, units, flags):
        width = font / 1000 * (MONO if mono else _units(char) * (BOLD if bold else 1.0))
        line += width
        piece = 0.0 if char == " " else piece + width
        widest = max(widest, piece)
        if breaks:
            piece = 0.0
    return widest, line


def _share(need: list[float], wish: list[float], avail: float) -> list[float]:
    """Each column gets its need. The rest of the line goes to the columns in proportion to
    how much more they wish for. When the needs do not fit, every column shrinks alike."""
    total = sum(need)
    if total >= avail:
        return [x * avail / total for x in need]
    room = [max(0.0, w - x) for w, x in zip(wish, need, strict=True)]
    extra = avail - total
    if not sum(room):
        return [x + extra / len(need) for x in need]
    return [x + extra * r / sum(room) for x, r in zip(need, room, strict=True)]


def layout(rows: list[list[Token]], units: bool = False) -> Layout:
    """The font, the padding and the column widths of one table, header row first. The column
    count picks the font tier. With the unit rule a table whose columns need the whole line or
    more moves down one tier while a smaller one is left."""
    columns = len(rows[0])
    tier = next(k for k, (most, *_) in enumerate(TIERS) if columns <= most)
    for choice in TIERS[tier : len(TIERS) if units else tier + 1]:
        command, font, sep = choice[1:]
        need, wish = [SLACK] * columns, [0.0] * columns
        for r, row in enumerate(rows):
            for c, cell in enumerate(row):
                # The header row is set as plain text, so the unit rule reads the body rows. A
                # flag in code stays whole in every row, as `inline` sets it.
                widest, line = _measure(cell, font, r == 0, units and r > 0, units)
                need[c] = max(need[c], widest + SLACK)
                wish[c] = max(wish[c], min(line, WISH * font))
        avail = LINE - 2 * columns * sep
        if sum(need) < avail:
            break
    width = _share(need, wish, avail)
    # Each F rounds up, so no column falls below its width. The column with the most width
    # above its need takes the rest, so the F values sum to 1000.
    parts = [math.ceil(1000 * w / avail) for w in width]
    rest = max(range(columns), key=lambda k: width[k] - need[k])
    parts[rest] = 1000 - (sum(parts) - parts[rest])
    size = command if sep == DEFAULT_SEP else rf"{command}\setlength{{\tabcolsep}}{{{sep}pt}}"
    return Layout(size, sep, avail, need, parts)


def _cell(cell: Token, ctx: _Context) -> str:
    """One body cell. Under the unit rule an interval cell sets each space as a no break space
    and a model id keeps no break point."""
    if not ctx.units:
        return inline(cell, ctx)
    latex = inline(cell, ctx, "cell")
    return latex.replace(" ", "~") if _interval_cell(cell) else latex


def table(
    tokens: list[Token], i: int, ctx: _Context, caption: str = "", title: str = ""
) -> tuple[str, int]:
    """One pipe table as a longtable with booktabs rules and a header that repeats on each
    page. A source row must hold the cells that the parser kept, so no cell is dropped. Under
    the unit rule a table that does not fit at the smallest font stops the build."""
    rows: list[list[Token]] = []
    row = tokens[i]
    j = i + 1
    while tokens[j].type != "table_close":
        token = tokens[j]
        if token.type == "tr_open":
            rows.append([])
            row = token
        elif token.type in ("th_open", "td_open") and token.attrs:
            raise ValueError(f"{_line(ctx, row)}: a table column with its own alignment")
        elif token.type == "inline":
            rows[-1].append(token)
        elif token.type == "tr_close":
            source = ctx.lines[row.map[0]] if row.map else ""
            if _squash(source) != _squash("|".join(cell.content for cell in rows[-1])):
                raise ValueError(f"{_line(ctx, row)}: a table row with more cells than its header")
        j += 1
    head = [r"\textbf{" + inline(cell, ctx) + "}" for cell in rows[0]]
    body = [[_cell(cell, ctx) for cell in row] for row in rows[1:]]
    plan = layout(rows, ctx.units)
    if ctx.units and (over := sum(plan.need) - plan.avail) >= 0:
        raise ValueError(
            f"{_line(ctx, tokens[i])}: {title!r} does not fit at the smallest font "
            f"{TIERS[-1][1]}: its columns need {sum(plan.need):.1f}pt and the line holds "
            f"{plan.avail:.1f}pt, {over:.1f}pt over"
        )
    # Column k is F_k \linewidth less C_k \tabcolsep with C_k = 2 N F_k, so each column gives
    # up padding in proportion to its width and the columns with their padding fill the line.
    pad = 2 * len(head)
    spec = "".join(
        rf">{{\raggedright\arraybackslash}}p{{\dimexpr {part / 1000:.3f}\linewidth"
        rf"-{part * pad / 1000:.3f}\tabcolsep\relax}}"
        for part in plan.parts
    )
    header = " & ".join(r"\hspace{0pt}" + cell for cell in head) + r" \\"
    lines = [
        "{" + plan.size + STRETCH,
        f"\\begin{{longtable}}{{{spec}}}",
        *([f"\\caption*{{{caption}}}\\\\"] if caption else []),
        r"\toprule",
        header,
        r"\midrule",
        r"\endfirsthead",
        r"\toprule",
        header,
        r"\midrule",
        r"\endhead",
        *(" & ".join(r"\hspace{0pt}" + cell for cell in row) + r" \\" for row in body),
        r"\bottomrule",
        r"\end{longtable}",
        "}",
    ]
    ctx.counts["tables"] += 1
    return "\n".join(lines) + "\n\n", j + 1


def _fence(tokens: list[Token], i: int, ctx: _Context) -> tuple[str, int]:
    """Each line of a fenced block as its own paragraph. A long line breaks only at a space,
    and its wrapped part hangs by 2em, so a reader sees that the line goes on."""
    fence = tokens[i]
    start = fence.map[0] + 2 if fence.map else 0
    lines = []
    for k, text in enumerate(fence.content.split("\n")[:-1]):
        where = f"{ctx.name}:{start + k}"
        if long := [part for part in text.split(" ") if len(part) > FENCE_TOKEN]:
            raise ValueError(f"{where}: a fenced token over {FENCE_TOKEN} characters: {long[0]}")
        lines.append(rf"\hangindent=2em\hangafter=1 \texttt{{{code(text, where, False)}}}\par")
    body = "\n".join(lines)
    return f"\\begin{{flushleft}}\\small\n{body}\n\\end{{flushleft}}\n\n", i + 1


def _uncaptioned(tokens: list[Token], i: int, ctx: _Context) -> tuple[str, int]:
    """A table reached as a block of its own has no caption paragraph directly before it. The
    author decided on one caption above each table, so the build stops."""
    raise ValueError(
        f"{_line(ctx, tokens[i])}: a table with no caption paragraph directly before it, "
        "such as 'Table 5.1. Text'"
    )


BLOCKS: dict[str, Callable[[list[Token], int, _Context], tuple[str, int]]] = {
    "heading_open": _heading,
    "paragraph_open": _paragraph,
    "bullet_list_open": _list,
    "ordered_list_open": _list,
    "table_open": _uncaptioned,
    "fence": _fence,
}


def _entries(tokens: list[Token], ctx: _Context) -> tuple[int, dict[str, Token]]:
    """The index of the ## References heading and each entry by id, with its [id] label cut."""
    starts = [
        i
        for i, token in enumerate(tokens)
        if token.type == "heading_open" and tokens[i + 1].content == "References"
    ]
    if len(starts) != 1 or tokens[starts[0]].tag != "h2":
        raise ValueError(f"{ctx.name}: the draft needs one ## References section")
    start = starts[0]
    rest = tokens[start + 3 :]
    if (
        not rest
        or rest[0].type != "bullet_list_open"
        or rest[-1].type != "bullet_list_close"
        or any(token.type.endswith("list_open") for token in rest[1:])
    ):
        raise ValueError(
            f"{_line(ctx, tokens[start])}: ## References must end the draft with one list"
        )
    entries: dict[str, Token] = {}
    for token in rest[1:-1]:
        if token.type in ITEM_PARTS:
            continue
        line = _line(ctx, token)
        match = LABEL.match(token.content) if token.type == "inline" else None
        if match is None:
            raise ValueError(
                f"{line}: a reference entry must be one paragraph that opens with [id]"
            )
        if match[1] in entries:
            raise ValueError(f"{line}: a second entry for [{match[1]}]")
        children = token.children or []
        label = children[0].copy(content=children[0].content[len(match[0]) :])
        entries[match[1]] = token.copy(children=[label, *children[1:]])
    return start, entries


def references(entries: dict[str, Token], ctx: _Context) -> str:
    """The reference list in the order of the earliest citation of each entry, set ragged
    right, so a long address leaves no loose line. \\raggedright changes \\leftskip,
    \\rightskip and \\parindent, and the list keeps its hanging indent in \\leftmargin."""
    order = list(ctx.cited)
    for key, token in entries.items():
        if key not in ctx.cited:
            raise ValueError(f"{_line(ctx, token)}: [{key}] is never cited in the text")
    items = [f"\\bibitem{{{key}}} {inline(entries[key], ctx)}" for key in order]
    ctx.counts["references"] = len(items)
    return (
        "\\begin{thebibliography}{99}\n\\raggedright\n"
        + "\n".join(items)
        + "\n\\end{thebibliography}\n"
    )


def _author(token: Token, ctx: _Context) -> str:
    """The author line as the \\author argument: 'Name, Affiliation, `email`', or in an
    anonymous build the line of ANON_AUTHOR with no email."""
    line = _line(ctx, token)
    kids = token.children or []
    if ctx.anonymous:
        anonymous = ", ".join(ANON_AUTHOR)
        if [kid.type for kid in kids] != ["text"] or kids[0].content != anonymous:
            raise ValueError(f"{line}: the anonymous author line must be {anonymous!r}")
        return r"\\ ".join(escape(part, line) for part in ANON_AUTHOR)
    parts = kids[0].content[:-2].split(", ") if kids else []
    if (
        [kid.type for kid in kids] != ["text", "code_inline"]
        or not kids[0].content.endswith(", ")
        or len(parts) != 2
    ):
        raise ValueError(f"{line}: the author line must be 'Name, Affiliation, `email`'")
    ctx.counts["code_spans"] += 1
    name, affiliation = (escape(part, line) for part in parts)
    return rf"{name}\\ {affiliation}\\ \texttt{{{code(kids[1].content, line, flags=ctx.units)}}}"


def _front(tokens: list[Token], ctx: _Context) -> tuple[dict[str, str], int]:
    """The title, the author, the abstract and the optional Status paragraph, in the printed
    order, and the index of the heading after the abstract."""
    has_status = (
        len(tokens) > 7
        and tokens[6].type == "paragraph_open"
        and tokens[7].content.startswith(STATUS)
    )
    starts = (0, 3, 9, 12, 15) if has_status else (0, 3, 6, 9, 12)
    for start, (kind, tag) in zip(starts, FRONT, strict=True):
        token = tokens[start] if start < len(tokens) else None
        if token is None or token.type != kind or token.tag != tag:
            where = _line(ctx, token) if token else ctx.name
            raise ValueError(
                f"{where}: the draft must open with the # title, the author line, an optional "
                "Status paragraph, ## Abstract with one paragraph, and then a ## heading"
            )
    title, author, abstract_head, abstract = (tokens[start + 1] for start in starts[:4])
    if abstract_head.content != "Abstract":
        raise ValueError(f"{_line(ctx, abstract_head)}: ## Abstract is missing")
    front = {
        "title": inline(title, ctx, "heading"),
        "author": _author(author, ctx),
        "abstract": inline(abstract, ctx),
        "status": "",
    }
    if has_status:
        status = inline(tokens[7], ctx)[len("Status:") :]
        front["status"] = rf"{{\small\noindent\textbf{{Status:}}{status}\par}}" + "\n\n"
    return front, starts[-1]


def _swap(match: re.Match[str], swap: Swap, quotes: list[tuple[int, int]]) -> str:
    quoted = any(start <= match.start() < end for start, end in quotes)
    if swap.quotes_only and not quoted:
        return match[0]
    words = match.expand(swap.words)
    return f"[{words}]" if quoted else words


def anonymize(text: str) -> str:
    """The Markdown with each row of ANONYMOUS applied in order. A match inside a quote marker
    gets its words in square brackets, and a quotes_only row leaves a match outside as it is."""
    for swap in ANONYMOUS:
        quotes = [span.span() for span in QUOTE_SPAN.finditer(text)]
        text = swap.pattern.sub(partial(_swap, swap=swap, quotes=quotes), text)
    return text


def banned(document: str) -> list[str]:
    """One line per row of BANNED found on a line of the tex, as is or with the break points of
    the build removed."""
    hits = []
    for number, line in enumerate(document.splitlines(), 1):
        plain = line
        for old, new in PLAIN:
            plain = plain.replace(old, new)
        hits += [
            f"tex line {number}: {ban.what} ({ban.pattern.pattern})"
            for ban in BANNED
            if ban.pattern.search(line) or ban.pattern.search(plain)
        ]
    return hits


def render(text: str, name: str, anonymous: bool = False) -> Tex:
    """The draft as one LaTeX document, with the counts of what it holds. An anonymous build
    that still holds a row of BANNED raises with the tex line of each hit."""
    if anonymous:
        text = anonymize(text)
    tokens = PARSER.parse(text)
    ctx = _Context(name, text.splitlines(), anonymous=anonymous, units=name not in FROZEN)
    start, entries = _entries(tokens, ctx)
    ctx.keys = frozenset(entries)
    front, i = _front(tokens, ctx)
    body: list[str] = []
    while i < start:
        handler = BLOCKS.get(tokens[i].type)
        if handler is None:
            raise ValueError(f"{_line(ctx, tokens[i])}: unknown block {tokens[i].type}")
        latex, i = handler(tokens, i, ctx)
        body.append(latex)
    bibliography = references(entries, ctx)
    document = DOCUMENT.substitute(front, name=name, body="".join(body), bibliography=bibliography)
    if anonymous and (hits := banned(document)):
        raise ValueError(
            f"{name}: the anonymous build still holds a banned string, so nothing is written:\n"
            + "\n".join(hits)
        )
    return Tex(document, *(ctx.counts[count] for count in COUNTS))


def default_out(source: Path, anonymous: bool) -> str:
    """build/<stem>/<stem>.tex for a source <STEM>.md, with ANON before .tex if anonymous."""
    stem = source.stem.lower()
    return OUT.format(stem=stem, suffix=ANON if anonymous else "")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="scripts.v2.paper_v2_tex",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--source", type=Path, default=Path(PAPER), help=f"the Markdown draft, default {PAPER}"
    )
    parser.add_argument(
        "--out", type=Path, help=f"default {OUT.format(stem='<stem>', suffix='')}, see above"
    )
    parser.add_argument(
        "--anonymous", action="store_true", help="hide the authors for blind review, see above"
    )
    args = parser.parse_args(argv)
    source = (REPO / args.source).resolve()
    # The header of the tex names the source: by its path in the repository, else by its name.
    name = source.relative_to(REPO).as_posix() if source.is_relative_to(REPO) else source.name
    out: Path = args.out or REPO / default_out(source, args.anonymous)
    if args.anonymous and not out.name.endswith(f"{ANON}.tex"):
        print(f"{out}: an anonymous build writes only to a file named *{ANON}.tex", file=sys.stderr)
        return 1
    try:
        tex = render(source.read_text(encoding="utf-8"), name, args.anonymous)
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(tex.text, encoding="ascii", newline="\n")
    print(f"{out}: " + ", ".join(f"{getattr(tex, count)} {count}" for count in COUNTS))
    return 0


# Font encoding, in the order of the builds of the owner. With no fontenc line, XeTeX
# (tectonic) set the TU encoding, where mathptmx has no Times: the log said "Font shape
# `TU/ptm/m/n' undefined, using `TU/lmr/m/n' instead", and the same for `TU/ptm/b/n' and
# `TU/ptm/m/it', so the body was Latin Modern and every bold and italic regular. With OT1 the
# body was Times, but OT1 Times has no underscore: \_ in text was a drawn rule, not a
# character of the PDF text, and an accented letter was two glyphs. T1 holds the underscore,
# the braces, the backslash, < > | and the accented letters as glyphs of the text font, so
# fontenc now sets T1 before mathptmx. The third build proved it: the log names T1/ptm and
# T1/lmtt with no font warning, and each underscore of the text is a character of the PDF.
# Two letters of the reference list are still two glyphs each there, c acute and n acute.
# \ttdefault is lmtt for both engines: tectonic set OT1/lmtt where pdfLaTeX, which arXiv
# runs, would set cmtt. Latin Modern has the typewriter font in T1 (t1lmtt.fd).
# \LTcapwidth takes \textwidth, not \linewidth: the kernel sets \linewidth only at
# \begin{document} (latex.ltx, \document), so in the preamble it is still 0pt, and a caption of
# that width would set one word per line. With one column the two widths are the same.
# \tolerance and \emergencystretch let a line with a long typewriter word break inside the
# margin: the build of the owner ran one line 10.05pt into it with 2em alone.
DOCUMENT = Template(r"""% Made from $name by scripts/v2/paper_v2_tex.py. Do not edit this file.
\documentclass[11pt]{article}
\usepackage[margin=1in]{geometry}
\usepackage[T1]{fontenc}
\usepackage{mathptmx}
\renewcommand{\ttdefault}{lmtt}
\usepackage{microtype}
\usepackage{array}
\usepackage{booktabs}
\usepackage{longtable}
\usepackage{caption}
\usepackage{xcolor}
\usepackage[hyphens]{url}
\usepackage{hyperref}
\hypersetup{
  colorlinks=true,
  linkcolor=blue!70!black,
  citecolor=blue!70!black,
  urlcolor=blue!70!black
}
\setlength{\LTcapwidth}{\textwidth}
\captionsetup{font=small,justification=raggedright,singlelinecheck=false}
\tolerance=2000
\setlength{\emergencystretch}{3em}

\title{$title}
\author{$author}
\date{}

\begin{document}
\maketitle

\begin{abstract}
$abstract
\end{abstract}

$status$body$bibliography\end{document}
""")


if __name__ == "__main__":
    sys.exit(main())
