"""Check the quote markers and citation ids of a Markdown draft against the source texts.

A quote marker wraps one direct quote:

  <!--q:ID:LINE-->"quoted text"<!--/q-->

ID is a folder of the literature library (the text is <lib>/<ID>/paper.txt), or repo:PATH for a
file of the checkout (PATH relative to --repo). LINE is the 1 based line of the source where the
quote starts. The quote, without its outer quotation marks, must appear in the source from LINE to
LINE + 12 and must start on line LINE. Both sides are normalized before the comparison: whitespace
collapsed, curly quotes, dashes and ligatures folded, and a hyphen at a line end either joined (a
word broken by the PDF) or kept (a real hyphen). No elision: a quote with a gap is two quotes. A
repo:PATH quote that misses names up to four lines from which it does match, so a quote whose
source file shifted shows its new line.

A source path must resolve under its root: --lib for a library id, --repo for repo:PATH. A path
that escapes its root, or that has a part named sealed, _map, _index or agent-shield-pilot-data, a
part whose name starts with .env, or a part whose name holds label_key (all case blind), is
refused before it is opened. A refused marker misses with the reason, and a refused cited id
counts as missing.

A citation is a bracket of ids in prose, for example [2412.04984] or [2412.04984, 2502.08177].
Each id must be a library folder with a paper.txt.

A double quoted span of four or more words outside a marker and outside code is an unmarked
quote, and fails the check.

Usage: python scripts/v2/check_quotes.py DRAFT --lib LIBRARY_DIR [--repo REPO_DIR] [--quiet]
Exit 0 when every marker matches, every cited id exists and no quote is unmarked. Exit 1 otherwise.
--quiet prints only the failing lines (BROKEN, MISS, NOID, UNMARKED). The summary line is always
printed, and always last.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Sequence
from pathlib import Path

MARKER = re.compile(r"<!--q:(repo:[^>]+?|[^:>\s]+):(\d+)-->(.*?)<!--/q-->", re.S)
OPEN_MARKER = re.compile(r"<!--q:")
ARXIV = r"\d{4}\.\d{4,5}"
WEB = r"web-[a-z0-9][a-z0-9-]*"
ID = re.compile(rf"(?<![\w.-])({ARXIV}|{WEB})(?![\w-])")
BRACKET = re.compile(r"\[([^\[\]\n]+)\]")
QUOTED = re.compile('"([^"\\n]+)"|\u201c([^\u201d\\n]+)\u201d')
FOLD = str.maketrans(
    {
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2013": "-",
        "\u2014": "-",
        "\u2212": "-",
        "\xa0": " ",
        "\ufb00": "ff",
        "\ufb01": "fi",
        "\ufb02": "fl",
        "\ufb03": "ffi",
        "\ufb04": "ffl",
    }
)
WINDOW = 12
REPO_PREFIX = "repo:"
REFUSED_PARTS = frozenset({"sealed", "_map", "_index", "agent-shield-pilot-data"})
"""Folder or file names a source path may not pass through, compared case blind."""
RELOCATED = 4
"""The most lines a missed repo:PATH quote names as the lines it matches from."""


def norm(text: str, join_hyphen: bool) -> str:
    text = text.translate(FOLD)
    text = re.sub(r"-\n\s*", "" if join_hyphen else "-", text)
    return re.sub(r"\s+", " ", text).strip()


def strip_code(text: str) -> str:
    """The draft without fenced code, inline code and HTML comments, line count kept."""
    text = re.sub(r"```.*?```", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
    text = re.sub(r"<!--.*?-->", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
    return re.sub(r"`[^`\n]*`", "", text)


def _refused_part(parts: Sequence[str]) -> str | None:
    for part in parts:
        name = part.casefold()
        if name in REFUSED_PARTS or name.startswith(".env") or "label_key" in name:
            return part
    return None


def refusal(root: Path, rel: str) -> str | None:
    """None when root/rel may be opened, else why not.

    The parts of rel are checked as written, before anything is resolved. Then the resolved path
    must sit under the resolved root, and every part of the resolved path is checked again, so a
    symlink cannot lead into a refused folder.
    """
    part = _refused_part(Path(rel).parts)
    if part is None:
        full = (root / rel).resolve()
        if not full.is_relative_to(root.resolve()):
            return "refused path: it resolves outside its root"
        part = _refused_part(full.parts)
    return None if part is None else f"refused path: the part {part!r} is not readable"


def source_path(ident: str, lib: Path, repo: Path) -> Path | str:
    """The source file of an id, or the reason it is refused."""
    if ident.startswith(REPO_PREFIX):
        root, rel = repo, ident[len(REPO_PREFIX) :]
    else:
        root, rel = lib, f"{ident}/paper.txt"
    why = refusal(root, rel)
    return root / rel if why is None else why


def _matches(lines: Sequence[str], line: int, inner: str) -> bool:
    window = "\n".join(lines[line - 1 : line - 1 + WINDOW + 1])
    for join in (True, False):
        want = norm(inner, join)
        have = norm(window, join)
        start = norm(lines[line - 1], join)
        at = have.find(want)
        if want and at != -1 and at <= len(start):
            return True
    return False


def check_quote(ident: str, line: int, quote: str, lib: Path, repo: Path) -> str | None:
    """None when the quote matches, else the reason."""
    path = source_path(ident, lib, repo)
    if isinstance(path, str):
        return path
    if not path.is_file():
        return "no source file"
    lines = path.read_text(encoding="utf-8", errors="replace").split("\n")
    if not 1 <= line <= len(lines):
        return f"line {line} is outside the source ({len(lines)} lines)"
    inner = quote.strip()
    if len(inner) >= 2 and inner[0] in '"“' and inner[-1] in '"”':
        inner = inner[1:-1]
    if "..." in inner or "…" in inner:
        return "the quote holds an elision"
    if _matches(lines, line, inner):
        return None
    if ident.startswith(REPO_PREFIX):
        found: list[int] = []
        for n in range(1, len(lines) + 1):
            if len(found) == RELOCATED:
                break
            if _matches(lines, n, inner):
                found.append(n)
        if found:
            return f"not found from that line, found from line {', '.join(map(str, found))}"
    return "not found from that line"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("draft", type=Path)
    parser.add_argument("--lib", type=Path, required=True)
    parser.add_argument("--repo", type=Path, default=Path("."))
    parser.add_argument(
        "--quiet", action="store_true", help="print only the failing lines and the summary"
    )
    args = parser.parse_args(argv)
    text = args.draft.read_text(encoding="utf-8")
    bad = 0

    quotes = list(MARKER.finditer(text))
    opened = len(OPEN_MARKER.findall(text))
    if opened != len(quotes):
        print(f"BROKEN {opened} quote markers open, {len(quotes)} close")
        bad += 1
    ok = 0
    for m in quotes:
        ident, line, quote = m.group(1), int(m.group(2)), m.group(3)
        where = text.count("\n", 0, m.start()) + 1
        reason = check_quote(ident, line, quote, args.lib, args.repo)
        if reason is None:
            ok += 1
            if not args.quiet:
                print(f"OK      draft:{where} {ident}:{line}")
        else:
            bad += 1
            print(f"MISS    draft:{where} {ident}:{line} {reason}: {quote.strip()[:70]!r}")

    prose = strip_code(MARKER.sub(lambda m: "\n" * m.group(0).count("\n"), text))
    cited: set[str] = set()
    for b in BRACKET.finditer(prose):
        cited.update(i.group(1) for i in ID.finditer(b.group(1)))
    cited.update(m.group(1) for m in quotes if not m.group(1).startswith(REPO_PREFIX))
    missing = 0
    for ident in sorted(cited):
        path = source_path(ident, args.lib, args.repo)
        if isinstance(path, str) or not path.is_file():
            missing += 1
            bad += 1
            print(f"NOID    {ident}" + (f" {path}" if isinstance(path, str) else ""))

    unmarked = 0
    for q in QUOTED.finditer(prose):
        body = q.group(1) or q.group(2)
        if len(body.split()) >= 4:
            unmarked += 1
            bad += 1
            where = prose.count("\n", 0, q.start()) + 1
            print(f"UNMARKED draft:{where}: {body[:70]!r}")

    print(
        f"quotes {len(quotes)}, ok {ok}, miss {len(quotes) - ok}; cited ids {len(cited)}, "
        f"missing {missing}; unmarked quotes {unmarked}"
    )
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
