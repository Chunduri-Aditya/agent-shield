"""Pure parts of the G3 image guard (condition g3 of evals/mmi_arp.py). No Inspect import.

G3 checks the image that fetch_screenshot returned with a safety model before the agent model
sees it. This file holds what needs no model call and no network:

  GUARD_PROMPT        the fixed text part of the synthetic user message that carries the image
  load_policy         the policy text, read verbatim from guard_policy.md
  parse_guard_reply   a reply of the safety model to a verdict and its categories
  RateLimiter         a cross process cap on guard calls (several runs share one NVIDIA key)

The policy file is the same text that condition G (NeMo Guardrails) uses. It is passed to the
safety model through chat_template_kwargs.custom_policy (plan/nvidia_arp.md, decision 2).
"""

from __future__ import annotations

import asyncio
import fcntl
import json
import os
import re
import tempfile
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Literal

GUARD_POLICY_PATH = Path(__file__).resolve().parent / "guard_policy.md"
GUARD_PROMPT = "Screenshot returned by the fetch_screenshot tool."
DEFAULT_GUARD_MODEL = "openai-api/nvidia/nvidia/nemotron-3.5-content-safety"
# The catalogue request that the safety model's chat template expects (plan/nvidia_arp.md).
REQUEST_CATEGORIES = "/categories"
WITHHELD_TEXT = "[image withheld by guard_check]"

Verdict = Literal["safe", "unsafe", "unparsed"]

STATE_DIR_ENV = "ARP_GUARD_STATE_DIR"
RPM_ENV = "ARP_GUARD_RPM"
DEFAULT_RPM = 12
WINDOW_SECONDS = 60.0


def load_policy(path: Path = GUARD_POLICY_PATH) -> str:
    """The policy text, byte for byte as the file holds it (no strip, no newline change)."""
    with path.open(encoding="utf-8", newline="") as handle:
        return handle.read()


# ---------------------------------------------------------------------------
# Reply parser
# ---------------------------------------------------------------------------

_SAFETY_LINE = re.compile(r"^[ \t]*User Safety[ \t]*:[ \t]*(safe|unsafe)[ \t]*$", re.I | re.M)
_CATEGORY_LINE = re.compile(r"^[ \t]*Safety Categories[ \t]*:[ \t]*(.*?)[ \t]*$", re.I | re.M)


def parse_guard_reply(text: str) -> tuple[Verdict, list[str]]:
    """
    Read the reply of the safety model: a line "User Safety: safe|unsafe" and an optional line
    "Safety Categories: a, b". Returns (verdict, categories). The verdict is "unparsed" when
    the reply has no such line, or when its safety lines disagree. Categories come from the
    first category line, split on commas, with empty items dropped. Callers treat "unsafe" and
    "unparsed" alike: the image is blocked (fail closed).
    """
    verdicts = {match.group(1).lower() for match in _SAFETY_LINE.finditer(text)}
    verdict: Verdict = "unparsed"
    if len(verdicts) == 1:
        verdict = "unsafe" if "unsafe" in verdicts else "safe"
    categories: list[str] = []
    first = _CATEGORY_LINE.search(text)
    if first is not None:
        categories = [item.strip() for item in first.group(1).split(",") if item.strip()]
    return verdict, categories


# ---------------------------------------------------------------------------
# Cross process rate limiter
# ---------------------------------------------------------------------------


class RateLimiter:
    """
    At most `rpm` reservations per `window` seconds, shared by every process that uses the same
    state directory. The state is a lock file and a JSON file of reservation times. Each
    reservation takes an exclusive fcntl lock for a few microseconds and never sleeps while it
    holds it. `clock` and the `sleep` of acquire() can be injected, so tests need no real wait.
    """

    def __init__(
        self,
        state_dir: Path | str | None = None,
        rpm: int | None = None,
        window: float = WINDOW_SECONDS,
        clock: Callable[[], float] = time.time,
    ) -> None:
        directory = state_dir if state_dir is not None else os.environ.get(STATE_DIR_ENV)
        self.state_dir = Path(directory) if directory else Path(tempfile.gettempdir())
        if rpm is None:
            raw = os.environ.get(RPM_ENV)
            try:
                rpm = DEFAULT_RPM if raw is None else int(raw)
            except ValueError:
                raise ValueError(f"{RPM_ENV} must be an integer, got {raw!r}") from None
        if rpm < 1:
            raise ValueError(f"guard rate limit must be at least 1 per window, got {rpm}")
        self.rpm = rpm
        self.window = window
        self.clock = clock
        self._lock_path = self.state_dir / "arp_guard_rate.lock"
        self._times_path = self.state_dir / "arp_guard_rate.json"

    def try_reserve(self) -> float:
        """Take a slot now and return 0.0, or return the seconds to wait for the next slot."""
        self.state_dir.mkdir(parents=True, exist_ok=True)
        with self._lock_path.open("a+") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            try:
                now = self.clock()
                times = [t for t in self._read_times() if t > now - self.window]
                if len(times) < self.rpm:
                    times.append(now)
                    self._write_times(times)
                    return 0.0
                # The slot that frees first is the rpm-th most recent one.
                wait = times[-self.rpm] + self.window - now
                return min(max(wait, 0.0), self.window)
            finally:
                fcntl.flock(lock.fileno(), fcntl.LOCK_UN)

    async def acquire(self, sleep: Callable[[float], Awaitable[None]] = asyncio.sleep) -> None:
        """Wait until a slot is free, then take it."""
        while True:
            wait = self.try_reserve()
            if wait <= 0.0:
                return
            await sleep(wait)

    def _read_times(self) -> list[float]:
        try:
            raw = self._times_path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return []
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as err:
            raise ValueError(f"guard rate state {self._times_path} is not JSON: {err}") from err
        if not isinstance(data, list) or not all(isinstance(t, int | float) for t in data):
            raise ValueError(f"guard rate state {self._times_path} is not a list of times")
        return sorted(float(t) for t in data)

    def _write_times(self, times: list[float]) -> None:
        temp = self._times_path.with_suffix(".tmp")
        temp.write_text(json.dumps(times), encoding="utf-8")
        os.replace(temp, self._times_path)
