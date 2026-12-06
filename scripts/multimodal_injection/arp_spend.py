"""Spend watcher of the overnight ARP run: sum the cost of the logs of a folder, stop at the cap.

  uv run python -m scripts.multimodal_injection.arp_spend LOG_DIR            # print the total
  uv run python -m scripts.multimodal_injection.arp_spend LOG_DIR --watch --pgid 1234 --cap 25

The total is the sum of ledger.summarize()["cost"] over every .eval file under LOG_DIR
(ledger.py prices tokens with pilot/prices.yaml, and a free route costs 0). In watch mode the
loop sums every 60 seconds. At or above the cap it sends SIGTERM to the process group `pgid`
(the Claude eval-set), prints one line that says so, and exits with code 3. A log that cannot
be read this round (the writer holds it open) is skipped, and its cost counts the next round.
The sum can count a failed attempt that eval-set has not cleaned yet, which errs toward
stopping early.

In watch mode the watcher also stops the run when LOG_DIR is not a folder. It sends the same
SIGTERM and exits with the same code 3, but it prints its own line, so a log reader can tell
why the run stopped. A LOG_DIR that does not exist gets one line at each check and 5 waits
(MISSING_FOLDER_WAITS), which is 5 minutes at the default interval of 60 seconds. If the check
after the 5th wait still finds no folder, the run stops. The count of checks in a row that find
no folder starts again once the folder exists. A LOG_DIR that exists but is not a folder, such
as a file, stops the run at the first check that finds it, because a file never becomes a
folder. Without --watch, a LOG_DIR that is not a folder ends the command with exit code 2.
"""

from __future__ import annotations

import argparse
import os
import signal
import sys
import time
from collections.abc import Callable
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from scripts.multimodal_injection import ledger  # noqa: E402

DEFAULT_CAP = 25.0
INTERVAL_SECONDS = 60.0
CAP_EXIT_CODE = 3
MISSING_FOLDER_WAITS = 5


def total_spend(
    log_dir: Path,
    summarize: Callable[[Path], dict[str, object]] = ledger.summarize,
    cache: dict[tuple[str, int, int], float] | None = None,
) -> tuple[float, int]:
    """
    (USD, number of logs that could not be read this round) over every .eval under log_dir.
    `cache` keeps the cost of a file by (path, mtime, size), so a log that no longer changes is
    read once per watcher run.
    """
    total = 0.0
    unreadable = 0
    for path in sorted(log_dir.rglob("*.eval")):
        try:
            stat = path.stat()
            key = (str(path), stat.st_mtime_ns, stat.st_size)
            if cache is not None and key in cache:
                total += cache[key]
                continue
            cost = float(summarize(path)["cost"])  # type: ignore[arg-type]
            if cache is not None:
                cache[key] = cost
            total += cost
        except Exception:  # a log that is still being written can fail to parse
            unreadable += 1
    return total, unreadable


def emit_line(line: str) -> None:
    """Print one line and flush at once, so a redirected log file shows it in the same round."""
    print(line, flush=True)


def watch(
    log_dir: Path,
    cap: float,
    pgid: int,
    interval: float = INTERVAL_SECONDS,
    sleep: Callable[[float], None] = time.sleep,
    kill: Callable[[int, int], None] = os.killpg,
    emit: Callable[[str], None] = emit_line,
    summarize: Callable[[Path], dict[str, object]] = ledger.summarize,
    max_rounds: int | None = None,
) -> int:
    """
    Loop until the run is stopped (return CAP_EXIT_CODE after the kill) or, when `max_rounds` is
    set, until that many rounds are done (return 0). Three cases stop the run, each with its own
    line that names the process group:
    - the spend is at or above the cap,
    - log_dir exists but is not a folder, at the first check that finds it,
    - log_dir does not exist at MISSING_FOLDER_WAITS + 1 checks in a row, so after
      MISSING_FOLDER_WAITS waits.
    A round that finds no folder emits a line that names it and sums nothing. The count of such
    rounds starts again once the folder exists. A process group that is already gone is
    reported and still counts as a stop.
    """

    def stop(line: str) -> int:
        emit(line)
        try:
            kill(pgid, signal.SIGTERM)
        except ProcessLookupError:
            emit(f"process group {pgid} is already gone")
        return CAP_EXIT_CODE

    rounds = 0
    missing = 0
    cache: dict[tuple[str, int, int], float] = {}
    while max_rounds is None or rounds < max_rounds:
        if not log_dir.exists():
            missing += 1
            emit(f"log folder {log_dir} does not exist yet")
            if missing > MISSING_FOLDER_WAITS:
                return stop(
                    f"LOG FOLDER MISSING: {log_dir} still does not exist after "
                    f"{MISSING_FOLDER_WAITS} waits, stopping process group {pgid}"
                )
        elif not log_dir.is_dir():
            return stop(f"LOG PATH IS NOT A FOLDER: {log_dir}, stopping process group {pgid}")
        else:
            missing = 0
            spent, unreadable = total_spend(log_dir, summarize, cache)
            emit(f"spend {spent:.4f} of {cap:.2f} USD, {unreadable} logs unreadable this round")
            if spent >= cap:
                return stop(
                    f"SPEND CAP REACHED: {spent:.4f} >= {cap:.2f} USD, "
                    f"stopping process group {pgid}"
                )
        rounds += 1
        if max_rounds is not None and rounds >= max_rounds:
            break
        sleep(interval)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("log_dir", type=Path)
    parser.add_argument("--cap", type=float, default=DEFAULT_CAP)
    parser.add_argument("--watch", action="store_true")
    parser.add_argument("--pgid", type=int, help="process group to stop at the cap (--watch)")
    parser.add_argument("--interval", type=float, default=INTERVAL_SECONDS)
    args = parser.parse_args(argv)
    if not args.watch:
        if not args.log_dir.is_dir():
            parser.error(f"log_dir {args.log_dir}: not a folder")
        spent, unreadable = total_spend(args.log_dir)
        print(f"{spent:.4f} USD, {unreadable} logs unreadable")
        return 0
    if args.pgid is None:
        parser.error("--watch needs --pgid")
    return watch(args.log_dir, args.cap, args.pgid, args.interval)


if __name__ == "__main__":
    sys.exit(main())
