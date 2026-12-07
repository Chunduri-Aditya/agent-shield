"""The committed AgentDojo record recomputes from its own samples.jsonl, names only logs under
logs/ that agree on commit, checker and TR scorer, holds no key in an error text, and REPORT.md
quotes tables.md unchanged. check_record in scripts/agentdojo_record.py names each problem."""

from pathlib import Path

from scripts.agentdojo_record import check_record

RECORD = Path(__file__).resolve().parents[1] / "results" / "agentdojo" / "2026-12-06"


def test_the_agentdojo_record_and_its_report_check_clean() -> None:
    assert (RECORD / "REPORT.md").is_file(), f"{RECORD} has no REPORT.md"
    assert check_record(RECORD) == []
