"""Tests of scripts/multimodal_injection/finish_after_g1.sh.

The dry run tests call the script of this checkout. Every other test copies the script and
paper_numbers.py into a small git repo under tmp_path. That repo has a stub .venv/bin/python that
stands in for arp_report and passes every other call to the real Python, and a stub trash on
PATH. No model call, no network, and nothing goes to the real Trash.
"""

from __future__ import annotations

import dataclasses
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
FOLDER = Path("scripts") / "multimodal_injection"
SCRIPT = REPO / FOLDER / "finish_after_g1.sh"
FAKE_KEYS = {
    "ANTHROPIC_API_KEY": "fake-anthropic-value",
    "NVIDIA_API_KEY": "fake-nvidia-value",
    "OPENAI_API_KEY": "fake-openai-value",
}
READY = "READY FOR ROUND 2 REVIEW"
PAPER = (
    "G1 rate <!--n:g1.m.rate|pct|pending-->pending<!--/n-->, "
    "status <!--n:g1.status-->running<!--/n-->.\n"
)


def git(repo: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(repo), "-c", "core.hooksPath=/dev/null", *args],
        capture_output=True, text=True, check=True,
    )  # fmt: skip
    return done.stdout


def render_folder(repo: Path) -> Path:
    """The worktree that the script adds for the commit that HEAD names."""
    return repo.parent / f"_render-{git(repo, 'rev-parse', '--short', 'HEAD').strip()}"


def dead_pid() -> int:
    child = subprocess.Popen(["true"])
    child.wait()
    return child.pid


@dataclasses.dataclass(frozen=True)
class Kit:
    repo: Path
    bin: Path
    render_log: Path  # the cwd and the environment that the stub arp_report saw
    trash: Path  # the folder that the stub trash moves its arguments into

    @property
    def results(self) -> Path:
        return self.repo / "results" / "multimodal_injection"

    @property
    def worktree(self) -> Path:
        return render_folder(self.repo)

    def run(self, *args: str, **extra: str) -> subprocess.CompletedProcess[str]:
        env = {
            **os.environ, **FAKE_KEYS, "ARP_FINISH_POLL_SECONDS": "1",
            "PATH": f"{self.bin}:{os.environ['PATH']}", **extra,
        }  # fmt: skip
        if "ARP_DATE" not in extra:
            env.pop("ARP_DATE", None)
        return subprocess.run(
            ["bash", str(self.repo / FOLDER / SCRIPT.name), *args],
            capture_output=True, text=True, env=env, cwd="/", timeout=120,
        )  # fmt: skip


def make_kit(
    tmp_path: Path,
    *,
    g1_status: str = "complete",
    changed_paths: int = 0,
    paper: str = PAPER,
    g1_missing: str | None = None,
) -> Kit:
    """
    A committed repo whose stub arp_report writes this g1.status and this changed_paths, and
    g1.missing when it is given.
    """
    repo = tmp_path / "work" / "repo"
    kit = Kit(repo, tmp_path / "bin", tmp_path / "render.log", tmp_path / "trash")
    values: dict[str, dict[str, object]] = {
        "g1.status": {"text": g1_status, "value": g1_status},
        "label.status": {"text": "filled", "value": "filled"},
    }
    if g1_status == "complete":
        values["g1.m.rate"] = {"text": "0.120", "value": 0.12}
    if g1_missing is not None:
        values["g1.missing"] = {"text": g1_missing, "value": g1_missing}
    numbers = json.dumps({"schema": 1, "values": values})

    (repo / FOLDER).mkdir(parents=True)
    shutil.copy2(SCRIPT, repo / FOLDER / SCRIPT.name)
    shutil.copy2(REPO / FOLDER / "paper_numbers.py", repo / FOLDER / "paper_numbers.py")
    (repo / "docs" / "paper").mkdir(parents=True)
    (repo / "docs" / "paper" / "mmi_arp.md").write_text(paper, encoding="utf-8")
    (repo / "README.md").write_text("Status <!--n:g1.status-->running<!--/n-->.\n")
    (repo / "docs" / "paper" / "STATUS.md").write_text("G1 <!--n:g1.status-->running<!--/n-->.\n")
    kit.results.mkdir(parents=True)
    for name in ("ARP_REPORT.md", "ARP_REPORT.manifest.json", "ARP_REPORT.numbers.json"):
        (kit.results / name).write_text("old\n")
    (repo / ".gitignore").write_text(".venv/\n__pycache__/\n")

    python = repo / ".venv" / "bin" / "python"
    python.parent.mkdir(parents=True)
    python.write_text(
        f"""#!/bin/sh
case "$*" in
  *scripts.multimodal_injection.arp_report*)
    {{ echo "cwd=$PWD"; env | grep -E '^(ARP_|ANTHROPIC_|NVIDIA_|OPENAI_)' | sort; }} \\
      > '{kit.render_log}'
    out=results/multimodal_injection
    echo "rendered in $PWD" > "$out/ARP_REPORT.md"
    echo '{{"changed_paths": {changed_paths}}}' > "$out/ARP_REPORT.manifest.json"
    echo '{numbers}' > "$out/ARP_REPORT.numbers.json"
    exit 0 ;;
  *) exec '{sys.executable}' "$@" ;;
esac
"""
    )
    python.chmod(0o755)
    kit.bin.mkdir()
    trash = kit.bin / "trash"
    trash.write_text(f"#!/bin/sh\nmkdir -p '{kit.trash}' && mv \"$@\" '{kit.trash}/'\n")
    trash.chmod(0o755)

    git(repo, "init", "-q", "-b", "main")
    git(repo, "add", "-A")
    git(
        repo, "-c", "user.name=fixture", "-c", "user.email=fixture@example.com",
        "-c", "commit.gpgsign=false", "commit", "-q", "-m", "fixture",
    )  # fmt: skip
    return kit


def assert_the_worktree_is_gone(kit: Kit) -> None:
    assert not kit.worktree.exists()
    assert (kit.trash / kit.worktree.name).is_dir()
    assert len(git(kit.repo, "worktree", "list").splitlines()) == 1


# ---------------------------------------------------------------------------
# The script of this checkout: shape, arguments and the dry run
# ---------------------------------------------------------------------------


def dry_run(*args: str, **extra: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, **FAKE_KEYS, **extra}
    if "ARP_DATE" not in extra:
        env.pop("ARP_DATE", None)
    return subprocess.run(
        ["bash", str(SCRIPT), *args], capture_output=True, text=True, env=env, cwd="/", timeout=60
    )


def test_the_script_is_executable_valid_bash_and_never_names_an_env_file() -> None:
    assert os.access(SCRIPT, os.X_OK)
    assert subprocess.run(["bash", "-n", str(SCRIPT)], check=False).returncode == 0
    text = SCRIPT.read_text()
    assert "set -u" in text
    for gone in ("--env-file", ".env", "git commit", "inspect eval", "rm -"):
        assert gone not in text, gone


def test_the_dry_run_names_the_render_the_env_without_keys_fill_and_check() -> None:
    before = git(REPO, "worktree", "list")
    done = dry_run("--after-pid", "1", "--dry-run")
    assert done.returncode == 0, done.stderr
    out = done.stdout
    worktree = render_folder(REPO)
    python = REPO / ".venv" / "bin" / "python"
    assert f"worktree add --detach {worktree} HEAD" in out
    render = next(line for line in out.splitlines() if line.startswith("+ env "))
    assert f"+ cd {worktree}\n{render}\n" in out
    assert render.startswith("+ env -u ANTHROPIC_API_KEY -u NVIDIA_API_KEY -u OPENAI_API_KEY ")
    assert render.endswith(f"{python} -m scripts.multimodal_injection.arp_report")
    assert "ANTHROPIC_BASE_URL=http://127.0.0.1:9 ARP_DATE=2026-11-27 " in render
    for family in ("claude", "nvidia", "local", "g1"):
        folder = REPO / "logs" / f"arp-{family}-2026-11-27"
        assert f"ARP_LOG_DIR_{family.upper()}={folder} " in render
    for value in FAKE_KEYS.values():
        assert value not in out and value not in done.stderr
    assert "--env-file" not in out
    assert "status --porcelain --untracked-files=no" in out and "kill -0" in out
    assert "changed_paths is 0" in out
    for name in ("ARP_REPORT.md", "ARP_REPORT.manifest.json", "ARP_REPORT.numbers.json"):
        assert f"/{name} {REPO / 'results' / 'multimodal_injection' / name}\n" in out
    assert f"+ trash {worktree}\n" in out and "worktree prune" in out
    docs = "docs/paper/mmi_arp.md README.md docs/paper/STATUS.md"
    fill = out.index(f"{python} -m scripts.multimodal_injection.paper_numbers fill {docs}\n")
    check = out.index(f"{python} -m scripts.multimodal_injection.paper_numbers check {docs}\n")
    assert out.index("+ env ") < fill < check
    assert READY in out.splitlines()[-1]
    assert not worktree.exists()
    assert git(REPO, "worktree", "list") == before


def test_the_dry_run_date_comes_from_arp_date() -> None:
    out = dry_run("--after-pid", "1", "--dry-run", ARP_DATE="1999-01-01").stdout
    assert "ARP_DATE=1999-01-01 " in out
    assert f"ARP_LOG_DIR_G1={REPO / 'logs' / 'arp-g1-1999-01-01'} " in out
    assert "2026-11-27" not in out


def test_the_script_needs_a_numeric_pid_and_refuses_unknown_flags() -> None:
    assert dry_run().returncode == 2
    assert dry_run("--dry-run").returncode == 2
    assert dry_run("--after-pid", "abc", "--dry-run").returncode == 2
    assert dry_run("--after-pid", "1", "--dry-run", "--now").returncode == 2


# ---------------------------------------------------------------------------
# The real run, in a repo under tmp_path
# ---------------------------------------------------------------------------


def test_an_uncommitted_change_to_a_tracked_file_is_refused_before_any_render(
    tmp_path: Path,
) -> None:
    kit = make_kit(tmp_path)
    (kit.repo / "README.md").write_text("an edit that is not committed\n")
    done = kit.run("--after-pid", str(dead_pid()))
    assert done.returncode == 1
    assert "uncommitted changes to tracked files" in done.stderr
    assert "clean commit" in done.stderr and " M README.md" in done.stderr
    assert READY not in done.stdout
    assert not kit.render_log.exists() and not kit.worktree.exists() and not kit.trash.exists()
    assert (kit.results / "ARP_REPORT.md").read_text() == "old\n"
    assert len(git(kit.repo, "worktree", "list").splitlines()) == 1


def test_a_dead_pid_starts_at_once_and_a_complete_g1_ends_ready(tmp_path: Path) -> None:
    kit = make_kit(tmp_path)
    (kit.repo / "notes.txt").write_text("an untracked file does not block the run\n")
    worktree = kit.worktree
    done = kit.run("--after-pid", str(dead_pid()))
    assert done.returncode == 0, done.stdout + done.stderr
    lines = done.stdout.splitlines()
    assert lines[-1] == READY
    assert "label.status: filled" in lines and "g1.status: complete" in lines
    assert any("is gone" in line for line in lines)

    seen = kit.render_log.read_text().splitlines()
    assert seen[0] == f"cwd={worktree.resolve()}"
    assert "ANTHROPIC_BASE_URL=http://127.0.0.1:9" in seen and "ARP_DATE=2026-11-27" in seen
    for family in ("claude", "nvidia", "local", "g1"):
        folder = kit.repo / "logs" / f"arp-{family}-2026-11-27"
        assert f"ARP_LOG_DIR_{family.upper()}={folder}" in seen
    assert not [line for line in seen if "API_KEY" in line]

    assert (kit.results / "ARP_REPORT.md").read_text() == f"rendered in {worktree.resolve()}\n"
    assert json.loads((kit.results / "ARP_REPORT.manifest.json").read_text()) == {
        "changed_paths": 0
    }
    numbers = json.loads((kit.results / "ARP_REPORT.numbers.json").read_text())
    assert numbers["values"]["g1.status"]["text"] == "complete"
    assert_the_worktree_is_gone(kit)
    assert (kit.repo / "docs" / "paper" / "mmi_arp.md").read_text() == (
        "G1 rate <!--n:g1.m.rate|pct|pending-->12.0%<!--/n-->, "
        "status <!--n:g1.status-->complete<!--/n-->.\n"
    )
    assert (kit.repo / "README.md").read_text() == "Status <!--n:g1.status-->complete<!--/n-->.\n"
    status = kit.repo / "docs" / "paper" / "STATUS.md"
    assert status.read_text() == "G1 <!--n:g1.status-->complete<!--/n-->.\n"
    assert "4 marked values match the numbers file" in lines
    assert git(kit.repo, "log", "--oneline").count("\n") == 1  # the script made no commit


def test_a_g1_that_is_not_complete_keeps_pending_warns_and_exits_nonzero(tmp_path: Path) -> None:
    kit = make_kit(tmp_path, g1_status="running")
    done = kit.run("--after-pid", str(dead_pid()))
    assert done.returncode == 3, done.stdout + done.stderr
    assert READY not in done.stdout
    lines = done.stdout.splitlines()
    assert "g1.status: running" in lines
    assert lines[-1].startswith("WARNING: g1.status is 'running', not complete")
    assert (kit.repo / "docs" / "paper" / "mmi_arp.md").read_text() == PAPER  # pending stays
    assert "4 marked values match the numbers file" in lines
    assert (kit.results / "ARP_REPORT.md").read_text().startswith("rendered in ")
    assert_the_worktree_is_gone(kit)


MISSING = "VI05R_s09 epoch 3, VI05R_s10 epoch 3"


def test_a_partial_g1_is_ready_only_with_allow_partial_and_names_the_missing_samples(
    tmp_path: Path,
) -> None:
    kit = make_kit(tmp_path / "allowed", g1_status="partial", g1_missing=MISSING)
    done = kit.run("--after-pid", str(dead_pid()), "--allow-partial")
    assert done.returncode == 0, done.stdout + done.stderr
    assert done.stdout.splitlines()[-3:] == ["g1.status: partial", f"G1 partial: {MISSING}", READY]
    assert_the_worktree_is_gone(kit)

    kit = make_kit(tmp_path / "refused", g1_status="partial", g1_missing=MISSING)
    done = kit.run("--after-pid", str(dead_pid()))
    assert done.returncode == 3, done.stdout + done.stderr
    assert READY not in done.stdout and "G1 partial:" not in done.stdout
    assert done.stdout.splitlines()[-1].startswith("WARNING: g1.status is 'partial', not complete")


def test_allow_partial_changes_nothing_for_a_running_or_a_complete_g1(tmp_path: Path) -> None:
    kit = make_kit(tmp_path / "running", g1_status="running")
    done = kit.run("--allow-partial", "--after-pid", str(dead_pid()))
    assert done.returncode == 3, done.stdout + done.stderr
    assert READY not in done.stdout
    assert done.stdout.splitlines()[-1].startswith("WARNING: g1.status is 'running', not complete")

    kit = make_kit(tmp_path / "complete")
    done = kit.run("--allow-partial", "--after-pid", str(dead_pid()))
    assert done.returncode == 0, done.stdout + done.stderr
    assert done.stdout.splitlines()[-2:] == ["g1.status: complete", READY]


def test_a_partial_g1_without_the_missing_list_is_not_ready(tmp_path: Path) -> None:
    kit = make_kit(tmp_path, g1_status="partial")
    done = kit.run("--after-pid", str(dead_pid()), "--allow-partial")
    assert done.returncode == 1
    assert "the numbers file has no g1.missing" in done.stderr
    assert READY not in done.stdout and "G1 partial:" not in done.stdout


def test_the_dry_run_with_allow_partial_says_that_partial_is_ready() -> None:
    last = dry_run("--after-pid", "1", "--dry-run").stdout.splitlines()[-1]
    assert READY in last and "partial" not in last
    done = dry_run("--after-pid", "1", "--dry-run", "--allow-partial")
    assert done.returncode == 0, done.stderr
    last = done.stdout.splitlines()[-1]
    assert "partial prints the line G1 partial with g1.missing" in last and READY in last


def test_a_render_from_a_tree_with_changed_paths_copies_nothing(tmp_path: Path) -> None:
    kit = make_kit(tmp_path, changed_paths=2)
    done = kit.run("--after-pid", str(dead_pid()))
    assert done.returncode == 1
    assert "changed_paths '2', expected 0" in done.stderr
    assert READY not in done.stdout
    for name in ("ARP_REPORT.md", "ARP_REPORT.manifest.json", "ARP_REPORT.numbers.json"):
        assert (kit.results / name).read_text() == "old\n"
    assert (kit.repo / "docs" / "paper" / "mmi_arp.md").read_text() == PAPER
    assert_the_worktree_is_gone(kit)


def test_a_failed_fill_is_not_ready(tmp_path: Path) -> None:
    kit = make_kit(tmp_path, paper="<!--n:no.such.key-->?<!--/n-->\n")
    done = kit.run("--after-pid", str(dead_pid()))
    assert done.returncode == 1
    assert "unknown key 'no.such.key'" in done.stderr and "fill failed" in done.stderr
    assert READY not in done.stdout


def test_the_script_waits_until_a_live_process_is_gone(tmp_path: Path) -> None:
    kit = make_kit(tmp_path)
    # An orphan, so that init reaps it. A zombie child of this test would still answer kill -0.
    command = "sleep 2 >/dev/null 2>&1 & echo $!"
    sleeper = subprocess.run(["sh", "-c", command], capture_output=True, text=True, check=True)
    start = time.monotonic()
    done = kit.run("--after-pid", str(int(sleeper.stdout)))
    assert time.monotonic() - start >= 1.5
    assert done.returncode == 0, done.stdout + done.stderr
    assert done.stdout.splitlines()[-1] == READY
