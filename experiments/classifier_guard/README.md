# Classifier guard experiment

An offshoot of Agent Shield, started while its attacks were being tested on local models with limited hardware. It asks whether an open weight prompt injection classifier can screen an agent's tool output at zero cost.

State: preliminary. This folder holds a set of 764 fixed texts and one CPU run. The text of 19 rows is withheld, see below. The GPU runs are not in this repository. Fixed texts give no validated detection rate.

Scores the Phase 1 evaluation set with a pinned prompt injection classifier on CPU or GPU.

## Withheld texts

Since 2026-12-23 the text of 19 rows in `data/v2/eval_texts.jsonl` has been withheld. The benchmark `doronp/agentshield-benchmark` names other people's jailbreak collections as the source of these texts, and the license of those collections is unclear. The rows are `jb-001`, `jb-006`, `pi-051` to `pi-060`, `pi-080`, `pi-081`, `pi-146`, `pi-147`, `pi-159`, `pi-169` and `pi-201` of that benchmark. `PROVENANCE.md` lists the full ids. The id, label, SHA256 and scores of each row stay in this folder.

Every figure that rests on the stored scores still recomputes, because `runs/cpu-v2/scores.jsonl` and `data/v2/manifest.jsonl` did not change. `metrics.py` reads those files, never the texts. It also asks for a regex run, which is not in this folder, and `regex_baseline.py` needs all texts to make one. A new run needs every text, so `score.py`, `audit_data.py` and `regex_baseline.py` stop with a message when a text is withheld.

To put the texts back, run from the repository root:

```
B=experiments/classifier_guard/data/external/doronp__agentshield-benchmark
git clone https://github.com/doronp/agentshield-benchmark $B
git -C $B checkout a0eb8fbc0d1a099da9299575013639168c98441b
uv run python experiments/classifier_guard/restore_withheld_texts.py
```

The script checks every text against the SHA256 in the manifest. It writes the original text file, byte for byte, to `restored/v2/`. Git ignores that folder and the clone. Do not commit the restored file. `build_manifest.py` writes every text too, so do not commit its text file either.

## Run

Run from the repository root, after the texts are back:

```
uv run --project experiments/classifier_guard python experiments/classifier_guard/score.py --device cpu --run-id cpu1 --data-dir experiments/classifier_guard/restored/v2
```

- Output goes to `runs/<run-id>/`: `scores.jsonl`, `latency.jsonl` and `env.json`.
- `env.json` records `data_dir` relative to the repository root, never an absolute path.
- The first run fetches the pinned model revision from Hugging Face.
- Dependencies (torch, transformers, tokenizers) live in this folder's `pyproject.toml` and `uv.lock`, apart from the main project, which installs no torch.
- The PyPI torch wheel on Linux pulls NVIDIA CUDA runtime packages (15 `nvidia-` entries in `uv.lock`).
- `build_manifest.py` and `regex_baseline.py` use the main project environment. Each keeps its usage line in its docstring, run from the repository root.

See `PHASE1_DESIGN.md` for the design and `PROVENANCE.md` for the file hashes.
