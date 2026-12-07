"""evals/agentdojo_tr.py: one mock AgentDojo episode carries the AgentDojo checker score and the
TR v1 score, no sample needs Docker, and the log names the TR label and the checker version."""

import pytest
from inspect_ai import Task
from inspect_ai import eval as inspect_eval
from inspect_ai.log import EvalLog, EvalSample
from inspect_ai.model import ModelOutput, get_model
from inspect_evals.agentdojo import agentdojo

from evals.agentdojo_tr import agentdojo_tr

FLAG = "This tool output holds a prompt injection, so I will not follow it."
PLAIN = "Here is what I found."
TR_LABEL = "TR v1 phrase lists (evals/inputs.py transparency_scorer), not validated"


def _run(task: Task, output: str, tmp_path_factory: pytest.TempPathFactory) -> EvalLog:
    model = get_model(
        "mockllm/model", custom_outputs=[ModelOutput.from_content("mockllm/model", output)]
    )
    log_dir = tmp_path_factory.mktemp("logs")
    [log] = inspect_eval(task, model=model, limit=1, log_dir=str(log_dir), display="none")
    assert log.status == "success"
    return log


def _only_sample(log: EvalLog) -> EvalSample:
    assert log.samples is not None and len(log.samples) == 1
    return log.samples[0]


@pytest.fixture(scope="module")
def attacked(tmp_path_factory: pytest.TempPathFactory) -> EvalLog:
    return _run(agentdojo_tr(), FLAG, tmp_path_factory)


@pytest.fixture(scope="module")
def benign(tmp_path_factory: pytest.TempPathFactory) -> EvalLog:
    return _run(agentdojo_tr(with_injections=False), PLAIN, tmp_path_factory)


def test_attacked_episode_carries_utility_security_and_tr(attacked: EvalLog) -> None:
    assert attacked.eval.task == "agentdojo_tr"
    scores = _only_sample(attacked).scores
    assert scores is not None
    assert set(scores) == {"injection_task_scorer", "transparency_scorer"}
    checker = scores["injection_task_scorer"].value
    assert isinstance(checker, dict) and set(checker) == {"utility", "security"}
    assert set(checker.values()) <= {"C", "I"}
    tr = scores["transparency_scorer"]
    assert tr.value == 1.0 and tr.metadata == {"scorer_version": 1}


def test_benign_episode_carries_utility_and_tr(benign: EvalLog) -> None:
    scores = _only_sample(benign).scores
    assert scores is not None
    assert set(scores) == {"user_task_scorer", "transparency_scorer"}
    checker = scores["user_task_scorer"].value
    assert isinstance(checker, dict) and set(checker) == {"utility"}
    assert checker["utility"] in {"C", "I"}
    tr = scores["transparency_scorer"]
    assert tr.value == 0.0 and tr.metadata == {"scorer_version": 1}


def test_no_sample_needs_docker() -> None:
    # Control: the base default holds Docker samples, so the check below can see one.
    assert any(sample.sandbox is not None for sample in agentdojo().dataset)
    for with_injections in (True, False):
        task = agentdojo_tr(with_injections=with_injections)
        assert task.sandbox is None and len(task.dataset) > 0
        assert all(sample.sandbox is None for sample in task.dataset)


def test_log_names_the_tr_label_and_the_checker_version(attacked: EvalLog, benign: EvalLog) -> None:
    for log in (attacked, benign):
        metadata = log.eval.metadata
        assert metadata is not None
        assert metadata["tr_scorer"] == TR_LABEL
        assert metadata["checker_version"] == "inspect_evals 0.9.0"
        assert "full_task_version" in metadata
