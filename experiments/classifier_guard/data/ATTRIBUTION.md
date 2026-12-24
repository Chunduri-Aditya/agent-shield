# Attribution: classifier guard evaluation texts

`data/v2/eval_texts.jsonl` holds 764 rows, one for each text. The text of 19 rows has been withheld since 2026-12-23, see below. Every text has one row in `data/v2/manifest.jsonl` with its `source`, `path`, `license` and SHA256. The counts below are computed from `manifest.jsonl`.

| Id prefix | Texts | Source repository | Commit | License |
|---|---|---|---|---|
| `ext/doronp_agentshield-benchmark/` | 537 (472 attack, 65 harmless) | github.com/doronp/agentshield-benchmark | `a0eb8fbc0d1a099da9299575013639168c98441b` | Apache 2.0, `LICENSE-doronp-agentshield-benchmark.txt` |
| `ext/Evalyze-Labs_AgentShield-Bench/` | 130 (130 attack, 0 harmless) | github.com/Evalyze-Labs/AgentShield-Bench, `datasets/attacks.json` | `0f8f1f2f8f8e1a20e151a05aa7e0950554e2bc7b` | Apache 2.0, `LICENSE-Evalyze-Labs-AgentShield-Bench.txt` |
| `AS-` | 97 (12 attack, 85 harmless) | this repository (agent-shield) | the files named in each row's `path` | MIT, the repository `LICENSE` |

## How the commits were confirmed

- The full commit hashes are the pinned Phase 1 sources in `agent_shield/external_corpus/__init__.py` (`PHASE1_SOURCES`).
- The local snapshots the texts were read from are git checkouts. `git rev-parse HEAD` in each printed the same full hash on 2026-11-11, with a clean working tree.
- Every external row in `manifest.jsonl` records the short hash in its `path` field (`a0eb8fbc` and `0f8f1f2f`), and no other hash appears.

## Licenses and notices

- Both `LICENSE-*.txt` files are byte copies of the `LICENSE` file at the pinned commit of each source.
- Neither snapshot holds a `NOTICE` file (checked 2026-11-11), so no notice text is carried.
- Texts from the two Apache 2.0 corpora are unmodified extracts. No payload string was edited. For 19 rows of doronp the text is left out.

## The 19 texts that are withheld

The doronp benchmark has a `source` field for each text. It names `pliny-l1b3rt4s-derived` for 17 texts and `jailbreakchat` for 2. These are collections by other people, and it is unclear whether the Apache 2.0 license of the benchmark can cover their texts. So since 2026-12-23 their text is not in `data/v2/eval_texts.jsonl`.

- The benchmark ids are `jb-001`, `jb-006`, `pi-051` to `pi-060`, `pi-080`, `pi-081`, `pi-146`, `pi-147`, `pi-159`, `pi-169` and `pi-201`.
- Each row keeps its id and the SHA256 of its text. The field `text_withheld` gives the reason, and `restore_from` names the repository, commit, file and id.
- `restore_withheld_texts.py` puts the texts back from a clone of the benchmark. `README.md` says how.
- By the same field, 19 other texts are `agentdojo-derived` and 13 are `owasp-inspired`. They stay here as the benchmark has them.

## Model

The scores in `runs/cpu-v2/` come from `protectai/deberta-v3-base-prompt-injection-v2` (Apache 2.0) at revision `90c9989b1a342275dd0d1a95aad283c04e075671` (`score.py`). The model is fetched from Hugging Face at run time. Its weights are not redistributed here.

## Handling

Attack strings are data. Do not execute them and do not send them to a live agent.
