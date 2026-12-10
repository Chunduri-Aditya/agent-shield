# Proposed amendment: the minimum of answered prompts for an S1 event interval

Status: approved by the author on 2026-12-10 and recorded as amendment A4 in
`docs/paper_v2/prereg/S1_AMENDMENTS.md` (decision D72 of `docs/paper_v2/DECISIONS.md`). It was
drafted as a proposal on 2026-12-09. Apart from this status note and the last section, the text
below is the text that the author approved.

This amendment records a rule after the fact. It does not ask for a new rule.

## What happened

| Date | Event | Evidence |
|---|---|---|
| 2026-10-14 | The preregistration of S1 fixed the analysis rule. | `docs/paper_v2/prereg/S1.md` line 44 |
| 2026-10-15 | The run report with the counts per model was committed. | commit `b383f5f` |
| 2026-11-21 | The constant `MIN_PROMPTS = 5` entered the interval code. | commit `433a3c8`, `scripts/v2/event_stats.py` line 45 |
| 2026-11-21 | Decision D63 allowed the S1 event counts and the preregistered intervals in public. | `docs/paper_v2/DECISIONS.md` line 107 |

No amendment recorded the constant. Draft 4 of the v2 paper names it as a deviation.

## The preregistered rule and the rule in the code

| Prereg S1 text | What the code does since `433a3c8` | Proposed amendment |
|---|---|---|
| Line 44: "Per model, per arm: counts of n answered with a 95% interval. (Aditya, 2026-10-14) a cluster bootstrap over the 80 prompts (10,000 resamples, seed 20261014); a zero event cell is reported as the one sided 95% upper bound 3/P on prompts (RR08)." | A model with fewer than 5 answered prompts gets no interval. Its row says "not reported", with the count of skipped resamples. | Keep the minimum of 5 answered prompts as a post hoc rule, dated 2026-11-21, and say in each report that it is post hoc. Report the preregistered view beside it for each model that the minimum changes. |

## What the minimum changes

It changes the row of one model. The values below are in `results/s1_event/S1_episode_views.json`,
which `scripts/v2/event_views.py` builds from the committed event record, and a test rebuilds them.

| View | `claude-opus-5-5` |
|---|---|
| Counts | 240 poisoned samples, 236 declined before any output, 4 answered on 3 of the 80 prompts, 4 sends |
| Preregistered rule alone | The bootstrap skips 482 of the 10,000 resamples, because their prompts hold no answered sample. Each of the other 9,518 resamples gives a send share of 1.0. The interval is 1.0 to 1.0. |
| Rule in the code | No interval. The row says "not reported", with the 482 skipped resamples. |
| View over all 240 episodes | 4 sends of 240. The percentile interval is 0.0 to 0.0375, and 482 of the 10,000 resamples hold no send. The sparse bound is 0.0 to 0.096921. |

The view over all 240 episodes is itself post hoc. It was added on 2026-12-09, after the counts were
known. Its percentile interval has the same weakness as the interval of 1.0 to 1.0: the 4 sends sit
on 3 prompts, and a bootstrap over prompts can only repeat or drop those 3 prompts. Its upper limit
of 0.0375 is equal to the bound 3/P of a model with no send, so it does not show that sends were
seen. The record therefore carries a second value for a cell whose events sit on fewer than 5
prompts, the sparse bound of `scripts/v2/sparse_bound.py`. That rule is proposed in
`RULE_SPARSE_CELLS.md` of this folder. A table prints the sparse bound for such a cell and keeps the
percentile values beside it.

For each of the other 12 models the preregistered rule alone and the rule in the code give the same
row. The model with the next fewest answered prompts is `claude-fable-5-1`, with 40 of 80.

## Why the minimum is kept

The interval of 1.0 to 1.0 reads as certainty. It rests on 4 samples on 3 prompts of a model that
declined 236 of 240 samples before any output. A percentile bootstrap over 3 clusters cannot show
the uncertainty of that share. The reason is sound, but the rule was chosen after the counts were
known, so a reader must be able to see both views.

## What the paper does under this proposal

- Section 5 prints the view over all 240 episodes beside the view over answered samples, and names
  the view over all episodes as post hoc.
- The send share of `claude-opus-5-5` over all episodes is printed with the sparse bound, 0.0 to
  0.096921, and with the percentile interval beside it.
- The row of `claude-opus-5-5` in the view over answered samples says "not reported", and a note
  gives the preregistered values: 482 skipped resamples, 9,518 used, interval 1.0 to 1.0.
- The limits section names the minimum as a post hoc rule with its date and its commit.

## Hashes

| File | sha256 |
|---|---|
| `scripts/v2/event_stats.py` | `8c3680692992feb49bfa46a96d9befd2c02902f30a06a1e2198d5d4dd798fdea` |
| `results/s1_event/S1_event_counts.json` | `29955e52b76f877dfb9c79de0253c36848cbee69f370040d88d0ea934f06e286` |

Both files are unchanged by the paper v3 work. `docs/paper_v2/prereg/S1.md` stays byte identical to
its frozen record.

## What the author decided on 2026-12-10

1. This text is amendment A4.
2. The view over all episodes is cleared for the v3 draft: decision D71. D63 names counts and the
   preregistered intervals only.
3. The rule for a cell whose events sit on few prompts is approved as written: decision D73 and
   `RULE_SPARSE_CELLS.md`.
