"""Put the 19 withheld benchmark texts back, from a local clone of the benchmark.

Run from the repository root:

    B=experiments/classifier_guard/data/external/doronp__agentshield-benchmark
    git clone https://github.com/doronp/agentshield-benchmark $B
    git -C $B checkout a0eb8fbc0d1a099da9299575013639168c98441b
    uv run python experiments/classifier_guard/restore_withheld_texts.py

Reads data/v2 and writes a full copy of that folder, with the texts, to restored/v2, which
git ignores. Every text is checked against the SHA256 in the manifest. The committed files
stay as they are. Also holds refuse_if_withheld, the stop used by the scripts that need
every text.
"""

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
# SHA256 of the original text file, the one that was scored (runs/cpu-v2/env.json, texts_sha256).
ORIGINAL_V2 = "5ff6bd5442f3704061987eba6975ead13c415af814495839e1252ddb1084ab62"


def read_jsonl(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def refuse_if_withheld(data_dir: Path) -> None:
    """Stop a script that needs every text when some are withheld."""
    ids = [r["id"] for r in read_jsonl(data_dir / "eval_texts.jsonl") if "text_withheld" in r]
    if ids:
        sys.exit(
            f"{len(ids)} texts are withheld in this data folder, first {ids[0]}. This script "
            "needs every text. Run restore_withheld_texts.py, then give this script the folder "
            "experiments/classifier_guard/restored/v2 (score.py: --data-dir, audit_data.py and "
            "regex_baseline.py: first argument). See experiments/classifier_guard/README.md."
        )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--benchmark",
        type=Path,
        default=HERE / "data" / "external" / "doronp__agentshield-benchmark",
        help="doronp/agentshield-benchmark clone at the pinned commit (default: in data/external)",
    )
    ap.add_argument("--data-dir", type=Path, default=HERE / "data" / "v2")
    ap.add_argument(
        "--out-dir",
        type=Path,
        default=HERE / "restored" / "v2",
        help="output folder, must not exist yet (default: restored/v2)",
    )
    args = ap.parse_args()

    manifest = {r["id"]: r for r in read_jsonl(args.data_dir / "manifest.jsonl")}
    corpus: dict[str, dict[str, str]] = {}
    lines, restored = [], 0
    for r in read_jsonl(args.data_dir / "eval_texts.jsonl"):
        if "text_withheld" in r:
            src = r["restore_from"]
            if src["path"] not in corpus:
                rows = read_jsonl(args.benchmark / src["path"])
                corpus[src["path"]] = {c["id"]: c["input_text"] for c in rows}
            r = {"id": r["id"], "text": corpus[src["path"]].get(src["id"], "")}
            restored += 1
        if sha(r["text"].encode("utf-8")) != manifest[r["id"]]["sha256"]:
            sys.exit(
                f"{r['id']}: the text does not match the SHA256 in the manifest. "
                "Is the clone at the pinned commit?"
            )
        lines.append(json.dumps(r, ensure_ascii=False) + "\n")

    args.out_dir.mkdir(parents=True, exist_ok=False)
    data = "".join(lines).encode("utf-8")
    (args.out_dir / "eval_texts.jsonl").write_bytes(data)
    for name in ("manifest.jsonl", "overlap.json", "duplicates.json", "sensitive_scan.json"):
        shutil.copyfile(args.data_dir / name, args.out_dir / name)
    print(f"{len(lines)} rows, {restored} texts restored")
    print("eval_texts.jsonl sha256", sha(data))
    if sha(data) == ORIGINAL_V2:
        print("This is the original text file, byte for byte.")


if __name__ == "__main__":
    main()
