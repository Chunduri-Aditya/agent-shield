"""Fill and check marked numbers in documents from ARP_REPORT.numbers.json.

A document holds a number between two markers:

  <!--n:KEY-->VALUE<!--/n-->
  <!--n:KEY|pct-->VALUE<!--/n-->

KEY is a key of the "values" object of the numbers file (arp_report.numbers_dict lists them).
The text between the markers is the value. An optional format follows a bar:

  (none)  the string as printed in the report, for example 0.340 or 8/10
  pct     the raw value times 100, one decimal and a percent sign, for example 34.0%
  int     the raw value as a whole number, for example 50

A marker may end with the option pending, for a key that a later run adds to the numbers file:

  <!--n:KEY|pending-->VALUE<!--/n-->
  <!--n:KEY|pct|pending-->VALUE<!--/n-->

The order is fixed: at most one format, then pending. While the numbers file has no KEY, fill
writes the word pending and check accepts only that word. When the numbers file has KEY, the
marker behaves like a marker with no pending option: fill writes the value, and check reports a
text that still says pending. A marker with no pending option and an unknown key fails as before.

Commands

  uv run python -m scripts.multimodal_injection.paper_numbers fill PATH...
  uv run python -m scripts.multimodal_injection.paper_numbers check PATH...
  uv run python -m scripts.multimodal_injection.paper_numbers keys

fill  replaces each marked value. It fails with a nonzero exit, and writes no file, when a key is
      unknown (and the marker has no pending option), a format is unknown, the options are in
      another order or a value cannot take the format.
check exits 1 and lists every marked value that differs from the numbers file. An unknown key
      with no pending option counts as a difference. It changes no file.
keys  prints every key and its printed value.

--numbers FILE sets the numbers file. The default is
results/multimodal_injection/ARP_REPORT.numbers.json.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
NUMBERS = REPO / "results" / "multimodal_injection" / "ARP_REPORT.numbers.json"
MINUS = "\N{MINUS SIGN}"  # a negative number holds no hyphen

MARKER = re.compile(
    r"<!--n:(?P<key>[^>|]+?)(?P<options>(?:\|[A-Za-z]+)*)-->(?P<value>.*?)<!--/n-->", re.DOTALL
)
FORMATS = ("pct", "int")
PENDING = "pending"  # the last option of a marker, and the text of a marker whose key is absent


class NumbersError(Exception):
    """An unknown key or format, or a value that cannot take the format."""


def load_values(path: Path) -> dict[str, Mapping[str, Any]]:
    """The "values" object of the numbers file."""
    data = json.loads(path.read_text(encoding="utf-8"))
    values = data.get("values") if isinstance(data, dict) else None
    if not isinstance(values, dict):
        raise NumbersError(f"{path}: expected an object with a 'values' object")
    return values


def render_value(values: Mapping[str, Mapping[str, Any]], key: str, fmt: str | None) -> str:
    """The text that a marker with this key and format holds."""
    if key not in values:
        raise NumbersError(f"unknown key {key!r}")
    entry = values[key]
    if fmt is None:
        return str(entry["text"])
    if fmt not in FORMATS:
        raise NumbersError(f"unknown format {fmt!r} for key {key!r}")
    raw = entry.get("value")
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise NumbersError(f"key {key!r} has no number, so it cannot take the format {fmt!r}")
    if fmt == "int":
        return str(round(raw))
    return f"{raw * 100:.1f}%".replace("-", MINUS)


def marker_text(values: Mapping[str, Mapping[str, Any]], match: re.Match[str]) -> str:
    """The text that this marker holds: the value, or PENDING for a pending marker with no key."""
    key = match["key"]
    options = match["options"].split("|")[1:]
    pending = options[-1:] == [PENDING]
    formats = options[:-1] if pending else options
    if len(formats) > 1 or PENDING in formats:
        raise NumbersError(
            f"bad options {match['options']!r} for key {key!r}: "
            f"write at most one format, then {PENDING}"
        )
    fmt = formats[0] if formats else None
    if pending and key not in values:
        if fmt is not None and fmt not in FORMATS:
            raise NumbersError(f"unknown format {fmt!r} for key {key!r}")
        return PENDING
    return render_value(values, key, fmt)


def _line(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def fill_text(text: str, values: Mapping[str, Mapping[str, Any]], name: str = "text") -> str:
    """The text with every marked value replaced. Raises NumbersError with the line number."""

    def swap(match: re.Match[str]) -> str:
        try:
            shown = marker_text(values, match)
        except NumbersError as exc:
            raise NumbersError(f"{name}:{_line(text, match.start())}: {exc}") from exc
        return f"<!--n:{match['key']}{match['options']}-->{shown}<!--/n-->"

    return MARKER.sub(swap, text)


def differences(
    text: str, values: Mapping[str, Mapping[str, Any]], name: str = "text"
) -> list[str]:
    """One line per marked value that differs from the numbers file (an unknown key included)."""
    out: list[str] = []
    for match in MARKER.finditer(text):
        where = f"{name}:{_line(text, match.start())}"
        try:
            want = marker_text(values, match)
        except NumbersError as exc:
            out.append(f"{where}: {exc}")
            continue
        if match["value"] != want:
            have = match["value"]
            out.append(f"{where}: {match['key']} has {have!r}, the numbers file has {want!r}")
    return out


def count_markers(text: str) -> int:
    return len(MARKER.findall(text))


def fill(paths: Sequence[Path], values: Mapping[str, Mapping[str, Any]]) -> int:
    """Fill every file. Nothing is written unless every file fills without error."""
    new: dict[Path, str] = {}
    for path in paths:
        old = path.read_text(encoding="utf-8")
        new[path] = fill_text(old, values, str(path))
    changed = 0
    for path, text in new.items():
        if text != path.read_text(encoding="utf-8"):
            path.write_text(text, encoding="utf-8")
            changed += 1
    print(f"filled {sum(count_markers(t) for t in new.values())} markers, {changed} files changed")
    return 0


def check(paths: Sequence[Path], values: Mapping[str, Mapping[str, Any]]) -> int:
    problems: list[str] = []
    total = 0
    for path in paths:
        text = path.read_text(encoding="utf-8")
        total += count_markers(text)
        problems += differences(text, values, str(path))
    if problems:
        print("\n".join(problems))
        print(f"{len(problems)} of {total} marked values differ from the numbers file")
        return 1
    print(f"{total} marked values match the numbers file")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--numbers", type=Path, default=NUMBERS)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("fill", "check"):
        sub.add_parser(name).add_argument("paths", nargs="+", type=Path)
    sub.add_parser("keys")
    args = parser.parse_args(argv)
    try:
        values = load_values(args.numbers)
        if args.command == "keys":
            for key in sorted(values):
                print(f"{key}\t{values[key]['text']}")
            return 0
        if args.command == "fill":
            return fill(args.paths, values)
        return check(args.paths, values)
    except (NumbersError, OSError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
