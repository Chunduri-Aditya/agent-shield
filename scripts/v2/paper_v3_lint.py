"""Check the wording rules of the v3 paper draft by program.

  uv run python -m scripts.v2.paper_v3_lint [PATH]

PATH defaults to docs/paper_v3/PAPER_V3.md. The linter prints one line per finding with the
file, the line and the rule, and exits 1 when it finds one, else 0. Each rule is a row of RULES:

  1  no priority word of PRIORITY, in any case
  2  no hyphen between two word characters, no dash character, no double hyphen and no hyphen
     with a space on each side between two words
  3  no internal governance id: D1 to D99, R4, R7, J8, E42, RR with digits, A1 to A3 and the
     slice name of GOVERNANCE. D1 to D4 stand inside Section 4.2 only.
  4  no repository path, no file name and no reference to a line by its number
  5  no pending token, no paragraph that starts with Status: and no pending option of a marker
  6  the abstract is one paragraph of ABSTRACT_WORDS words, counted with the marker tags removed
  7  no word that tests/test_public_claims.py bans in the files it audits (its BANNED)

Rules 5 and 6 read the raw text. The other rules read the text after one masking step, masked,
which replaces with spaces every span of EXEMPT that exempts the rule, so each line keeps its
number. EXEMPT exempts from rules 1 to 4 and 7 the text of a quote marker, a code span, a fenced
block, a citation bracket, the comment of a number marker and a URL. Two rows narrow that: a
code span is exempt from rule 4 only inside Appendix A, and D1 to D4 are exempt from rule 3 only
inside Section 4.2. Three rows serve rule 2 alone: the delimiter row of a Markdown table and,
inside the reference list, the title and the author names of an entry.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:  # run by file path, the repository root is not on the path
    sys.path.insert(0, str(REPO))

from scripts.v2.check_quotes import ARXIV, WEB  # noqa: E402
from scripts.v2.check_quotes import MARKER as QUOTE_MARKER  # noqa: E402
from tests.test_public_claims import BANNED  # noqa: E402

DRAFT = REPO / "docs" / "paper_v3" / "PAPER_V3.md"
ABSTRACT = "## Abstract"
ABSTRACT_WORDS = range(200, 251)
PRIORITY = re.compile(r"\b(?:first(?:ly)?|novel)\b", re.I)
GOVERNANCE = re.compile(
    r"\b(?:D(?:[1-9]|[1-9][0-9])|R4|R7|J8|E42|RR[0-9]+|A[1-3])\b|\b(?i:slice one)\b"
)
# The top folders of the repository that a path in prose would start with.
FOLDERS = (
    "agent_shield",
    "agent_shield_providers",
    "approvals",
    "defenses",
    "docs",
    "evals",
    "experiments",
    "multimodal_injection",
    "pilot",
    "research",
    "results",
    "rulebook",
    "scripts",
    "showcase",
    "tests",
    "wallet",
)
EXTENSIONS = (
    "csv eval html ipynb json jsonl lock md pdf py sh sha256 SHA256SUMS tex toml tsv txt yaml yml"
)
LOCATION = re.compile(
    r"(?i:\blines? [0-9]+)"
    rf"|\b[\w./-]*\w\.(?:{'|'.join(EXTENSIONS.split())})\b"
    rf"|\b(?:{'|'.join(FOLDERS)})/"
)
HYPHEN = re.compile(r"(?<=\w)-(?=\w)|[\u2010-\u2015]|--|(?<=\w) - (?=\w)")
PENDING = re.compile(r"\[\[PENDING|^Status:|<!--n:[^>]*\|pending", re.M)
MARKER_TAG = re.compile(r"<!--/?[nq](?::[^>]*)?-->")
HEADING = re.compile(r"^(#{1,6}) ", re.M)


@dataclass(frozen=True)
class Exempt:
    """A kind of span that the rules of rules skip. A pattern with a group named span exempts
    that group of each match, else the whole match. within, when set, is the start of a heading:
    the span is exempt only between that heading and the next heading of its level or above."""

    name: str
    pattern: re.Pattern[str]
    rules: frozenset[int]
    within: str | None = None


PROSE = frozenset({1, 2, 3, 4, 7})
CODE_SPAN = re.compile(r"`[^`\n]+`")
IDS = rf"(?:{ARXIV}|{WEB})"
EXEMPT: tuple[Exempt, ...] = (
    Exempt("quote marker", QUOTE_MARKER, PROSE),
    Exempt("fenced block", re.compile(r"^```.*?^```", re.M | re.S), PROSE),
    Exempt("comment of a number marker", re.compile(r"<!--n:[^>]*-->|<!--/n-->"), PROSE),
    Exempt("URL", re.compile(r"https?://[^\s<>`)\]]+"), PROSE),
    Exempt("citation bracket", re.compile(rf"\[{IDS}(?:, {IDS})*\]"), PROSE),
    Exempt("code span", CODE_SPAN, PROSE - {4}),
    Exempt("code span in Appendix A", CODE_SPAN, frozenset({4}), "## Appendix A"),
    Exempt("D1 to D4 in Section 4.2", re.compile(r"\bD[1-4]\b"), frozenset({3}), "### 4.2"),
    Exempt("table delimiter row", re.compile(r"^\|(?:[ :-]*\|)+ *$", re.M), frozenset({2})),
    Exempt(
        "title of a reference",
        re.compile(r"^- \[[^\]\n]+\] [^\n]*? \([0-9]{4}\)\. (?P<span>\*[^*\n]+\*)", re.M),
        frozenset({2}),
        "## References",
    ),
    Exempt(
        "authors of a reference",
        re.compile(r"^- \[[^\]\n]+\] (?P<span>[^\n]*?) \([0-9]{4}\)\.", re.M),
        frozenset({2}),
        "## References",
    ),
)


def section(text: str, heading: str) -> range:
    """The offsets from the heading that starts with heading to the next heading of its level
    or above. Empty when no heading starts with it."""
    for match in HEADING.finditer(text):
        end_of_line = text.find("\n", match.start())
        line = text[match.start() : end_of_line if end_of_line != -1 else len(text)]
        if line.startswith(heading) and not line[len(heading) : len(heading) + 1].isalnum():
            level = len(match[1])
            after = (m.start() for m in HEADING.finditer(text, match.end()) if len(m[1]) <= level)
            return range(match.start(), next(after, len(text)))
    return range(0)


def masked(text: str, rule: int) -> str:
    """The text with every span of EXEMPT that exempts the rule replaced by spaces. A newline
    stays, so every line keeps its number."""
    chars = list(text)
    for exempt in EXEMPT:
        if rule not in exempt.rules:
            continue
        inside = section(text, exempt.within) if exempt.within else range(len(text) + 1)
        group = "span" if "span" in exempt.pattern.groupindex else 0
        for match in exempt.pattern.finditer(text):
            start, end = match.span(group)
            if start in inside:
                for at in range(start, end):
                    if chars[at] != "\n":
                        chars[at] = " "
    return "".join(chars)


Found = Iterator[tuple[int, str]]  # the line of a finding and the text found there


def _line(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def matches(*patterns: re.Pattern[str]) -> Callable[[str], Found]:
    def find(text: str) -> Found:
        for pattern in patterns:
            for match in pattern.finditer(text):
                yield _line(text, match.start()), match[0]

    return find


def abstract(text: str) -> Found:
    """One paragraph under ABSTRACT with a word count in ABSTRACT_WORDS."""
    lines = text.split("\n")
    if ABSTRACT not in lines:
        yield 1, f"no {ABSTRACT} heading"
        return
    at = lines.index(ABSTRACT)
    body = []
    for number, line in enumerate(lines[at + 1 :], at + 2):
        if line.startswith("#"):
            break
        body.append((number, line))
    starts = [
        n
        for (n, line), (_, before) in zip(body, [(0, ""), *body], strict=False)
        if line.strip() and not before.strip()
    ]
    if len(starts) != 1:
        yield at + 1, f"{len(starts)} paragraphs, not one"
        return
    words = len(MARKER_TAG.sub("", " ".join(line for _, line in body)).split())
    if words not in ABSTRACT_WORDS:
        yield starts[0], f"{words} words, not {ABSTRACT_WORDS.start} to {ABSTRACT_WORDS.stop - 1}"


@dataclass(frozen=True)
class Rule:
    """One wording rule: its number, its name, how it finds a fault and whether it reads the
    text after the masking step."""

    number: int
    name: str
    find: Callable[[str], Found]
    reads_masked: bool = True


RULES: tuple[Rule, ...] = (
    Rule(1, "priority word", matches(PRIORITY)),
    Rule(2, "hyphen or dash in prose", matches(HYPHEN)),
    Rule(3, "internal governance id", matches(GOVERNANCE)),
    Rule(4, "repository path or line reference", matches(LOCATION)),
    Rule(5, "pending text", matches(PENDING), reads_masked=False),
    Rule(6, "abstract of one paragraph and 200 to 250 words", abstract, reads_masked=False),
    Rule(7, "word banned in the audited files", matches(*BANNED.values())),
)


@dataclass(frozen=True)
class Finding:
    line: int
    rule: Rule
    found: str

    def render(self, name: str) -> str:
        return f"{name}:{self.line}: rule {self.rule.number} ({self.rule.name}): {self.found!r}"


def lint(text: str) -> list[Finding]:
    """Every finding of every rule, by line."""
    found = [
        Finding(line, rule, hit)
        for rule in RULES
        for line, hit in rule.find(masked(text, rule.number) if rule.reads_masked else text)
    ]
    return sorted(found, key=lambda finding: (finding.line, finding.rule.number))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("path", nargs="?", type=Path, default=DRAFT)
    args = parser.parse_args(argv)
    findings = lint(args.path.read_text(encoding="utf-8"))
    for finding in findings:
        print(finding.render(str(args.path)))
    print(f"{args.path}: {len(findings)} findings over {len(RULES)} rules")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
