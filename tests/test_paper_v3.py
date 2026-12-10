"""The committed v3 paper draft passes its wording lint, its numbers check and its quote check."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from scripts.multimodal_injection import paper_numbers
from scripts.v2 import paper_v3_lint, paper_v3_numbers
from scripts.v2.check_quotes import MARKER, REPO_PREFIX, check_quote, main

REPO = Path(__file__).resolve().parent.parent
DRAFT = REPO / "docs" / "paper_v3" / "PAPER_V3.md"
LIBRARY = Path(os.environ.get("AGENT_SHIELD_LITERATURE", REPO / "docs" / "research" / "literature"))


def test_the_draft_passes_the_wording_lint() -> None:
    assert [
        finding.render(DRAFT.name) for finding in paper_v3_lint.lint(DRAFT.read_text("utf-8"))
    ] == []


def test_the_numbers_file_is_current_and_every_marker_of_the_draft_matches_it() -> None:
    assert paper_v3_numbers.check(paper_v3_numbers.NUMBERS, paper_v3_numbers.Sources()) == 0
    values = paper_numbers.load_values(paper_v3_numbers.NUMBERS)
    assert paper_numbers.check([DRAFT], values) == 0


def test_every_repo_quote_of_the_draft_is_found_at_its_line(tmp_path: Path) -> None:
    quotes = [m for m in MARKER.finditer(DRAFT.read_text("utf-8")) if m[1].startswith(REPO_PREFIX)]
    misses = [
        (m[1], m[2], why)
        for m in quotes
        if (why := check_quote(m[1], int(m[2]), m[3], tmp_path, REPO)) is not None
    ]
    assert quotes and misses == []


@pytest.mark.skipif(not LIBRARY.is_dir(), reason="the literature library is not in this checkout")
def test_every_quote_and_cited_id_of_the_draft_checks_against_the_library() -> None:
    assert main([str(DRAFT), "--lib", str(LIBRARY), "--repo", str(REPO), "--quiet"]) == 0
