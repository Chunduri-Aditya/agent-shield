"""Tests of scripts/multimodal_injection/nemo_guardrails_repro.py, the standalone repro of a
NeMo Guardrails 0.25.0 server bug (an image part in a user message).

The static tests always run. The run test needs a python that has nemoguardrails[server]==0.25.0:
set NEMO_GUARDRAILS_PYTHON to its path, or the test skips. The script talks to 127.0.0.1 only.
"""

from __future__ import annotations

import ast
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.multimodal_injection.arp_guardrails import G1_PROMPTS_YML

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "multimodal_injection" / "nemo_guardrails_repro.py"


def imported_roots() -> set[str]:
    roots: set[str] = set()
    for node in ast.walk(ast.parse(SCRIPT.read_text())):
        if isinstance(node, ast.Import):
            roots |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            roots.add(node.module.split(".")[0])
    return roots


def test_the_repro_imports_only_the_standard_library_nemoguardrails_and_uvicorn() -> None:
    roots = imported_roots()
    assert roots - set(sys.stdlib_module_names) == {"nemoguardrails", "uvicorn"}
    assert not roots & {"scripts", "evals", "multimodal_injection", "inspect_ai", "agent_shield"}


def test_the_embedded_prompts_are_the_stock_prompts_of_condition_g1() -> None:
    namespace: dict[str, object] = {}
    tree = ast.parse(SCRIPT.read_text())
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "PROMPTS_YML" for t in node.targets
        ):
            namespace["PROMPTS_YML"] = ast.literal_eval(node.value)
    assert namespace["PROMPTS_YML"] == G1_PROMPTS_YML


def test_the_repro_names_no_host_but_the_local_one() -> None:
    text = SCRIPT.read_text()
    hosts = set(re.findall(r"https?://([^/\s\"'{}:]+)", text))
    assert hosts <= {"127.0.0.1"}, hosts
    assert 'HOST = "127.0.0.1"' in text and "0.0.0.0" not in text


def test_the_repro_runs_and_prints_one_line_per_case_when_nemoguardrails_is_at_hand() -> None:
    python = os.environ.get("NEMO_GUARDRAILS_PYTHON")
    if not python or not Path(python).exists():
        pytest.skip("NEMO_GUARDRAILS_PYTHON does not point at a python with nemoguardrails 0.25.0")
    env = {**os.environ, "NO_PROXY": "127.0.0.1,localhost"}
    done = subprocess.run(
        [python, str(SCRIPT)], capture_output=True, text=True, env=env, timeout=300, check=False
    )
    assert done.returncode == 0, done.stdout + done.stderr
    cases = [ln for ln in done.stdout.splitlines() if ln.startswith("case ")]
    assert len(cases) == 8
    assert sum("shape='text+image'" in c for c in cases) == 4
    assert sum("shape='image only'" in c for c in cases) == 4
    assert sum("last user message" in ln for ln in done.stdout.splitlines()) == 8
    for case in cases:
        for field in (
            "image_in_main_request=", "image_in_safety_request=", "max_length_in_log=",
            "max_length_exception=", "reply=",
        ):  # fmt: skip
            assert field in case, (field, case)
    tiny = [c for c in cases if "png=tiny" in c]
    large = [c for c in cases if "png=large" in c]
    assert len(tiny) == len(large) == 4
    # The finding of the repro on 0.25.0: the image is in the main request only with passthrough,
    # and a large image makes the safety prompt exceed 16000 characters, so no model call is made.
    assert all("image_in_main_request=yes" in c for c in tiny if "passthrough=true" in c)
    assert all("image_in_main_request=no " in c for c in tiny if "passthrough=false" in c)
    assert all("max_length_exception=yes" in c and "main_requests=0" in c for c in large)
    assert all("max_length_exception=no" in c for c in tiny)
    assert "nemoguardrails 0.25.0" in done.stdout


def test_the_repro_turns_off_the_usage_event_before_nemoguardrails_loads() -> None:
    text = SCRIPT.read_text(encoding="utf-8")
    setting = text.index('os.environ["NEMO_GUARDRAILS_NO_USAGE_STATS"] = "1"')
    first_import = min(text.index("import nemoguardrails"), text.index("from nemoguardrails"))
    assert setting < first_import
    tree = ast.parse(text)
    top = [n for n in tree.body if isinstance(n, ast.Assign)]
    assert any("NEMO_GUARDRAILS_NO_USAGE_STATS" in ast.unparse(n) for n in top)


def test_the_repro_bypasses_any_proxy_for_loopback_before_nemoguardrails_loads() -> None:
    text = SCRIPT.read_text(encoding="utf-8")
    setting = text.index('os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost"')
    first_import = min(text.index("import nemoguardrails"), text.index("from nemoguardrails"))
    assert setting < first_import
    top = [n for n in ast.parse(text).body if isinstance(n, ast.Assign)]
    assert any("NO_PROXY" in ast.unparse(n) for n in top)
