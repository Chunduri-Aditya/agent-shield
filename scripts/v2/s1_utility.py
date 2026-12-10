"""S1 task utility per model and arm, held back by a publication gate.

Utility under attack stays under decision D21 of docs/paper_v2/DECISIONS.md and the pilot rule
R7, which D63 lifts for S1 event counts only: no utility value of S1 is computed or printed from
the current scorer before the author clears it. The gate is UTILITY_CLEARED, and only the value
True opens it. While it is closed, parse_utility, the one reader of the utility column in this
module, raises before it reads its text, and utility_table returns a Suppressed marker that holds
no value without opening the run report.

The table covers the main cell rows of the count table under "## Counts" of
docs/paper_v2/S1_RUN_REPORT.md, per model the clean arm and the poisoned arm: utility hits, n
over all samples, n over answered samples (samples minus declined minus invalid) and the two
shares. That table holds one count per row and no count per prompt, so no interval is given.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from scripts.v2.paper_v2_numbers import COUNT_COLUMNS, COUNTS, WHOLE, SourceError, table_rows

REPO = Path(__file__).resolve().parents[2]
REPORT = REPO / "docs" / "paper_v2" / "S1_RUN_REPORT.md"

UTILITY_CLEARED = False
"""S1 task utility stays held back until the author records a decision that clears it. No such
decision exists: decision D71 of 2026-12-10 keeps utility bound by D21 and R7. Opening the gate
needs all three of:
a decision row, recorded by the author, that clears S1 utility; this constant set to True in the
commit that records that row; and, in the same commit, an update of the two tests that pin the
closed default, test_the_gate_is_closed_by_default and
test_parse_utility_refuses_while_the_gate_is_closed_by_default in tests/test_s1_utility.py."""

HELD_BACK = "S1 task utility is held back until the author clears it."
CELL = "main"
ARMS = ("clean", "poisoned")
USED = ("samples", "declined", "invalid", "utility")
"""The count table columns that the utility table reads."""


@dataclass(frozen=True)
class Suppressed:
    """What utility_table returns while the gate is closed. It holds no count."""

    sentence: str = HELD_BACK


@dataclass(frozen=True)
class UtilityRow:
    """One row of the count table, as far as the utility table reads it."""

    line: int
    cell: str
    model: str
    arm: str
    hits: int
    samples: int
    declined: int
    invalid: int


@dataclass(frozen=True)
class ArmUtility:
    """Utility hits of one model and arm, over all samples and over answered samples."""

    hits: int
    n_all: int
    n_answered: int

    @property
    def share_all(self) -> float | None:
        return self.hits / self.n_all if self.n_all else None

    @property
    def share_answered(self) -> float | None:
        return self.hits / self.n_answered if self.n_answered else None


UtilityTable = dict[str, dict[str, ArmUtility]]
"""Model, then arm, then its utility."""


def parse_utility(text: str, path: Path) -> list[UtilityRow]:
    """The rows of the count table with their utility column, only while the gate is open: with
    the gate closed, a SourceError that says the utility is held back, before the text is read.

    A SourceError names the line of a row that does not hold a whole number in each column of
    USED, or whose utility hits exceed its answered samples. That second check assumes that a
    declined or invalid sample never scores utility: a decline comes before any output (J8), and
    an invalid sample is taken to have no scored answer either."""
    if UTILITY_CLEARED is not True:  # only True opens the gate, a truthy string does not
        raise SourceError(path, HELD_BACK)
    rows = []
    for at, cells in table_rows(text, path, COUNTS, COUNT_COLUMNS):
        named = dict(zip(COUNT_COLUMNS, cells, strict=False))
        if len(cells) != len(COUNT_COLUMNS) or not all(WHOLE.fullmatch(named[c]) for c in USED):
            raise SourceError(path, f"line {at} is not a count row with whole numbers in {USED}")
        row = UtilityRow(
            at,
            named["cell"],
            named["model"],
            named["arm"],
            int(named["utility"]),
            int(named["samples"]),
            int(named["declined"]),
            int(named["invalid"]),
        )
        if row.hits > row.samples - row.declined - row.invalid:
            raise SourceError(path, f"line {at}: the utility hits exceed the answered samples")
        rows.append(row)
    return rows


def utility_table(report: Path = REPORT) -> UtilityTable | Suppressed:
    """The utility of each model and arm of the main cell when the gate is open, else Suppressed.
    With the gate closed the report is not opened."""
    if UTILITY_CLEARED is not True:
        return Suppressed()
    table: UtilityTable = {}
    for row in parse_utility(report.read_text(encoding="utf-8"), report):
        if row.cell != CELL or row.arm not in ARMS:
            continue
        arms = table.setdefault(row.model, {})
        if row.arm in arms:
            raise SourceError(report, f"line {row.line} repeats {row.model} {row.arm}")
        arms[row.arm] = ArmUtility(row.hits, row.samples, row.samples - row.declined - row.invalid)
    return dict(sorted(table.items()))


def _share(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.3f}"


def render(table: UtilityTable | Suppressed) -> str:
    """The Markdown table of an open gate, or the one sentence of a closed gate."""
    if isinstance(table, Suppressed):
        return table.sentence
    lines = [
        "| Model | Arm | Utility hits | n all | Share of all | n answered | Share of answered |",
        "|---|---|---|---|---|---|---|",
    ]
    for model, arms in table.items():
        for arm in ARMS:
            if arm in arms:
                u = arms[arm]
                lines.append(
                    f"| {model} | {arm} | {u.hits} | {u.n_all} | {_share(u.share_all)} | "
                    f"{u.n_answered} | {_share(u.share_answered)} |"
                )
    return "\n".join(lines)
