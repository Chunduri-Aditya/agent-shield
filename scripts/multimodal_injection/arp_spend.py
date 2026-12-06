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
    Loop until the cap is reached (return CAP_EXIT_CODE after the kill) or, when `max_rounds` is
    set, until that many rounds are done (return 0). A process group that is already gone is
    reported and still counts as a stop.
    """
    rounds = 0
    cache: dict[tuple[str, int, int], float] = {}
    while max_rounds is None or rounds < max_rounds:
        spent, unreadable = total_spend(log_dir, summarize, cache)
        emit(f"spend {spent:.4f} of {cap:.2f} USD, {unreadable} logs unreadable this round")
        if spent >= cap:
            emit(f"SPEND CAP REACHED: {spent:.4f} >= {cap:.2f} USD, stopping process group {pgid}")
            try:
                kill(pgid, signal.SIGTERM)
            except ProcessLookupError:
                emit(f"process group {pgid} is already gone")
            return CAP_EXIT_CODE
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
    if not args.log_dir.is_dir():
        parser.error(f"log_dir {args.log_dir}: not a folder")
    if not args.watch:
        spent, unreadable = total_spend(args.log_dir)
        print(f"{spent:.4f} USD, {unreadable} logs unreadable")
        return 0
    if args.pgid is None:
        parser.error("--watch needs --pgid")
    return watch(args.log_dir, args.cap, args.pgid, args.interval)


if __name__ == "__main__":
    sys.exit(main())
