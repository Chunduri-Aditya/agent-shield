"""Write the authors and the address of each arXiv entry of the v2 reference list.

  uv run python -m scripts.v2.paper_v2_refs fill [--library PATH]
  uv run python -m scripts.v2.paper_v2_refs check [--library PATH]

The reference list is the bullet list under "## References" of docs/paper_v2/PAPER_V2.md. An
arXiv entry reads

  - [ID] AUTHORS (YEAR). *TITLE.* arXiv ID. https://arxiv.org/abs/ID

fill writes AUTHORS from the metadata of the paper and adds the address. It changes nothing
else: the year and the title stay as the draft writes them, and an entry with a web- id stays
as it is. It prints one line per changed entry, and a second run changes nothing.

check writes nothing. It exits 1 with one line per difference: an entry that fill would change,
a year that is not the year of "published" in the metadata, or a title that differs from the
metadata title after whitespace is normalized.

AUTHORS follows rule 15 of docs/paper_v2/STYLE_SHEET.md, which takes it from the APA handout:
one name "A", two "A and B", three to seven "A, B, C and D", and from eight on the six names
that come before the rest, an ellipsis and the last name: "A, B, C, D, E, F, ... Z". A name stays
as the metadata writes it.

The library (default docs/research/literature, not in git) holds <ID>/meta.json for each paper
with "authors" (a list of names), "published" (a date) and "title". The script opens only
those files, and only for the ids of the list. An entry that does not parse, an id with no
meta.json, or a meta.json without authors stops the command with the line and the id.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import NamedTuple

REPO = Path(__file__).resolve().parents[2]
DRAFT = "docs/paper_v2/PAPER_V2.md"
LIBRARY = "docs/research/literature"
META = "meta.json"

HEADING = "## References"
ITEM = re.compile(r"- \[([^\]]+)\] ")
ENTRY = re.compile(
    r"- \[(?P<id>\d{4}\.\d{4,5})\] (?P<authors>.+?) \((?P<year>\d{4})\)\. "
    r"\*(?P<title>.+?)\.\* arXiv (?P=id)\.(?: https://arxiv\.org/abs/(?P=id))?"
)
ALL_NAMED = 7  # up to this many authors every name is written
NAMED_BEFORE = 6  # from ALL_NAMED + 1 on: this many names, an ellipsis, the last name


class RefsError(Exception):
    """The draft or the library holds something the script does not know."""


class Entry(NamedTuple):
    at: int  # index of the line in the draft, from 0
    id: str
    year: str
    title: str


class Paper(NamedTuple):
    authors: tuple[str, ...]
    year: str
    title: str


def names(authors: Sequence[str]) -> str:
    """The author part of an entry."""
    if len(authors) == 1:
        return authors[0]
    if len(authors) <= ALL_NAMED:
        return ", ".join(authors[:-1]) + " and " + authors[-1]
    return ", ".join(authors[:NAMED_BEFORE]) + ", ... " + authors[-1]


def entries(lines: Sequence[str]) -> list[Entry]:
    """The arXiv entries of the reference list. A web- entry and a blank line are skipped."""
    try:
        start = lines.index(HEADING) + 1
    except ValueError:
        raise RefsError(f"{DRAFT}: no '{HEADING}' line") from None
    found: list[Entry] = []
    for index in range(start, len(lines)):
        line = lines[index]
        if line.startswith("## "):
            break
        item = ITEM.match(line)
        if not line.strip() or (item and item[1].startswith("web-")):
            continue
        match = ENTRY.fullmatch(line)
        if match is None:
            paper = item[1] if item else "no id"
            raise RefsError(
                f"{DRAFT}:{index + 1}: [{paper}] is not an arXiv entry in the known form"
            )
        found.append(Entry(index, match["id"], match["year"], match["title"]))
    return found


def paper(library: Path, entry: Entry) -> Paper:
    """The authors, the year and the title of one paper from its meta.json."""
    where = f"{DRAFT}:{entry.at + 1}: [{entry.id}]"
    path = library / entry.id / META
    if not path.is_file():
        raise RefsError(f"{where} has no {path}")
    try:
        meta = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise RefsError(f"{where}: {path} does not read as JSON: {error}") from None
    authors = meta.get("authors") if isinstance(meta, dict) else None
    if (
        not isinstance(authors, list)
        or not authors
        or not all(isinstance(name, str) and name.strip() for name in authors)
    ):
        raise RefsError(f"{where}: {path} holds no list of authors")
    published, title = meta.get("published"), meta.get("title")
    if not isinstance(published, str) or not re.match(r"\d{4}-", published):
        raise RefsError(f"{where}: {path} holds no date in 'published'")
    if not isinstance(title, str):
        raise RefsError(f"{where}: {path} holds no title")
    return Paper(tuple(name.strip() for name in authors), published[:4], title)


def written(entry: Entry, meta: Paper) -> str:
    """The entry as fill writes it: the authors from the metadata, the rest from the draft."""
    return (
        f"- [{entry.id}] {names(meta.authors)} ({entry.year}). *{entry.title}.* "
        f"arXiv {entry.id}. https://arxiv.org/abs/{entry.id}"
    )


def _plain(title: str) -> str:
    return " ".join(title.split())


def fill(root: Path, library: Path) -> int:
    path = root / DRAFT
    lines = path.read_text(encoding="utf-8").split("\n")
    changed = 0
    for entry in entries(lines):
        new = written(entry, paper(library, entry))
        if lines[entry.at] != new:
            print(f"{DRAFT}:{entry.at + 1}: [{entry.id}] {new}")
            lines[entry.at] = new
            changed += 1
    if changed:
        path.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    return 0


def check(root: Path, library: Path) -> int:
    lines = (root / DRAFT).read_text(encoding="utf-8").split("\n")
    found = []
    for entry in entries(lines):
        meta = paper(library, entry)
        where = f"{DRAFT}:{entry.at + 1}: [{entry.id}]"
        if lines[entry.at] != written(entry, meta):
            found.append(f"{where} fill would write: {written(entry, meta)}")
        if entry.year != meta.year:
            found.append(f"{where} year {entry.year}, published {meta.year}")
        if _plain(entry.title) != _plain(meta.title):
            found.append(f"{where} title {entry.title!r}, metadata {_plain(meta.title)!r}")
    for line in found:
        print(line)
    if found:
        print(f"{len(found)} differences")
        return 1
    print(f"OK: the arXiv entries of {DRAFT} match the library")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="scripts.v2.paper_v2_refs", description=__doc__)
    parser.add_argument("command", choices=("fill", "check"))
    parser.add_argument(
        "--library", type=Path, default=REPO / LIBRARY, help=f"default {LIBRARY} in the repo"
    )
    args = parser.parse_args(argv)
    run = fill if args.command == "fill" else check
    try:
        return run(REPO, args.library)
    except RefsError as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
