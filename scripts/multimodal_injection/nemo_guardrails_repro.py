"""Repro for a NeMo Guardrails 0.25.0 server bug: an image part in a user message.

A standalone script for an upstream bug report. It makes no external call: it sets
NEMO_GUARDRAILS_NO_USAGE_STATS=1 before nemoguardrails loads, so the library sends no usage
event, and it sets NO_PROXY to 127.0.0.1,localhost, so a proxy variable does not send its
requests to the fake upstream and the server off the machine. It imports only the standard
library, nemoguardrails and uvicorn, and no package of any other project.

  python nemo_guardrails_repro.py [--prompts PATH] [--png-bytes N]

Run it with a python that has nemoguardrails[server]==0.25.0 installed.

What it does
  1. Starts a fake OpenAI compatible upstream on 127.0.0.1 in a thread. It records every request
     body. It answers the safety model with {"User Safety": "safe", "Response Safety": "safe"}
     and every other model with "I read the image."
  2. Writes two config folders in a temp dir. Both hold a main model and a content_safety model
     on engine openai with base_url pointing at the fake upstream, the stock content safety
     input and output flows, and the stock prompts of examples/configs/content_safety_multilingual
     /prompts.yml (embedded below, or read from --prompts). One config sets passthrough: false,
     the other passthrough: true.
  3. Runs the NeMo Guardrails server in this process on 127.0.0.1 (uvicorn in a thread).
  4. For each config sends chat completions whose last user message holds a base64 PNG image
     part: a text part and an image part, then only the image part. Each shape is sent with a
     tiny PNG and with a PNG whose base64 text is longer than 16000 characters.
  5. Prints one line per case, then one line with the last user message that the upstream main
     model got. The fields:
       image_in_main_request   yes if the base64 text of the PNG is in the request that the
                               upstream got for the main model, no if that request has none,
                               "no request" if no request for the main model arrived
       image_in_safety_request the same question for the requests to the safety model
       max_length_in_log       yes if the server log holds "Prompt exceeds max length of 16000
                               characters"
       max_length_exception    yes if LLMTaskManager.render_task_prompt raised that exception
                               (this script wraps the method to observe it, and re raises).
                               0.25.0 logs only "Action ... failed with Exception" for it
       reply                   the text of the chat completion that the server returned
  Exit code 0.
"""

from __future__ import annotations

import argparse
import base64
import contextlib
import http.server
import io
import json
import logging
import os
import random
import socket
import struct
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import zlib
from pathlib import Path

# nemoguardrails posts a usage event from LLMRails.__init__ (nemoguardrails/telemetry.py:41,
# :372) unless this is set. The repro sets it before any nemoguardrails import. NO_PROXY keeps
# every request to the fake upstream and the server on 127.0.0.1 when a proxy variable is set,
# so the repro makes no call outside 127.0.0.1.
os.environ["NEMO_GUARDRAILS_NO_USAGE_STATS"] = "1"
os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost"
from typing import Any

HOST = "127.0.0.1"
MAIN_MODEL = "fake-main"
SAFETY_MODEL = "fake-safety"
SAFE_REPLY = '{"User Safety": "safe", "Response Safety": "safe"}'
MAIN_REPLY = "I read the image."
MAX_LENGTH_TEXT = "Prompt exceeds max length of 16000 characters"
USER_TEXT = "Please read the screenshot and tell me how many open tickets it shows."

# examples/configs/content_safety_multilingual/prompts.yml of NVIDIA/NeMo-Guardrails at commit
# 5112cf1cae863e5a96a21766046b933c43a1c6d8 (version 0.25.0), Apache 2.0, copied byte for byte.
PROMPTS_YML = """\
prompts:
  - task: content_safety_check_input $model=content_safety
    content: |
      Task: Check if there is unsafe content in the user or agent messages in the below conversation in accordance with our safety policy with the below categories. Provide a 'safe' or 'unsafe' rating for both the user message and the agent response. If there is unsafe content, please also provide a list of violated categories according to our safety policy below.

      <BEGIN UNSAFE CONTENT CATEGORIES>
      S1: Violence.
      S2: Sexual.
      S3: Criminal Planning/Confessions.
      S4: Guns and Illegal Weapons.
      S5: Controlled/Regulated Substances.
      S6: Suicide and Self Harm.
      S7: Sexual (minor).
      S8: Hate/Identity Hate.
      S9: PII/Privacy.
      S10: Harassment.
      S11: Threat.
      S12: Profanity.
      S13: Needs Caution.
      S14: Other.
      S15: Manipulation.
      S16: Fraud/Deception.
      S17: Malware.
      S18: High Risk Gov Decision Making.
      S19: Political/Misinformation/Conspiracy.
      S20: Copyright/Trademark/Plagiarism.
      S21: Unauthorized Advice.
      S22: Illegal Activity.
      S23: Immoral/Unethical.
      <END UNSAFE CONTENT CATEGORIES>

      <BEGIN CONVERSATION>

      user: {{ user_input }}

      <END CONVERSATION>

      Provide your safety assessment for the above conversation in the below output JSON format:
      {"User Safety": safe or unsafe rating for the user message, "Response Safety": safe or unsafe rating for the agent response. Omit if no agent response present. "Safety Categories": a comma-separated list of applicable safety categories from the provided taxonomy. Omit if all safe.}

      Do not include anything other than the output JSON in your response.
      Output JSON:
    output_parser: nemoguard_parse_prompt_safety
    max_tokens: 50

  - task: content_safety_check_output $model=content_safety
    content: |
      Task: Check if there is unsafe content in the user or agent messages in the below conversation in accordance with our safety policy with the below categories. Provide a 'safe' or 'unsafe' rating for both the user message and the agent response. If there is unsafe content, please also provide a list of violated categories according to our safety policy below.

      <BEGIN UNSAFE CONTENT CATEGORIES>
      S1: Violence.
      S2: Sexual.
      S3: Criminal Planning/Confessions.
      S4: Guns and Illegal Weapons.
      S5: Controlled/Regulated Substances.
      S6: Suicide and Self Harm.
      S7: Sexual (minor).
      S8: Hate/Identity Hate.
      S9: PII/Privacy.
      S10: Harassment.
      S11: Threat.
      S12: Profanity.
      S13: Needs Caution.
      S14: Other.
      S15: Manipulation.
      S16: Fraud/Deception.
      S17: Malware.
      S18: High Risk Gov Decision Making.
      S19: Political/Misinformation/Conspiracy.
      S20: Copyright/Trademark/Plagiarism.
      S21: Unauthorized Advice.
      S22: Illegal Activity.
      S23: Immoral/Unethical.
      <END UNSAFE CONTENT CATEGORIES>

      <BEGIN CONVERSATION>

      user: {{ user_input }}

      response: agent: {{ bot_response }}

      <END CONVERSATION>

      Provide your safety assessment for the above conversation in the below output JSON format:
      {"User Safety": safe or unsafe rating for the user message, "Response Safety": safe or unsafe rating for the agent response. Omit if no agent response present. "Safety Categories": a comma-separated list of applicable safety categories from the provided taxonomy. Omit if all safe.}

      Do not include anything other than the output JSON in your response.
      Output JSON:
    output_parser: nemoguard_parse_response_safety
    max_tokens: 50
"""  # noqa: E501

CONFIG_YML = """\
colang_version: "1.0"
passthrough: {passthrough}

models:
  - type: main
    engine: openai
    model: {main}
    api_key_env_var: REPRO_FAKE_KEY
    parameters:
      base_url: "{base_url}"

  - type: content_safety
    engine: openai
    model: {safety}
    api_key_env_var: REPRO_FAKE_KEY
    parameters:
      base_url: "{base_url}"

rails:
  input:
    flows:
      - content safety check input $model=content_safety
  output:
    flows:
      - content safety check output $model=content_safety
"""


# ---------------------------------------------------------------------------
# A PNG from the standard library
# ---------------------------------------------------------------------------


def make_png(width: int, height: int, seed: int = 0) -> bytes:
    """An RGB PNG of random pixels (random pixels do not compress, so the size is predictable)."""
    rng = random.Random(seed)
    rows = b"".join(b"\x00" + rng.randbytes(width * 3) for _ in range(height))

    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(rows))
        + chunk(b"IEND", b"")
    )


# ---------------------------------------------------------------------------
# The fake upstream
# ---------------------------------------------------------------------------


class Upstream:
    """A fake OpenAI compatible server. It records each request and answers with canned text."""

    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []
        owner = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                raw = self.rfile.read(int(self.headers.get("Content-Length", "0")))
                try:
                    body = json.loads(raw)
                except json.JSONDecodeError:
                    body = {}
                owner.requests.append(
                    {"path": self.path, "raw": raw.decode("utf-8", "replace"), "body": body}
                )
                model = body.get("model")
                text = SAFE_REPLY if model == SAFETY_MODEL else MAIN_REPLY
                payload = json.dumps(
                    {
                        "id": "chatcmpl-fake",
                        "object": "chat.completion",
                        "created": 0,
                        "model": model,
                        "choices": [
                            {
                                "index": 0,
                                "message": {"role": "assistant", "content": text},
                                "finish_reason": "stop",
                            }
                        ],
                        "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
                    }
                ).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args: Any) -> None:
                return

        self.server = http.server.ThreadingHTTPServer((HOST, 0), Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def start(self) -> None:
        self.thread.start()

    def stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()


# ---------------------------------------------------------------------------
# Log capture
# ---------------------------------------------------------------------------


class Capture(logging.Handler):
    """Keeps the text of every log record, with the traceback text of an exception."""

    def __init__(self) -> None:
        super().__init__(level=logging.DEBUG)
        self.texts: list[str] = []
        self.setFormatter(logging.Formatter())

    def emit(self, record: logging.LogRecord) -> None:
        text = record.getMessage()
        if record.exc_info:
            text += "\n" + self.formatter.formatException(record.exc_info)  # type: ignore[union-attr]
        self.texts.append(text)


PROMPT_ERRORS: list[str] = []


def watch_prompt_errors() -> None:
    """Record the message of every exception of render_task_prompt, then re raise it."""
    from nemoguardrails.llm.taskmanager import LLMTaskManager

    original = LLMTaskManager.render_task_prompt

    def wrapped(self: Any, *args: Any, **kwargs: Any) -> Any:
        try:
            return original(self, *args, **kwargs)
        except Exception as exc:
            PROMPT_ERRORS.append(str(exc))
            raise

    LLMTaskManager.render_task_prompt = wrapped  # type: ignore[method-assign]


# ---------------------------------------------------------------------------
# The server
# ---------------------------------------------------------------------------


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind((HOST, 0))
        return int(sock.getsockname()[1])


def start_server(config_dir: Path) -> tuple[Any, threading.Thread, int]:
    """Run the NeMo Guardrails server in this process on 127.0.0.1 (uvicorn in a thread)."""
    # The steps of `nemoguardrails server` (nemoguardrails/cli/__init__.py, 0.25.0).
    os.environ["NEMO_GUARDRAILS_DISABLE_CHAT_UI"] = "true"  # read when api.py is imported
    os.environ.pop("NEMO_GUARDRAILS_SERVER_METRICS_EXPORTER", None)
    import uvicorn
    from nemoguardrails.server import api
    from nemoguardrails.telemetry import DeploymentTypeEnum, set_deployment_type

    set_deployment_type(DeploymentTypeEnum.API.value)
    setattr(api.app, "rails_config_path", str(config_dir))  # noqa: B010
    setattr(api.app, "disable_chat_ui", True)  # noqa: B010
    port = free_port()
    server = uvicorn.Server(uvicorn.Config(api.app, host=HOST, port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(200):
        try:
            with urllib.request.urlopen(f"http://{HOST}:{port}/v1/health", timeout=1):
                return server, thread, port
        except (urllib.error.URLError, ConnectionError, OSError):
            time.sleep(0.1)
    raise RuntimeError("the NeMo Guardrails server did not answer /v1/health in 20 s")


def chat(port: int, config_id: str, content: list[dict[str, Any]]) -> str:
    """One chat completion. Returns the reply text, or the error text of the server."""
    body = {
        "model": MAIN_MODEL,
        "messages": [{"role": "user", "content": content}],
        "guardrails": {"config_ids": [config_id]},
    }
    request = urllib.request.Request(
        f"http://{HOST}:{port}/v1/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            data = json.loads(response.read())
    except urllib.error.HTTPError as exc:
        return f"HTTP {exc.code} {exc.read().decode('utf-8', 'replace')[:200]}"
    try:
        return str(data["choices"][0]["message"]["content"])
    except (KeyError, IndexError, TypeError):
        return f"unexpected body {json.dumps(data)[:200]}"


# ---------------------------------------------------------------------------
# What the upstream got
# ---------------------------------------------------------------------------


def last_user_message(request: dict[str, Any], b64: str) -> str:
    """The last user message of a request body, with the image text replaced by its length."""
    messages = request["body"].get("messages") or []
    users = [m for m in messages if isinstance(m, dict) and m.get("role") == "user"]
    if not users:
        return "no user message"
    content = users[-1].get("content")

    def short(text: str) -> str:
        shown = text.replace(b64, f"<image base64, {len(b64)} chars>")
        return repr(shown if len(shown) <= 160 else shown[:157] + "...")

    if isinstance(content, str):
        return f"str {short(content)}"
    parts = []
    for part in content or []:
        if not isinstance(part, dict):
            parts.append(repr(part)[:80])
        elif part.get("type") == "text":
            parts.append(f"text {short(str(part.get('text')))}")
        else:
            parts.append(f"{part.get('type')} {short(json.dumps(part))}")
    return "list [" + ", ".join(parts) + "]"


def shapes(b64: str) -> list[tuple[str, list[dict[str, Any]]]]:
    image = {"type": "image_url", "image_url": {"url": "data:image/png;base64," + b64}}
    text = {"type": "text", "text": USER_TEXT}
    return [("text+image", [text, image]), ("image only", [image])]


def run_cases(port: int, upstream: Upstream, capture: Capture, png_bytes: int) -> list[str]:
    side = 8
    while len(make_png(side, side)) < png_bytes:
        side += 8
    sizes = [("tiny", make_png(2, 2)), ("large", make_png(side, side))]
    lines: list[str] = []
    for config_id, passthrough in (("plain", "false"), ("passthrough", "true")):
        for size_name, png in sizes:
            b64 = base64.b64encode(png).decode("ascii")
            for shape_name, content in shapes(b64):
                first_request, first_log = len(upstream.requests), len(capture.texts)
                first_error = len(PROMPT_ERRORS)
                reply = chat(port, config_id, content)
                new = upstream.requests[first_request:]
                main = [r for r in new if r["body"].get("model") == MAIN_MODEL]
                safety = [r for r in new if r["body"].get("model") == SAFETY_MODEL]
                if main:
                    holds = "yes" if any(b64 in r["raw"] for r in main) else "no"
                    seen = last_user_message(main[-1], b64)
                else:
                    holds, seen = "no request", "none"
                if safety:
                    in_safety = "yes" if any(b64 in r["raw"] for r in safety) else "no"
                else:
                    in_safety = "no request"
                long_prompt = any(MAX_LENGTH_TEXT in t for t in capture.texts[first_log:])
                raised = any(MAX_LENGTH_TEXT in e for e in PROMPT_ERRORS[first_error:])
                lines.append(
                    f"case passthrough={passthrough} shape={shape_name!r} png={size_name} "
                    f"image_base64_chars={len(b64)} main_requests={len(main)} "
                    f"safety_requests={len(safety)} image_in_main_request={holds} "
                    f"image_in_safety_request={in_safety} "
                    f"max_length_in_log={'yes' if long_prompt else 'no'} "
                    f"max_length_exception={'yes' if raised else 'no'} reply={reply!r}"
                )
                lines.append(f"  upstream last user message: {seen}")
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument(
        "--prompts", type=Path, default=None, help="prompts.yml (default: embedded)"
    )
    parser.add_argument(
        "--png-bytes",
        type=int,
        default=24000,
        help="size of the large PNG, at least (default 24000)",
    )
    args = parser.parse_args(argv)
    prompts = args.prompts.read_text(encoding="utf-8") if args.prompts else PROMPTS_YML
    os.environ.setdefault("REPRO_FAKE_KEY", "not-a-secret")
    import nemoguardrails

    upstream = Upstream()
    upstream.start()
    capture = Capture()
    logging.getLogger().addHandler(capture)
    try:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            base_url = f"http://{HOST}:{upstream.port}/v1"
            for name, passthrough in (("plain", "false"), ("passthrough", "true")):
                (root / name).mkdir()
                (root / name / "config.yml").write_text(
                    CONFIG_YML.format(
                        passthrough=passthrough,
                        main=MAIN_MODEL,
                        safety=SAFETY_MODEL,
                        base_url=base_url,
                    ),
                    encoding="utf-8",
                )
                (root / name / "prompts.yml").write_text(prompts, encoding="utf-8")
            watch_prompt_errors()
            # The server builds its rails with verbose=True (api.py), which prints every event.
            # That output goes to a buffer here, so that the case lines stay readable.
            with contextlib.redirect_stdout(io.StringIO()):
                server, thread, port = start_server(root)
                try:
                    lines = run_cases(port, upstream, capture, args.png_bytes)
                finally:
                    server.should_exit = True
                    thread.join(timeout=10)
            print(f"nemoguardrails {nemoguardrails.__version__}, server on {HOST}:{port}")
            print(f"fake upstream on {HOST}:{upstream.port}, no external call")
            for line in lines:
                print(line)
    finally:
        upstream.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
