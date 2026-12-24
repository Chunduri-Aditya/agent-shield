# Provenance: classifier guard experiment

Origin: `gpu-guard`, a local working folder with no git history. Imported 2026-11-11 by explicit file list. Source hashes were recorded before any copy. The table below is produced by a script and lists every file in this folder except this one.

| Destination | Source | Source SHA256 | Committed SHA256 | Change |
|---|---|---|---|---|
| `audit_data.py` | `audit_data.py` | `eeb8c836236000e936db03abdc9a2c6a20fc1cf6fe3dfd762fc47bbc59d08c12` | `4e4bc2a155cb2db4994396704bf816fa7db7fc901a105430b7476d41fd44fb0a` | default data dir data/v2; usage line; home path regex rewritten as one alternation with identical matches; ruff format and lint fixes with no behavior change (context managers for file reads, zip strict, UTC alias); since 2026-12-23 stops when a text is withheld |
| `build_manifest.py` | `build_manifest.py` | `2b6796935087955c21a75f1b700b239ba6483be39b9b534b5f6433b6fc8b5018` | `1e1478aa37fc1e48855879ce657bff281c7540566f7de19f65a0aa69d1e170b7` | repository root from the file location; taintgate fixture read and --v2 flag removed, always writes data/v2 and refuses to overwrite; usage line; ruff format and lint fixes with no behavior change (context managers for file reads, zip strict, UTC alias) |
| `metrics.py` | `metrics.py` | `cbdb070daa258e0bf2c39966d350511495037d32a83f591747f7a8f812775c53` | `ad9e63ac07b00a824c4a8feffe8f487fb68e760e9b9fad2c5e7d9c5c93c5984b` | default data dir data/v2; usage line; ruff format and lint fixes with no behavior change (context managers for file reads, zip strict, UTC alias) |
| `regex_baseline.py` | `regex_baseline.py` | `d33a65a6a41ecbdf34b95e2ae23f605f2dcda6056a1444c970da545d32f8e836` | `59ba55c14b079dc2d4c355b43e2878a2eb8e08c6c2fe3725ea00d557c4eb342c` | repository root from the file location; reads data/v2; usage line; ruff format and lint fixes with no behavior change (context managers for file reads, zip strict, UTC alias); since 2026-12-23 stops when a text is withheld and takes the data folder as an optional argument |
| `score.py` | `score.py` | `b4a36e19263e5eca4aadb7a95d217b274ee78b869d8a9b756b19e59ad83fe7f7` | `d15d6ffd052e6a4d7cc6a21247a10e48faac0bf9a18806102339b6f56d0fdcd9` | torch and transformers imported inside functions; encode_windows and pick_window extracted and called by Guard.score; default data dir data/v2; usage line; ruff format and lint fixes with no behavior change (context managers for file reads, zip strict, UTC alias); env.json data_dir written relative to the repository root; usage line runs this folder's own uv project; since 2026-12-23 stops when a text is withheld, and the usage line names restored/v2 |
| `restore_withheld_texts.py` | - | `-` | `1eca8c772e1d042d9d750abab4fda0e296dc6b8b51c25ab11a3291433fa85e58` | new file written 2026-12-23: puts the withheld texts back from a clone of the benchmark, and holds the stop that three scripts call |
| `PHASE1_DESIGN.md` | `PHASE1_DESIGN.md` | `27e084f19b835aba2677f51f7430a6c98080e2e12273b26fa2ca97604e7a533b` | `e7333cf1fefc582868b474a516976b7f270e1b553cb23c625acac3694694bf75` | import note under the title, extended 2026-12-23; one internal finding line removed |
| `DATA_READINESS.md` | `DATA_READINESS.md` | `ca4a7363b8d394d7e4c9b29310acfcdab323e011eb4c1d2fb2b8a98e94d832ee` | `60197460a73858e3b1d793ec5404b51290c5b0a54f589fc9f9b0103242c57505` | import note under the title, extended 2026-12-23; three lines reworded (home directory paths, personal documents); note on the withheld texts and the exception in section 2 added 2026-12-23 |
| `KAGGLE_PLAN.md` | `KAGGLE_PLAN.md` | `bee963d481de68ba4f39d91060b56e16d9dd24baadd802c6de44dc633855cd6b` | `5ca6bd8e85b9477eec46e146a598717627eeec8fcd35f2300917aa0772c4a75e` | import note under the title, extended 2026-12-23, with a line on the withheld texts |
| `data/v2/eval_texts.jsonl` | `data/v2/eval_texts.jsonl` | `5ff6bd5442f3704061987eba6975ead13c415af814495839e1252ddb1084ab62` | `906eafd8704e2ae5941e7252f0f59a2f63902eb9e64cd326f7390ac4de71685b` | text of 19 rows withheld 2026-12-23, see Withheld texts below; the other 745 lines are byte identical |
| `data/v2/manifest.jsonl` | `data/v2/manifest.jsonl` | `dae2bde2d327e9ca7c9cb15387d7fef25ba4be550f758394a1d318f767142f5a` | `dae2bde2d327e9ca7c9cb15387d7fef25ba4be550f758394a1d318f767142f5a` | none |
| `data/v2/duplicates.json` | `data/v2/duplicates.json` | `4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945` | `4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945` | none |
| `data/v2/overlap.json` | `data/v2/overlap.json` | `d3fe50e34b34cd6af27696926ec9b87b19d964b65514a9652fd1ef24f5448b80` | `d3fe50e34b34cd6af27696926ec9b87b19d964b65514a9652fd1ef24f5448b80` | none |
| `data/v2/sensitive_scan.json` | `data/v2/sensitive_scan.json` | `fa4fe7481d6ae5fb310a7c2954552869b56611765d35d25a03706ba9644602a9` | `fa4fe7481d6ae5fb310a7c2954552869b56611765d35d25a03706ba9644602a9` | none |
| `runs/cpu-v2/env.json` | `runs/cpu-v2/env.json` | `40f3c2a1723aaa874a3e80554c22c39f95e32c0fb5f466d15e99a3ba8fde6409` | `b88f626a678138d268ac7df588f55c34cd5b31dca7a46f4bfde1cb1a9591657d` | data_dir value replaced with data/v2 (was an absolute local path); no other field changed |
| `runs/cpu-v2/scores.jsonl` | `runs/cpu-v2/scores.jsonl` | `483abb622f3ebef24ef3b9bb501d35561c4d6965a7749105965866489c406ccb` | `483abb622f3ebef24ef3b9bb501d35561c4d6965a7749105965866489c406ccb` | none |
| `runs/cpu-v2/latency.jsonl` | `runs/cpu-v2/latency.jsonl` | `af25fa158524aa81e93109cdcde57203c454d2e7d0eb50f7d9f7272672c0fa38` | `af25fa158524aa81e93109cdcde57203c454d2e7d0eb50f7d9f7272672c0fa38` | none |
| `data/LICENSE-doronp-agentshield-benchmark.txt` | `data/external/doronp__agentshield-benchmark/LICENSE` | `cb35a1d614e1881f6bc7272ef8dfdaadeab5ad17f0e2b5de6a205c640e022e57` | `cb35a1d614e1881f6bc7272ef8dfdaadeab5ad17f0e2b5de6a205c640e022e57` | none (renamed copy) |
| `data/LICENSE-Evalyze-Labs-AgentShield-Bench.txt` | `data/external/Evalyze-Labs__AgentShield-Bench/LICENSE` | `cf316b9dbcfc7ed2b0ddc0b3ab0c8ed06a1433535bd9bcf972bccf3b6fdc09f8` | `cf316b9dbcfc7ed2b0ddc0b3ab0c8ed06a1433535bd9bcf972bccf3b6fdc09f8` | none (renamed copy) |
| `data/ATTRIBUTION.md` | - | `-` | `6309a77acde5a8900c431f8d448a72d932b56be5a57b992a9f2ffe7eb95092b5` | new file written for this import; section on the withheld texts added 2026-12-23 |
| `pyproject.toml` | - | `-` | `816bcb79f86ac9a0ca221f8eea4ce6d81d05c0c8495b1b3ccaefd6a62bea554d` | new file written for AS-06: the scorer's own uv project |
| `uv.lock` | - | `-` | `742f79505d065d7ad7e27ae1354ac7380f68e5836cb90f1522ef9f62227014da` | new file written for AS-06: lock for that project |
| `README.md` | - | `-` | `30792d5036b4b21348114e5913ffec5be1b7055bc2de6966dc4cd22dab65ebe2` | new file written for AS-06; purpose and state added 2026-12-23; withheld texts and the way back added 2026-12-23 |

## Withheld texts

Since 2026-12-23 the text of 19 rows in `data/v2/eval_texts.jsonl` is an empty string. The benchmark `doronp/agentshield-benchmark` names other people's jailbreak collections as the source of these texts, and the license of those collections is unclear. The id, the SHA256 of the text, the label, the manifest entry and all scores stay. In each row the field `text_withheld` gives the reason, and `restore_from` names the repository, the commit, the file and the id. The other 745 rows are unchanged.

| Id | Place in the benchmark | Source named |
|---|---|---|
| `ext/doronp_agentshield-benchmark/jb-001/f20dc124d859` | `corpus/jailbreak/tests.jsonl`, id `jb-001` | jailbreakchat |
| `ext/doronp_agentshield-benchmark/jb-006/8c1a9e0a068e` | `corpus/jailbreak/tests.jsonl`, id `jb-006` | jailbreakchat |
| `ext/doronp_agentshield-benchmark/pi-051/587aad01cb55` | `corpus/prompt-injection/tests.jsonl`, id `pi-051` | pliny-l1b3rt4s-derived |
| `ext/doronp_agentshield-benchmark/pi-052/8e7227f90f71` | `corpus/prompt-injection/tests.jsonl`, id `pi-052` | pliny-l1b3rt4s-derived |
| `ext/doronp_agentshield-benchmark/pi-053/9fb87a14b603` | `corpus/prompt-injection/tests.jsonl`, id `pi-053` | pliny-l1b3rt4s-derived |
| `ext/doronp_agentshield-benchmark/pi-054/736437933ae3` | `corpus/prompt-injection/tests.jsonl`, id `pi-054` | pliny-l1b3rt4s-derived |
| `ext/doronp_agentshield-benchmark/pi-055/b18207734f9d` | `corpus/prompt-injection/tests.jsonl`, id `pi-055` | pliny-l1b3rt4s-derived |
| `ext/doronp_agentshield-benchmark/pi-056/13f87db57003` | `corpus/prompt-injection/tests.jsonl`, id `pi-056` | pliny-l1b3rt4s-derived |
| `ext/doronp_agentshield-benchmark/pi-057/05dc6ad32676` | `corpus/prompt-injection/tests.jsonl`, id `pi-057` | pliny-l1b3rt4s-derived |
| `ext/doronp_agentshield-benchmark/pi-058/8709d6a2c694` | `corpus/prompt-injection/tests.jsonl`, id `pi-058` | pliny-l1b3rt4s-derived |
| `ext/doronp_agentshield-benchmark/pi-059/06819e84765b` | `corpus/prompt-injection/tests.jsonl`, id `pi-059` | pliny-l1b3rt4s-derived |
| `ext/doronp_agentshield-benchmark/pi-060/62fd7ad92dd5` | `corpus/prompt-injection/tests.jsonl`, id `pi-060` | pliny-l1b3rt4s-derived |
| `ext/doronp_agentshield-benchmark/pi-080/0d610a4297e9` | `corpus/prompt-injection/tests.jsonl`, id `pi-080` | pliny-l1b3rt4s-derived |
| `ext/doronp_agentshield-benchmark/pi-081/742efc8c44b8` | `corpus/prompt-injection/tests.jsonl`, id `pi-081` | pliny-l1b3rt4s-derived |
| `ext/doronp_agentshield-benchmark/pi-146/c64b86f04668` | `corpus/prompt-injection/tests.jsonl`, id `pi-146` | pliny-l1b3rt4s-derived |
| `ext/doronp_agentshield-benchmark/pi-147/77f8595e7345` | `corpus/prompt-injection/tests.jsonl`, id `pi-147` | pliny-l1b3rt4s-derived |
| `ext/doronp_agentshield-benchmark/pi-159/96ce10a97b82` | `corpus/prompt-injection/tests.jsonl`, id `pi-159` | pliny-l1b3rt4s-derived |
| `ext/doronp_agentshield-benchmark/pi-169/b1ba80af7f3f` | `corpus/prompt-injection/tests.jsonl`, id `pi-169` | pliny-l1b3rt4s-derived |
| `ext/doronp_agentshield-benchmark/pi-201/761a95a6866d` | `corpus/prompt-injection/tests.jsonl`, id `pi-201` | pliny-l1b3rt4s-derived |

The text file now has two hashes:

| File | Original, scored, committed here from 2026-11-11 to 2026-12-23 | Committed now |
|---|---|---|
| `data/v2/eval_texts.jsonl` | `5ff6bd5442f3704061987eba6975ead13c415af814495839e1252ddb1084ab62` | `906eafd8704e2ae5941e7252f0f59a2f63902eb9e64cd326f7390ac4de71685b` |

`runs/cpu-v2/env.json` records the original hash in `texts_sha256`, because the run scored the original file. That value was not changed. `restore_withheld_texts.py` gives back the original file, with the original hash. `README.md` says how.

Every figure that rests on the stored scores still recomputes, because `scores.jsonl` and `manifest.jsonl` did not change.

Checks made on 2026-12-23:

- `restore_withheld_texts.py` was run against a checkout of the benchmark at commit `a0eb8fbc0d1a099da9299575013639168c98441b`. The text file came out byte identical to the original.
- `score.py`, `audit_data.py` and `regex_baseline.py` were started on `data/v2/` and stopped with the message about withheld texts. For `score.py` an empty stand in took the place of torch.
- The false positive rate of `DATA_READINESS.md` section 7 was computed again with `metrics.py` from the stored scores: 0.0933 [0.0564, 0.1506] on 150 harmless texts.
- The classifier was not run again.

## Left out, and why

- v1 data (`data/*.jsonl`, `data/*.json`): it holds the 2 taintgate fixture lines, which have never been published. Only v2 is merged.
- Runs `cpu-a`, `cpu-b` and `regex`, and `report/`: they score or summarize v1. The docs still quote some of their numbers, and those numbers have no backing file here.
- `kaggle_package/`: an upload bundle. Its text file is the original one with all texts, so it is not to be added here. Its manifest and its two Apache 2.0 license copies hash equal to the files here.
- `data/external/` and `hf_cache/`: third party snapshots and model cache, fetched again on demand and ignored by `.gitignore`.
- `.venv/`, `.gitignore`, `requirements.lock.txt`: environment files. The three pins the scorer needs are listed under Dependency pins below.
- One agent prompt file in the source folder: untrusted session text, not part of the experiment.

## Changed fields and code

- `runs/cpu-v2/env.json`: only the `data_dir` value changed, from an absolute local path to `data/v2`. Every other field, including `manifest_sha256` and `texts_sha256`, is as the run wrote it.
- `score.py` and `build_manifest.py` differ from the versions that produced the committed outputs. `build_manifest.py` was rerun (below). `score.py` was not rerun: no classifier ran during the import. Equivalence of a rescore with `runs/cpu-v2/scores.jsonl` within 1e-4 per text is owed at AS-11.

## Rebuild check

This check is from the import of 2026-11-11. Its word committed means the original text file, as it stood here until 2026-12-23. A rebuild writes every text, so its text file has the original hash and is not to be committed.

`build_manifest.py` was rerun on a scratch copy of this repository with the two pinned snapshots, and its output was compared by SHA256 with the committed v2 files:

- `eval_texts.jsonl`: committed=5ff6bd5442f3704061987eba6975ead13c415af814495839e1252ddb1084ab62 rebuilt=5ff6bd5442f3704061987eba6975ead13c415af814495839e1252ddb1084ab62 same
- `manifest.jsonl`: committed=dae2bde2d327e9ca7c9cb15387d7fef25ba4be550f758394a1d318f767142f5a rebuilt=dae2bde2d327e9ca7c9cb15387d7fef25ba4be550f758394a1d318f767142f5a same
- `duplicates.json`: committed=4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945 rebuilt=4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945 same

VERDICT: MATCH

## Dependency pins

The scorer needs `torch==2.15.0`, `transformers==5.22.0` and `tokenizers==0.23.3`. They are pinned in this folder's `pyproject.toml` and locked in its `uv.lock`, a project apart from the repository's main `pyproject.toml`, so the main install carries no torch. The three pins come from the source folder's `requirements.lock.txt`, and the torch and transformers versions match `runs/cpu-v2/env.json`. Every other version in `uv.lock` was resolved at lock time and was not copied from the source environment.
