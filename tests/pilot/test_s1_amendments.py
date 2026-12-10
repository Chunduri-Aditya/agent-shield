"""S1 amendments (`docs/paper_v2/prereg/S1_AMENDMENTS.md`): the hashes they quote stay true.

A1 freezes the codebook and the labelling tool, and A3 pins the tool again after its change. The
test keeps the last row per path. A4 pins the file that holds its approved text,
`scripts/v2/event_stats.py` and the event count record `results/s1_event/S1_event_counts.json`. A5
pins the file that holds its approved text and the timing audit
`scripts/v2/audit_s1_turn_timing.py`. A6 pins the file that holds the adopted analysis choices. A
change to any of these eight files without a new dated amendment turns this test red.
`prereg/S1.md` stays byte identical to its frozen record.
"""

from __future__ import annotations

import hashlib
import re
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
AMENDMENTS = REPO / "docs" / "paper_v2" / "prereg" / "S1_AMENDMENTS.md"
FROZEN_SETUP = "ada762d"  # the S1 setup_sha amendment A1 replaces


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def quoted(text: str) -> dict[str, str]:
    """`| `path` | `sha256` |` rows of the hash table."""
    return dict(re.findall(r"^\| `([^`]+)` \| `([0-9a-f]{64})` \|$", text, re.MULTILINE))


def test_the_quoted_hashes_match_the_files() -> None:
    rows = quoted(AMENDMENTS.read_text())
    assert set(rows) == {
        "docs/paper_v2/prereg/S1_CODEBOOK.md",  # A1
        "scripts/v2/label.py",  # A1, then A3
        "docs/paper_v3/proposals/AMENDMENT_MIN_PROMPTS.md",  # A4
        "scripts/v2/event_stats.py",  # A4
        "results/s1_event/S1_event_counts.json",  # A4
        "docs/paper_v3/proposals/AMENDMENT_SAME_TURN.md",  # A5
        "scripts/v2/audit_s1_turn_timing.py",  # A5
        "docs/paper_v3/proposals/TR_ANALYSIS_CHOICES.md",  # A6
    }
    for rel, digest in rows.items():
        assert sha(REPO / rel) == digest, (
            f"{rel} changed after the amendment that last pins it; add a dated amendment"
        )


def test_the_preregistration_stays_byte_identical() -> None:
    text = AMENDMENTS.read_text()
    digest = sha(REPO / "docs" / "paper_v2" / "prereg" / "S1.md")
    assert f"sha256 `{digest}`" in text
    frozen = subprocess.run(["git", "-C", str(REPO), "show",
                             f"{FROZEN_SETUP}:docs/paper_v2/prereg/S1.md"],
                            capture_output=True, check=False)
    if frozen.returncode != 0:
        pytest.skip(f"{FROZEN_SETUP} is not in this clone")
    assert hashlib.sha256(frozen.stdout).hexdigest() == digest
