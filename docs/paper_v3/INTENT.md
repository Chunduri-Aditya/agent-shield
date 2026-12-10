# Intent for paper v3

Status: confirmed by the author on 2026-12-09, with the picks 1A, 2A, 3A, 4A and 5A.
Base commit: `60a7f34` on the branch `paper/v2-format`. Work branch: `paper/v3`.

Update of 2026-12-10: the author decided the proposals and approved the edit of
`docs/paper_v2/DECISIONS.md`. Rows D70 to D80 of that file and amendments A4, A5 and A6 of
`docs/paper_v2/prereg/S1_AMENDMENTS.md` record the decisions. The lines below that keep the
decisions file unchanged, and the open approval under "What still needs a person", describe the
work before that date.

## Goal

Build `docs/paper_v3/PAPER_V3.md` beside draft 4 of the v2 paper. The new draft answers each ground
of the review of draft 4 that code and records can answer. Each ground that needs a person or a
paid run gets a work packet, and the draft says plainly that the result does not exist yet.

## Done looks like

- Nine commits on `paper/v3`, one per slice, each with its tests.
- `docs/paper_v2/PAPER_V2.md`, `docs/paper_v2/DECISIONS.md` and every file under a `sealed/` folder
  are byte identical to the base commit.
- Each number of `PAPER_V3.md` outside a quote is a marker of
  `results/paper_v3/PAPER_V3.numbers.json`, and the number check passes.
- Each quote of `PAPER_V3.md` is a marker that `scripts/v2/check_quotes.py` finds in its source.
- No paid model call was made.

## Locked decisions

| Pick | Decision |
|---|---|
| 1A | The paper drops the NeMo Guardrails note, the DW-01 note and the image injection study. The AgentDojo audit becomes a main section. The image injection study is not rerun. |
| 2A | Section 3 is a related work table of about 12 papers on the parts P1 to P5. Each cell rests on a checked quote. The table gives no count over the literature. The sealed map files stay closed. |
| 3A | The judge 2 runner and the direct send control are built and proven on `mockllm/model` only. |
| 4A | No venue template yet. The generator gets an `--anonymous` flag. The public git history limits what that flag can hide, and the documents say so. |
| 5A | A script may open only the 30 run logs of S1 and `ledger.jsonl`. It prints counts and SHA-256 hashes only, never text of a transcript. The qualitative failure sample waits until the blind labels are complete. |

## Protected records

- `docs/paper_v2/PAPER_V2.md` (draft 4) is the checked record and does not change.
- `docs/paper_v2/DECISIONS.md` does not change. Each proposed decision row and each proposed
  amendment is a file under `docs/paper_v3/proposals/`, and none is in force until the author
  approves it.
- Sealed paths stay closed beyond line counts.
- The files that the S1 setup record pins do not change.

## Rules that hold

- D48 stays at 100 items for the second human labeller.
- D52 decides which judge carries the headline estimate.
- The labels D1 to D4 of Section 4.2 belong to the cited paper and stay. The decision ids of this
  repository leave the prose.
- The prose of `PAPER_V3.md` holds no "first", no "novel" and no hyphen. Code, model ids, paths,
  addresses and quotes keep theirs. A script checks this.
- No number is typed by hand.

## Slices

| Slice | Content |
|---|---|
| a | Branch, this file, the proposals folder, the baseline |
| b | AgentDojo: cluster bootstrap, four views, the blind sheet of the 26 answers |
| c | S1: the view over all episodes, the raw diagnostic for Opus 5.5, the draft amendment for the minimum of answered prompts, the gated utility table |
| d | The quote checker as a tracked script, the hash list of the S1 logs, the same turn timing audit |
| e | The gate and the PPI runner, which fail closed, on synthetic data |
| f | The judge 2 runner and the direct send control on `mockllm/model`, and the approval packets |
| g | `scripts/v2/paper_v3_numbers.py` and `docs/paper_v3/PAPER_V3.md` |
| h | Generator: source flag, `--anonymous`, interval cells that do not wrap, reference entries |
| i | Final checks, a claim check on another model, the morning report |

## Out of scope

- A push, a pull request, a Pages run, an upload.
- Any paid model call.
- A rerun of the image injection study.
- A change to the preregistered rules. A refinement is a proposal with a date, reported beside the
  preregistered view.

## What still needs a person

- The practice round and the blind held out labels of S1. The gate needs 140, and they are not
  complete.
- The second human labeller for 100 items.
- The paid runs: judge 2 on the answered S1 samples, and the direct send control.
- The approval of each file under `docs/paper_v3/proposals/`.
- The PDF build and the full test suite, which run in the author's terminal.
