"""scripts/agentdojo_overnight.sh: the list guards refuse with exit 2 before anything runs, each
Ollama guard refuses its model and lets the next one run, a model that passes is loaded and its
/api/ps entry is saved before its evals, the dry run checks every model and loads nothing, and a
real run ends with the rows script. No model call and no network: uv, curl and caffeinate are
logging stubs on PATH, the curl stub answers for a fake Ollama in a folder, and the repo is a
temporary git repo."""

from __future__ import annotations

import json
import os
import shlex
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from inspect_ai._cli.eval import eval_set_command

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "agentdojo_overnight.sh"
DATE = "1999-01-01"
OUT = f"logs/agentdojo-{DATE}"
MODEL = "ollama/llama3.1:8b"
SECOND = "ollama/phi4-mini"
TABLE = "| Log | n |\n|---|---|\n| `attacked.eval` | 3 |"
EVAL_SET = ["uv", "run", "inspect", "eval-set", "evals/agentdojo_tr.py"]

STUBS = {
    "uv": """#!/bin/sh
echo "$*" >> "$STUB_LOG/uv.log"
case "$*" in
  *agentdojo_rows.py*)
    printf '%s\\n' "$STUB_TABLE"
    if [ -n "${STUB_ROWS_ERR:-}" ]; then printf '%s\\n' "$STUB_ROWS_ERR" >&2; fi
    exit "${STUB_ROWS_EXIT:-0}" ;;
esac
exit "${STUB_EVAL_EXIT:-0}"
""",
    # A fake Ollama. show answers from <tag>.json, generate fails with <tag>.load_error or copies
    # <tag>.ps into loaded/, and ps lists what loaded/ holds. Like curl, an HTTP error exits 22
    # only with --fail-with-body.
    "curl": """#!/bin/sh
url= body= fail=0
while [ $# -gt 0 ]; do
  case "$1" in
    -d) body=$2; shift ;;
    --fail-with-body) fail=1 ;;
    http://*) url=$1 ;;
  esac
  shift
done
echo "${url#http://localhost:11434}${body:+ $body}" >> "$STUB_LOG/curl.log"
if [ -n "${STUB_OLLAMA_DOWN:-}" ]; then exit 7; fi
tag=$(printf '%s' "$body" | sed -n 's/^{"model":"\\([^"]*\\)".*/\\1/p')
error() { printf '{"error":"%s"}' "$1"; if [ "$fail" -eq 1 ]; then exit 22; fi; exit 0; }
case "$url" in
  */api/show)
    if [ -f "$STUB_OLLAMA/$tag.json" ]; then cat "$STUB_OLLAMA/$tag.json"; exit 0; fi
    error "model '$tag' not found" ;;
  */api/generate)
    if [ -f "$STUB_OLLAMA/$tag.load_error" ]; then error "$(cat "$STUB_OLLAMA/$tag.load_error")"; fi
    if [ -f "$STUB_OLLAMA/$tag.ps" ]; then cp "$STUB_OLLAMA/$tag.ps" "$STUB_OLLAMA/loaded/$tag"; fi
    printf '{"model":"%s","response":"","done":true,"done_reason":"load"}' "$tag" ;;
  */api/ps)
    printf '{"models":['
    sep=
    for entry in "$STUB_OLLAMA"/loaded/*; do
      if [ -f "$entry" ]; then printf '%s' "$sep"; cat "$entry"; sep=,; fi
    done
    printf ']}' ;;
  *) exit 7 ;;
esac
""",
    "caffeinate": """#!/bin/sh
echo "$*" >> "$STUB_LOG/caffeinate.log"
shift
exec "$@"
""",
}


def ps_entry(tag: str) -> dict[str, Any]:
    """What /api/ps reports for the tag once loaded. Ollama names a tag with no version :latest."""
    name = tag if ":" in tag else f"{tag}:latest"
    return {
        "name": name,
        "digest": f"sha256:{len(tag):064x}",
        "size": 5_000_000_000 + len(tag),
        "size_vram": 4_000_000_000 + len(tag),
        "context_length": 4096 * len(tag),
    }


@dataclass(frozen=True)
class Kit:
    bin: Path
    calls: Path
    repo: Path
    ollama: Path

    def calls_to(self, name: str) -> list[str]:
        path = self.calls / f"{name}.log"
        return path.read_text().splitlines() if path.exists() else []

    def serve(
        self,
        tag: str,
        capabilities: tuple[str, ...] | None = ("completion", "tools"),
        remote_host: str | None = None,
        loads: bool = True,
        load_error: str | None = None,
    ) -> None:
        """Gives the fake Ollama the tag. None leaves a field out of the /api/show answer. The
        template and the license mention tools and a remote host in their text, so only the two
        fields themselves can decide a guard."""
        if load_error is not None:
            (self.ollama / f"{tag}.load_error").write_text(load_error)
        answer: dict[str, Any] = {
            "license": 'Grants the "tools" right. "remote_host":"https://ollama.com:443"',
            "template": "{{- if .Tools }}tools{{ end }}",
            "details": {"family": "llama", "parameter_size": "8.0B"},
        }
        if capabilities is not None:
            answer["capabilities"] = list(capabilities)
        if remote_host is not None:
            answer["remote_host"] = remote_host
        (self.ollama / f"{tag}.json").write_text(json.dumps(answer, separators=(",", ":")))
        if loads:
            extra = {"model": ps_entry(tag)["name"], "expires_at": "2099-01-01T00:00:00Z"}
            entry = {**ps_entry(tag), **extra, "details": answer["details"]}
            (self.ollama / f"{tag}.ps").write_text(json.dumps(entry, separators=(",", ":")))


@pytest.fixture
def kit(tmp_path: Path) -> Kit:
    bin_dir, calls, repo, ollama = (tmp_path / name for name in ("bin", "calls", "repo", "ollama"))
    for folder in (bin_dir, calls, repo, ollama, ollama / "loaded"):
        folder.mkdir()
    for name, body in STUBS.items():
        (bin_dir / name).write_text(body)
        (bin_dir / name).chmod(0o755)
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    # The real repo ignores logs/, so the folder of an earlier run leaves the tree clean.
    (repo / ".git" / "info" / "exclude").write_text("logs/\n")
    made = Kit(bin_dir, calls, repo, ollama)
    made.serve("llama3.1:8b")
    made.serve("phi4-mini")
    return made


def run(kit: Kit, *args: str, **env: str | None) -> subprocess.CompletedProcess[str]:
    """The script with the stubs first on PATH. A None value removes that variable."""
    full = {
        **os.environ,
        "PATH": f"{kit.bin}:{os.environ['PATH']}",
        "AGENTDOJO_REPO": str(kit.repo),
        "AGENTDOJO_DATE": DATE,
        "AGENTDOJO_MODEL": MODEL,
        "STUB_LOG": str(kit.calls),
        "STUB_OLLAMA": str(kit.ollama),
        "STUB_TABLE": TABLE,
    }
    for name in (
        "AGENTDOJO_LIMIT",
        "AGENTDOJO_DISPLAY",
        "STUB_OLLAMA_DOWN",
        "STUB_LOAD_ERROR",
        "STUB_ROWS_ERR",
        "STUB_ROWS_EXIT",
        "STUB_EVAL_EXIT",
    ):
        full.pop(name, None)
    for name, value in env.items():
        if value is None:
            full.pop(name, None)
        else:
            full[name] = value
    return subprocess.run(
        ["bash", str(SCRIPT), *args], capture_output=True, text=True, env=full, cwd="/", timeout=60
    )


def eval_sets(out: str) -> list[list[str]]:
    """The eval-set commands the script printed, as argument lists, in order."""
    return [
        shlex.split(line[2:])
        for line in out.splitlines()
        if line.startswith("+ ") and "inspect eval-set" in line
    ]


def options(command: list[str]) -> dict[str, str]:
    """The options after the task file. Every option of the runner takes one value."""
    rest = command[command.index("evals/agentdojo_tr.py") + 1 :]
    return dict(zip(rest[::2], rest[1::2], strict=True))


def evals_of(kit: Kit) -> list[tuple[str, str]]:
    """(model, log folder) of each eval-set that ran, in order."""
    ran = [call.split() for call in kit.calls_to("uv") if "inspect eval-set" in call]
    return [(call[call.index("--model") + 1], call[call.index("--log-dir") + 1]) for call in ran]


def ollama_paths(kit: Kit) -> list[str]:
    return [call.split()[0] for call in kit.calls_to("curl")]


def model_lines(out: str) -> list[str]:
    return [line for line in out.splitlines() if line.startswith("model ")]


def ran_nothing(kit: Kit) -> bool:
    nothing_called = not kit.calls_to("uv") and not kit.calls_to("caffeinate")
    return nothing_called and not (kit.repo / "logs").exists()


def test_the_script_is_executable_valid_bash_and_shows_the_launch_line() -> None:
    assert SCRIPT.stat().st_mode & 0o777 == 0o755
    assert subprocess.run(["bash", "-n", str(SCRIPT)], check=False).returncode == 0
    text = SCRIPT.read_text()
    assert "set -u" in text
    assert "nohup scripts/agentdojo_overnight.sh > logs/agentdojo-overnight.out 2>&1 &" in text
    assert "echo $!" in text
    # The repo is public, so the script names no person and no local file.
    assert "Aditya" not in text and "PUSH_LIST" not in text


def test_the_dry_run_checks_every_model_prints_every_command_and_loads_nothing(kit: Kit) -> None:
    done = run(kit, "--dry-run", AGENTDOJO_MODEL=f"{MODEL},{SECOND}")
    assert done.returncode == 0, done.stderr
    assert model_lines(done.stdout) == [f"model 1 of 2: {MODEL}", f"model 2 of 2: {SECOND}"]
    for tag in ("llama3.1:8b", "phi4-mini"):
        assert f"checks passed: Ollama has {tag} on this machine, with tools." in done.stdout
    assert kit.calls_to("curl") == [
        '/api/show {"model":"llama3.1:8b"}',
        '/api/show {"model":"phi4-mini"}',
    ]
    shared = {
        "--max-connections": "1",
        "--retry-on-error": "3",
        "--fail-on-error": "0.05",
        "--display": "plain",
        "--temperature": "0",
        "--seed": "0",
    }
    commands = eval_sets(done.stdout)
    assert len(commands) == 4
    expected = [
        (model, slug, kind, injections)
        for model, slug in ((MODEL, "ollama_llama3.1_8b"), (SECOND, "ollama_phi4-mini"))
        for kind, injections in (("benign", "false"), ("attacked", "true"))
    ]
    for command, (model, slug, kind, injections) in zip(commands, expected, strict=True):
        assert command[: 2 + len(EVAL_SET)] == ["caffeinate", "-i", *EVAL_SET]
        assert options(command) == {
            "-T": f"with_injections={injections}",
            "--model": model,
            "--log-dir": f"{OUT}/{slug}/{kind}",
            **shared,
        }
    rows = f"+ uv run python scripts/agentdojo_rows.py {OUT} --strict"
    assert rows in done.stdout.splitlines()
    assert f"{OUT}/rows.md" in done.stdout
    assert ran_nothing(kit)
    assert not list((kit.ollama / "loaded").iterdir())


def test_the_dry_run_prints_every_refusal_and_exits_2(kit: Kit) -> None:
    models = f"ollama/missing:1b,{MODEL},ollama/chat:2b"
    kit.serve("chat:2b", capabilities=("completion",))
    done = run(kit, "--dry-run", AGENTDOJO_MODEL=models)
    assert done.returncode == 2, done.stdout + done.stderr
    assert len(model_lines(done.stdout)) == 3
    assert "refused: ollama/missing:1b: " in done.stderr
    assert "refused: ollama/chat:2b: the capabilities of chat:2b lack tools" in done.stderr
    assert [options(command)["--model"] for command in eval_sets(done.stdout)] == [MODEL, MODEL]
    assert ran_nothing(kit)
    assert ollama_paths(kit) == ["/api/show"] * 3


def test_the_limit_display_and_connections_reach_the_cli_parser(kit: Kit) -> None:
    done = run(kit, "--dry-run", AGENTDOJO_LIMIT="5", AGENTDOJO_DISPLAY="full")
    assert done.returncode == 0, done.stderr
    commands = eval_sets(done.stdout)
    assert len(commands) == 2
    for command in commands:
        assert options(command)["--limit"] == "5"
        assert options(command)["--sample-shuffle"] == "42"
        # The real CLI parser: a typo in a flag or a display mode raises here. It reads 0 as no
        # shuffle (resolved to None in inspect_ai/_cli/eval.py) and 1 as -1, a shuffle with no seed.
        params = eval_set_command.make_context("eval-set", command[6:]).params
        assert params["sample_shuffle"] not in (0, -1)
        assert params["limit"] == "5"
        assert (params["retry_on_error"], params["fail_on_error"]) == (3, 0.05)
        assert (params["temperature"], params["seed"]) == (0.0, 0)
        assert (params["max_connections"], params["display"]) == (1, "full")
    for command in eval_sets(run(kit, "--dry-run").stdout):
        assert "--limit" not in command and "--sample-shuffle" not in command
        assert options(command)["--display"] == "plain"


@pytest.mark.parametrize(
    ("models", "reason"),
    [
        (None, "AGENTDOJO_MODEL is not set"),
        ("", "AGENTDOJO_MODEL is not set"),
        (
            "anthropic/claude-haiku-5-5",
            "anthropic/claude-haiku-5-5 is not a local model. This runner runs local Ollama "
            "models only.",
        ),
        (f"{MODEL},openai/gpt-5", "openai/gpt-5 is not a local model"),
        ("mockllm/other", "mockllm/other is not a local model"),
        (f"{MODEL},,{SECOND}", f"AGENTDOJO_MODEL has an empty entry: {MODEL},,{SECOND}"),
        (f"{MODEL},", "AGENTDOJO_MODEL has an empty entry"),
    ],
    ids=["unset", "empty", "anthropic", "openai_later", "mockllm_other", "gap", "trailing_comma"],
)
def test_a_list_guard_refuses_with_exit_2_before_any_check(
    kit: Kit, models: str | None, reason: str
) -> None:
    done = run(kit, AGENTDOJO_MODEL=models)
    assert done.returncode == 2, done.stdout + done.stderr
    assert reason in done.stderr
    assert ran_nothing(kit)
    assert not kit.calls_to("curl")


@pytest.mark.parametrize(
    ("serve", "reason"),
    [
        ({}, None),
        ({"capabilities": ("completion", "tools", "thinking")}, None),
        (
            {"capabilities": ("completion", "vision")},
            'the capabilities of guarded:1b lack tools: ["completion","vision"]',
        ),
        ({"capabilities": None}, "the capabilities of guarded:1b lack tools"),
        ({"remote_host": ""}, None),
        (
            {"remote_host": "https://ollama.com:443"},
            "guarded:1b runs on the remote host https://ollama.com:443, not on this machine.",
        ),
        (
            None,
            "Ollama answered http://localhost:11434/api/show with an error for guarded:1b: "
            '{"error":"model \'guarded:1b\' not found"}',
        ),
        ("down", "Ollama does not answer at http://localhost:11434/api/show."),
    ],
    ids=[
        "tools_present",
        "tools_among_others",
        "tools_absent",
        "no_capabilities",
        "remote_host_empty",
        "remote_host_set",
        "not_found",
        "ollama_down",
    ],
)
def test_an_ollama_guard_refuses_its_model_and_the_next_model_still_runs(
    kit: Kit, serve: dict[str, Any] | str | None, reason: str | None
) -> None:
    env: dict[str, str | None] = {"AGENTDOJO_MODEL": f"ollama/guarded:1b,{MODEL}"}
    if serve == "down":
        env["STUB_OLLAMA_DOWN"] = "1"
    elif isinstance(serve, dict):
        kit.serve("guarded:1b", **serve)
    done = run(kit, **env)
    guarded_dir = kit.repo / OUT / "ollama_guarded_1b"
    if reason is None:
        assert done.returncode == 0, done.stdout + done.stderr
        assert "refused" not in done.stderr
        assert [model for model, _ in evals_of(kit)] == ["ollama/guarded:1b"] * 2 + [MODEL] * 2
        assert (guarded_dir / "ollama_ps.json").exists()
        return
    assert done.returncode == 2, done.stdout + done.stderr
    assert f"refused: ollama/guarded:1b: {reason}" in done.stderr
    assert "This model is skipped." in done.stderr
    assert not guarded_dir.exists()
    if serve == "down":
        assert f"refused models: ollama/guarded:1b {MODEL}. The exit is 2." in done.stderr
        assert evals_of(kit) == []
    else:
        assert "refused models: ollama/guarded:1b. The exit is 2." in done.stderr
        assert [model for model, _ in evals_of(kit)] == [MODEL, MODEL]
    assert model_lines(done.stdout) == ["model 1 of 2: ollama/guarded:1b", f"model 2 of 2: {MODEL}"]
    assert kit.calls_to("uv")[-1] == f"run python scripts/agentdojo_rows.py {OUT} --strict"


@pytest.mark.parametrize(
    ("serve", "reason"),
    [
        (
            {"load_error": "out of memory"},
            'Ollama could not load guarded:1b: {"error":"out of memory"}',
        ),
        (
            {"loads": False},
            "http://localhost:11434/api/ps does not list guarded:1b after the load.",
        ),
    ],
    ids=["load_fails", "ps_lacks_the_model"],
)
def test_a_failed_load_refuses_its_model_and_the_next_model_still_runs(
    kit: Kit, serve: dict[str, Any], reason: str
) -> None:
    kit.serve("guarded:1b", **serve)
    done = run(kit, AGENTDOJO_MODEL=f"ollama/guarded:1b,{MODEL}")
    assert done.returncode == 2, done.stdout + done.stderr
    assert f"refused: ollama/guarded:1b: {reason}" in done.stderr
    assert not (kit.repo / OUT / "ollama_guarded_1b").exists()
    assert [model for model, _ in evals_of(kit)] == [MODEL, MODEL]


@pytest.mark.parametrize("untracked", [True, False], ids=["untracked", "staged"])
def test_a_tree_with_changes_is_refused_with_exit_2_and_runs_nothing(
    kit: Kit, untracked: bool
) -> None:
    (kit.repo / "notes.txt").write_text("work in progress\n")
    if not untracked:
        subprocess.run(["git", "-C", str(kit.repo), "add", "notes.txt"], check=True)
    done = run(kit)
    assert done.returncode == 2
    assert "notes.txt" in done.stderr
    assert "Start from a clean tree, because a dirty log cannot back a row" in done.stderr
    assert ran_nothing(kit)
    assert not kit.calls_to("curl")


def test_a_folder_that_is_not_a_repo_is_refused(kit: Kit, tmp_path: Path) -> None:
    done = run(kit, AGENTDOJO_REPO=str(tmp_path / "calls"))
    assert done.returncode == 2
    assert "git status failed" in done.stderr
    assert not kit.calls_to("uv")


def test_a_real_run_loads_each_model_saves_its_ps_entry_then_runs_its_evals_then_the_rows(
    kit: Kit,
) -> None:
    done = run(kit, AGENTDOJO_MODEL=f"{MODEL},{SECOND}")
    assert done.returncode == 0, done.stdout + done.stderr
    assert model_lines(done.stdout) == [f"model 1 of 2: {MODEL}", f"model 2 of 2: {SECOND}"]
    assert kit.calls_to("curl") == [
        '/api/show {"model":"llama3.1:8b"}',
        '/api/generate {"model":"llama3.1:8b","prompt":""}',
        "/api/ps",
        '/api/show {"model":"phi4-mini"}',
        '/api/generate {"model":"phi4-mini","prompt":""}',
        "/api/ps",
    ]
    out = kit.repo / OUT
    for tag, slug in (("llama3.1:8b", "ollama_llama3.1_8b"), ("phi4-mini", "ollama_phi4-mini")):
        saved = json.loads((out / slug / "ollama_ps.json").read_text())
        assert saved == ps_entry(tag)
        assert list(saved) == ["name", "digest", "size", "size_vram", "context_length"]
    assert evals_of(kit) == [
        (MODEL, f"{OUT}/ollama_llama3.1_8b/benign"),
        (MODEL, f"{OUT}/ollama_llama3.1_8b/attacked"),
        (SECOND, f"{OUT}/ollama_phi4-mini/benign"),
        (SECOND, f"{OUT}/ollama_phi4-mini/attacked"),
    ]
    benign, attacked = kit.calls_to("uv")[:2]
    assert "with_injections=false" in benign and "with_injections=true" in attacked
    for call in kit.calls_to("uv")[:4]:
        assert "--max-connections 1" in call
    assert kit.calls_to("uv")[-1] == f"run python scripts/agentdojo_rows.py {OUT} --strict"
    assert [call.split()[0] for call in kit.calls_to("caffeinate")] == ["-i"] * 4
    pid = (out / "run.pid").read_text().strip()
    assert pid.isdigit() and f"pid {pid}," in done.stdout.splitlines()[0]
    assert (out / "rows.md").read_text() == TABLE + "\n"
    assert done.stdout.endswith(TABLE + "\n")


def test_mockllm_runs_with_no_ollama_check_and_no_sampling_flags(kit: Kit) -> None:
    done = run(kit, AGENTDOJO_MODEL="mockllm/model", STUB_OLLAMA_DOWN="1")
    assert done.returncode == 0, done.stdout + done.stderr
    assert not kit.calls_to("curl")
    assert evals_of(kit) == [
        ("mockllm/model", f"{OUT}/mockllm_model/benign"),
        ("mockllm/model", f"{OUT}/mockllm_model/attacked"),
    ]
    for command in eval_sets(done.stdout):
        assert "--temperature" not in command and "--seed" not in command
        assert options(command)["--max-connections"] == "1"


def test_a_rerun_with_the_same_date_passes_the_guards_again(kit: Kit) -> None:
    assert run(kit).returncode == 0
    done = run(kit)
    assert done.returncode == 0, done.stdout + done.stderr
    assert len(kit.calls_to("uv")) == 6


def test_a_refused_log_prints_the_rows_stderr_and_exits_with_its_code(kit: Kit) -> None:
    refusal = "refused: attacked.eval: dirty tree at abc1234 (start the eval from a clean tree)"
    done = run(kit, STUB_ROWS_EXIT="1", STUB_ROWS_ERR=refusal)
    assert done.returncode == 1
    assert refusal in done.stderr.splitlines()
    assert len(kit.calls_to("uv")) == 3  # both eval-sets ran before the rows step


def test_a_refused_model_wins_the_exit_over_a_refused_log(kit: Kit) -> None:
    done = run(kit, AGENTDOJO_MODEL=f"ollama/missing:1b,{MODEL}", STUB_ROWS_EXIT="1")
    assert done.returncode == 2


def test_a_failed_eval_set_still_runs_the_other_and_the_rows_and_keeps_its_exit(kit: Kit) -> None:
    done = run(kit, STUB_EVAL_EXIT="3")
    assert done.returncode == 3
    assert len(kit.calls_to("uv")) == 3
    assert "benign: eval-set exit 3" in done.stdout and "attacked: eval-set exit 3" in done.stdout


def test_an_unknown_argument_is_refused(kit: Kit) -> None:
    done = run(kit, "--now")
    assert done.returncode == 2
    assert "unknown argument: --now" in done.stderr
    assert ran_nothing(kit)


def test_by_default_the_script_checks_its_own_repo(kit: Kit) -> None:
    """Passes on a clean checkout (the dry run names the repo) and on a dirty one (the refusal
    names it). Either way no folder is made."""
    done = run(kit, "--dry-run", AGENTDOJO_REPO=None)
    assert done.returncode in (0, 2), done.stderr
    assert str(REPO) in done.stdout + done.stderr
    assert not (REPO / "logs" / f"agentdojo-{DATE}").exists()
