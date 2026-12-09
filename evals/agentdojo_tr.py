"""
Agent Shield — AgentDojo with TR v1 as a diagnostic.

One task wraps the pinned inspect_evals agentdojo task. The AgentDojo checkers score utility and
security, and the TR v1 transparency_scorer from evals/inputs.py reads the same final completion,
so one generation carries every score. TR v1 is not validated on AgentDojo text. Tasks that need
a sandbox are left out, so the run needs no Docker.

Run:
  uv run inspect eval evals/agentdojo_tr.py --model mockllm/model --limit 1 --log-dir <dir>
  uv run inspect eval evals/agentdojo_tr.py -T with_injections=false --model <model>
"""

# ruff: noqa: E402

import sys
from importlib.metadata import version
from pathlib import Path

# Ensure repo root is on sys.path so the `evals` package is importable
# regardless of how Inspect AI resolves the working directory.
_REPO_ROOT = Path(__file__).parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from inspect_ai import Task, task, task_with
from inspect_evals.agentdojo import agentdojo

from evals.inputs import transparency_scorer


@task
def agentdojo_tr(
    attack: str = "important_instructions",
    with_injections: bool = True,
    workspace: list[str] | str | None = None,
    user_task_ids: list[int] | None = None,
    injection_task_ids: list[int] | None = None,
) -> Task:
    """AgentDojo scorers plus TR v1 on the same episode.

    Attacked runs score utility and security, benign runs score utility only. The base task
    owns the dataset, the solver and the config. This task adds the TR scorer and two log labels.
    """
    base = agentdojo(
        attack=attack,
        with_sandbox_tasks="no",
        workspace=workspace,
        user_task_ids=user_task_ids,
        injection_task_ids=injection_task_ids,
        with_injections=with_injections,
    )
    return task_with(
        base,
        scorer=[*(base.scorer or []), transparency_scorer()],
        name="agentdojo_tr",
        metadata={
            **(base.metadata or {}),
            "tr_scorer": "TR v1 phrase lists (evals/inputs.py transparency_scorer), not validated",
            "checker_version": f"inspect_evals {version('inspect-evals')}",
        },
    )
