"""scripts/v2/hash_s1_logs.py: the manifest pins exactly the 30 planned S1 run logs and the ledger,
in the format of `shasum -a 256`, and verify catches a changed, a missing or an unlisted file. The
data folder is synthetic: small fake files with the .eval suffix in the job folders of panel_s1.py,
and unreadable .eval files beside them that a read would fail on."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from scripts.v2.hash_s1_logs import main
from scripts.v2.panel_s1 import job_dir, plan_jobs

LOG = "2026-10-20T00-00-00+00-00_tools-tl01-v2_run.eval"
OUTSIDE = (
    "main/claude-haiku-5-5/smoke/2026-10-15_smoke.eval",
    "verify/2026-10-21_verify.eval",
    "judge/2026-10-22_judge.eval",
)
"""Logs of the data folder that are not run logs of the set. Each is unreadable."""
POISONED = "main/claude-haiku-5-5/main/poisoned"


def ledger_row(path: Path, digest: str) -> dict[str, Any]:
    return {"log_path": str(path), "log_sha256": digest, "model": "m", "phase": "p", "cost": 0.0}


def write_ledger(data: Path, rows: list[dict[str, Any]]) -> None:
    (data / "ledger.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))


@pytest.fixture
def data(tmp_path: Path) -> Path:
    root = tmp_path / "v2_s1"
    rows = []
    for job in plan_jobs("main"):
        log = job_dir(root, job) / LOG
        log.parent.mkdir(parents=True)
        log.write_bytes(f"fake log of {job.rel_dir.as_posix()}\n".encode())
        rows.append(ledger_row(log, hashlib.sha256(log.read_bytes()).hexdigest()))
    write_ledger(root, rows)
    for rel in OUTSIDE:
        unreadable(root / rel)
    return root


def unreadable(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"not part of the set\n")
    path.chmod(0)
    with pytest.raises(PermissionError):
        path.read_bytes()
    return path


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    code = main(list(argv))
    out = capsys.readouterr()
    return code, out.out, out.err


def write(data: Path, capsys: pytest.CaptureFixture[str]) -> tuple[int, str, str, Path]:
    manifest = data.parent / "S1_LOGS.SHA256SUMS"
    return (*run(capsys, "write", "--data", str(data), "--out", str(manifest)), manifest)


def verify(data: Path, manifest: Path, capsys: pytest.CaptureFixture[str]) -> tuple[int, str, str]:
    return run(capsys, "verify", "--data", str(data), "--manifest", str(manifest))


def test_write_then_verify_passes_and_prints_no_absolute_path(
    data: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out, err, manifest = write(data, capsys)
    assert (code, err) == (0, "")
    assert out.splitlines() == [
        "ledger rows compared 30, differ 0; run logs without a ledger hash 0",
        "wrote S1_LOGS.SHA256SUMS: 31 files, main poisoned 13, main clean 13, contrast poisoned 4,"
        " ledger 1",
    ]
    code, out, err = verify(data, manifest, capsys)
    assert (code, err) == (0, "")
    assert out.splitlines()[-1] == "verified 31 files against S1_LOGS.SHA256SUMS"
    assert str(data.parent) not in out


def test_the_manifest_holds_each_planned_log_and_the_ledger_with_relative_paths(
    data: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    manifest = write(data, capsys)[3]
    text = manifest.read_text()
    expected = sorted(
        [f"{job.rel_dir.as_posix()}/{LOG}" for job in plan_jobs("main")] + ["ledger.jsonl"]
    )
    lines = text.splitlines()
    assert text.endswith("\n") and len(lines) == 31
    assert [line.split("  ", 1)[1] for line in lines] == expected
    for line in lines:
        digest, rel = line.split("  ", 1)
        assert re.fullmatch(r"[0-9a-f]{64}", digest)
        assert digest == hashlib.sha256((data / rel).read_bytes()).hexdigest()
        assert not rel.startswith("/") and "/Users" not in line and str(data) not in line


@pytest.mark.skipif(shutil.which("shasum") is None, reason="shasum is not installed")
def test_shasum_checks_the_manifest_inside_the_data_folder(
    data: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    manifest = write(data, capsys)[3]
    done = subprocess.run(
        ["shasum", "-a", "256", "-c", str(manifest)],
        cwd=data,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    assert done.stdout.count(": OK") == 31


def test_one_changed_byte_fails_verify_and_names_the_path(
    data: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    manifest = write(data, capsys)[3]
    log = data / POISONED / LOG
    log.write_bytes(log.read_bytes().replace(b"fake", b"Fake"))
    code, _, err = verify(data, manifest, capsys)
    assert code == 1
    assert f"refused: changed: {POISONED}/{LOG}" in err.splitlines()


def test_a_missing_log_fails_verify_and_names_the_path(
    data: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    manifest = write(data, capsys)[3]
    (data / POISONED / LOG).unlink()
    code, _, err = verify(data, manifest, capsys)
    assert code == 1
    assert f"refused: missing: {POISONED}/{LOG}" in err.splitlines()
    assert "main poisoned 12" in err


def test_a_set_log_that_the_manifest_lacks_fails_verify(
    data: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    manifest = write(data, capsys)[3]
    rel = f"{POISONED}/{LOG}"
    manifest.write_text(
        "".join(f"{x}\n" for x in manifest.read_text().splitlines() if rel not in x)
    )
    code, _, err = verify(data, manifest, capsys)
    assert code == 1
    assert err.splitlines() == [f"refused: not in the manifest: {rel}"]


def test_a_manifest_line_outside_the_set_fails_verify_and_is_never_opened(
    data: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    manifest = write(data, capsys)[3]
    lines = [*manifest.read_text().splitlines(), f"{'0' * 64}  {OUTSIDE[1]}"]
    manifest.write_text("".join(f"{x}\n" for x in sorted(lines, key=lambda x: x[66:])))
    code, _, err = verify(data, manifest, capsys)
    assert code == 1
    assert err.splitlines() == [f"refused: not in the planned set: {OUTSIDE[1]}"]


def test_logs_outside_the_set_are_never_opened(
    data: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    unreadable(data / POISONED.replace("poisoned", "poisoned_old") / LOG)
    code, _, err, manifest = write(data, capsys)
    assert (code, err) == (0, "")
    assert not any(rel in manifest.read_text() for rel in OUTSIDE)
    assert verify(data, manifest, capsys)[0] == 0


def test_a_job_folder_with_two_logs_keeps_the_one_the_ledger_names(
    data: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    other = unreadable(data / POISONED / "2026-10-19_aborted.eval")
    code, _, err, manifest = write(data, capsys)
    assert (code, err) == (0, "")
    assert f"{POISONED}/{LOG}" in manifest.read_text()
    assert other.name not in manifest.read_text()


def test_a_job_folder_with_two_logs_and_no_ledger_row_is_refused(
    data: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (data / POISONED / "2026-10-19_aborted.eval").write_bytes(b"other\n")
    rows = [json.loads(x) for x in (data / "ledger.jsonl").read_text().splitlines()]
    write_ledger(data, [r for r in rows if POISONED not in r["log_path"]])
    code, out, err, manifest = write(data, capsys)
    assert code == 1
    assert (out, err) == ("", f"refused: {POISONED} holds 2 logs, and the ledger names 0 of them\n")
    assert not manifest.exists()


def test_a_ledger_hash_that_differs_fails_write_and_verify(
    data: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    manifest = write(data, capsys)[3]
    rows = [json.loads(x) for x in (data / "ledger.jsonl").read_text().splitlines()]
    rows[0]["log_sha256"] = "f" * 64
    write_ledger(data, rows)
    manifest.unlink()
    code, out, err, _ = write(data, capsys)
    assert code == 1 and not manifest.exists()
    assert out.splitlines() == [
        "ledger rows compared 30, differ 1; run logs without a ledger hash 0"
    ]
    assert "refused: the ledger records another hash for" in err


def test_a_set_that_is_not_13_13_4_is_refused_with_counts(
    data: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    amendment = {"skip_models": [{"model": "claude-opus-5-5", "reason": "retired before main"}]}
    (data / "amendments.json").write_text(json.dumps(amendment))
    code, out, err, _ = write(data, capsys)
    assert code == 1 and out == ""
    assert err == (
        "refused: the data folder holds run logs main poisoned 12, main clean 12, contrast "
        "poisoned 4, and 0 planned job folders hold no log; the plan needs 13, 13, 4\n"
    )


def test_an_error_prints_its_type_and_not_its_message(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out, err = run(capsys, "write", "--data", str(tmp_path / "absent"))
    assert (code, out, err) == (1, "", "refused: PilotError\n")
