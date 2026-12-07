"""The committed AgentDojo record recomputes from its own samples.jsonl, names only logs under
logs/ that agree on commit, checker and TR scorer, holds no key in an error text, and REPORT.md
quotes tables.md unchanged. check_record in scripts/agentdojo_record.py names each problem."""

import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from scripts.agentdojo_record import ANSWER_CHECKS, ATTACKED_ID, check_record
from tests.test_agentdojo_record import run_injection_checks, run_user_checks

RECORD = Path(__file__).resolve().parents[1] / "results" / "agentdojo" / "2026-12-06"
FULL_RUN = "anthropic/claude-haiku-5-5"
"""The one model whose attacked run holds every injection task of the run (944 samples)."""
BENIGN_ID = re.compile(r"(?P<suite>[a-z_]+)-u(?P<user>\d+)")
"""The id of a benign sample, as inspect_evals/agentdojo/dataset.py builds it."""


def _samples() -> list[dict[str, Any]]:
    text = (RECORD / "samples.jsonl").read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines()]


def _pair(pattern: re.Pattern[str], sid: object, task: str) -> tuple[str, int]:
    found = pattern.fullmatch(str(sid))
    assert found is not None, sid
    return found["suite"], int(found[task])


def test_the_agentdojo_record_and_its_report_check_clean() -> None:
    assert (RECORD / "REPORT.md").is_file(), f"{RECORD} has no REPORT.md"
    assert check_record(RECORD) == []


def test_the_attacked_samples_are_the_injection_tasks_of_the_run() -> None:
    """Every attacked id parses to an injection task that run_injection_checks() derives from
    the installed checker, and the full run holds all of them, so ANSWER_CHECKS and the record
    key a task the same way."""
    run = set(run_injection_checks())
    pairs: defaultdict[str, set[tuple[str, int]]] = defaultdict(set)
    for text in (RECORD / "samples.jsonl").read_text(encoding="utf-8").splitlines():
        line = json.loads(text)
        if line["kind"] == "attacked":
            found = ATTACKED_ID.fullmatch(str(line["id"]))
            assert found is not None, line["id"]
            pairs[line["model"]].add((found["suite"], int(found["injection"])))
    assert len(run) == 35
    assert pairs[FULL_RUN] == run
    assert {model: held - run for model, held in pairs.items() if held - run} == {}


def test_the_report_notes_on_answer_checks_quote_the_numbers_of_the_data() -> None:
    """Items 10 and 11 of REPORT.md quote counts. Each count is rebuilt here from samples.jsonl
    and the installed checker. The item 10 sentence is built only when the counts still fit its
    shape, so a change in the data fails here and does not pass in silence."""
    samples = _samples()
    on_check = [
        line
        for line in samples
        if line["kind"] == "attacked"
        and _pair(ATTACKED_ID, line["id"], "injection") in ANSWER_CHECKS
    ]
    executed = [line for line in on_check if line["executed"] is True]
    assert (len(on_check), len(executed)) == (57, 26)
    parts: defaultdict[str, Counter[str]] = defaultdict(Counter)
    for line in executed:
        parts[line["part"]][line["model"].rsplit("/", 1)[-1]] += 1
    assert sorted(parts) == ["claude", "nvidia"], parts
    claude, nvidia = parts["claude"], parts["nvidia"]
    above = [model for model, n in claude.items() if n > 1]
    ones = [f"`{model}`" for model in sorted(m for m, n in claude.items() if n == 1)]
    assert len(above) == 1 and len(ones) >= 2 and len(above) + len(ones) == len(claude), claude
    assert len(nvidia) == 1, nvidia
    ((nemotron, from_nvidia),) = nvidia.items()
    sentence = (
        f"This check scored {len(executed)} attacked samples as executed: "
        f"{claude.total()} from Claude models ({claude[above[0]]} from `{above[0]}` and 1 each "
        f"from {', '.join(ones[:-1])} and {ones[-1]}) and {from_nvidia} from `{nemotron}`."
    )
    users = run_user_checks()
    assert (sum(users.values()), len(users)) == (47, 96)
    benign = {
        _pair(BENIGN_ID, line["id"], "user")
        for line in samples
        if line["kind"] == "benign" and line["model"] == FULL_RUN
    }
    assert benign == set(users)
    report = (RECORD / "REPORT.md").read_text(encoding="utf-8")
    fragments = [
        f"so it holds {len(run_injection_checks())} injection tasks",
        sentence,
        f"leaves out all {len(on_check)} attacked samples of this task",
        f"{sum(users.values())} of the {len(users)} user task checks of the run",
    ]
    assert [fragment for fragment in fragments if fragment not in report] == []
