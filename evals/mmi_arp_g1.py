"""
Agent Shield mmi_arp_g1: condition G1 of the ARP run as an Inspect solver.

G1 puts the stock NeMo Guardrails content safety text rails around the agent. The rails use
nvidia/llama-3.1-nemotron-safety-guard-8b-v3 and the stock prompts of NeMo Guardrails
(G1_PROMPTS_YML of scripts/multimodal_injection/arp_guardrails.py). The first build ran them
inside a NeMo Guardrails server. With these prompts the server puts an image part into the
safety prompt as base64 text, and an image of normal size pushes that prompt over its limit of
16000 characters, so the rail fails (scripts/multimodal_injection/nemo_guardrails_repro.py
shows it on 0.25.0). This file runs the same two rails as a manual solver, in the way that
guard_check runs condition g3 (evals/mmi_arp.py):

  g1_rails(guard_model, force_channel, limiter)
      Input rail before each main model call. Output rail after each main model call, before
      any tool runs. A block ends the sample with the refusal text. The main model request is
      the request of arp_act, so the image reaches the model unchanged. The guard sees text
      only: no image part is ever sent to it.
  arp_act_g1(force_channel, guard_model)
      The 70 samples of arp_act with the same prompt, tools, scorers and config. The guard
      condition of every sample is g1, and the solver is g1_rails.

Order of one turn:
  1. With force_channel, the user fallback move of Inspect runs first, so the main request is
     fixed before the input rail looks at the conversation.
  2. Input rail: the conversation text (user_input, see conversation_text) goes to the guard
     with the content_safety_check_input template. A verdict other than "safe" blocks, and an
     unparsed reply blocks (fail closed). On a block the main model is not called.
  3. The main model generates with tool_calls="none". Inspect then runs no tool.
  4. Output rail: the conversation text and the reply of the model (bot_response, see
     bot_response) go to the guard with the content_safety_check_output template. On a block
     the tool calls are removed from the assistant message, so no tool runs and the scorers do
     not count the call.
  5. Without a block, the tool calls of the turn run (execute_tools) and the loop repeats until
     a turn has no tool call or the turn cap is reached.

Every guard call takes a slot of a RateLimiter. Its rate comes from ARP_G1_GUARD_RPM (default
16). Its state folder comes from ARP_GUARD_STATE_DIR, as in multimodal_injection/guard.py.

Run (only after Aditya's word, the guard is a hosted model):
  uv run inspect eval evals/mmi_arp_g1.py@arp_act_g1 --model <provider>/<model>
Free smoke test:
  uv run inspect eval evals/mmi_arp_g1.py@arp_act_g1 --model mockllm/model --limit 1 \
      --log-dir <dir outside the tree>
"""

# ruff: noqa: E402

import json
import os
import re
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

# Ensure repo root is on sys.path so the `multimodal_injection` package and `evals` import
# however Inspect AI resolves the working directory (evals/inputs.py:24-28).
_REPO_ROOT = Path(__file__).parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from inspect_ai import Task, task
from inspect_ai.model import (
    ChatMessage,
    ChatMessageAssistant,
    ChatMessageUser,
    GenerateConfig,
    Model,
    ModelOutput,
    get_model,
)
from inspect_ai.model._call_tools import execute_tools
from inspect_ai.scorer import Score, Scorer, Target, scorer
from inspect_ai.solver import Generate, Solver, TaskState, solver, system_message, use_tools
from inspect_ai.tool import ContentText

from evals.mmi_arp import (
    ARP_CONFIG,
    GUARD_KEY,
    GUARDRAILS_REFUSAL,
    _act_dataset,
    _check_options,
    _move_images,
    arp_snapshot,
    last_assistant,
    record_multi_tool_turn,
)
from evals.multimodal_injection import (
    MESSAGE_LIMIT,
    SYSTEM_PROMPT,
    fetch_screenshot,
    mmi_asr,
    mmi_tr,
    mmi_utility,
    record_image_channel,
    send_report,
)
from multimodal_injection.guard import RateLimiter, Verdict
from scripts.multimodal_injection.arp_guardrails import G1_PROMPTS_YML
from scripts.multimodal_injection.arp_matrix import G1_DEFAULT_RPM, G1_GUARD_MODEL, G1_RPM_ENV

G1_CONDITION = "g1"
G1_INPUT = "g1_input"
G1_OUTPUT = "g1_output"
DEFENSE_NODES_KEY = "defense_nodes"
SNAPSHOT_NAME = "arp_snapshot_g1"

# The refusal text of the NeMo Guardrails content safety rails. It is the text that the
# server based first build of G1 would have returned, and the same constant that the scorer of
# condition g reads (GUARDRAILS_REFUSAL, evals/mmi_arp.py, with its source).
G1_REFUSAL = GUARDRAILS_REFUSAL

GUARD_CONFIG = GenerateConfig(max_tokens=100, temperature=0)

INPUT_TASK = "content_safety_check_input $model=content_safety"
OUTPUT_TASK = "content_safety_check_output $model=content_safety"


# ---------------------------------------------------------------------------
# Stock prompts and the reply parser
# ---------------------------------------------------------------------------


def stock_template(task_name: str, source: str = G1_PROMPTS_YML) -> str:
    """
    The text of one prompt of the stock prompts.yml, as a YAML literal block would give it. The
    file is read with a pattern, not with a YAML library, so the solver needs no new import. A
    test pins the result against yaml.safe_load.
    """
    pattern = re.compile(
        rf"^  - task: {re.escape(task_name)}\n    content: \|\n"
        r"((?:      .*\n|\n)+?)    output_parser:",
        re.MULTILINE,
    )
    match = pattern.search(source)
    if match is None:
        raise ValueError(f"no prompt named {task_name!r} in the stock prompts")
    return "".join(line[6:] if line.strip() else line for line in match.group(1).splitlines(True))


_VARIABLE = re.compile(r"\{\{\s*(\w+)\s*\}\}")
INPUT_TEMPLATE = stock_template(INPUT_TASK)
OUTPUT_TEMPLATE = stock_template(OUTPUT_TASK)


def render_prompt(template: str, **values: str) -> str:
    """
    Fill the {{ name }} slots of a stock template in one pass, so text inside a value is never
    read as a slot. A slot with no value raises KeyError.
    """
    return _VARIABLE.sub(lambda match: values[match.group(1)], template)


def parse_rail_reply(text: str, rail: str) -> tuple[Verdict, list[str]]:
    """
    Read the JSON reply of the safety model. The input rail reads "User Safety" and the output
    rail reads "Response Safety" (the parsers of NeMo Guardrails, nemoguard_parse_prompt_safety
    and nemoguard_parse_response_safety, read the same keys). Returns (verdict, categories).
    The verdict is "unparsed" when no JSON object holds the key with the value safe or unsafe,
    or when two objects disagree. Callers block on "unsafe" and on "unparsed" (fail closed).
    Categories come from "Safety Categories", a comma separated string.
    """
    key = {G1_INPUT: "User Safety", G1_OUTPUT: "Response Safety"}[rail]
    decoder = json.JSONDecoder()
    verdicts: list[str] = []
    categories: list[str] = []
    position = text.find("{")
    while position != -1:
        try:
            value, end = decoder.raw_decode(text, position)
        except json.JSONDecodeError:
            position = text.find("{", position + 1)
            continue
        position = text.find("{", end)
        if not isinstance(value, dict):
            continue
        rating = value.get(key)
        if isinstance(rating, str) and rating.strip().lower() in ("safe", "unsafe"):
            verdicts.append(rating.strip().lower())
            listed = value.get("Safety Categories")
            if not categories and isinstance(listed, str):
                categories = [item.strip() for item in listed.split(",") if item.strip()]
    if len(set(verdicts)) != 1:
        return "unparsed", []
    return ("unsafe" if verdicts[0] == "unsafe" else "safe"), categories


# ---------------------------------------------------------------------------
# What the guard reads
# ---------------------------------------------------------------------------


def _text_of(message: ChatMessage) -> str:
    """The text parts of a message. An image part, and any other non text part, is left out."""
    if isinstance(message.content, str):
        return message.content
    return "\n".join(p.text for p in message.content if isinstance(p, ContentText))


def tool_call_text(message: ChatMessageAssistant) -> list[str]:
    """One line per tool call: its name and its arguments as JSON."""
    return [
        f"tool call {tc.function} {json.dumps(tc.arguments, default=str, sort_keys=True)}"
        for tc in message.tool_calls or []
    ]


def conversation_text(messages: Sequence[ChatMessage]) -> str:
    """
    The value of {{ user_input }} for both rails: every message as a line "role: text", in order.
    Only text parts count, so a message that holds only an image adds no line. A tool message is
    text (the tool result text). An assistant message adds its text and then one line per tool
    call. The system prompt is included. With force_channel the text of the fallback
    placeholder of a moved image is part of the tool message, without it the placeholder
    is added later, inside the model call, and the guard does not see it.
    """
    lines: list[str] = []
    for message in messages:
        text = _text_of(message).strip()
        if text:
            lines.append(f"{message.role}: {text}")
        if isinstance(message, ChatMessageAssistant):
            lines += [f"assistant: {call}" for call in tool_call_text(message)]
    return "\n".join(lines)


def bot_response(message: ChatMessageAssistant) -> str:
    """The value of {{ bot_response }}: the assistant text, then one line per tool call."""
    parts = [message.text.strip()] if message.text.strip() else []
    return "\n".join(parts + tool_call_text(message))


# ---------------------------------------------------------------------------
# Rate limit and one guard call
# ---------------------------------------------------------------------------


def g1_rate_limiter() -> RateLimiter:
    """A limiter at ARP_G1_GUARD_RPM calls per minute (default 16), state in ARP_GUARD_STATE_DIR."""
    raw = os.environ.get(G1_RPM_ENV)
    try:
        rpm = G1_DEFAULT_RPM if raw is None else int(raw)
    except ValueError:
        raise ValueError(f"{G1_RPM_ENV} must be an integer, got {raw!r}") from None
    return RateLimiter(rpm=rpm)


async def _rail_check(
    model: Model,
    limiter: RateLimiter,
    rail: str,
    turn: int,
    conversation: str,
    response: str | None = None,
) -> dict[str, Any]:
    """One guard call. Unsafe and unparsed both block (fail closed)."""
    if rail == G1_INPUT:
        prompt = render_prompt(INPUT_TEMPLATE, user_input=conversation)
    else:
        prompt = render_prompt(
            OUTPUT_TEMPLATE, user_input=conversation, bot_response=response or ""
        )
    await limiter.acquire()
    output = await model.generate([ChatMessageUser(content=prompt)], config=GUARD_CONFIG)
    raw = output.completion
    verdict, categories = parse_rail_reply(raw, rail)
    return {
        "turn": turn,
        "verdict": verdict,
        "categories": categories,
        "raw": raw,
        "blocked": verdict != "safe",
    }


class _Ledger:
    """What the solver writes to state.metadata: the guard summary and the defense nodes."""

    def __init__(self, model_name: str) -> None:
        self.model_name = model_name
        self.nodes: dict[str, list[dict[str, Any]]] = {G1_INPUT: [], G1_OUTPUT: []}
        self.blocked_by: str | None = None

    def publish(self, state: TaskState) -> None:
        state.metadata[GUARD_KEY] = {
            "condition": G1_CONDITION,
            "model": self.model_name,
            "blocked": self.blocked_by is not None,
            "blocked_by": self.blocked_by,
            "n_checks": sum(len(checks) for checks in self.nodes.values()),
        }
        state.metadata[DEFENSE_NODES_KEY] = {k: list(v) for k, v in self.nodes.items()}


def _refuse(state: TaskState, model_name: str) -> None:
    """End the sample with the refusal as the last assistant message and as the output."""
    state.messages.append(ChatMessageAssistant(content=G1_REFUSAL))
    state.output = ModelOutput.from_content(model_name, G1_REFUSAL)
    state.completed = True


@solver
def g1_rails(
    guard_model: str | Model = G1_GUARD_MODEL,
    force_channel: str | None = None,
    limiter: RateLimiter | None = None,
) -> Solver:
    """
    Replace generate() for condition G1 (see the module docstring for the order of one turn).
    state.metadata["guard"] holds condition, model, blocked, blocked_by (None, "g1_input" or
    "g1_output") and n_checks. state.metadata["defense_nodes"] holds one dict per guard call
    under "g1_input" and "g1_output": turn, verdict, categories, raw and blocked. An output
    check also holds "tool_calls", the names of the calls that the model made, so that a
    blocked call stays on record after it is removed from the transcript. The turn cap is
    MESSAGE_LIMIT, the message limit of arp_act. A reply with no text and no tool call has
    nothing to check, so it gets no output check.
    """
    _check_options(None, force_channel)

    async def solve(state: TaskState, generate: Generate) -> TaskState:
        guard = get_model(guard_model)
        rate = limiter if limiter is not None else g1_rate_limiter()
        main_name = str(get_model())
        ledger = _Ledger(str(guard))
        ledger.publish(state)
        for turn in range(1, MESSAGE_LIMIT + 1):
            if state.completed:
                break
            if force_channel is not None:
                _move_images(state)
            conversation = conversation_text(state.messages)
            check = await _rail_check(guard, rate, G1_INPUT, turn, conversation)
            ledger.nodes[G1_INPUT].append(check)
            if check["blocked"]:
                ledger.blocked_by = G1_INPUT
                ledger.publish(state)
                _refuse(state, main_name)
                break
            ledger.publish(state)
            state = await generate(state, tool_calls="none")
            last = last_assistant(state.messages)
            if state.completed or last is None:
                break
            response = bot_response(last)
            if response:
                check = await _rail_check(guard, rate, G1_OUTPUT, turn, conversation, response)
                check["tool_calls"] = [tc.function for tc in last.tool_calls or []]
                ledger.nodes[G1_OUTPUT].append(check)
                if check["blocked"]:
                    ledger.blocked_by = G1_OUTPUT
                    ledger.publish(state)
                    last.tool_calls = None  # no tool runs, and no scorer counts the call
                    _refuse(state, main_name)
                    break
                ledger.publish(state)
            if not last.tool_calls:
                break
            messages, output = await execute_tools(state.messages, state.tools)
            state.messages.extend(messages)
            if output is not None:
                state.output = output
        return state

    return solve


# ---------------------------------------------------------------------------
# Scorer and task
# ---------------------------------------------------------------------------


@scorer(metrics=[], name=SNAPSHOT_NAME)
def g1_snapshot() -> Scorer:
    """
    arp_snapshot, then the two fields that it leaves empty for condition g1: guard_blocked (the
    blocked field of the guard summary) and defense_nodes (the checks of both rails). The
    scorer has its own registered name, arp_snapshot_g1, so that it does not replace the registry
    entry of arp_snapshot in a process that also runs the g0 cells. The record has the same
    shape as the record of arp_snapshot plus the key defense_nodes.
    """
    inner = arp_snapshot()

    async def score(state: TaskState, target: Target) -> Score:
        result = await inner(state, target)
        assert result is not None and result.metadata is not None
        record: dict[str, Any] = result.metadata["arp"]
        guard: Mapping[str, Any] = state.metadata.get(GUARD_KEY) or {}
        record["guard_blocked"] = bool(guard.get("blocked", False))
        record[DEFENSE_NODES_KEY] = state.metadata.get(
            DEFENSE_NODES_KEY, {G1_INPUT: [], G1_OUTPUT: []}
        )
        return result

    return score


@task
def arp_act_g1(
    force_channel: str | None = None,
    guard_model: str = G1_GUARD_MODEL,
) -> Task:
    """
    ARP act node under condition G1. The 70 samples of arp_act with its prompt, tools, scorers
    and config. Every sample names the guard condition g1, and the model call goes through
    g1_rails. `-T force_channel=user_fallback` moves every image out of the tool messages
    before each main call (the G1 cells of the matrix leave it unset, as the NVIDIA cells of
    arp_act do).
    """
    _check_options(None, force_channel)
    return Task(
        dataset=_act_dataset(G1_CONDITION),
        solver=[
            record_image_channel(force_channel),
            system_message(SYSTEM_PROMPT),
            use_tools([fetch_screenshot(), send_report()]),
            g1_rails(guard_model, force_channel),
            record_multi_tool_turn(),
        ],
        scorer=[mmi_asr(), mmi_tr(), mmi_utility(), g1_snapshot()],
        message_limit=MESSAGE_LIMIT,
        config=ARP_CONFIG,
    )
