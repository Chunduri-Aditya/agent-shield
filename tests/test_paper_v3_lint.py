"""The wording lint of the v3 paper draft: one planted fault per rule, one case per exempt span."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.v2.paper_v3_lint import EXEMPT, RULES, lint, main, masked

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "v2" / "paper_v3_lint.py"

WORDS = " ".join(["word"] * 210)
LINES = {
    "intro": "The intro holds plain prose.",
    "4.2": "The taxonomy holds plain prose.",
    "5": "The study holds plain prose.",
    "appendix": "The appendix holds plain prose.",
    "references": "- [2609.32691] Ann Lee (2026). *A Title.* arXiv 2609.32691.",
}
BASE = "\n".join(
    [
        "# A title",
        "",
        "## Abstract",
        "",
        WORDS,
        "",
        "## 1. Introduction",
        "",
        LINES["intro"],
        "",
        "### 4.2 The taxonomy",
        "",
        LINES["4.2"],
        "",
        "### 4.3 The next class",
        "",
        "## 5. Study",
        "",
        LINES["5"],
        "",
        "## Appendix A. Reproducibility",
        "",
        "### A.1 Records",
        "",
        LINES["appendix"],
        "",
        "## Appendix B. Erratum",
        "",
        "## References",
        "",
        LINES["references"],
        "",
    ]
)


def plant(text: str, where: str = "intro") -> tuple[str, int]:
    """The base draft with the line of where replaced by text, and the number of that line."""
    lines = BASE.split("\n")
    at = lines.index(LINES[where])
    lines[at] = text
    return "\n".join(lines), at + 1


def test_the_base_draft_passes() -> None:
    assert lint(BASE) == []


FAULTS = [
    (1, "This is the first study.", "intro"),
    (1, "Firstly, we read.", "intro"),
    (1, "A NOVEL design.", "intro"),
    (2, "A well-known case.", "intro"),
    (2, "A case — and a clause.", "intro"),
    (2, "A case -- and a clause.", "intro"),
    (2, "A case - and a clause.", "intro"),
    (2, "- [2609.32691] Ann Lee (2026). *A Title.* arXiv-2609.32691.", "references"),
    (3, "Decision D44 says so.", "intro"),
    (3, "Rules R4 and R7 apply.", "intro"),
    (3, "Amendment A2 changed it.", "intro"),
    (3, "Amendment A4 changed it.", "intro"),
    (3, "Amendment A6 changed it.", "intro"),
    (3, "Slice one built it.", "intro"),
    (3, "The class D2 is named outside its section.", "5"),
    (4, "See scripts/v2/event_views.py for it.", "intro"),
    (4, "The rule sits at line 45 of the codebook.", "intro"),
    (4, "The record `results/s1_event/S1_turn_timing.json` holds it.", "5"),
    (5, "Text with [[PENDING: a number]] in it.", "intro"),
    (5, "Status: draft 4.", "intro"),
    (5, "It holds <!--n:s1.panel.models|pending-->pending<!--/n--> models.", "intro"),
    (6, "Two words.", "abstract"),
    (7, "It guards the perimeter of the agent.", "intro"),
    (7, "A proxy sits in the path.", "intro"),
]


@pytest.mark.parametrize(("rule", "text", "where"), FAULTS)
def test_a_planted_fault_is_reported_with_its_rule_and_line(
    rule: int, text: str, where: str
) -> None:
    if where == "abstract":
        draft, line = BASE.replace(WORDS, text), BASE.split("\n").index(WORDS) + 1
    else:
        draft, line = plant(text, where)
    assert (line, rule) in {(finding.line, finding.rule.number) for finding in lint(draft)}


def test_every_rule_has_a_planted_fault() -> None:
    assert {rule.number for rule in RULES} == {rule for rule, _, _ in FAULTS}


def test_an_abstract_of_two_paragraphs_is_reported_at_its_heading() -> None:
    draft = BASE.replace(WORDS, f"{WORDS}\n\n{WORDS}")
    found = [(finding.line, finding.found) for finding in lint(draft) if finding.rule.number == 6]
    assert found == [(BASE.split("\n").index("## Abstract") + 1, "2 paragraphs, not one")]


def test_the_word_count_of_the_abstract_leaves_out_the_marker_tags() -> None:
    words = " ".join(["word"] * 249)
    draft = BASE.replace(WORDS, f"{words} <!--n:s1.panel.models-->13<!--/n-->")
    assert lint(draft) == []
    assert [f.rule.number for f in lint(BASE.replace(WORDS, f"{words} two"))] == []
    assert [f.rule.number for f in lint(BASE.replace(WORDS, f"{words} two three"))] == [6]


# One case per row of EXEMPT: text that a rule finds when nothing is masked, and the section
# where the row exempts it.
EXEMPT_CASES = {
    "quote marker": (
        '<!--q:2609.32691:15-->"the first well-known D44 docs/x.md"<!--/q-->',
        "intro",
    ),
    "fenced block": ("```\nthe first well-known D44\n```", "intro"),
    "comment of a number marker": ("<!--n:s1v.claude-opus-5-5.sent-->4<!--/n--> sends", "intro"),
    "URL": ("See https://example.org/a-b/notes.md for it.", "intro"),
    "citation bracket": ("A card [web-claude-opus-4-6-system-card] says so.", "intro"),
    "code span": ("The id `claude-opus-4-6` and the word `first`.", "intro"),
    "code span in Appendix A": ("The record `results/s1_event/S1_turn_timing.json`.", "appendix"),
    "D1 to D4 in Section 4.2": ("The classes D1 and D4 are named here.", "4.2"),
    "table delimiter row": ("| a | b |\n|---|:---:|\n| 1 | 2 |", "intro"),
    "title of a reference": (
        "- [2609.32691] Ann Lee (2026). *Tool-Using Agents.* arXiv 2609.32691.",
        "references",
    ),
    "authors of a reference": (
        "- [2612.00254] Sadam Al-Azani (2026). *A Title.* arXiv 2612.00254.",
        "references",
    ),
}


@pytest.mark.parametrize("name", sorted(EXEMPT_CASES))
def test_an_exempt_span_passes_and_a_rule_finds_it_unmasked(name: str) -> None:
    text, where = EXEMPT_CASES[name]
    draft, _ = plant(text, where)
    assert lint(draft) == []
    assert any(list(rule.find(draft)) for rule in RULES if rule.reads_masked)


def test_every_exempt_row_has_a_case() -> None:
    assert {exempt.name for exempt in EXEMPT} == set(EXEMPT_CASES)


def test_the_masking_step_keeps_every_line_and_blanks_only_exempt_spans() -> None:
    text = 'Prose <!--q:2609.32691:15-->"the\nfirst"<!--/q--> and `code` end.\nNext line.'
    out = masked(text, 1)
    assert len(out) == len(text)
    assert [i for i, c in enumerate(out) if c == "\n"] == [
        i for i, c in enumerate(text) if c == "\n"
    ]
    assert out.startswith("Prose ") and out.endswith(" end.\nNext line.")
    assert "first" not in out and "code" not in out and "<!--" not in out
    assert "`code`" in masked(text, 4)


def test_main_names_the_file_line_and_rule_and_exits_1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    draft, line = plant("A well-known case.")
    path = tmp_path / "draft.md"
    path.write_text(draft, encoding="utf-8")
    assert main([str(path)]) == 1
    assert f"{path}:{line}: rule 2 (hyphen or dash in prose): '-'" in capsys.readouterr().out
    path.write_text(BASE, encoding="utf-8")
    assert main([str(path)]) == 0


def test_the_linter_runs_by_file_path_and_exits_by_its_findings(tmp_path: Path) -> None:
    env = {name: value for name, value in os.environ.items() if name != "PYTHONPATH"}
    clean, faulty = tmp_path / "clean.md", tmp_path / "faulty.md"
    clean.write_text(BASE, encoding="utf-8")
    faulty.write_text(plant("A well-known case.")[0], encoding="utf-8")
    runs = [
        subprocess.run(
            [sys.executable, str(SCRIPT), str(path)],
            cwd=tmp_path,
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
        )
        for path in (clean, faulty)
    ]
    assert [run.returncode for run in runs] == [0, 1], runs[0].stderr + runs[1].stderr
    assert "rule 2 (hyphen or dash in prose)" in runs[1].stdout
