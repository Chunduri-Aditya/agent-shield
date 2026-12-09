"""Build site/paper_v2.html, one static page with the v2 paper overview and the full paper text.

`render` turns one Markdown source into HTML with markdown-it-py (CommonMark plus pipe tables).
`build` renders docs/paper_v2/OVERVIEW.md and docs/paper_v2/PAPER_V2.md and fills `TEMPLATE`.
The command writes `site/paper_v2.html`. With `--check` it writes nothing and exits 1 when that
file differs from a fresh build.

The number markers and quote markers of the sources are HTML comments. They pass through
unchanged and in place, so `scripts/multimodal_injection/paper_numbers.py check` runs on the page
as on the sources. The nav and the page title show heading text without the markers, so the
page holds each marker exactly once. Raw HTML other than a comment stops the build. The page
has no script, no external request and no build date.
"""

from __future__ import annotations

import argparse
import html
import re
import sys
from collections.abc import Sequence
from pathlib import Path
from string import Template
from typing import NamedTuple

from markdown_it import MarkdownIt
from markdown_it.renderer import RendererHTML
from markdown_it.token import Token
from markdown_it.utils import EnvType, OptionsDict

from scripts.multimodal_injection.paper_numbers import MARKER

REPO = Path(__file__).resolve().parents[2]
OVERVIEW = "docs/paper_v2/OVERVIEW.md"
PAPER = "docs/paper_v2/PAPER_V2.md"
OUT = "site/paper_v2.html"

COMMENT = re.compile(r"<!--.*?-->", re.S)
TAG = re.compile(r"<[^>]+>")
LAST_HEADING_LEVEL = 6


class Document(NamedTuple):
    html: str
    title: str  # plain text of the first # heading, "" when there is none
    toc: list[tuple[str, str]]  # (id, label HTML) for each ## heading, in order


class _Renderer(RendererHTML):
    """The markdown-it HTML renderer, with each table inside a wrapper that scrolls sideways."""

    def table_open(
        self, tokens: Sequence[Token], idx: int, options: OptionsDict, env: EnvType
    ) -> str:
        return '<div class="table-wrap" tabindex="0">\n' + self.renderToken(
            tokens, idx, options, env
        )

    def table_close(
        self, tokens: Sequence[Token], idx: int, options: OptionsDict, env: EnvType
    ) -> str:
        return self.renderToken(tokens, idx, options, env) + "</div>\n"


# A line that opens with "<!--" would start a raw HTML block, and some paragraphs and list items
# of the paper open with a quote marker. Without HTML blocks such a line stays a paragraph, and a
# marker is an inline comment that passes through unchanged.
PARSER = MarkdownIt("commonmark").enable("table").disable("html_block")
RENDERER = _Renderer()


def slug(source: str) -> str:
    """Lowercase words of a heading source, joined by "-". A number marker and its value drop
    out, so the id stays the same when the numbers file changes a value."""
    words = re.findall(r"[a-z0-9]+", COMMENT.sub("", MARKER.sub("", source)).lower())
    return "-".join(words) or "section"


def _unique(base: str, seen: set[str]) -> str:
    anchor, count = base, 1
    while anchor in seen:
        count += 1
        anchor = f"{base}-{count}"
    seen.add(anchor)
    return anchor


def _only_comments(inline: Token, name: str) -> None:
    for child in inline.children or []:
        if child.type == "html_inline" and not COMMENT.fullmatch(child.content):
            line = inline.map[0] + 1 if inline.map else 0
            raise ValueError(f"{name}:{line}: raw HTML other than a comment: {child.content!r}")


def render(text: str, prefix: str, name: str) -> Document:
    """One Markdown source as HTML. Each heading gets the id prefix-slug, made unique, and moves
    one level down, because the page header holds the only h1."""
    env: EnvType = {}
    tokens = PARSER.parse(text, env)
    seen: set[str] = set()
    title = ""
    toc: list[tuple[str, str]] = []
    for i, token in enumerate(tokens):
        if token.type == "inline":
            _only_comments(token, name)
        if token.type != "heading_open":
            continue
        inline = tokens[i + 1]
        children = inline.children or []
        label = COMMENT.sub("", RENDERER.renderInline(children, PARSER.options, env))
        anchor = _unique(f"{prefix}-{slug(inline.content)}", seen)
        token.attrSet("id", anchor)
        if token.tag == "h1" and not title:
            title = html.unescape(TAG.sub("", label))
        elif token.tag == "h2":
            toc.append((anchor, label))
        level = min(int(token.tag[1:]) + 1, LAST_HEADING_LEVEL)
        token.tag = tokens[i + 2].tag = f"h{level}"
    return Document(RENDERER.render(tokens, PARSER.options, env), title, toc)


def _toc(document: Document) -> str:
    return "\n".join(f'<li><a href="#{anchor}">{label}</a></li>' for anchor, label in document.toc)


def page(overview: Document, paper: Document) -> str:
    return TEMPLATE.substitute(
        title=html.escape(paper.title),
        sources=" and ".join(f"<code>{rel}</code>" for rel in (OVERVIEW, PAPER)),
        overview_toc=_toc(overview),
        paper_toc=_toc(paper),
        overview=overview.html,
        paper=paper.html,
    )


def build(root: Path) -> str:
    overview = render((root / OVERVIEW).read_text(encoding="utf-8"), "overview", OVERVIEW)
    paper = render((root / PAPER).read_text(encoding="utf-8"), "paper", PAPER)
    if not paper.title:
        raise ValueError(f"{PAPER}: no # title")
    return page(overview, paper)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="scripts.v2.paper_v2_page", description=__doc__)
    parser.add_argument("--check", action="store_true", help=f"write nothing, compare with {OUT}")
    args = parser.parse_args(argv)
    text = build(REPO)
    out = REPO / OUT
    if args.check:
        if not out.is_file() or out.read_text(encoding="utf-8") != text:
            print(f"differs from a fresh build: {OUT}", file=sys.stderr)
            return 1
        print(f"OK: {OUT} matches a fresh build")
        return 0
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8", newline="\n")
    return 0


TEMPLATE = Template("""\
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>$title</title>
<style>
:root {
  color-scheme: light dark;
  --bg: #ffffff;
  --fg: #1b1b1b;
  --muted: #4a4a4a;
  --accent: #0b57a4;
  --line: #b8b8b8;
  --shade: #f1f1f1;
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg: #141414;
    --fg: #e6e6e6;
    --muted: #b8b8b8;
    --accent: #8ec5ff;
    --line: #4d4d4d;
    --shade: #252525;
  }
}
body {
  margin: 0 auto;
  max-width: 76rem;
  padding: 1.5rem 1rem 4rem;
  background: var(--bg);
  color: var(--fg);
  font-family: system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
  font-size: 1.0625rem;
  line-height: 1.6;
  overflow-wrap: break-word;
}
p, ul, ol, h1, h2, h3, h4 { max-width: 70ch; }
h1, h2, h3, h4 { line-height: 1.25; margin: 2.5em 0 0.5em; }
h1 { font-size: 1.75rem; margin-top: 0; }
h2 { font-size: 1.5rem; }
h3 { font-size: 1.25rem; }
h4 { font-size: 1.0625rem; }
.source { color: var(--muted); }
a { color: var(--accent); text-underline-offset: 0.15em; }
a:focus-visible, .table-wrap:focus-visible {
  outline: 3px solid var(--accent);
  outline-offset: 2px;
}
nav { margin: 2rem 0; padding: 1rem 0; border-block: 1px solid var(--line); }
nav h2 { margin-top: 0; }
nav ul { list-style: none; padding: 0; margin: 0 0 1rem; }
nav li { margin: 0.25rem 0; }
.toc-group { font-weight: 600; margin: 1rem 0 0.25rem; }
article + article { border-top: 1px solid var(--line); margin-top: 3rem; }
code, pre {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 0.9em;
}
code { background: var(--shade); padding: 0.1em 0.3em; border-radius: 3px; }
pre {
  background: var(--shade);
  padding: 0.75rem 1rem;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
pre code { background: none; padding: 0; font-size: inherit; }
.table-wrap { overflow-x: auto; margin: 1rem 0 1.5rem; }
table { border-collapse: collapse; font-size: 0.9375rem; line-height: 1.45; }
th, td {
  border: 1px solid var(--line);
  padding: 0.375rem 0.625rem;
  text-align: left;
  vertical-align: top;
}
thead th { background: var(--shade); }
/* A table wider than a phone scrolls in its wrapper. Wider cells keep its rows short. */
@media (max-width: 40rem) {
  th, td { min-width: 8rem; }
  td code { white-space: nowrap; }
}
@media print {
  :root {
    color-scheme: light;
    --bg: #ffffff;
    --fg: #000000;
    --muted: #333333;
    --accent: #000000;
    --line: #808080;
    --shade: #f1f1f1;
  }
  nav { display: none; }
  body { max-width: none; padding: 0; }
  .table-wrap { overflow: visible; }
  tr { break-inside: avoid; page-break-inside: avoid; }
}
</style>
</head>
<body>
<header>
<h1 id="title">$title</h1>
<p class="source">This page is generated from $sources.</p>
</header>
<nav aria-labelledby="contents">
<h2 id="contents">Contents</h2>
<p class="toc-group">Overview</p>
<ul>
$overview_toc
</ul>
<p class="toc-group">Full paper</p>
<ul>
$paper_toc
</ul>
</nav>
<main>
<article id="overview">
$overview
</article>
<article id="paper">
$paper
</article>
</main>
</body>
</html>
""")


if __name__ == "__main__":
    sys.exit(main())
