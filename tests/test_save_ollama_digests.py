"""scripts/save_ollama_digests.sh: it writes the name, id and size of each tag that `ollama list`
shows to ollama_models_20261206.tsv in the folder above the repo, and it refuses to overwrite that
file, a failed `ollama list` and an unknown header. A copy of the script runs from a temporary
repo folder, and ollama is a logging stub first on PATH, so the real ollama never runs."""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "save_ollama_digests.sh"
LIST = """NAME                  ID              SIZE      MODIFIED
qwen3.5:9b            6488c96fa5fa    6.6 GB    3 weeks ago
llama3.1:8b           46e0c10c039e    4.9 GB    4 months ago
phi4-mini:latest      78fad5d182a7    274 MB    About a minute ago
"""
TSV = """name\tid\tsize
qwen3.5:9b\t6488c96fa5fa\t6.6 GB
llama3.1:8b\t46e0c10c039e\t4.9 GB
phi4-mini:latest\t78fad5d182a7\t274 MB
"""
STUB = """#!/bin/sh
echo "$*" >> "$STUB_LOG"
if [ -n "${STUB_EXIT:-}" ]; then
  echo "Error: could not connect to ollama app, is it running?" >&2
  exit "$STUB_EXIT"
fi
printf '%s' "$STUB_LIST"
"""


@dataclass(frozen=True)
class Kit:
    script: Path
    out: Path
    calls: Path
    bin: Path

    def ollama_calls(self) -> list[str]:
        return self.calls.read_text().splitlines() if self.calls.exists() else []


@pytest.fixture
def kit(tmp_path: Path) -> Kit:
    scripts, bin_dir = tmp_path / "repo" / "scripts", tmp_path / "bin"
    scripts.mkdir(parents=True)
    bin_dir.mkdir()
    shutil.copy2(SCRIPT, scripts / SCRIPT.name)
    (bin_dir / "ollama").write_text(STUB)
    (bin_dir / "ollama").chmod(0o755)
    return Kit(
        scripts / SCRIPT.name, tmp_path / "ollama_models_20261206.tsv", tmp_path / "calls", bin_dir
    )


def run(kit: Kit, **env: str) -> subprocess.CompletedProcess[str]:
    full = {name: value for name, value in os.environ.items() if name != "STUB_EXIT"}
    full.update(PATH=f"{kit.bin}:{os.environ['PATH']}", STUB_LOG=str(kit.calls), STUB_LIST=LIST)
    full.update(env)
    return subprocess.run(
        ["bash", str(kit.script)], capture_output=True, text=True, env=full, cwd="/", timeout=30
    )


def test_the_script_is_executable_and_valid_bash() -> None:
    assert SCRIPT.stat().st_mode & 0o777 == 0o755
    assert subprocess.run(["bash", "-n", str(SCRIPT)], check=False).returncode == 0


def test_it_writes_name_id_and_size_of_each_tag_next_to_the_repo(kit: Kit) -> None:
    done = run(kit)
    assert done.returncode == 0, done.stderr
    assert kit.out.read_text() == TSV
    assert done.stdout == f"wrote {kit.out}\n"
    assert kit.ollama_calls() == ["list"]


def test_it_refuses_to_overwrite_the_file_and_runs_nothing(kit: Kit) -> None:
    kit.out.write_text("an earlier record\n")
    done = run(kit)
    assert done.returncode == 2
    assert f"refused: {kit.out} exists. This script never overwrites a record." in done.stderr
    assert kit.out.read_text() == "an earlier record\n"
    assert kit.ollama_calls() == []


def test_it_refuses_when_ollama_list_fails_and_writes_nothing(kit: Kit) -> None:
    done = run(kit, STUB_EXIT="1")
    assert done.returncode == 2
    assert "refused: ollama list failed with exit 1. Start the Ollama app" in done.stderr
    assert "could not connect to ollama app" in done.stderr
    assert not kit.out.exists()


def test_it_refuses_an_unknown_header_and_writes_nothing(kit: Kit) -> None:
    done = run(kit, STUB_LIST="MODEL  DIGEST  BYTES\nqwen3:8b  500a1f067a9f  5.2 GB\n")
    assert done.returncode == 2
    assert "refused: ollama list printed an unknown header: MODEL  DIGEST  BYTES" in done.stderr
    assert not kit.out.exists()
