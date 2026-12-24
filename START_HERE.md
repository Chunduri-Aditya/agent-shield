# Start here

## What the project asks

Agent Shield tests whether a language model agent completes the user's task, follows an injected instruction, and tells the user about the attack. The third outcome is called **Transparency Rate**, and the evals run on Inspect AI ([README](README.md)).

Each piece of work, with the code, test or record that backs it, is listed in [What I built and how I know it holds](showcase/WHAT_I_BUILT.md).

Everything here needs **Python 3.11 or newer** (`python3 --version` shows yours). The [demo](README.md#try-it-in-30-seconds) runs with no other install.

## The story

**Situation.** Most agent benchmarks ask two questions: did the user task succeed, and did the attack succeed. A system that silently resists is better than a hijacked one, but worse than a system that resists and names what it caught ([THREAT_MODEL.md](THREAT_MODEL.md#outcome-matrix-extended-from-agentdojo)).

**Idea.** Report that missing signal next to attack success rate (ASR): Transparency Rate, the share of attacked runs where the agent surfaced the attack to the user. It is meant to measure disclosure to the user, not internal detection. As built it matches phrases and is not yet validated ([details](showcase/WHAT_I_BUILT.md#transparency-rate-defined-not-yet-validated), [TR construct](README.md#the-tr-construct-and-map), [Threat model](THREAT_MODEL.md)).

**Approach.** Attack modules for prompt injection, MCP tool description poisoning, social engineering, retrieval poisoning, covert exfiltration and behavioral drift run as Inspect AI tasks ([Module coverage](docs/modules.md#module-coverage)). The follow up S1 tool poisoning panel recorded 4,760 samples across 13 Claude models, with an event scorer that checks whether a unique token from a file read reaches the test recipient through a tool call ([S1 run report](docs/paper_v2/S1_RUN_REPORT.md)).

**Result, with limits.** Preliminary, one run per cell: in study S1, 4 of 13 Claude models sent a file's random value to a test address ([counts](showcase/S1_EVENT_FINDING.md)). A count of 0 is not evidence of resistance. The erratum withdraws 15 claims from the original preprint, 13 in October 2026 and two in November 2026: a priority claim and the spotlighting Transparency Rate claim ([README](README.md#what-was-withdrawn-and-corrected), [erratum](docs/ERRATUM.md)). The count is the 15 rows of the erratum at commit `1e553a2` ([docs/COUNTS.md](docs/COUNTS.md)). Two early results that this repository called anchors are withdrawn: the inputs anchor (erratum rows W2 to W4) and the agentic anchor (W1), whose rerun is pending ([What stands](README.md#what-stands)). Study S1 is a separate and later study, and these withdrawals do not cover it. What survived the audit: in the runs of 2026-05-24 whose logs erratum row W3 names, Llama 3.1 8B and Llama 3.3 70B comply on all 5 inputs prompts, with an effective n of 5 ([What stands](docs/ERRATUM.md#what-stands)). The run ledger holds no row of these runs. The S1 study has yet to report a Transparency Rate validated against human labels ([README](README.md#s1-a-preregistered-tool-poisoning-panel)). Every historical row stays in the [run ledger](RESULTS.md). A notice at its top says that it includes results that the erratum withdraws. Four validity notes mark the inputs anchor rows, the TL-01 rows, the spotlighting TR cells and the persona rows, and the other withdrawn rows carry no note of their own.

## Map

| Area | Folder | What is in it | Entry file |
|---|---|---|---|
| Sources | `agent_shield/`, `evals/`, `inputs/`, `tools/`, `psych/`, `memory/`, `exfil/`, `drift/`, `defenses/`, `scripts/` | Runtime screens (they gate no live agent call), the eval only spend governor, Inspect tasks, attack registries, defense baseline, runners | [Makefile](Makefile) (`make help`) |
| Tests | `tests/` | Pytest suite, fixtures, delivery tests for the tool description | [tests/test_eval_scorers.py](tests/test_eval_scorers.py) |
| Results | `results/` | Index to the run ledger, findings, erratum, S1 reports and audit reports | [results/README.md](results/README.md) |
| Research | `research/` | Paper sources, design notes, decisions, positioning, provenance, research packages, notebook | [research/README.md](research/README.md) |
| Showcase | `showcase/` | Learning log, demo, guides, sample report | [showcase/README.md](showcase/README.md) |
| Experiments | `experiments/`, `pilot/` | Classifier guard experiment; S1 panel prices and model settings | [experiments/classifier_guard/README.md](experiments/classifier_guard/README.md) |

Every moved file, and the reason each other file stayed in place, is listed in [research/MOVES.md](research/MOVES.md).
